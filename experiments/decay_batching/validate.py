"""Integration checks for the synthetic, pinned decay probe. Run via run.sh validate."""

import datetime as dt
import json
import logging
import random
import resource
import sys
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from probe import (
    BATCH,
    Bulk,
    BulkVector,
    Clocked,
    FalkorDB,
    Problems,
    check,
    models,
    vector_client,
)

NOW = dt.datetime(2026, 5, 1, tzinfo=dt.UTC)
START = 0.12345  # Deliberately different from any score on the eligible fixtures.
THRESHOLD = 0.3


def fixture(dense):
    rows = []
    for i in range(389):
        age = (i * 13) % 147
        rows.append(
            {
                "id": str(uuid.UUID(int=i + 1)),
                "content": f"Fictional orchard {i} harvest",
                "timestamp": (NOW - dt.timedelta(days=age)).isoformat(),
                "last_accessed": (NOW - dt.timedelta(days=age % 9)).isoformat(),
                "importance": [0.6, 0.3, 0.29, 0.8, None, 0.51, 0.4, 0.7][i % 8],
                "confidence": (i % 10) / 10,
                "archived": i % 13 == 0,
                "t_invalid": (NOW - dt.timedelta(hours=3)).isoformat() if i % 11 == 0 else None,
                "relevance_score": START,
            }
        )
    pairs = []
    for i in range(1, len(rows)):
        for distance in range(1, 13) if dense else ([1] if i % 4 == 0 else []):
            pairs.append({"left": rows[i]["id"], "right": rows[i - distance]["id"]})
    # Multiple relationships between the same endpoints count separately.
    pairs.extend((pairs[0], {"left": pairs[0]["right"], "right": pairs[0]["left"]}))
    return {row["id"]: row for row in rows}, pairs


def eligible(rows):
    return {
        mid
        for mid, row in rows.items()
        if not row["archived"] and (row["importance"] or 0) >= THRESHOLD
    }


def seed(graph, vectors, name, rows, pairs):
    graph.query("CREATE INDEX FOR (m:Memory) ON (m.id)")
    vectors.create_collection(
        name, vectors_config=models.VectorParams(size=1024, distance=models.Distance.COSINE)
    )
    data = list(rows.values())
    for i in range(0, len(data), 64):
        batch = data[i : i + 64]
        graph.query("UNWIND $rows AS row CREATE (m:Memory) SET m = row", {"rows": batch})
        vectors.upsert(
            name,
            [
                models.PointStruct(id=row["id"], payload=row, vector=[1.0, j / 389] + [0.0] * 1022)
                for j, row in enumerate(batch, i)
            ],
            wait=True,
        )
    for i in range(0, len(pairs), 128):
        graph.query(
            "UNWIND $pairs AS p MATCH (a:Memory {id:p.left}), (b:Memory {id:p.right}) "
            "CREATE (a)-[:PRECEDED_BY]->(b)",
            {"pairs": pairs[i : i + 128]},
        )
    graph.query(
        "CREATE (e:Entity {name:'Orchard'}) WITH e MATCH (m:Memory) CREATE (m)-[:ABOUT]->(e)"
    )


class Observed:
    """Count client operations, validate update IDs, and inject one partial batch."""

    def __init__(self, graph, vectors, fail=False):
        self.graph, self.vectors = graph, vectors
        self.graph_reads = 0
        self.graph_writes, self.vector_writes = [], []
        self.fail = fail

    def query(self, query, params=None):
        if "SET m.relevance_score" in query:
            self.graph_writes.append([row["id"] for row in params.get("updates", [params])])
        else:
            self.graph_reads += 1
        return self.graph.query(query, params or {})

    def set_payload(self, collection_name, points, payload):
        self.vector_writes.append(points)
        return self.vectors.set_payload(collection_name, payload, points, wait=True)

    def batch_update_points(self, name, ops, wait):
        self.vector_writes.append([op.set_payload.points[0] for op in ops])
        if self.fail and len(self.vector_writes) == 2:
            self.vectors.batch_update_points(name, ops[:7], wait=True)
            raise PartialWrite("Injected disconnect on batch two after seven confirmed updates")
        return self.vectors.batch_update_points(name, ops, wait=wait)


class PartialWrite(Exception):
    pass


