"""Chronological development replay in isolated stores, with a pinned local encoder.

Only aggregate counters go to stdout. Never supply a service URL or a live database.
Run with the offline procedure in REPLAY.md, in a fresh Python process.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sqlite3
import sys
import time
import traceback
import uuid
from collections import Counter, defaultdict
from contextlib import ExitStack, contextmanager
from datetime import timedelta
from pathlib import Path

from ..briefing import require
from ..clock import Clock, Event, Settings
from ..clock.model import JOBS, instant
from . import baseline
from .isolated import connect, fresh
from .restore import chunks, digest, identifier
from .sample import new_private_dir, save
from .semantic import SearchCounter, valid_args, validate_request
from .semantic_vectors import (
    BIN,
    DIM,
    Encoder,
    bind_recall,
    locator,
    offline,
    source_text,
    verified,
)

POLICIES = {"stock": 0.01, "slow": 0.005, "fast": 0.02}
COLLECTION = "memories"


def development(path):
    rows = json.loads(path.read_text())
    require(len(rows) == 50, "unexpected development size")
    for row in rows:
        require(
            row["split"] == "development"
            and row["surface"] == "explicit_mcp"
            and len(row["cases"]) == 1,
            "unexpected case",
        )
        instant(row["clock"])
        require(valid_args(row["cases"][0]["tool_args"]), "unsupported development query")
    return rows


def schedule(history, rows):
    events = [Event(**e) for e in history["events"]]
    require(
        all(e.sequence >= 0 and e.kind not in {"probe", "settings"} for e in events),
        "untrusted event",
    )
    # At equal timestamps, probe before any completion. Never silently supply later replies.
    for i, row in enumerate(rows):
        events.append(
            Event(
                row["clock"],
                i - len(rows),
                "probe",
                {"index": i, "args": row["cases"][0]["tool_args"]},
            )
        )
    times = [instant(e.available_at) for e in events]
    return min(times), max(times), events


class Vectors:
    """One owner-only content cache for one fixed model and authorized corpus."""

    def __init__(self, path, encoder, scope, cold):
        self.encoder = encoder
        self.cold = cold
        self.stats = Counter()
        self.pin = digest([scope, encoder.config])
        if not cold:
            require(path.exists(), "missing frozen embeddings")
        self.db = sqlite3.connect(path.as_uri() + ("?mode=rwc" if cold else "?mode=ro"), uri=True)
        self.db.execute("PRAGMA trusted_schema=OFF")
        if cold:
            self.db.execute("CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, vec BLOB)")

    def get(self, kind, text):
        key = digest([self.pin, kind, source_text(text)])
        item = self.db.execute("SELECT vec FROM cache WHERE key=?", (key,)).fetchone()
        if item:
            self.stats[kind + "_hits"] += 1
            return verified(BIN.unpack(item[0]))
        require(self.cold, "unexpected model request in cached replay")
        vector = getattr(self.encoder, kind)(text)
        self.stats[kind + "_misses"] += 1
        self.db.execute("INSERT INTO cache VALUES (?,?)", (key, BIN.pack(*vector)))
        return verified(BIN.unpack(BIN.pack(*vector)))

    def document(self, text):
        return self.get("document", text)

    def query(self, text):
        return self.get("query", text)

    def check_point(self, text, stored):
        key = digest([self.pin, "document", source_text(text)])
        row = self.db.execute("SELECT vec FROM cache WHERE key=?", (key,)).fetchone()
        require(row and stored and len(stored) == DIM, "missing source vector")
        require(
            all(abs(a - b) < 1e-6 for a, b in zip(BIN.unpack(row[0]), stored, strict=True)),
            "stored embedding drift",
        )

    def close(self):
        self.db.commit()
        self.db.close()


class VirtualTime:
    """Patch only the disposable product export. Leave transports and timers alone."""

    now = None

    @classmethod
    def read(cls):
        require(cls.now is not None, "virtual time not initialized")
        return cls.now


def instrument(source, *, maintenance=True):
    # The scorer has a function-local datetime import. Patching module globals alone
    # would silently leave a wall-clock dependency in every ranking.
    for filename, count in {
        "automem/utils/time.py": 2,
        "automem/utils/scoring.py": 1,
        "automem/api/recall.py": 3,
        "consolidation.py": 12,
    }.items():
        if not maintenance and filename == "consolidation.py":
            continue
        path = source / filename
        text = path.read_text()
        expr = "datetime.now(timezone.utc)"
        require(text.count(expr) == count, "pinned clock call sites changed")
        text = text.replace(expr, "__import__('_pilot_clock').read()")
        if filename == "consolidation.py":
            require(text.count("ORDER BY rand()") == 1, "sample shape changed")
            text = text.replace("ORDER BY rand()", "ORDER BY m.timestamp, m.id")
        path.write_text(text)
    sys.modules["_pilot_clock"] = VirtualTime


def store_id(key):
    try:
        return str(uuid.UUID(key))
    except ValueError:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, "replay/" + key))


def properties(event, metadata, previous):
    """Use only the revision observed by this instant. No final snapshot lookups."""
    p = event.payload
    if event.kind == "create":
        require(not previous, "duplicate create")
        stamp = event.timestamp or event.available_at
        row = {
            "id": store_id(p["id"]),
            "timestamp": stamp,
            "last_accessed": stamp,
            "tags": [],
            "metadata": "{}",
            "importance": 0.5,
            "type": "Memory",
            "confidence": 0.5,
        }
    else:
        require(previous, "event before source")
        row = previous.copy()
    if event.kind == "access":
        access = event.timestamp or event.available_at
        if instant(access) > instant(row["last_accessed"]):
            row["last_accessed"] = access
        return row
    if event.kind == "invalidate":
        row["t_invalid"] = event.timestamp or event.available_at
    elif event.kind in {"create", "edit"}:
        for field in ("content", "type", "importance", "t_valid", "t_invalid", "archived"):
            if field in p:
                row[field] = p[field]
        for field in ("tags", "confidence", "metadata"):
            if field in metadata and metadata[field] is not None:
                row[field] = metadata[field] if field != "metadata" else json.dumps(metadata[field])
    else:
        raise ValueError("unimplemented event")
    row["updated_at"] = metadata.get("updated_at", event.available_at)
    require(instant(row["updated_at"]) <= instant(event.available_at), "future revision")
    require(instant(row["timestamp"]) <= instant(event.available_at), "future source")
    return row


def omit_identical(scorer, committed):
    keep, payloads = [], []
    for row, op in zip(scorer.writes, scorer.vector_store.writes, strict=True):
        require(
            op.set_payload.points == [row["id"]]
            and op.set_payload.payload == {"relevance_score": row["score"]},
            "mismatched graph and vector batch",
        )
        if committed.get(row["id"]) != row["score"]:
            keep.append(row)
            payloads.append(op)
    scorer.writes = keep
    scorer.vector_store.writes = payloads


def prefetched(base):
    """Fetch existing links once per sample, before any new discovery is committed."""

    class Associations(base):
        def _query_graph(self, query, params=None):
            if "RETURN COUNT(r) as count" in query and params and set(params) == {"id1", "id2"}:
                require(
                    params["id1"] in self.sample and params["id2"] in self.sample,
                    "association outside sample",
                )
                return [[self.pairs[frozenset(params.values())]]]
            rows = super()._query_graph(query, params)
            if "ORDER BY m.timestamp, m.id" in query:
                self.sample = {row[0] for row in rows}
                edges = self.graph.query(
                    "MATCH (a:Memory)-[r]->(b:Memory) WHERE a.id IN $ids AND b.id IN $ids "
                    "RETURN a.id,b.id",
                    {"ids": sorted(self.sample)},
                ).result_set
                self.pairs = Counter(frozenset(row) for row in edges)
            return rows

    return Associations


def read_edges(graph, sources, explicit):
    """Verify *all* links despite FalkorDB's per-query result cap.

    Every project starts empty. This adapter does not implement deletes,
    so edge IDs are dense. A gap or a missing original link fails the run.
    """
    count = graph.query("MATCH ()-[r]->() RETURN count(r)").result_set[0][0]
    edges = []
    for lower in range(0, count, 2000):
        upper = min(count, lower + 2000)
        rows = graph.query(
            "MATCH (a:Memory)-[r]->(b:Memory) "
            "WHERE id(r) >= $lower AND id(r) < $upper "
            "RETURN id(r),a.id,b.id,type(r)",
            {"lower": lower, "upper": upper},
        ).result_set
        require(sorted(row[0] for row in rows) == list(range(lower, upper)), "edge page incomplete")
        edges.extend(tuple(row[1:]) for row in rows)
    require(len(edges) == count and explicit.issubset(edges), "missing directed links")
    summaries = dict(graph.query("MATCH (m:MetaMemory) RETURN m.id, m.cluster_size").result_set)
    saved = Counter(
        a for a, b, rel in edges if a in summaries and b in sources and rel == "SUMMARIZES"
    )
    require(dict(saved) == summaries, "summary lost source links")
    return edges


class Replay(Clock):
    """Use clock scheduling with product maintenance, search and MCP rendering."""

    def __init__(
        self, start, events, rate, meta, graph, client, vectors, recall, reader, tokenizer
    ):
        super().__init__(start.isoformat(), events, settings=Settings(rate=rate, enrichment=False))
        self.meta = meta
        self.graph = graph
        self.client = client
        self.encoder = vectors
        self.search = recall
        self.mcp = reader
        self.tokenizer = tokenizer
        self.sources = {}
        self.dirty = {}
        self.links = defaultdict(list)
        self.packets = []
        self.probes = []
        self.eligible = set()
        self.scored = {}
        self.progress = time.monotonic()
        self.trace = []
        self.skip_equal = False

    def _apply(self, event):
        VirtualTime.now = self.now
        self.check_time()
        p = event.payload
        if event.kind == "probe":
            self.sync()
            args = p["args"]
            queries = self.encoder.stats["query_hits"] + self.encoder.stats["query_misses"]
            attempted = self.client.attempted

            def search(path):
                validate_request(path, args)
                response = self.search(path)
                require(
                    response["status"] == "success" and response["vector_search"]["enabled"],
                    "disabled or failed vector path",
                )
                return response

            start = time.monotonic()
            packet = self.mcp(args, search)
            duration = time.monotonic() - start
            searches = self.client.completed - attempted
            require(
                self.client.completed == self.client.attempted
                and searches
                == self.encoder.stats["query_hits"] + self.encoder.stats["query_misses"] - queries
                and bool(searches) == bool(args.get("query") or args.get("queries")),
                "query path mismatch",
            )
            self.affected["searches"] += searches
            measures = baseline.metrics(packet, self.tokenizer)
            self.probes.append(
                {
                    "index": p["index"],
                    "seconds": duration,
                    "available": len(self.sources),
                    **measures,
                }
            )
            self.packets.append({"index": p["index"], "packet": packet})
            return
        meta = self.meta.get(str(event.sequence), {})
        if event.kind == "link":
            require(all(p[k] in self.sources for k in ("source", "target")), "link to future ID")
            rel = identifier(p["relation"])
            self.links[rel].append(
                {
                    "a": store_id(p["source"]),
                    "b": store_id(p["target"]),
                    "at": event.available_at,
                    "strength": meta.get("strength"),
                }
            )
            return
        key = p["id"]
        row = properties(event, meta, self.sources.get(key))
        require(row["content"] and row["id"] == store_id(key), "blank or changed ID")
        self.sources[key] = self.dirty[key] = row
        if row.get("archived") or (row.get("importance") or 0) < self.settings.threshold:
            self.eligible.discard(row["id"])
        else:
            self.eligible.add(row["id"])

    def sync(self):
        from automem.stores.vector_payload import build_qdrant_payload
        from automem.utils.tags import _compute_tag_prefixes, _normalize_tag_list
        from qdrant_client import models

        started = time.monotonic()
        for batch in chunks(list(self.dirty.values()), 64):
            points = []
            for row in batch:
                key = row["id"]
                row["tags"] = _normalize_tag_list(row["tags"])
                row["tag_prefixes"] = _compute_tag_prefixes(row["tags"])
                if key in self.scored:
                    row["relevance_score"] = self.scored[key]
                points.append(
                    models.PointStruct(
                        id=key,
                        vector=self.encoder.document(row["content"]),
                        payload=build_qdrant_payload(row),
                    )
                )
            self.graph.query(
                "UNWIND $rows AS row MERGE (m:Memory {id:row.id}) SET m += row", {"rows": batch}
            )
            status = self.client.upsert(COLLECTION, points=points, wait=True)
            require(status.status == models.UpdateStatus.COMPLETED, "incomplete upsert")
            self.affected["upserts"] += len(batch)
        for rel, links in self.links.items():
            for batch in chunks(links):
                (n,) = self.graph.query(
                    "UNWIND $rows AS row MATCH (a:Memory {id:row.a}),(b:Memory {id:row.b}) "
                    f"MERGE (a)-[r:{rel}]->(b) SET r.updated_at=row.at,r.strength=row.strength "
                    "RETURN count(r)",
                    {"rows": batch},
                ).result_set[0]
                require(n == len(batch), "incomplete link")
        self.links.clear()
        self.dirty.clear()
        self.timings["sync"] += time.monotonic() - started

    def check_time(self):
        from automem.utils.time import utc_now

        require(instant(utc_now()) == self.now, "product time drift")

    def advance(self, until, **kwargs):
        super().advance(until, **kwargs)
        VirtualTime.now = self.now

    def _run_job(self, name):
        from consolidation import MemoryConsolidator

        from ...decay_batching.probe import Bulk, BulkVector

        VirtualTime.now = self.now
        self.check_time()
        self.sync()
        if name == "decay":
            scorer = Bulk(self.graph, BulkVector(COLLECTION), COLLECTION, self.now)
            scorer.base_decay_rate = self.settings.rate
            scorer.prefetch()
            result = scorer.consolidate(
                mode=name, dry_run=False, decay_threshold=self.settings.threshold
            )
            scores = {row["id"]: row["score"] for row in scorer.writes}
            require(
                result["success"]
                and scores.keys() == self.eligible
                and result["steps"][name]["processed"]
                == len(scorer.writes)
                == len(scorer.vector_store.writes)
                == len(scores),
                "incomplete decay",
            )
            if self.skip_equal:
                # Only legal here, on an exclusive fixture. sync carries forward
                # the last acknowledged score on every upsert. No policy change.
                omit_identical(scorer, self.scored)
            self.affected["score_writes"] += len(scorer.writes)
            scorer.flush(self.client)
            self.scored.update(scores)
            self.affected["scored"] += len(scores)
            self.trace.append(digest(scores))
        else:
            scorer = prefetched(MemoryConsolidator)(
                self.graph,
                self.client,
                collection_name=COLLECTION,
                base_decay_rate=self.settings.rate,
            )
            result = scorer.consolidate(mode=name, dry_run=False)
            require(result["success"], "maintenance failed")
            row = result["steps"][name]
            if name == "creative":
                require(row["created"] == row["discovered"], "incomplete associations")
                self.affected["discovered"] += row["created"]
            elif name == "cluster":
                self.affected["summaries"] += row["meta_memories_created"]
                self.affected["clusters"] += row["clusters_found"]
            else:
                raise ValueError("unsupported job")
        if time.monotonic() - self.progress > 45:
            self.progress = time.monotonic()
            print(
                json.dumps(
                    {
                        "days": (self.now - self.start).days,
                        "sources": len(self.sources),
                        "probes": len(self.probes),
                        "scored": self.affected["scored"],
                    }
                ),
                flush=True,
            )

    def verify(self):
        self.sync()
        count = self.graph.query("MATCH (m:Memory) RETURN count(m)").result_set[0][0]
        stored = {}
        for start in range(0, count, 2000):
            page = self.graph.query(
                "MATCH (m:Memory) WHERE id(m) >= $start AND id(m) < $end "
                "RETURN m.id,m.relevance_score,m.content,m.last_accessed,m.t_invalid",
                {"start": start, "end": start + 2000},
            ).result_set
            require(len(page) == min(2000, count - start), "incomplete source page")
            stored.update((row[0], row[1:]) for row in page)
        require(len(stored) == count, "duplicate graph IDs")
        ids = {row["id"]: row for row in self.sources.values()}
        require(
            len(ids) == len(self.sources) == self.client.count(COLLECTION, exact=True).count
            and len(stored) == len(ids) + self.affected["summaries"],
            "store count mismatch",
        )
        for group in chunks(list(ids)):
            points = self.client.retrieve(COLLECTION, group, with_payload=True, with_vectors=True)
            require({p.id for p in points} == set(group), "missing vector")
            for point in points:
                key = point.id
                graph_score, content, access, invalid = stored[key]
                self.encoder.check_point(content, point.vector)
                require(
                    content == ids[key]["content"] == point.payload["content"]
                    and access == ids[key]["last_accessed"] == point.payload["last_accessed"]
                    and invalid == ids[key].get("t_invalid") == point.payload.get("t_invalid"),
                    "source, validity or access drift",
                )
                expected = self.scored.get(key)
                for score in [graph_score, point.payload.get("relevance_score")]:
                    require(
                        score == expected
                        or (
                            score is not None
                            and expected is not None
                            and abs(score - expected) < 1e-6
                        ),
                        "score drift",
                    )
        explicit = {
            (store_id(e.payload["source"]), store_id(e.payload["target"]), e.payload["relation"])
            for e in self.events[: self.cursor]
            if e.kind == "link"
        }
        edges = read_edges(self.graph, ids, explicit)
        self.affected["verified_explicit_links"] = len(explicit)
        self.affected["verified_source_vectors"] = len(ids)
        self.affected["edges"] = len(edges)
        return digest([stored, sorted(edges)])


@contextmanager
def controlled_environment():
    require(not os.getenv("DOCKER_HOST"), "use local context")
    keep = {
        k: v for k, v in os.environ.items() if k in {"HOME", "PATH", "TMPDIR", "PYTHONHASHSEED"}
    }
    os.environ.clear()
    os.environ.update(
        keep,
        HF_HUB_OFFLINE="1",
        PYTHON_DOTENV_DISABLED="1",
        JIT_ENRICHMENT_ENABLED="false",
        MEMORY_AUTO_SUMMARIZE="false",
        TZ="UTC",
        TOKENIZERS_PARALLELISM="false",
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
    )
    time.tzset()
    logging.disable(logging.CRITICAL)
    yield


def run(args):
    started = time.monotonic()
    require(os.environ.get("PYTHONHASHSEED") == "42", "set PYTHONHASHSEED=42 for cluster ties")
    out = new_private_dir(args.output)
    paths = locator(args.inputs)
    history = json.loads(args.timeline.read_text())
    rows = development(paths["sample"] / "development.json")
    start, end, events = schedule(history, rows)
    start = min(start, instant(history["start"]))
    end = max(end, instant(history["end"]))
    if args.days:
        end = min(end, start + timedelta(days=args.days))
    expected = Counter(e.kind for e in events if instant(e.available_at) <= end)
    VirtualTime.now = start
    with controlled_environment(), ExitStack() as stack:
        from qdrant_client import models
        from tokenizers import Tokenizer

        tok = Tokenizer.from_file(str(paths["tokenizer"]))
        ports = stack.enter_context(fresh())
        offline({("127.0.0.1", port) for port in ports[:2]})
        app = baseline.product(args.repo, out, prepare=instrument)
        import consolidation
        from automem import config
        from automem.utils.time import utc_now

        settings = Settings()
        require(
            config.COLLECTION_NAME == COLLECTION
            and config.CONSOLIDATION_DECAY_IMPORTANCE_THRESHOLD == settings.threshold
            and config.CONSOLIDATION_DECAY_INTERVAL_SECONDS == settings.decay
            and config.CONSOLIDATION_CREATIVE_INTERVAL_SECONDS == settings.creative
            and config.CONSOLIDATION_CLUSTER_INTERVAL_SECONDS == settings.cluster,
            "configuration drift",
        )
        require(instant(utc_now()) == start, "wall clock leak")
        graph, client = connect(ports, reuse=True)
        stack.callback(client.close)
        graph.query("CREATE INDEX FOR (m:Memory) ON (m.id)")
        client.create_collection(
            COLLECTION,
            vectors_config=models.VectorParams(size=DIM, distance=models.Distance.COSINE),
        )
        # Equal member sets on the same simulated day produce equal summary IDs.
        original_cluster = consolidation.MemoryConsolidator.cluster_similar_memories

        def stable_cluster(self):
            clusters = original_cluster(self)
            for cluster in clusters:
                cluster["cluster_id"] = store_id(
                    "meta:" + digest([cluster["created_at"], sorted(cluster["memory_ids"])])
                )
            return clusters

        consolidation.MemoryConsolidator.cluster_similar_memories = stable_cluster
        encoder = Encoder(paths["models"], cache=paths.get("bge_cache"), threads=2)
        stack.callback(encoder.close)
        scope = digest(
            [
                baseline.checksum(args.timeline),
                baseline.checksum(paths["sample"] / "development.json"),
            ]
        )
        db = args.output.parent / "vectors.sqlite"
        require(
            not db.is_symlink() and db.parent.stat().st_mode & 0o077 == 0, "private parent required"
        )
        vectors = Vectors(db.resolve(), encoder, scope, args.prepare)
        stack.callback(vectors.close)
        client = SearchCounter(client)
        recall = bind_recall(app, graph, client, vectors)
        mcp = stack.enter_context(baseline.bridge(paths["mcp"]))
        engine = Replay(
            start,
            events,
            POLICIES[args.arm],
            history["event_metadata"],
            graph,
            client,
            vectors,
            recall,
            mcp,
            tok,
        )
        engine.skip_equal = args.skip_equal
        before = time.monotonic()
        year = None
        if end - start >= timedelta(days=365):
            engine.advance((end - timedelta(days=365)).isoformat())
            prefix_jobs = engine.jobs.copy()
            prefix_counts = engine.event_counts.copy()
            boundary = time.monotonic()
        engine.advance(end.isoformat())
        elapsed = time.monotonic() - before
        if end - start >= timedelta(days=365):
            year = {
                "elapsed_s": time.monotonic() - boundary,
                "lead_in_s": boundary - before,
                "jobs": dict(engine.jobs - prefix_jobs),
                "events": dict(engine.event_counts - prefix_counts),
            }
        require(engine.event_counts == expected, "lost events")
        for job in JOBS:
            interval = getattr(settings, job)
            required = (
                max(0, ((end - start).total_seconds() - settings.tick) // interval)
                if interval
                else 0
            )
            require(engine.jobs[job] == required, "job mismatch")
        if not args.days:
            require(
                engine.cursor == len(events) and len(engine.probes) == len(rows),
                "unfinished replay",
            )
        state = engine.verify()
        require(instant(utc_now()) == engine.now, "time drift")
        stats = {
            "arm": args.arm,
            "rate": POLICIES[args.arm],
            "duration_days": (end - start).total_seconds() / 86400,
            "last_year": year,
            "skip_equal": engine.skip_equal,
            "events": dict(engine.event_counts),
            "jobs": dict(engine.jobs),
            "affected": dict(engine.affected),
            "scores": len(engine.scored),
            "state": state,
            "score_trace": digest(engine.trace),
            "cache": dict(vectors.stats),
            "encoder": dict(encoder.stats),
            "elapsed_s": elapsed,
            "timings_s": dict(engine.timings),
            "verify_s": time.monotonic() - before - elapsed,
            "zero_hits": sum(not r["rows"] for r in engine.probes),
            "rows": sum(r["rows"] for r in engine.probes),
            "visible_tokens": sum(r["tokens"] for r in engine.probes),
            "generative_requests": 0,
            "paid_usd": 0,
        }
        save(out / "packets.json", engine.packets)
    stats["wall_s"] = time.monotonic() - started
    save(
        out / "result.json",
        {
            "stats": stats,
            "observations": engine.probes,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "input_digest": scope,
            "model": encoder.config,
            "product": baseline.PRODUCT,
            "mcp": baseline.MCP,
            "images": ports[2],
        },
    )
    print(
        json.dumps({k: v for k, v in stats.items() if k not in {"state", "score_trace"}}),
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs", "timeline", "repo", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--arm", choices=list(POLICIES), required=True)
    parser.add_argument("--prepare", action="store_true", help="allow offline cache fill")
    parser.add_argument("--days", type=int)
    parser.add_argument(
        "--skip-equal",
        action="store_true",
        help="omit byte-equal score writes in exclusive lab only",
    )
    args = parser.parse_args()
    os.umask(0o077)
    try:
        run(args)
    except Exception as exc:  # noqa: BLE001 - prevent payload disclosure
        trace = [(Path(f.filename).name, f.lineno) for f in traceback.extract_tb(exc.__traceback__)]
        raise SystemExit(
            json.dumps({"failure": type(exc).__name__, "frames": trace[-10:]})
        ) from None
