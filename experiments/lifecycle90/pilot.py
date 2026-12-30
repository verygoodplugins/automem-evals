"""Public CPU lab pilot. Entry point runs only inside an isolated automem-bench worker."""

import datetime as dt
import hashlib
import json
import logging
import math
import os
import statistics
import subprocess
import sys
import time
import uuid
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

REV = "8e825a9df23701c5cfdf587676b86afe43723c6d"
MODEL = "BAAI/bge-small-en-v1.5"
DAYS = (1, 7, 30, 90)
ARMS = ("cold", "native", "inline", "written", "cluster", "decay")
BUDGET = 100
START = dt.datetime(2025, 1, 1, 12, tzinfo=dt.timezone.utc)  # noqa: UP017 - Python 3.10


def history(project, split, day):
    """Emit only new observations, directed links, retirements and current probes."""
    name, topic, service, old, new, database, detail = project
    dev = split == "dev"
    docs, links, retire = {}, [], []

    def add(key, content, importance=0.55, kind="Context"):
        docs[key] = {"content": content, "importance": importance, "type": kind}

    if day == 1:
        add(
            "design",
            f"{name} chose {database} for durable {topic} storage.",
            0.96,
            "Decision",
        )
        add(
            "route",
            f"{name} {topic} depends on the {service} gateway."
            if dev
            else f"All traffic for {name} goes through {service}, including {topic}.",
        )
        add(
            "old",
            f"{old} owns the {service} gateway."
            if dev
            else f"Escalation directory for {service} lists {old} as the responder.",
        )
        add(
            "temporary", f"{name} temporary {topic} workaround is a manual retry.", 0.32
        )
        add("hot", f"{name} recovery instructions are in binder alpha.", 0.6)
        add("idle", f"{name} audit instructions are in binder beta.", 0.6)
        links.append(("route", "old"))
    if day == 7:
        for i in range(6):
            note = f" The sample finish was {detail}." if i == 2 else ""
            add(
                f"log{i}",
                (
                    f"{name} {topic} daily briefing shift {i}. Review the retry queue."
                    if dev
                    else f"Shift {i} report from {name}. Inspect {topic} retry backlog again."
                )
                + note,
                0.45,
            )
    if day == 30:
        add(
            "new",
            f"{new} now owns the {service} gateway."
            if dev
            else f"Escalation duty for {service} transferred to {new}.",
        )
        add(
            "fix",
            f"{name} permanent {topic} fix is automatic failover.",
            0.85,
            "Decision",
        )
        links.append(("route", "new"))
        retire = ["old", "temporary"]
    if day == 90:
        add(
            "withdrawal",
            f"{service} coverage ended. No replacement has been appointed.",
        )
        links.append(("route", "withdrawal"))
        retire = ["new"]
    owner = "old" if day < 30 else "new" if day == 30 else "withdrawal"
    probes = [
        (
            "dependency" if day != 90 else "absence",
            f"Who owns the upstream gateway used by {name}?"
            if dev
            else f"Whom do I page for the service behind {name}?",
            ["route", owner],
        ),
        (
            "durable",
            f"Which database did {name} choose?"
            if dev
            else f"Where does {name} persist {topic}?",
            ["design"],
        ),
        (
            "repair",
            f"How does {name} handle {topic} failures?",
            ["temporary" if day < 30 else "fix"],
        ),
    ]
    if day >= 7:
        probes.append(
            (
                "detail",
                f"Which sample finish did {name} report?"
                if dev
                else f"What material was noted during the {name} shifts?",
                ["log2"],
            )
        )
    if day >= 30:
        probes.append(
            ("history", f"Who first handled {service} before the handover?", ["old"])
        )
    prefix = name + "/"
    return (
        {prefix + k: v for k, v in docs.items()},
        [(prefix + a, prefix + b) for a, b in links],
        [prefix + k for k in retire],
        [
            (name, kind, query, [prefix + k for k in keys])
            for kind, query, keys in probes
        ],
    )


def events(projects, split, day):
    rows = [history(p, split, day) for p in projects]
    docs = {k: v for row in rows for k, v in row[0].items()}
    assert len(docs) == sum(len(row[0]) for row in rows)
    return (docs, *([v for row in rows for v in row[i]] for i in (1, 2, 3)))


