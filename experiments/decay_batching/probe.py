"""Time stock decay or verify grouped writes on an isolated synthetic chain.

Use run.sh to export the pinned server and start both databases on loopback.
"""

import json
import logging
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import dotenv
import httpx
from falkordb import FalkorDB
from qdrant_client import QdrantClient, models

# Never load configuration from parent directories of the disposable export.
dotenv.load_dotenv = lambda *args, **kwargs: False
sys.path.insert(0, str(Path(__file__).parent / "server"))
from consolidation import MemoryConsolidator

BATCH = 128
CONTENT = "Fictional note. " * 25
VECTOR = [1.0] + [0.0] * 1023


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


class Problems(logging.Handler):
    """The stock scorer catches individual database failures. Reject such timings."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.count = 0

    def emit(self, record):
        self.count += 1
        if self.count == 1:
            cause = record.exc_info[0].__name__ if record.exc_info else record.levelname
            print(f"First consolidation warning: {cause}: {record.msg}", file=sys.stderr)


def grow(graph, vectors, name, ids, n, start):
    for a in range(len(ids), n, 100):
        end = min(a + 100, n)
        ids.extend(str(uuid.uuid4()) for _ in range(end - a))
        rows = [
            dict(id=ids[i], ts=(start + timedelta(days=i * 365 / 5000)).isoformat())
            for i in range(a, end)
        ]
        graph.query(
            "UNWIND $rows AS row CREATE (:Memory {id:row.id, timestamp:row.ts, "
            "content:$content, importance:0.6, last_accessed:row.ts})",
            dict(rows=rows, content=CONTENT),
        )
        graph.query(
            "UNWIND $pairs AS p MATCH (a:Memory {id:p.left}), (b:Memory {id:p.right}) "
            "CREATE (a)-[:PRECEDED_BY]->(b)",
            dict(pairs=[dict(left=ids[i], right=ids[i - 1]) for i in range(max(a, 1), end)]),
        )
        vectors.upsert(
            name,
            [
                models.PointStruct(
                    id=m["id"],
                    vector=VECTOR,
                    payload={"importance": 0.6, "timestamp": m["ts"], "content": CONTENT},
                )
                for m in rows
            ],
            wait=True,
        )
    check(graph.query("MATCH (m:Memory) RETURN count(m)").result_set[0][0] == n, "Graph size")
    check(
        graph.query("MATCH ()-[r:PRECEDED_BY]->() RETURN count(r)").result_set[0][0] == n - 1,
        "Chain size",
    )
    check(vectors.count(name, exact=True).count == n, "Vector count")


class Clocked(MemoryConsolidator):
    def __init__(self, graph, vectors, name, now):
        super().__init__(graph, vectors, collection_name=name)
        self.now = now

    def calculate_relevance_score(self, memory, current_time=None):
        return super().calculate_relevance_score(memory, current_time=self.now)


class BulkVector:
    def __init__(self, name):
        self.name = name
        self.writes = []

    def set_payload(self, collection_name, points, payload):
        check(collection_name == self.name, "Unexpected collection")
        self.writes.append(
            models.SetPayloadOperation(
                set_payload=models.SetPayload(points=points, payload=payload)
            )
        )


class Bulk(Clocked):
    """Buffer the pinned scorer's write operations on a quiescent fixture only."""

    def _query_graph(self, query, params=None):
        if "SET m.relevance_score = $score" in query:
            self.writes.append(params)
            return []
        return super()._query_graph(query, params)

    def _get_relationship_count(self, mid):
        return self.counts[mid]

    def prefetch(self):
        self.writes = []
        self.counts = dict(
            self.graph.query(
                "MATCH (m:Memory) OPTIONAL MATCH (m)-[r]-(o:Memory) RETURN m.id, count(DISTINCT r)"
            ).result_set
        )

    def run(self, vectors, n):
        self.prefetch()
        check(len(self.counts) == n and sum(self.counts.values()) == 2 * (n - 1), "Degree mismatch")
        result = self.consolidate(mode="decay", dry_run=False, decay_threshold=0.3)
        check(len(self.writes) == len(self.vector_store.writes) == n, "Incomplete buffered updates")
        self.flush(vectors)
        return result

    def flush(self, vectors):
        for i in range(0, len(self.writes), BATCH):
            self.graph.query(
                "UNWIND $updates AS u MATCH (m:Memory {id:u.id}) SET m.relevance_score = u.score",
                dict(updates=self.writes[i : i + BATCH]),
            )
            ops = self.vector_store.writes[i : i + BATCH]
            replies = vectors.batch_update_points(self.collection_name, ops, wait=True)
            check(
                len(replies) == len(ops)
                and all(r.status == models.UpdateStatus.COMPLETED for r in replies),
                "Qdrant failed to commit the entire batch",
            )


