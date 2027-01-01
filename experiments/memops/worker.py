"""VPS worker. Input is public user turns and questions, no gold labels."""

import datetime as dt
import hashlib
import json
import logging
import math
import os
import statistics
import time
import uuid
from collections import Counter, deque
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

LEGACY_REV = "e8e556f56d9bf0df74f6a446cd594076a1027c9e"
REV = "afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb"
CLASSIFIER = "gpt-6-luna"
WRITERS = ("luna", "sol", "luna_cross", "sol_cross", "control")
MODEL = "BAAI/bge-small-en-v1.5"
START = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)


def prior_reads(groups, ranks):
    """Use only the first question per history. Match placebo reads by timestamp."""
    prior, placebo = set(), set()
    offset = 0
    for g, group in enumerate(groups):
        trace = ranks[offset]
        offset += len(group["queries"])
        stamps = [dt.datetime.fromisoformat(t[0].replace("Z", "+00:00")) for t in group["turns"]]
        candidates = set(range(len(stamps))) - set(trace)
        for i in trace[:5]:
            j = min(candidates, key=lambda x: (abs(stamps[x] - stamps[i]), x))
            prior.add((g, i))
            placebo.add((g, j))
            candidates.remove(j)
    assert len(prior) == len(placebo) == 25 and prior.isdisjoint(placebo)
    return prior, placebo


def isolate(engine, mode, ids, connected, prior, placebo, access_time):
    """Apply a counterfactual only to the score input. Persist via the real decay pass."""
    original = engine.calculate_relevance_score
    reads = {"access": prior, "both": prior, "full": prior, "placebo": placebo}.get(mode, set())
    links = mode in {"links", "both", "full", "stock"}
    residual = mode in {"links", "access", "both", "placebo"}
    affected = set()

    def score(memory):
        mid = memory["id"]
        with patch.object(engine, "relationship_preservation", 0.0):
            baseline = original(memory)
        read = ids[mid] in reads
        linked = links and mid in connected
        trial = dict(memory, last_accessed=access_time) if read else memory
        if links:
            value = original(trial)
        else:
            with patch.object(engine, "relationship_preservation", 0.0):
                value = original(trial)
        assert value >= baseline and (read or linked or value == baseline)
        if value > baseline:
            affected.add(mid)
        return value - baseline if residual else value

    engine.calculate_relevance_score = score
    return affected


