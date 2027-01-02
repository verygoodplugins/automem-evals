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
REV = "ff5414d0f7edeb53d0d569e5b866b61940f9ca3e"
CLASSIFIER = "gpt-6-luna"
WRITERS = ("luna", "sol", "luna_cross", "sol_cross", "control")
MODEL = "BAAI/bge-small-en-v1.5"
START = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)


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

    assert app.CLASSIFICATION_MODEL == app.memory_classifier._classification_model == CLASSIFIER
    if writers:
        assert cfg["classifier"] == CLASSIFIER and not os.getenv("OPENAI_API_KEY")
        if cfg["all_luna"]:
            app.memory_classifier.PATTERNS={}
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

    # Lab-only provenance from write payloads. Do not infer provenance from score/type.
    explicit = set()
    seen = Counter()
    touched = set()
    policy = "current"
    errors = []

    def filtered(result, *a, **k):
        memory = result.get("memory") or {}
        mid = str(result.get("id") or memory.get("id") or "")
        if not mid:
            errors.append("missing ID")
        retain = mid in explicit
        if retain:
            touched.add(mid)
        seen["retained" if retain else "masked"] += 1
        if not retain:
            result = dict(result, memory=dict(memory, confidence=0.0))
        score, parts = scoring._compute_metadata_score(result, *a, **k)
        if not retain and parts["confidence"] != 0:
            errors.append("not masked")
        if retain and parts["confidence"] > 0:
            seen["retained_nonzero"] += 1
        return score, parts

    def observe(*args, **kw):
        kw["on_access"] = None
        assert args[6] is scoring._compute_metadata_score
        if policy == "explicit":
            args = (*args[:6], filtered, *args[7:])
        return handler(*args, **kw)

    recall.handle_recall = observe

    def compare(params, n):
        nonlocal policy
        results = {}
        order = (("current","zero","explicit"), ("zero","explicit","current"),
                 ("explicit","current","zero"), ("explicit","zero","current"),
                 ("current","explicit","zero"), ("zero","current","explicit"))[n%6]
        for policy in order:
            w = 0.0 if policy=="zero" else .05
            steps = seen["masked"]+seen["retained"]
            with patch.object(scoring, "SEARCH_WEIGHT_CONFIDENCE", w):
                begin = time.perf_counter()
                response = api("/recall",method="GET",query_string=params)
                ms = round(1000*(time.perf_counter()-begin),3)
            assert response["score_weights"]["confidence"]==w
            assert response["score_weights"]["relevance"]==0
            assert response["state_mode"]==params["state_mode"]
            vs=response["vector_search"]
            assert vs["enabled"] and vs["matched"] and not errors
            if policy=="explicit":
                assert seen["masked"]+seen["retained"]>steps
            rows=response["results"]
            assert 0<len(rows)<=params["limit"]
            assert len({r["id"] for r in rows})==len(rows)
            results[policy]=(rows,ms)
        if not explicit:
            def sig(mode):
                return [(r["id"],r["final_score"]) for r in results[mode][0]]
            assert sig("zero")==sig("explicit")
        return results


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
                if "confidence" in batch[i]:
                    explicit.add(mid)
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
        "classifier": CLASSIFIER,
        "type_sources": dict(sources) if writers else {"explicit": documents},
        "retired": len(retired),
        "edges": len(edges),
        "model": provider.model_name,
        "writes": documents,
        "queries": len(queries),
        "digest": input_digest.hexdigest(),
        "stages": [],
    }

    assert len(explicit)==1 and scoring.SEARCH_WEIGHT_CONFIDENCE==.05
    before=audit()
    runs=report["runs"]=[]
    for n,((group,params),vec) in enumerate(zip(queries,qvecs,strict=True)):
        query=dict(params,embedding=",".join(map(str,vec)))
        rr=compare(query,n)
        if n%10==0:
            check=compare(query,n+1)
            for k,(rows,_) in rr.items():
                assert [(r["id"],r["final_score"]) for r in rows]==[(r["id"],r["final_score"]) for r in check[k][0]]
        rec={}
        for k,(rows,ms) in rr.items():
            assert all(ids[r["id"]][0]==group for r in rows)
            if params["state_mode"]=="current":
                for row in rows:
                    assert row["id"] not in retired
                    for edge in row.get("relations") or []:
                        memory=edge.get("memory") or {}
                        if memory.get("id") in retired:
                            assert set(memory)=={"id"}
            rec[k]=[[ids[r["id"]][1] for r in rows],ms,[round(r["final_score"],7)for r in rows]]
        runs.append(rec)
    assert before==audit() and app.state.embedding_provider is provider and not unexpected and not errors
    report.update(fallback_embeddings=unexpected,explicit_inputs=len(explicit),touched=len(touched),mask=dict(seen))
    return report


if __name__=="__main__":
    print("RESULT "+json.dumps(run(json.loads(Path("/fixture.json").read_bytes())),separators=(",",":")))