def measure(rows, required, stale, budget=BUDGET):
    """Count complete source texts, never link IDs alone. Also scan the uncapped envelope."""
    visible, words = set(), 0
    for row in rows[:5]:
        for segment in [row, *(row.get("relations") or [])]:
            mem = segment.get("memory") or {}
            text = mem.get("content") or mem.get("summary") or ""
            size = len(text.split())
            if not size or words + size > budget:
                continue
            words += size
            visible.add(text)
    envelope = json.dumps(rows, ensure_ascii=False)
    return (
        int(set(required) <= visible),
        int(any(s in envelope for s in stale)),
        words,
    )


def verify_response(response, mode, invalid_ids):
    vector = response["vector_search"]
    assert vector["enabled"] and vector["matched"], "vector search fallback"
    if mode == "current":
        for row in response["results"]:
            assert row["id"] not in invalid_ids
            for edge in row.get("relations") or []:
                memory = edge.get("memory") or {}
                if memory.get("id") in invalid_ids:
                    assert set(memory) == {"id"}, "retired inline evidence"


def audit(pairs, actual, groups, scores, retired, visible):
    return {
        "missing_links": len(pairs - actual),
        "duplicate_clusters": len(groups) - len(set(groups)),
        "excessive_decay": sum(v < floor - 1e-6 for v, floor in scores),
        "invalid_current": len(retired & visible),
    }


def controls():
    good = {("route", "old")}
    args = [good, good, [("a", "b")], [(0.31, 0.3)], {"old"}, {"new"}]
    clean = audit(*args)
    assert not any(clean.values())
    for i, bad in enumerate([set(), args[2] * 2, [(0.01, 0.3)], {"old", "new"}]):
        changed = args.copy()
        changed[(1, 2, 3, 5)[i]] = bad
        assert list(audit(*changed).values()) == [int(j == i) for j in range(4)]
    return list(clean)