def decay(graph, vectors, name, rows, pairs, mode, *, fail=False, interleave=None):
    observed = Observed(graph, vectors, fail)
    grouped = mode == "bulk"
    wanted = eligible(rows)
    scorer = (
        Bulk(observed, BulkVector(name), name, NOW)
        if grouped
        else Clocked(observed, observed, name, NOW)
    )
    scorer._get_relationship_count_cached_impl.cache_clear()
    degrees = Counter(node for p in pairs for node in p.values())
    before = time.perf_counter()
    if grouped:
        scorer.prefetch()
        check(scorer.counts == {mid: degrees[mid] for mid in rows}, "Wrong relationship counts")
    result = scorer.consolidate(mode="decay", dry_run=False, decay_threshold=THRESHOLD)
    check(
        result["success"] and result["steps"]["decay"]["processed"] == len(wanted),
        "Incorrect decay statistics",
    )
    if grouped:
        if interleave:
            interleave()
        scorer.flush(observed)
    elapsed = time.perf_counter() - before
    for writes in [observed.graph_writes, observed.vector_writes]:
        check(
            Counter(mid for batch in writes for mid in batch) == Counter(wanted),
            "Duplicate, missing or ineligible update",
        )
        if grouped:
            check(
                [len(part) for part in writes]
                == [min(BATCH, len(wanted) - i) for i in range(0, len(wanted), BATCH)],
                "Unexpected partial batch",
            )
    return {
        "mode": mode,
        "duration_s": elapsed,
        "memories_per_second": len(wanted) / elapsed,
        "graph_reads": observed.graph_reads,
        "graph_writes": len(observed.graph_writes),
        "vector_writes": len(observed.vector_writes),
    }


class FixedTime(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)


def render(vectors, name):
    """Compare exact vector search + product metadata reranker, not the full HTTP/MCP path."""
    from automem.utils import scoring  # probe installs the path of the pinned export

    packets = []
    for angle in [0.0, 0.4, 0.9]:
        found = vectors.search(
            name,
            [1.0, angle] + [0.0] * 1022,
            limit=48,
            search_params=models.SearchParams(exact=True),
            with_payload=True,
        )
        for weight in [0.0, 0.2]:
            ranked = []
            with (
                patch.object(dt, "datetime", FixedTime),
                patch.object(scoring, "SEARCH_WEIGHT_RELEVANCE", weight),
            ):
                for hit in found:
                    memory = hit.payload
                    if memory["archived"] or memory["t_invalid"]:
                        continue
                    score, _ = scoring._compute_metadata_score(
                        {"memory": memory, "match_type": "vector", "match_score": hit.score},
                        "orchard",
                        ["orchard"],
                    )
                    ranked.append((round(score, 7), hit.id, memory["content"]))
            check(len(ranked) >= 5, "Insufficient candidates")
            packets.append(json.dumps(sorted(ranked, reverse=True)[:5]))
    check(
        any(p != q for p, q in zip(packets[::2], packets[1::2], strict=True)), "No relevance signal"
    )
    return packets


def snapshot(graph, vectors, name, rows):
    entries = graph.query("MATCH (m:Memory) RETURN m.id, m.relevance_score").result_set
    scores = dict(entries)
    check(len(entries) == len(rows) and scores.keys() == rows.keys(), "Graph ID mismatch")
    points, cursor = vectors.scroll(name, limit=len(rows) + 1, with_payload=True)
    payloads = {point.id: point.payload for point in points}
    check(cursor is None and payloads.keys() == rows.keys(), "Vector ID mismatch")
    mismatches = set()
    for mid, row in rows.items():
        check(payloads[mid] | {"relevance_score": START} == row, "Unrelated vector field changed")
        if abs(scores[mid] - payloads[mid]["relevance_score"]) > 1e-6:
            mismatches.add(mid)
    return scores, payloads, mismatches


def reset(graph, vectors, name, rows):
    graph.query("MATCH (m:Memory) SET m.relevance_score = $score", {"score": START})
    vectors.set_payload(name, {"relevance_score": START}, list(rows), wait=True)


def no_write_controls(graph, vectors, name, rows):
    """Dry scoring and an empty selection must leave both stores untouched."""
    before = snapshot(graph, vectors, name, rows)
    for dry, threshold in ((True, THRESHOLD), (False, 1.0)):
        grouped = Bulk(graph, BulkVector(name), name, NOW)
        grouped.prefetch()
        result = grouped.consolidate(mode="decay", dry_run=dry, decay_threshold=threshold)
        expected = len(eligible(rows)) if dry else 0
        check(
            result["success"] and result["steps"]["decay"]["processed"] == expected,
            "Unexpected dry-run or empty pass size",
        )
        check(not grouped.writes and not grouped.vector_store.writes, "Unexpected pending writes")
        grouped.flush(vectors)
        check(snapshot(graph, vectors, name, rows) == before, "Unexpected mutation")


