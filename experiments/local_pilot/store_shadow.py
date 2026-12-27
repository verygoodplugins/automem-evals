"""Write the synthetic clock's state to two disposable stores at job boundaries.

The pinned stock scorer reads the actual graph on every decay. Compare its
eligible IDs and every score against the clock before grouped writes. Other
jobs and read-only probes use the synthetic clock's in-memory implementation.
This module is only loaded by the run_campaign.sh disposable lab.
"""

import os
import uuid
from collections import Counter, defaultdict
from functools import lru_cache
from time import perf_counter

from ..decay_batching.probe import Bulk, BulkVector, FalkorDB, models, vector_client
from .briefing import require


@lru_cache(maxsize=16384)
def uid(mid):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "synthetic-pilot/" + mid))


def batches(items, size=128):
    for i in range(0, len(items), size):
        yield items[i : i + size]


class Shadow:
    def __init__(self, graph_port, vector_port, *, memories):
        require(
            os.environ.get("PILOT_SHADOW") == f"127.0.0.1:{graph_port},127.0.0.1:{vector_port}",
            "run via run_campaign.sh",
        )
        self.name = "shadow" + uuid.uuid4().hex
        self.graph = FalkorDB(host="127.0.0.1", port=graph_port).select_graph(self.name)
        self.client = vector_client(vector_port, "keepalive")
        self.graph.query("CREATE INDEX FOR (m:Memory) ON (m.id)")
        self.size = (memories + 9) // 10
        self.client.create_collection(
            self.name,
            vectors_config=models.VectorParams(size=self.size, distance=models.Distance.COSINE),
        )
        self.versions, self.edges, self.committed = {}, set(), {}
        self.engine = None
        self.counts = Counter()
        self.timing = Counter()

    def sync(self, engine):
        start = perf_counter()
        changes, points = [], []
        removed = self.versions.keys() - engine.graph.keys()
        if removed:
            deleted = [uid(k) for k in removed]
            self.graph.query(
                "MATCH (m:Memory) WHERE m.id IN $ids DETACH DELETE m", {"ids": deleted}
            )
            self.client.delete(self.name, points_selector=deleted, wait=True)
            self.edges = {e for e in self.edges if not removed.intersection(e[:2])}
            for mid in removed:
                self.versions.pop(mid)
        for key, m in engine.graph.items():
            version = (m.available_at, m.last_accessed, m.t_invalid, m.archived, m.importance)
            if self.versions.get(key) == version:
                continue
            self.versions[key] = version
            fields = {
                "id": uid(key),
                "content": m.content,
                "type": m.type,
                "timestamp": m.timestamp,
                "importance": m.importance,
                "last_accessed": m.last_accessed,
                "t_invalid": m.t_invalid,
                "archived": m.archived,
            }
            if key not in engine.vectors:
                fields["meta_score"] = m.relevance_score
            changes.append(fields)
            if key in engine.vectors:
                topic = engine.vectors[key]["topic"]
                index = int(topic.removeprefix("orchard"))
                vector = [0.0] * self.size
                vector[index] = 1.0
                payload = dict(fields)
                if fields["id"] in self.committed:
                    payload["relevance_score"] = self.committed[fields["id"]]
                points.append(models.PointStruct(id=fields["id"], vector=vector, payload=payload))
        for rows in batches(changes):
            self.graph.query(
                """
                UNWIND $rows AS row MERGE (m:Memory {id:row.id})
                SET m.content=row.content, m.type=row.type, m.timestamp=row.timestamp,
                m.importance=row.importance, m.last_accessed=row.last_accessed,
                m.t_invalid=row.t_invalid, m.archived=row.archived,
                m.relevance_score=coalesce(row.meta_score, m.relevance_score)
            """,
                {"rows": rows},
            )
        for rows in batches(points):
            self.client.upsert(self.name, points=rows, wait=True)
        require(not self.edges.difference(engine.edges), "unexpected edge removal")
        new = defaultdict(list)
        for a, b, rel in engine.edges.keys() - self.edges:
            require(
                rel in {"RELATES_TO", "SUMMARIZES", "DISCOVERED", "CONTRADICTS"}, "unknown edge"
            )
            new[rel].append({"a": uid(a), "b": uid(b)})
        for rel, links in new.items():
            for rows in batches(links):
                self.graph.query(
                    "UNWIND $rows AS row MATCH (a:Memory {id:row.a}),(b:Memory {id:row.b}) "
                    f"CREATE (a)-[:{rel}]->(b)",
                    {"rows": rows},
                )
        self.edges = set(engine.edges)
        self.counts["node_upserts"] += len(changes)
        self.counts["vector_upserts"] += len(points)
        self.timing["sync"] += perf_counter() - start

    def __call__(self, engine, name):
        self.engine = engine
        self.sync(engine)
        if name != "decay":
            return
        start = perf_counter()
        scorer = Bulk(self.graph, BulkVector(self.name), self.name, engine.now)
        scorer.base_decay_rate = engine.settings.rate
        scorer.prefetch()
        require(
            len(scorer.counts) == len(engine.graph)
            and sum(scorer.counts.values()) == 2 * len(engine.edges),
            "degree drift",
        )
        threshold = engine.settings.threshold
        result = scorer.consolidate(mode="decay", dry_run=False, decay_threshold=threshold)
        expected = {
            uid(k): m.relevance_score
            for k, m in engine.graph.items()
            if not m.archived and m.importance is not None and m.importance >= threshold
        }
        require(
            result["success"]
            and result["steps"]["decay"]["processed"] == len(expected)
            and len(scorer.writes) == len(scorer.vector_store.writes) == len(expected)
            and {w["id"]: w["score"] for w in scorer.writes} == expected,
            "pinned scorer disagrees with clock",
        )
        scorer.flush(self.client)
        self.committed.update(expected)
        self.counts["score_pairs"] += len(expected)
        self.counts["decay_passes"] += 1
        self.timing["grouped_decay"] += perf_counter() - start
        if self.counts["decay_passes"] % 60 == 0:
            print("  verified decay through pass", self.counts["decay_passes"], flush=True)

    def finish(self):
        engine = self.engine
        self.sync(engine)
        start = perf_counter()
        graph = dict(self.graph.query("MATCH (m:Memory) RETURN m.id, m.relevance_score").result_set)
        expected = {uid(k): v["relevance_score"] for k, v in engine.vectors.items()}
        require(
            len(graph) == len(engine.graph)
            and self.client.count(self.name, exact=True).count == len(expected),
            "size mismatch",
        )
        max_error = 0.0
        for key, memory in engine.graph.items():
            value = graph[uid(key)]
            if memory.relevance_score is None:
                require(value is None, "unexpected unscored graph value")
            else:
                max_error = max(max_error, abs(value - memory.relevance_score))
        require(max_error < 1e-12, "graph score exceeded wire precision tolerance")
        self.counts["max_graph_error"] = max_error
        persisted = self.graph.query(
            "MATCH (a:Memory)-[r]->(b:Memory) RETURN a.id,b.id,type(r)"
        ).result_set
        require(
            set(map(tuple, persisted)) == {(uid(a), uid(b), rel) for a, b, rel in engine.edges},
            "wrong edge endpoint or type",
        )
        for keys in batches(list(expected), 500):
            points = self.client.retrieve(self.name, keys, with_payload=["relevance_score"])
            require({p.id for p in points} == set(keys), "vector IDs changed")
            for point in points:
                score = expected[point.id]
                stored = point.payload.get("relevance_score")
                require(
                    (
                        stored == score
                        or score is not None
                        and stored is not None
                        and abs(score - stored) < 1e-6
                    ),
                    f"store readback mismatch: {score=} {stored=} graph={graph[point.id]}",
                )
        require(self.counts["score_pairs"] == engine.affected["scored"], "missed scores")
        self.counts["final_pairs_verified"] = len(expected)
        self.timing["verify"] += perf_counter() - start
        self.client.close()
        return {"counts": dict(self.counts), "timing_s": dict(self.timing)}