def run(projects, split, arm):
    # Separate product imports and database names per arm. The CPU worker owns teardown.
    name = f"pilot_{split}_{arm}"
    os.environ.update(
        VECTOR_SIZE="384",
        EMBEDDING_PROVIDER="local",
        FALKORDB_GRAPH=name,
        QDRANT_COLLECTION=name,
    )
    import app
    import automem.utils.time as api_time
    import consolidation
    from automem.api import recall
    from automem.config import (
        ENRICHMENT_SIMILARITY_LIMIT,
        ENRICHMENT_SIMILARITY_THRESHOLD,
        SEARCH_WEIGHT_RELEVANCE,
    )
    from automem.embedding.fastembed import FastEmbedProvider
    from automem.enrichment.runtime_helpers import link_semantic_neighbors

    logging.disable(logging.INFO)
    provider = FastEmbedProvider(model_name=MODEL, dimension=384)
    assert provider.model_name == MODEL and provider.dimension() == 384
    app.state.embedding_provider = provider
    app.state.effective_vector_size = 384
    app.init_falkordb()
    app.init_qdrant()
    g, q = app.state.memory_graph, app.state.qdrant
    client = app.app.test_client()

    def read(cypher, **kw):
        return g.query(cypher, kw).result_set

    assert not read("MATCH (m:Memory) RETURN m.id LIMIT 1")
    assert q.count(name, exact=True).count == 0
    assert SEARCH_WEIGHT_RELEVANCE == 0

    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)

    # Includes the function-local datetime import in _compute_recency_score.
    api_time.datetime = recall.datetime = consolidation.datetime = Clock
    handler = recall.handle_recall

    def probe(*args, **kwargs):
        kwargs["on_access"] = None
        return handler(*args, **kwargs)

    recall.handle_recall = probe

    def request(method, url, **kw):
        with patch.object(dt, "datetime", Clock):
            r = client.open(
                url, method=method, headers={"Authorization": "Bearer synthetic"}, **kw
            )
        assert r.status_code in (200, 201), (url, r.status_code, r.data[:200])
        result = r.get_json()
        if url == "/recall":
            verify_response(result, kw["query_string"]["state_mode"], retired_at)
        return result

    retired_at = {}
    vectors, ids, documents, retired, explicit = {}, {}, {}, set(), set()
    counts, day_stats, hits, raw, durations = Counter(), {}, [], [], []

    def cosine(a, b):
        return sum(x * y for x, y in zip(a, b, strict=True)) / (
            math.hypot(*a) * math.hypot(*b)
        )

    embed = provider.generate_embeddings_batch

    def record(texts):
        out = embed(texts)
        assert len(out) == len(texts)
        for t, vec in zip(texts, out, strict=True):
            assert len(vec) == 384 and 0 < math.hypot(*vec) < math.inf
            vectors[t] = vec
        return out

    def unexpected(*_):
        counts["unexpected_embeddings"] += 1
        raise AssertionError("unexpected embedding fallback")

    provider.generate_embeddings_batch = record
    provider.generate_embedding = provider.generate_query_embedding = unexpected
    for day in DAYS:
        instant = START + dt.timedelta(days=day - 1)
        stamp = instant.isoformat()
        assert api_time.utc_now() == stamp
        added, links, removed, probes = events(projects, split, day)
        documents.update(added)
        assert len(documents) == len(ids) + len(added)
        payload = [dict(doc, timestamp=stamp) for doc in added.values()]
        # Stabilize source IDs for ties without changing library or cluster UUIDs.
        fixed = [uuid.uuid5(uuid.NAMESPACE_URL, "pilot90/" + k) for k in added]
        seq = iter(fixed)
        with patch(
            "automem.api.memory.uuid",
            SimpleNamespace(uuid4=seq.__next__, UUID=uuid.UUID),
        ):
            stored = request("POST", "/memory/batch", json={"memories": payload})
        assert stored["memory_ids"] == list(map(str, fixed))
        assert stored["qdrant"] == f"stored ({len(added)})", stored
        ids.update(zip(added, stored["memory_ids"], strict=True))
        assert all(d["content"] in vectors for d in added.values())
        # Batch ingestion has no initial relevance. Equalize eligibility across all arms.
        read(
            "MATCH (m:Memory) WHERE m.id IN $ids SET m.relevance_score = 1.0",
            ids=[ids[k] for k in added],
        )
        q.set_payload(
            collection_name=name,
            payload={"relevance_score": 1.0},
            points=[ids[k] for k in added],
        )
        retired.update(removed)
        for key in removed:
            retired_at[ids[key]] = instant
            request("PATCH", "/memory/" + ids[key], json={"t_invalid": stamp})
        if day > 1:
            q.set_payload(
                collection_name=name,
                payload={"last_accessed": stamp},
                points=[ids[k] for k in ids if k.endswith("/hot")],
            )
            read(
                "MATCH (m:Memory) WHERE m.id IN $ids SET m.last_accessed = $ts",
                ids=[ids[k] for k in ids if k.endswith("/hot")],
                ts=stamp,
            )
        if arm in ("inline", "written", "cluster", "decay"):
            for a, b in links:
                request(
                    "POST",
                    "/associate",
                    json={
                        "memory1_id": ids[a],
                        "memory2_id": ids[b],
                        "type": "RELATES_TO",
                        "strength": 0.95,
                    },
                )
                explicit.add((ids[a], ids[b]))
        if arm == "native":
            for key in added:
                link_semantic_neighbors(
                    graph=g,
                    memory_id=ids[key],
                    get_qdrant_client_fn=lambda: q,
                    collection_name=name,
                    similarity_limit=ENRICHMENT_SIMILARITY_LIMIT,
                    similarity_threshold=ENRICHMENT_SIMILARITY_THRESHOLD,
                    utc_now_fn=api_time.utc_now,
                    logger=logging.getLogger("pilot"),
                )
        if arm == "decay" or (arm == "cluster" and day >= 7):
            engine = consolidation.MemoryConsolidator(g, q, collection_name=name)
            if arm == "decay":
                stats = engine.consolidate(
                    mode="decay", dry_run=False, decay_threshold=0.3
                )
                assert stats["success"] and stats["steps"]["decay"]["processed"] == len(
                    ids
                ), stats
                counts["decay_writes"] += len(ids)
            if day >= 7:
                result = engine.consolidate(mode="cluster", dry_run=False)
                assert result["success"]
                counts["summaries"] += result["steps"]["cluster"][
                    "meta_memories_created"
                ]
        snap = "MATCH (m:MemoryOriginalText) RETURN m.id,m.last_accessed,m.t_invalid,m.relevance_score,m.timestamp,m.content"
        before = {row[0]: row[1:] for row in read(snap)}
        assert set(before) == set(ids.values())
        assert q.count(name, exact=True).count == len(ids)
        points = {
            str(p.id): p
            for p in q.retrieve(
                collection_name=name,
                ids=list(ids.values()),
                with_vectors=True,
                with_payload=True,
            )
        }
        for key, mid in ids.items():
            _access, invalid, score, created, text = before[mid]
            point = points[mid]
            assert (
                text == documents[key]["content"]
                and dt.datetime.fromisoformat(created) <= instant
            )
            assert (
                bool(invalid)
                == (key in retired)
                == bool(point.payload.get("t_invalid"))
            ), key
            if key in retired:
                for value in (invalid, point.payload["t_invalid"]):
                    assert dt.datetime.fromisoformat(value) == retired_at[mid]
            assert cosine(vectors[text], point.vector) > 0.99999
            assert abs(point.payload["relevance_score"] - score) < 1e-6
        groups = [
            tuple(sorted(row[0]))
            for row in read(
                "MATCH (s:MetaMemory)-[:SUMMARIZES]->(m:Memory) RETURN collect(m.id),s.id"
            )
        ]
        assert len(groups) == counts["summaries"] and all(
            len(group) >= 5 for group in groups
        )
        pairs = {
            tuple(row)
            for row in read(
                "MATCH (a:Memory)-[:RELATES_TO]->(b:Memory) RETURN a.id,b.id"
            )
        }
        native = {
            tuple(row)
            for row in read(
                "MATCH (a:Memory)-[:SIMILAR_TO]->(b:Memory) RETURN a.id,b.id"
            )
        }
        assert all((b, a) in native for a, b in native)
        owner = {mid: k.split("/")[0] for k, mid in ids.items()}
        current = {mid for mid, row in before.items() if not row[1]}
        check = audit(
            explicit,
            pairs,
            groups,
            [
                (before[mid][2], documents[k]["importance"] * 0.3)
                for k, mid in ids.items()
            ],
            {ids[k] for k in retired},
            current,
        )
        assert not (
            check["missing_links"]
            or check["excessive_decay"]
            or check["invalid_current"]
        ), check

        def avg(key, before=before):
            return round(
                statistics.mean(before[ids[p[0] + "/" + key]][2] for p in projects), 5
            )

        intended = {
            (ids[p[0] + "/route"], ids[p[0] + "/" + target])
            for p in projects
            for target in ("old", "new", "withdrawal")
            if p[0] + "/" + target in ids
        }
        day_stats[day] = {
            "documents": len(ids),
            "written": len(pairs),
            "native": len(native) // 2,
            "cross_project_pairs": sum(owner[a] != owner[b] for a, b in native) // 2,
            "mixed_clusters": sum(
                len({owner[mid] for mid in group}) > 1 for group in groups
            ),
            "dependency_links": len(intended & (pairs | native)),
            "summaries": len(groups),
            "duplicates": check["duplicate_clusters"],
            "hot": avg("hot"),
            "idle": avg("idle"),
            "durable": avg("design"),
        }
        if arm == "decay" and day > 1:
            assert avg("hot") > avg("idle")
        new_queries = list(
            dict.fromkeys(t for _, _, t, _ in probes if t not in vectors)
        )
        if new_queries:
            record(new_queries)
        for project, kind, query, expected in probes:
            vec = vectors[query]
            params = {
                "query": query,
                "limit": 5,
                "embedding": ",".join(map(str, vec)),
                "expand_relations": str(arm not in ("cold", "inline")).lower(),
                "recency_bias": "off",
                "state_mode": "history" if kind == "history" else "current",
            }
            start = time.perf_counter()
            result = request("GET", "/recall", query_string=params)
            durations.append(1000 * (time.perf_counter() - start))
            assert result["state_mode"] == params["state_mode"]
            assert result["vector_search"]["enabled"]
            counts["vector_matches"] += int(result["vector_search"]["matched"])
            counts["expansion_candidates"] += result.get("expansion", {}).get(
                "candidate_count", 0
            )
            rows = result["results"]
            assert len(rows) <= 5 and rows
            counts["summary_rows"] += sum(row["id"] not in before for row in rows)
            counts["api_calls"] += 1
            required = [documents[k]["content"] for k in expected]
            forbidden = (
                [] if kind == "history" else [documents[k]["content"] for k in retired]
            )
            hits.append(measure(rows, required, forbidden))
            # Diagnostic only. Do not feed evidence labels into the request or the packer.
            if kind in ("dependency", "absence"):
                top = {(row.get("memory") or {}).get("content") for row in rows}
                available = measure(rows, required, [], budget=10**9)[0]
                route, target = required
                counts[f"{kind}_route_top"] += int(route in top)
                counts[f"{kind}_target_top"] += int(target in top)
                counts[f"{kind}_both_top"] += int(route in top and target in top)
                counts[f"{kind}_both_uncapped"] += available
                counts[f"{kind}_budget_losses"] += available - hits[-1][0]
                counts[f"{kind}_neither_top"] += int(
                    route not in top and target not in top
                )
            if arm == "cold":
                nearest = sorted(
                    documents,
                    key=lambda k: -cosine(vectors[documents[k]["content"]], vec),
                )[:5]
                raw.append(
                    measure(
                        [{"memory": documents[k]} for k in nearest], required, forbidden
                    )
                )
        assert before == {row[0]: row[1:] for row in read(snap)}, "probe changed state"
    assert (
        counts["vector_matches"]
        and not counts["unexpected_embeddings"]
        and app.state.embedding_provider is provider
    )
    if arm == "native":
        assert native
    if arm in ("cluster", "decay"):
        assert counts["summaries"]
    if arm == "cluster":
        # Re-run only after scoring, so a duplicate cannot contaminate the comparison.
        again = engine.consolidate(mode="cluster", dry_run=False)
        assert again["success"]
        repeated = [
            tuple(sorted(row[0]))
            for row in read(
                "MATCH (s:MetaMemory)-[:SUMMARIZES]->(m:Memory) RETURN collect(m.id),s.id"
            )
        ]
        counts["duplicate_groups_added_on_repeat"] = (
            len(repeated) - len(set(repeated)) - check["duplicate_clusters"]
        )
    return {
        "vector_digest": hashlib.sha256(
            json.dumps(vectors, sort_keys=True).encode()
        ).hexdigest(),
        "model": provider.model_name,
        "counts": dict(counts),
        "days": day_stats,
        "hits": hits,
        "raw": raw,
        "median_ms": round(statistics.median(durations), 2),
    }


def main():
    assert __debug__ and os.environ["AUTOMEM_REVISION"] == REV
    config = json.loads(Path("/fixture.json").read_text())
    assert set(config) in ({"dev"}, {"dev", "holdout"})
    if len(sys.argv) > 1:
        split, arm = sys.argv[1:]
        output = run(config[split], split, arm)
        print("ARM " + json.dumps(output))
        return
    report = {"controls": controls(), "splits": {}}
    for split in config:
        results = report["splits"][split] = {}
        for arm in ARMS:
            print("PROGRESS", split, arm, flush=True)
            out = subprocess.run(
                [sys.executable, "-B", __file__, split, arm],
                check=False,
                stdout=subprocess.PIPE,
                text=True,
            )
            if out.returncode:
                print(out.stdout[-800:])
                raise RuntimeError(f"failed {split}/{arm}")
            results[arm] = json.loads(
                next(s[4:] for s in out.stdout.splitlines() if s.startswith("ARM "))
            )
        assert len({r["vector_digest"] for r in results.values()}) == 1
    print("RESULT " + json.dumps(report, separators=(",", ":")))


if __name__ == "__main__":
    main()
