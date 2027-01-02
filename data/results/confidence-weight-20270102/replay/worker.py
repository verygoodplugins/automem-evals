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
    if cfg["dataset"]=="long":
        os.environ.update(MEMORY_CONTENT_HARD_LIMIT="100000",MEMORY_CONTENT_SOFT_LIMIT="100000")
    writers = cfg["mode"]=="luna"
    assert not os.getenv("OPENAI_API_KEY")
    proposed=False
    import app
    import consolidation
    from automem.api import recall
    from automem.embedding.fastembed import FastEmbedProvider
    from automem.utils import scoring
    from automem.utils import time as clock

    assert app.CLASSIFICATION_MODEL == app.memory_classifier._classification_model == CLASSIFIER
    if writers:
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
    classes={}
    assert scoring.SEARCH_WEIGHT_CONFIDENCE==.05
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
                else:
                    body["type"],body["confidence"]=app.memory_classifier.classify(body["content"],use_llm=False)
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
                if writers:
                    classes[mid]=record["classes"][start+i]
                else:
                    k,c=batch[i]["type"],batch[i]["confidence"]
                    classes[mid]=[k,c,"rules" if k!="Memory" else "offline"]
                group_ids.append(mid)
        queries.extend((group, params) for params in record["queries"])
        print("PROGRESS stored",group,len(ids),flush=True)
    assert documents == len(ids) == sum(len(r["turns"])for r in cfg["groups"])
    assert len(queries)==cfg["questions"] and queries
    assert q.count("memops",exact=True).count==len(ids)
    if writers:
        assert not queue and expected_calls==sum(x[2]=="luna" for x in classes.values())>0
    qvecs=[]
    for start in range(0,len(queries),32):
        qvecs.extend(vectors([p["query"]for _,p in queries[start:start+32]]))
    report=dict(model=provider.model_name,classifier=CLASSIFIER if writers else None,writes=documents,
        queries=len(queries),digest=input_digest.hexdigest(),results={})
    def audit():
        typed=g.query("MATCH (m:Memory) RETURN m.id,m.type,m.confidence").result_set
        assert {r[0]for r in typed}==set(ids)
        for mid,k,c in typed:
            assert k==classes[mid][0] and abs(c-classes[mid][1])<1e-6,(k,c,classes[mid][:2])
        for offset in range(0,len(ids),100):
            batch=list(ids)[offset:offset+100]
            points=q.retrieve(collection_name="memops",ids=batch,with_payload=True,with_vectors=False)
            assert len(points)==len(batch)
            for point in points:
                k,c,_=classes[str(point.id)]
                assert point.payload["type"]==k and abs(point.payload["confidence"]-c)<1e-6,(point.payload["type"],k)
    for mode in cfg["passes"]:
        if mode=="flat":
            g.query("MATCH (m:Memory) SET m.type='Context',m.confidence=0.9")
            q.set_payload(collection_name="memops",payload={"type":"Context","confidence":0.9},points=list(ids),wait=True)
            classes={mid:["Context",.9,"typed"]for mid in ids}
        audit()
        out=dict(confidence=dict(Counter(v[1] for v in classes.values())),sources=dict(Counter(v[2] for v in classes.values())),runs=[])
        report["results"][mode]=out
        for n,((group,params),vec) in enumerate(zip(queries,qvecs,strict=True)):
            query=dict(params,embedding=",".join(map(str,vec)))
            def fetch(w):
                with patch.object(scoring,"SEARCH_WEIGHT_CONFIDENCE",w):
                    begin=time.perf_counter()
                    response=api("/recall",method="GET",query_string=query)
                    ms=round((time.perf_counter()-begin)*1000,2)
                    assert response["score_weights"]["confidence"]==w
                    assert response["state_mode"]==params["state_mode"]
                    vs=response["vector_search"]
                    assert vs["enabled"] and vs["matched"],(group,n,"vector miss")
                    rows=response["results"]
                    assert 0<len(rows)<=10 and all(ids[r["id"]][0]==group for r in rows),(group,n,"scope")
                    ranks=[ids[r["id"]][1] for r in rows]
                    assert len(set(ranks))==len(ranks)
                    return [ranks,ms]
            pair={w:fetch(w) for w in ([.05,0.] if n%2==0 else [0.,.05])}
            if n%50==0:
                assert all(fetch(w)[0]==pair[w][0]for w in (.05,0.)),(n,"unstable")
                print("PROGRESS",mode,n,flush=True)
            out["runs"].append([pair[.05],pair[0.]])
        audit()
        assert app.state.embedding_provider is provider and not unexpected and documents==len(ids)
    report["fallback_embeddings"]=unexpected
    return report

if __name__=="__main__":
    result=json.dumps(run(json.loads(Path("/fixture.json").read_bytes())),separators=(",",":"))
    assert len(result)<261000,len(result)
    print("RESULT "+result)
