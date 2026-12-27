"""Mechanism stress test, no production data. Force all 78 eligible, examine all pairs."""

from audit import (
    root,
    cache,
    dump,
    json,
    FalkorDB,
    QdrantClient,
    MemoryConsolidator,
    datetime,
    timezone,
)
from live import embedder
from collections import Counter
import uuid, logging
from qdrant_client.models import PointStruct, VectorParams, Distance
from automem.enrichment.runtime_helpers import link_semantic_neighbors

source = root / "automem-evals/data/seed_memories/corpus_v1.embedded.jsonl"
data = [json.loads(line) for line in source.read_text().splitlines()]
v = embedder(cache)


def run(encoding):
    name = "lab_" + uuid.uuid4().hex
    q = QdrantClient(":memory:")
    graph = FalkorDB(host="127.0.0.1", port=16387).select_graph(name)
    encode = {
        "snapshot": lambda row: row["embedding"],
        "bge": lambda row: v(row["content"]),
    }[encoding]
    m = {row["memory_id"]: row for row in data}
    clock = datetime.fromisoformat("2026-04-17T12:00:00+00:00")
    labels = {
        i: next(
            iter(set(r["tags"]) & {"old-service", "tensor-pipeline", "dashboard-app"}),
            None,
        )
        for i, r in m.items()
    }
    try:
        q.create_collection(
            name,
            vectors_config=VectorParams(
                size=len(encode(data[0])), distance=Distance.COSINE
            ),
        )
        q.upsert(
            collection_name=name,
            points=[PointStruct(id=i, vector=encode(row)) for i, row in m.items()],
        )
        for i, row in m.items():
            graph.query(
                "CREATE (:Memory {id:$id,content:$content,timestamp:$ts,type:$type,relevance_score:0.9})",
                {
                    "id": i,
                    "content": row["content"],
                    "ts": row["timestamp"],
                    "type": row["type"],
                },
            )
        for i in m:
            link_semantic_neighbors(
                graph=graph,
                memory_id=i,
                get_qdrant_client_fn=lambda: q,
                collection_name=name,
                similarity_limit=5,
                similarity_threshold=0.8,
                utc_now_fn=lambda: clock.isoformat(),
                logger=logging.getLogger(__name__),
            )
        edges = graph.query(
            "MATCH (a:Memory)-[:SIMILAR_TO]->(b:Memory) RETURN a.id,b.id"
        ).result_set
        directed = set(tuple(e) for e in edges)
        assert all((b, a) in directed for a, b in directed)
        out = dict(
            dims=len(encode(data[0])),
            n=len(m),
            semantic_pairs=len(directed) // 2,
            incident=len(set(a for a, b in directed)),
        )
        c = MemoryConsolidator(
            graph, q, collection_name=name, delete_threshold=0, archive_threshold=0
        )
        c.set_evaluation_clock(clock)
        cs = c.cluster_similar_memories()
        out["cluster_sizes"] = sorted([r["size"] for r in cs], reverse=True)
        a = c.discover_creative_associations(sample_size=len(m))
        out["creative_eligible_pairs"] = dict(
            Counter(assoc["kind"] or assoc["type"] for assoc in a)
        )
        out["cross_project"] = dict(
            Counter(
                assoc["kind"] or assoc["type"]
                for assoc in a
                if (l := labels[assoc["memory1_id"]])
                and (r := labels[assoc["memory2_id"]])
                and l != r
            )
        )
        out["contrast_row_pairs"] = [
            sorted([list(m).index(assoc[k]) + 1 for k in ("memory1_id", "memory2_id")])
            for assoc in a
            if assoc["type"] == "CONTRASTS_WITH"
        ]
        return out
    finally:
        graph.delete()
        q.close()


dump("geometry", {k: run(k) for k in ["snapshot", "bge"]})