def validate(graph_db, vectors, dense):
    name = "scratch" + uuid.uuid4().hex
    graph = graph_db.select_graph(name)
    rows, pairs = fixture(dense)
    wanted = eligible(rows)
    seed(graph, vectors, name, rows, pairs)
    no_write_controls(graph, vectors, name, rows)
    order = ["stock", "bulk"] * 3
    random.Random(2026 + dense).shuffle(order)
    reference = None
    trials = []
    for mode in order:
        reset(graph, vectors, name, rows)
        trials.append(decay(graph, vectors, name, rows, pairs, mode))
        scores, payloads, mismatches = snapshot(graph, vectors, name, rows)
        check(not mismatches, "Vector scores diverged")
        check(
            {mid for mid, score in scores.items() if score != START} == wanted,
            "Eligibility mismatch",
        )
        result = scores, payloads, render(vectors, name)
        if reference is None:
            reference = result
        check(reference == result, "Scores, payloads or retrieval changed across passes")
    reset(graph, vectors, name, rows)
    try:
        decay(graph, vectors, name, rows, pairs, "bulk", fail=True)
    except PartialWrite:
        pass
    else:
        raise RuntimeError("Injection didn't fire")
    _, _, mismatches = snapshot(graph, vectors, name, rows)
    check(len(mismatches) == min(BATCH, len(wanted) - BATCH) - 7, "Unexpected partial-write state")
    decay(graph, vectors, name, rows, pairs, "bulk")
    scores, payloads, retry_issues = snapshot(graph, vectors, name, rows)
    check(
        not retry_issues and (scores, payloads, render(vectors, name)) == reference, "Retry drift"
    )

    # Interleave a second writer after scoring but before flush. Both stores agree
    # after this race, but the result is stale and even an archived row was updated.
    reset(graph, vectors, name, rows)
    archive, edit = sorted(wanted)[:2]

    def concurrent_edit():
        other = graph_db.select_graph(name)
        for mid, fields in [(archive, {"archived": True}), (edit, {"importance": 0.97})]:
            other.query("MATCH (m:Memory {id:$id}) SET m += $fields", {"id": mid, "fields": fields})
            vectors.set_payload(name, fields, [mid], wait=True)
            rows[mid].update(fields)

    with ThreadPoolExecutor(1) as pool:
        decay(
            graph,
            vectors,
            name,
            rows,
            pairs,
            "bulk",
            interleave=lambda: pool.submit(concurrent_edit).result(timeout=20),
        )
    stale, _, race_issues = snapshot(graph, vectors, name, rows)
    check(not race_issues, "Cross-store mismatch under concurrent edit")
    reset(graph, vectors, name, rows)
    decay(graph, vectors, name, rows, pairs, "stock")
    fresh, _, issues = snapshot(graph, vectors, name, rows)
    drift = {mid for mid in stale if stale[mid] != fresh[mid]}
    check(not issues and drift == {archive, edit}, "Expected both stale writes to be detectable")
    return {
        "nodes": len(rows),
        "memory_edges": len(pairs),
        "eligible": len(wanted),
        "expired_eligible": sum(bool(rows[mid]["t_invalid"]) for mid in wanted),
        "matched_packets_per_run": len(reference[2]),
        "trials": trials,
        "partial_mismatches": len(mismatches),
        "retry_mismatches": len(retry_issues),
        "stale_after_edit": len(drift),
        "cross_store_mismatches_after_edit": len(race_issues),
    }


if __name__ == "__main__":
    check(len(sys.argv) == 5 and sys.argv[1] == "validate", "Run via run.sh")
    warnings = Problems()
    logging.getLogger("consolidation").addHandler(warnings)
    db = FalkorDB(host="127.0.0.1", port=int(sys.argv[2]))
    client = vector_client(int(sys.argv[3]), sys.argv[4])
    t0 = time.perf_counter()
    report = {
        name: validate(db, client, dense) for name, dense in [("sparse", False), ("dense", True)]
    }
    check(not warnings.count, "Unexpected consolidation warnings")
    report["duration_s"] = time.perf_counter() - t0
    report["transport"] = sys.argv[4]
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    report["python_peak_rss_bytes"] = rss if sys.platform == "darwin" else rss * 1024
    Path("validation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report)