def replay_classifier(classifier, groups):
    """Supply only verified public text classifications. AutoMem still runs its rule pass."""
    queue = deque(
        (text[:1000], result)
        for group in groups
        for (_, text), result in zip(group["turns"], group["classes"], strict=True)
        if result[2] == "luna"
    )
    total = len(queue)

    def create(**kw):
        assert kw["model"] == CLASSIFIER and kw["max_completion_tokens"] == 50
        assert kw["extra_body"]["reasoning_effort"] == "none"
        assert kw["response_format"] == {"type": "json_object"}
        text, result = queue[0]
        assert kw["messages"] == [
            {"role": "system", "content": classifier.SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ]
        kind, confidence, _ = result
        queue.popleft()
        msg = SimpleNamespace(content=json.dumps({"type": kind, "confidence": confidence}))
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    stream = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    classifier._get_openai_client = lambda: stream
    return queue, total


def run(cfg):
    assert __debug__ and os.environ["AUTOMEM_REVISION"] == REV
    os.environ.update(
        VECTOR_SIZE="384",
        EMBEDDING_PROVIDER="local",
        MEMORY_AUTO_SUMMARIZE="false",
        FALKORDB_GRAPH="memops",
        QDRANT_COLLECTION="memops",
    )
    writers = cfg["sweep"] == "writers"
    proposed = cfg["sweep"] == "proposed"
    if proposed:
        os.environ["SEARCH_WEIGHT_RELEVANCE"] = "0.25"
    import app
    import consolidation
    from automem.api import recall
    from automem.embedding.fastembed import FastEmbedProvider
    from automem.utils import scoring
    from automem.utils import time as clock

    if writers:
        assert app.CLASSIFICATION_MODEL == app.memory_classifier._classification_model == CLASSIFIER
        assert cfg["classifier"] == CLASSIFIER and not os.getenv("OPENAI_API_KEY")
        queue, expected_calls = replay_classifier(app.memory_classifier, cfg["groups"])
    logging.disable(logging.INFO)
    provider = FastEmbedProvider(model_name=MODEL, dimension=384)
    assert provider.model_name == MODEL and provider.dimension() == 384
    app.state.embedding_provider = provider
    app.state.effective_vector_size = 384
    app.init_falkordb()
    app.init_qdrant()
    g, q = app.state.memory_graph, app.state.qdrant
    client = app.app.test_client()
    assert scoring.SEARCH_WEIGHT_RELEVANCE == (0.25 if proposed else 0)
    assert not g.query("MATCH (m:Memory) RETURN m.id LIMIT 1").result_set
    assert q.count("memops", exact=True).count == 0
    instant = START + dt.timedelta(days=cfg["days"])

    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)

    clock.datetime = recall.datetime = consolidation.datetime = Clock
    handler = recall.handle_recall

    def observe(*args, **kw):
        kw["on_access"] = None
        return handler(*args, **kw)

    recall.handle_recall = observe

    def api(url, **kw):
        with patch.object(dt, "datetime", Clock):
            r = client.open(url, headers={"Authorization": "Bearer synthetic"}, **kw)
        assert r.status_code in (200, 201), (url, r.status_code, r.data[:160])
        return r.get_json()

    embed = provider.generate_embeddings_batch
    input_digest = hashlib.sha256()
    documents = 0
    unexpected = 0

    def vectors(texts):
        out = embed(texts)
        assert len(out) == len(texts)
        for vec in out:
            assert len(vec) == 384 and math.isfinite(math.hypot(*vec)) and math.hypot(*vec) > 0
            input_digest.update(bytes(str(vec), "ascii"))
        return out

    def store_batch(texts):
        nonlocal documents
        documents += len(texts)
        return vectors(texts)

    def fallback(*args, **kwargs):
        nonlocal unexpected
        unexpected += 1
        raise AssertionError("unexpected embedding")

    provider.generate_embeddings_batch = store_batch
    provider.generate_embedding = provider.generate_query_embedding = fallback
    ids, queries, inputs = {}, [], {}
    retired, edges, connected = {}, set(), set()
    for group, record in enumerate(cfg["groups"]):
        group_ids = []
        insights = dict(record.get("insights", []))
        turns = record["turns"]
        for start in range(0, len(turns), 32):
            batch = [
                {
                    "timestamp": ts,
                    "content": text,
                    "tags": record["tags"],
                    "type": "Context",
                    "confidence": 0.9,
                    "importance": 0.6,
                }
                for ts, text in turns[start : start + 32]
            ]
            for i, body in enumerate(batch, start):
                if i in insights:
                    body.update(type="Insight", confidence=insights[i])
                elif writers:
                    del body["type"], body["confidence"]
            fixed = [
                uuid.uuid5(uuid.NAMESPACE_URL, f"memops/{group}/{start + i}")
                for i in range(len(batch))
            ]
            with patch(
                "automem.api.memory.uuid",
                SimpleNamespace(uuid4=iter(fixed).__next__, UUID=uuid.UUID),
            ):
                result = api("/memory/batch", method="POST", json={"memories": batch})
            assert result["memory_ids"] == list(map(str, fixed))
            assert result["qdrant"] == f"stored ({len(batch)})"
            for i, mid in enumerate(result["memory_ids"]):
                ids[mid] = (group, start + i)
                inputs[mid] = turns[start + i]
                group_ids.append(mid)
        for i, when in record.get("invalid", []):
            api("/memory/" + group_ids[i], method="PATCH", json={"t_invalid": when})
            retired[group_ids[i]] = when
        connected.update(group_ids[i] for i in record.get("tracked", []))
        for a, b, kind in record.get("edges", []):
            api(
                "/associate",
                method="POST",
                json={
                    "memory1_id": group_ids[a],
                    "memory2_id": group_ids[b],
                    "type": kind,
                    "strength": 1.0,
                },
            )
            edges.add((group_ids[a], group_ids[b], kind))
        queries.extend((group, params) for params in record["queries"])
        print("PROGRESS stored", group, len(ids), flush=True)
    assert len(queries) == 25 and documents == len(ids) == sum(
        len(r["turns"]) for r in cfg["groups"]
    )
    qvecs = vectors([params["query"] for _, params in queries])
    assert q.count("memops", exact=True).count == len(ids)

    actual = g.query("MATCH (a:Memory)-[r]->(b:Memory) RETURN a.id,b.id,type(r)").result_set
    assert {tuple(row) for row in actual} == edges and len(actual) == len(edges)
    if retired:
        points = q.retrieve(
            collection_name="memops", ids=list(retired), with_payload=True, with_vectors=False
        )
        assert len(points) == len(retired)
        for point in points:
            assert dt.datetime.fromisoformat(
                point.payload["t_invalid"]
            ) == dt.datetime.fromisoformat(retired[str(point.id)])

    def audit():
        rows = g.query(
            "MATCH (m:Memory) RETURN m.id,m.content,m.timestamp,m.last_accessed,m.relevance_score,m.t_invalid"
        ).result_set
        assert len(rows) == len(ids)
        scores = {}
        for mid, text, ts, accessed, relevance, end in rows:
            assert bool(end) == (mid in retired)
            if end:
                assert dt.datetime.fromisoformat(end) == dt.datetime.fromisoformat(retired[mid])
            expected, body = inputs[mid]
            assert text == body and dt.datetime.fromisoformat(
                expected.replace("Z", "+00:00")
            ) == dt.datetime.fromisoformat(ts)
            assert dt.datetime.fromisoformat(accessed) == dt.datetime.fromisoformat(ts)
            scores[mid] = relevance
        assert ids.keys() == scores.keys()
        return scores

    if writers:
        assert not queue and not edges
        typed = g.query("MATCH (m:Memory) RETURN m.id,m.type,m.confidence").result_set
        assert len(typed) == len(ids)
        sources = Counter()
        for mid, kind, confidence in typed:
            group, i = ids[mid]
            predicted, probability, source = cfg["groups"][group]["classes"][i]
            assert predicted == kind and abs(confidence - probability) < 1e-6
            sources[source] += 1
        assert expected_calls == sources["luna"] > 0
    report = {
        "classifier": CLASSIFIER if writers else None,
        "type_sources": dict(sources) if writers else {"explicit": documents},
        "retired": len(retired),
        "edges": len(edges),
        "model": provider.model_name,
        "writes": documents,
        "queries": len(queries),
        "digest": input_digest.hexdigest(),
        "stages": [],
    }

    def stage(age, weights, mode=None):
        nonlocal instant
        instant = START + dt.timedelta(days=cfg["days"] + (age or 0))
        assert clock.utc_now() == instant.isoformat()
        if age is not None:
            engine = consolidation.MemoryConsolidator(g, q, collection_name="memops")
            if mode:
                affected = isolate(engine, mode, ids, connected, prior, placebo, access_time)
            stats = engine.consolidate(mode="decay", dry_run=False)
            assert stats["success"] and stats["steps"]["decay"]["processed"] == len(ids)
            print("PROGRESS decay", age, len(ids), flush=True)
        scores = audit()
        if age is not None:
            for start in range(0, len(ids), 128):
                subset = list(ids)[start : start + 128]
                pts = q.retrieve(
                    collection_name="memops", ids=subset, with_payload=True, with_vectors=False
                )
                assert {str(p.id) for p in pts} == set(subset)
                assert all(
                    abs(p.payload["relevance_score"] - scores[str(p.id)]) < 1e-6 for p in pts
                )
        sv = [v or 0 for v in scores.values()]
        stage_data = {"age": age, "range": [min(sv), max(sv)], "runs": []}
        if writers and age is not None:
            stage_data.update(writer=writer, edges=len(edges), endpoints=len(connected))
            assert affected <= connected
            if age == 0:
                assert affected == connected
        if mode:
            stage_data.update(mode=mode, increased=len(affected))
            if age == 0 and not writers:
                assert bool(affected) == (mode != "age")
        if connected and age is not None and not mode:
            stage_data["connected"] = [[*ids[mid], scores[mid]] for mid in sorted(connected)]
        for weight in weights:
            ranks, times, components, totals = [], [], [], []
            override = weight != scoring.SEARCH_WEIGHT_RELEVANCE
            with (
                patch.object(scoring, "SEARCH_WEIGHT_RELEVANCE", weight)
                if override
                else nullcontext()
            ):
                for (group, params), vec in zip(queries, qvecs, strict=True):
                    query = dict(params, embedding=",".join(map(str, vec)))
                    begin = time.perf_counter()
                    response = api("/recall", method="GET", query_string=query)
                    times.append((time.perf_counter() - begin) * 1000)
                    assert response["score_weights"]["relevance"] == weight
                    assert response["state_mode"] == params["state_mode"]
                    vs = response["vector_search"]
                    assert vs["enabled"] and vs["matched"]
                    rows = response["results"]
                    assert 0 < len(rows) <= params["limit"]
                    assert all(ids[r["id"]][0] == group for r in rows)
                    if params["state_mode"] == "current":
                        for row in rows:
                            assert row["id"] not in retired
                            for edge in row.get("relations") or []:
                                memory = edge.get("memory") or {}
                                if memory.get("id") in retired:
                                    assert set(memory) == {"id"}
                    ranks.append([ids[r["id"]][1] for r in rows])
                    assert len(set(ranks[-1])) == len(rows)
                    components.append([round(r["score_components"]["relevance"], 6) for r in rows])
                    totals.append([round(r["final_score"], 7) for r in rows])
            assert audit() == scores and app.state.embedding_provider is provider and not unexpected
            print("PROGRESS measured", age, weight, sum(map(len, ranks)), flush=True)
            stage_data["runs"].append(
                {
                    "weight": weight,
                    "ranks": ranks,
                    "rel": components,
                    "scores": totals,
                    "median_ms": round(statistics.median(times), 3),
                }
            )
        report["stages"].append(stage_data)

    stage(None, [0.0])
    if writers:
        prior, placebo, access_time = set(), set(), None
        reverse = {loc: mid for mid, loc in ids.items()}
        for writer in WRITERS:
            # This graph was checked empty on entry and belongs to this single disposable job.
            if edges:
                g.query("MATCH (:Memory)-[r]->(:Memory) DELETE r")
                edges.clear()
                connected.clear()
            for group, record in enumerate(cfg["groups"]):
                for a, b, kind in record["writers"][writer]:
                    x, y = reverse[group, a], reverse[group, b]
                    assert x != y and kind in {
                        "RELATES_TO",
                        "LEADS_TO",
                        "EXEMPLIFIES",
                        "PART_OF",
                        "PREFERS_OVER",
                        "REINFORCES",
                        "CONTRADICTS",
                        "DERIVED_FROM",
                    }
                    api(
                        "/associate",
                        method="POST",
                        json={"memory1_id": x, "memory2_id": y, "type": kind, "strength": 1.0},
                    )
                    edges.add((x, y, kind))
                    connected.update((x, y))
            actual = g.query("MATCH (a:Memory)-[r]->(b:Memory) RETURN a.id,b.id,type(r)").result_set
            assert (
                len(actual) == len(edges) == sum(len(r["writers"][writer]) for r in cfg["groups"])
            )
            assert {tuple(row) for row in actual} == edges
            print("PROGRESS graph", writer, len(edges), flush=True)
            for age in [0, 30]:
                stage(age, [0.0, 0.25, 0.0], "links")
                a, b, c = report["stages"][-1]["runs"]
                assert a["ranks"] == c["ranks"] and a["scores"] == c["scores"]
                # The closing score/rank equality is checked on the VPS to bound result size.
                report["stages"][-1]["runs"].pop()
                report["stages"][-1]["repeat_verified"] = True
    elif cfg["sweep"] == "signals":
        ranks = report["stages"][0]["runs"][0]["ranks"]
        prior, placebo = prior_reads(cfg["groups"], ranks)
        access_time = instant.isoformat()
        report.update(prior=sorted(prior), placebo=sorted(placebo))
        for age in [0, 30]:
            for mode in ("age", "stock", "links", "access", "placebo", "both", "full"):
                weights = [0.0, 0.25] if mode == "age" else [0.25]
                if mode == "both":
                    weights.insert(0, 0.05)
                if mode == "full":
                    weights.append(0.0)
                stage(age, weights, mode)
    elif cfg["sweep"]:
        for age in [0, 30]:
            stage(age, [0.0, 0.25, 0.0] if proposed else [0.0, 0.05, 0.1, 0.2, 0.35, 0.0])
    report["unexpected_embeddings"] = unexpected
    return report


if __name__ == "__main__":
    print(
        "RESULT "
        + json.dumps(run(json.loads(Path("/fixture.json").read_text())), separators=(",", ":"))
    )
