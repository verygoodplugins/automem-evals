"""Loopback-only, fixed BGE vectors for both raw retrieval and AutoMem."""

import math
import os
import time
from functools import lru_cache

from stack import MODEL, REVISION


def embedder(cache):
    os.environ["HF_HUB_OFFLINE"] = "1"
    from fastembed import TextEmbedding

    path = cache / "models--qdrant--bge-small-en-v1.5-onnx-q"
    if (path / "refs/main").read_text().strip() != REVISION:
        raise ValueError("unexpected BGE revision")
    model = TextEmbedding(
        model_name=MODEL, cache_dir=str(cache), threads=3, local_files_only=True
    )

    @lru_cache(maxsize=1024)
    def vector(text):
        return next(model.embed([text])).tolist()

    return vector


def raw_rank(query, docs, vector):
    q = vector(query)

    def cosine(v):
        return sum(a * b for a, b in zip(q, v, strict=True)) / (
            math.hypot(*q) * math.hypot(*v)
        )

    return dict(
        sorted(((k, cosine(vector(v))) for k, v in docs.items()), key=lambda x: -x[1])
    )


def write(call, vector, docs, dates, scope, stale=None, foreign=None):
    ids = {}
    for key, text in docs.items():
        data = dict(
            content=text,
            timestamp=dates[key],
            t_valid=dates[key],
            tags=[scope if key != foreign else "outside"],
            importance=0.5,
            type="Context",
            embedding=vector(text),
        )
        if key == stale:
            data["t_invalid"] = "2024-05-01T00:00:00+00:00"
        result = call("/memory", data)
        if (
            result.get("qdrant") != "stored"
            or result.get("embedding_status") != "provided"
        ):
            raise RuntimeError(
                f"unverified write: {result.get('qdrant')} {result.get('embedding_status')}"
            )
        ids[key] = result["memory_id"]
    if len(set(ids.values())) != len(ids):
        raise RuntimeError("colliding writes")
    return ids


def link(call, ids, edges):
    for a, b, kind in edges:
        call(
            "/associate",
            dict(memory1_id=ids[a], memory2_id=ids[b], type=kind, strength=0.9),
        )


def recall(
    call, vector, query, ids, scope, cutoff, k, expand=False, adaptive=False, weight=0
):
    inverse = {v: key for key, v in ids.items()}
    emb = ",".join(map(str, vector(query)))
    t = time.perf_counter()
    res = call(
        "/recall",
        query=query,
        tags=scope,
        tag_match="exact",
        limit=k,
        end=cutoff,
        embedding=emb,
        expand_relations=str(expand).lower(),
        expand_respect_tags="true",
        current_only="true",
        min_score=0,
        adaptive_floor=str(adaptive).lower(),
        relation_limit=5,
        expansion_limit=5,
        auto_decompose="false",
        recency_bias="off",
    )
    elapsed = 1000 * (time.perf_counter() - t)
    if len(res["results"]) > k or res["score_weights"]["relevance"] != weight:
        raise RuntimeError("server settings or limit mismatch")
    ranked = {}
    for row in res["results"]:
        for rel in row.get("relations", []):
            target = rel.get("memory") or {}
            if (target.get("content") or target.get("summary")) and target.get(
                "id"
            ) not in inverse:
                raise RuntimeError("unexpected inline evidence")
        if row["id"] not in inverse:
            raise RuntimeError("unexpected top-level evidence")
        ranked[inverse[row["id"]]] = row["final_score"]
    return ranked, elapsed


def percentile(values, p):
    return round(sorted(values)[math.ceil(p * len(values)) - 1], 3)


def controlled(cost, edges, expansion, extra):
    return dict(
        embedding_model=dict(
            name=MODEL, mode="fixed", revision=REVISION, dimensions=384
        ),
        reader_model=dict(name="none", family="none"),
        judge=dict(
            model="none",
            profile="evidence-only",
            provider="local",
            snapshot_pinned=False,
        ),
        graph=dict(edges="on" if edges else "off", edge_types=sorted(set(edges))),
        recall=dict(
            relation_expansion="on" if expansion else "off",
            relation_limit=5,
            expansion_limit=5,
            expansion_only_memory_count=extra,
        ),
        write_path_cost=dict(
            input_tokens=None,
            source_content_tokens=None,
            output_tokens=None,
            enrichment_calls=cost.get("enrichment"),
            memory_write_calls=cost["writes"],
            association_write_calls=cost["links"],
            association_write_failures=0,
            latency_ms=round(cost["ms"], 2),
            unavailable_measurements=[
                "input_tokens",
                "source_content_tokens",
                "output_tokens",
            ]
            + ([] if "enrichment" in cost else ["enrichment_calls"]),
        ),
    )
