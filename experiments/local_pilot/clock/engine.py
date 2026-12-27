"""Chronological clock, event application and restartable in-memory snapshots."""

import hashlib
import json
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from datetime import timedelta
from random import Random
from time import perf_counter

from . import model
from .model import JOBS, Memory, Settings, coordinate, instant

ACTIONS = {"decay": model.decay, "creative": model.creative, "cluster": model.cluster}
KINDS = {"create", "edit", "access", "invalidate", "link", "unlink", "delete", "probe", "settings"}


def digest(value):
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True)
class Event:
    available_at: str
    sequence: int
    kind: str
    payload: dict
    timestamp: str | None = None

    def __post_init__(self):
        if self.kind not in KINDS or type(self.sequence) is not int:
            raise ValueError("invalid event kind or sequence")
        available = instant(self.available_at)
        if self.timestamp and instant(self.timestamp) > available:
            raise ValueError("event timestamp after availability")


class Clock:
    """One deterministic isolated replay. No wall-clock reads in decisions."""

    def __init__(
        self,
        start,
        events,
        *,
        settings=None,
        seed=42,
        worker=None,
        on_probe=None,
        after_job=None,
        last_run=None,
    ):
        self.start = self.now = instant(start)
        self.settings = settings or Settings()
        self.rng = Random(seed)
        self.worker = worker
        self.on_probe = on_probe
        self.after_job = after_job
        self.events = sorted(
            deepcopy(list(events)), key=lambda e: (instant(e.available_at), e.sequence)
        )
        if len({(instant(e.available_at), e.sequence) for e in self.events}) != len(self.events):
            raise ValueError("ambiguous event order")
        if self.events and instant(self.events[0].available_at) < self.start:
            raise ValueError("event before clock origin")
        self.last_run = {job: None for job in JOBS}
        for job, time in (last_run or {}).items():
            if job not in JOBS or instant(time) > self.start:
                raise ValueError("invalid prior run")
            self.last_run[job] = instant(time)
        self.cursor = self.ticks = self.polls = 0
        self.graph = {}
        self.vectors = {}
        self.edges = {}
        self.receipts = {}
        self.evidence = []
        self.history = []
        self.event_counts = Counter()
        self.jobs = Counter(dict.fromkeys(JOBS, 0))
        self.affected = Counter()
        self.timings = Counter()

    def _next_poll(self, stepped):
        tick = timedelta(seconds=self.settings.tick)
        first = self.start + (self.ticks + 1) * tick
        if stepped or self.ticks == 0:
            return first
        due = []
        for name in JOBS:
            interval = getattr(self.settings, name)
            if interval <= 0:
                continue
            last = self.last_run[name]
            target = last + timedelta(seconds=interval) if last else first
            # Ceil to the next tick relative to startup, never to midnight.
            due_tick = -((self.start - target) // tick)
            due.append(max(first, self.start + due_tick * tick))
        return min(due) if due else None

    def advance(self, until, *, stepped=False):
        """Apply events through 'until' inclusive. At a tie, events precede polling."""
        end = instant(until)
        if end < self.now:
            raise ValueError("rewind requires restoring an earlier snapshot")
        tick = timedelta(seconds=self.settings.tick)
        while True:
            poll = self._next_poll(stepped)
            target = min(end, poll) if poll else end
            if self.cursor < len(self.events):
                target = min(target, instant(self.events[self.cursor].available_at))
            self.now = target
            while self.cursor < len(self.events):
                event = self.events[self.cursor]
                if instant(event.available_at) != target:
                    break
                before = perf_counter()
                self._apply(event)
                self.timings[event.kind] += perf_counter() - before
                self.event_counts[event.kind] += 1
                self.cursor += 1
            ticks, offset = divmod(self.now - self.start, tick)
            if not offset and ticks > self.ticks:
                self.polls += 1
                for name in JOBS:
                    # runtime_helpers.load_control_record fills every missing
                    # cursor with the first poll's time, even for disabled jobs.
                    if self.last_run[name] is None:
                        self.last_run[name] = self.now
                    interval = getattr(self.settings, name)
                    last = self.last_run[name]
                    if interval <= 0 or (last and self.now - last < timedelta(seconds=interval)):
                        continue
                    before = perf_counter()
                    self._run_job(name)
                    self.timings[name] += perf_counter() - before
                    self.last_run[name] = self.now
                    self.jobs[name] += 1
                    self.history.append([self.now.isoformat(), name])
                    if self.after_job:
                        before = perf_counter()
                        self.after_job(self, name)
                        self.timings["after_" + name] += perf_counter() - before
            self.ticks = ticks
            if self.now == end:
                return

    def _run_job(self, name):
        ACTIONS[name](self)

    def link(self, source, target, relation):
        if source == target or source not in self.graph or target not in self.graph:
            raise ValueError("self edge or unavailable endpoint")
        self.edges[(source, target, relation)] = self.now.isoformat()

    def _enrich(self, event, memory):
        if not self.settings.enrichment or self.worker is None:
            return
        request = {
            "id": memory.id,
            "content": memory.content,
            "timestamp": memory.timestamp,
            "available_at": memory.available_at,
            "sequence": event.sequence,
            "kind": event.kind,
            "hour_bucket": int(self.now.timestamp()) // 3600,
        }
        before = perf_counter()
        # The adapter verifies its canonical model digest and returns only a
        # validated receipt. Exceptions leave this event at the head of the queue.
        receipt = self.worker(request.copy())
        self.timings["worker"] += perf_counter() - before
        fields = ("job_id", "request_digest", "result_ref")
        if (
            not isinstance(receipt, dict)
            or receipt.get("status") not in {"ok", "completed", "complete"}
            or not all(isinstance(receipt.get(k), str) and receipt[k] for k in fields)
        ):
            raise ValueError("missing or failed worker receipt")
        if receipt["job_id"] in self.receipts:
            raise ValueError("worker job reused for another event")
        self.receipts[receipt["job_id"]] = {
            **{k: receipt[k] for k in fields},
            "event_digest": digest(request),
        }

    def _apply(self, event):
        p = event.payload
        now = self.now.isoformat()
        kind = event.kind
        if kind == "settings":
            if "tick" in p:
                raise ValueError("a tick-period change requires a scheduler restart")
            self.settings = replace(self.settings, **p)
        elif kind == "probe":
            query = {k: v for k, v in p.items() if k != "labels"}
            hits = self.recall(**query)
            if self.on_probe:
                self.on_probe(now, deepcopy(p), deepcopy(hits))
            self.evidence.append(
                {"clock": now, "sequence": event.sequence, "query": query, "hits": hits}
            )
        elif kind in {"link", "unlink"}:
            key = p["source"], p["target"], p["relation"]
            if kind == "link":
                self.link(*key)
            else:
                del self.edges[key]
        else:
            mid = p["id"]
            if kind == "create":
                if mid in self.graph or mid.startswith("meta:"):
                    raise ValueError("duplicate or reserved memory id")
                stamp = event.timestamp or now
                m = Memory(**p, timestamp=stamp, available_at=now, last_accessed=stamp)
            elif kind == "edit":
                if set(p) - {
                    "id",
                    "content",
                    "importance",
                    "type",
                    "archived",
                    "t_valid",
                    "t_invalid",
                }:
                    raise ValueError("invalid edit fields")
                m = replace(self.graph[mid], **p, available_at=now)
            elif kind == "invalidate":
                self.graph[mid].t_invalid = event.timestamp or now
                return
            elif kind == "access":
                m = self.graph[mid]
                at = event.timestamp or now
                if instant(at) > instant(m.last_accessed):
                    m.last_accessed = at
                return
            elif kind == "delete":
                del self.graph[mid]
                self.vectors.pop(mid, None)
                self.edges = {k: v for k, v in self.edges.items() if mid not in k[:2]}
                return
            else:
                raise ValueError("unsupported event")
            if "content" in p:
                topic = coordinate(m.content)
                self._enrich(event, m)
                self.vectors[mid] = {"topic": topic, "relevance_score": m.relevance_score}
            self.graph[mid] = m

    def recall(self, query, **kwargs):
        return model.recall(self, query, **kwargs)

    def snapshots(self):
        graph = {
            "nodes": {mid: vars(m) for mid, m in self.graph.items()},
            "edges": sorted([*key, stamp] for key, stamp in self.edges.items()),
        }
        return {
            "graph_digest": digest(graph),
            "vector_digest": digest(self.vectors),
            "evidence_digest": digest(self.evidence),
        }

    def checkpoint(self):
        """Return JSON data including pending input. Never write it into a checkout."""
        state = {
            "version": 1,
            "start": self.start.isoformat(),
            "now": self.now.isoformat(),
            "settings": asdict(self.settings),
            "rng": self.rng.getstate(),
            "pending": [asdict(e) for e in self.events[self.cursor :]],
            "ticks": self.ticks,
            "last_run": {k: v.isoformat() for k, v in self.last_run.items() if v},
            "nodes": [asdict(m) for m in self.graph.values()],
            "vectors": self.vectors,
            "edges": [[*k, v] for k, v in self.edges.items()],
            "receipts": self.receipts,
            "worker_required": self.worker is not None,
            "evidence": self.evidence,
            "history": self.history,
            "jobs": dict(self.jobs),
            "affected": dict(self.affected),
            "event_counts": dict(self.event_counts),
            "snapshots": self.snapshots(),
        }
        return deepcopy({"state": state, "checksum": digest(state)})

    @classmethod
    def resume(cls, checkpoint, *, worker=None, on_probe=None, after_job=None):
        s = deepcopy(checkpoint["state"])
        if s["version"] != 1 or digest(s) != checkpoint["checksum"]:
            raise ValueError("incompatible or damaged checkpoint")
        if s["worker_required"] != (worker is not None):
            raise ValueError("restore requires the same worker mode")
        engine = cls(
            s["start"],
            [Event(**e) for e in s["pending"]],
            settings=Settings(**s["settings"]),
            worker=worker,
            on_probe=on_probe,
            after_job=after_job,
        )
        engine.now = instant(s["now"])
        engine.ticks = s["ticks"]
        engine.last_run.update({k: instant(v) for k, v in s["last_run"].items()})
        version, numbers, gauss = s["rng"]
        engine.rng.setstate((version, tuple(numbers), gauss))
        engine.graph = {m["id"]: Memory(**m) for m in s["nodes"]}
        engine.edges = {(a, b, t): stamp for a, b, t, stamp in s["edges"]}
        for k in ("vectors", "receipts", "history", "evidence"):
            setattr(engine, k, s[k])
        for k in ("jobs", "affected", "event_counts"):
            setattr(engine, k, Counter(s[k]))
        if engine.snapshots() != s["snapshots"]:
            raise ValueError("restored snapshots differ")
        return engine