def verify(graph, vectors, name, ids):
    scores = dict(graph.query("MATCH (m:Memory) RETURN m.id, m.relevance_score").result_set)
    check(scores.keys() == set(ids) and None not in scores.values(), "Missing graph scores")
    for i in range(0, len(ids), 500):
        batch = ids[i : i + 500]
        points = vectors.retrieve(name, batch, with_vectors=False, with_payload=["relevance_score"])
        check({p.id for p in points} == set(batch), "Missing vector scores")
        check(
            all(abs(scores[p.id] - p.payload["relevance_score"]) < 1e-6 for p in points),
            "Graph and vector scores diverged",
        )
    return scores


def vector_client(port, transport):
    # qdrant-client 1.11.3 opens a new connection per loopback request by default.
    options = {}
    if transport == "keepalive":
        options["limits"] = httpx.Limits(max_connections=1, max_keepalive_connections=1)
    return QdrantClient(url=f"http://127.0.0.1:{port}", timeout=30, **options)


def main(mode, graph_port, vector_port, transport="default"):
    issues = Problems()
    logging.getLogger("consolidation").addHandler(issues)
    name = "scratch" + uuid.uuid4().hex
    graph = FalkorDB(host="127.0.0.1", port=graph_port).select_graph(name)
    vectors = vector_client(vector_port, transport)
    graph.query("CREATE INDEX FOR (m:Memory) ON (m.id)")
    vectors.create_collection(
        name, vectors_config=models.VectorParams(size=1024, distance=models.Distance.COSINE)
    )
    compare = mode == "compare"
    rows, ids = [], []
    start = datetime.now(timezone.utc) - timedelta(days=365)
    for size in ([2500] if compare else [500, 2500, 5000]):
        grow(graph, vectors, name, ids, size, start)
        now = datetime.now(timezone.utc)
        reference = None
        order = ["bulk", "stock", "bulk", "bulk"] if compare else ["stock", "stock"]
        for index, variant in enumerate(order, 1):
            if compare:
                graph.query("MATCH (m:Memory) SET m.relevance_score = 0.5")
                vectors.set_payload(name, payload={"relevance_score": 0.5}, points=ids, wait=True)
                scorer = (
                    Bulk(graph, BulkVector(name), name, now)
                    if variant == "bulk"
                    else Clocked(graph, vectors, name, now)
                )
            else:
                scorer = MemoryConsolidator(graph, vectors, collection_name=name)
            scorer._get_relationship_count_cached_impl.cache_clear()
            before = time.perf_counter()
            result = (
                scorer.run(vectors, size)
                if variant == "bulk"
                else scorer.consolidate(mode="decay", dry_run=False, decay_threshold=0.3)
            )
            elapsed = time.perf_counter() - before
            check(
                result["success"]
                and result["steps"]["decay"]["processed"] == size
                and not issues.count,
                f"Decay failed, logged {issues.count} warnings or skipped records at size {size}",
            )
            if variant == "stock":
                check(
                    scorer._get_relationship_count_cached_impl.cache_info().misses == size,
                    "Expected one cold relationship lookup per memory",
                )
            scores = verify(graph, vectors, name, ids)
            row = dict(n=size, duration_s=elapsed, memories_per_second=size / elapsed)
            if transport != "default":
                row["transport"] = transport
            if compare:
                if reference is None:
                    reference = scores
                check(scores == reference, "Fixed-clock scores differ across passes")
                row.update(mode=variant, matched_scores=len(scores))
            else:
                row["pass_number"] = index
            rows.append(row)
            print(row, flush=True)
    # A failed comparison must not leave a partial report that looks successful.
    path = Path("comparison.json" if compare else "timing.json")
    path.write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    check(len(sys.argv) in (4, 5) and sys.argv[1] in ("compare", "timing"), "Run via run.sh")
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), *sys.argv[4:])
