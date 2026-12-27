"""Small deterministic model of the db9150a consolidation and vector paths.

Each synthetic topic is a unit basis vector, represented by its coordinate.
This makes grouping by coordinate exactly equivalent to connected components
at the pinned 0.75 cosine threshold. It is not a real embedding model.
"""

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import combinations

DAY = 86400
JOBS = ("decay", "creative", "cluster", "forget", "identity")


def instant(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("use an explicit timezone")
    return dt.astimezone(UTC)


def tokens(text):
    return re.findall(r"\b[a-z0-9]+\b", text.lower())


def coordinate(text):
    words = tokens(text)
    if not words:
        raise ValueError("expected a synthetic topic")
    return words[0]


@dataclass(frozen=True)
class Settings:
    tick: int = 60
    decay: int = DAY
    creative: int = 7 * DAY
    cluster: int = 30 * DAY
    forget: int = 0
    identity: int = 0
    rate: float = 0.01
    threshold: float | None = 0.3
    weight: float = 0.0
    enrichment: bool = True

    def __post_init__(self):
        if self.forget or self.identity:
            raise ValueError("forget and identity unsupported, leave disabled")
        if self.tick <= 0 or any(type(getattr(self, k)) is not int for k in ("tick", *JOBS)):
            raise ValueError("expected integer seconds and positive tick")
        if self.threshold is not None and not 0 <= self.threshold <= 1:
            raise ValueError("threshold outside [0,1]")
        if not all(math.isfinite(x) and x >= 0 for x in (self.rate, self.weight)):
            raise ValueError("expected finite nonnegative rate and weight")
        if not isinstance(self.enrichment, bool):
            raise TypeError("expected boolean enrichment")


@dataclass
class Memory:
    id: str
    content: str
    timestamp: str
    available_at: str
    last_accessed: str
    importance: float | None = 0.5
    type: str = "Context"
    t_valid: str | None = None
    t_invalid: str | None = None
    archived: bool = False
    relevance_score: float | None = None

    def __post_init__(self):
        if not self.id or not self.content or not isinstance(self.id, str):
            raise ValueError("missing memory id or content")
        for date in (
            self.timestamp,
            self.available_at,
            self.last_accessed,
            self.t_valid,
            self.t_invalid,
        ):
            if date is not None:
                instant(date)
        if self.importance is not None and not 0 <= self.importance <= 1:
            raise ValueError("importance outside [0,1]")

    def current(self, now):
        return (
            not self.archived
            and instant(self.t_valid or self.timestamp) <= now
            and (self.t_invalid is None or instant(self.t_invalid) > now)
        )


def relevance(memory, now, degree, rate):
    """MemoryConsolidator.calculate_relevance_score with _apply_decay's columns.

    _apply_decay does not SELECT confidence. The stock scorer uses 0.5 here
    even on a well-classified source.
    """
    age = max(0.0, (now - instant(memory.timestamp)).total_seconds() / DAY)
    idle = max(0.0, (now - instant(memory.last_accessed)).total_seconds() / DAY)
    access = 1.0 if idle < 1 else math.exp(-0.05 * idle)
    importance = memory.importance or 0.0
    score = (
        math.exp(-rate * age)
        * (0.3 + 0.3 * access)
        * (1.0 + 0.3 * math.log1p(degree))
        * (0.5 + importance)
        * (0.7 + 0.3 * 0.5)
    )
    return min(1.0, max(score, 0.3 * importance))


def decay(engine):
    # The pinned scheduler creates a fresh consolidator per tick. No degrees
    # can survive that boundary, even when two ticks share an hour bucket.
    degree = Counter(mid for a, b, _ in engine.edges for mid in (a, b))
    threshold = engine.settings.threshold
    for m in engine.graph.values():
        if m.archived or (
            threshold is not None and (m.importance is None or m.importance < threshold)
        ):
            continue
        m.relevance_score = relevance(m, engine.now, degree[m.id], engine.settings.rate)
        if m.id in engine.vectors:
            engine.vectors[m.id]["relevance_score"] = m.relevance_score
        engine.affected["scored"] += 1
        if m.t_invalid and instant(m.t_invalid) <= engine.now:
            engine.affected["scored_expired"] += 1


def creative(engine):
    eligible = sorted(m.id for m in engine.graph.values() if (m.relevance_score or 0) > 0.3)
    sample = engine.rng.sample(eligible, min(len(eligible), 30))
    connected = {frozenset((a, b)) for a, b, _ in engine.edges}
    for a, b in combinations(sample, 2):
        if frozenset((a, b)) in connected:
            continue
        m, n = engine.graph[a], engine.graph[b]
        same = (
            a in engine.vectors
            and b in engine.vectors
            and engine.vectors[a]["topic"] == engine.vectors[b]["topic"]
        )
        if m.type == n.type == "Decision":
            if same:
                continue
            relation = "CONTRADICTS"
        elif (
            same
            and m.type != n.type
            or not same
            and abs((instant(m.timestamp) - instant(n.timestamp)).days) < 7
        ):
            relation = "DISCOVERED"
        else:
            continue
        engine.link(a, b, relation)
        engine.affected["discovered"] += 1


def cluster(engine):
    components = defaultdict(list)
    for mid in sorted(engine.vectors):
        if (engine.graph[mid].relevance_score or 0) > 0.3:
            components[engine.vectors[mid]["topic"]].append(mid)
    for ids in components.values():
        if len(ids) >= 3:
            engine.affected["clusters"] += 1
        if len(ids) < 5:
            continue
        # The stock Qdrant metadata query omits timestamps, giving a zero span.
        counts = Counter(engine.graph[mid].type for mid in ids)
        dominant = min(counts, key=lambda t: (-counts[t], t))
        sample = engine.graph[ids[0]].content[:100]
        body = f"Meta-pattern: {dominant} cluster with {len(ids)} memories over 0 days. Theme: {sample}"
        key = f"meta:{engine.affected['summaries']}"
        if key in engine.graph:
            raise ValueError("reserved summary ID")
        at = engine.now.isoformat()
        engine.graph[key] = Memory(
            key, body, at, at, at, importance=None, type="MetaPattern", relevance_score=0.9
        )
        engine.affected["summaries"] += 1
        for mid in ids:
            engine.link(key, mid, "SUMMARIZES")
            if not engine.graph[mid].current(engine.now):
                engine.affected["noncurrent_members"] += 1


def window(expression, now):
    if not expression:
        return None
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if expression in ("yesterday", "today"):
        start = midnight - timedelta(days=int(expression == "yesterday"))
        return start, start + timedelta(days=1)
    if expression in ("last 24 hours", "last 48 hours"):
        return now - timedelta(hours=int(expression.split()[1])), now
    match = re.fullmatch(r"last (\d+) days", expression)
    if match:
        return now - timedelta(days=int(match[1])), now
    raise ValueError("unsupported time_query")


def recall(engine, query, *, limit=5, state_mode="current", time_query=None):
    """Read-only vector-path control. No graph traversal, JIT work or inference."""
    if state_mode not in ("current", "history") or limit < 1:
        raise ValueError("invalid state_mode or limit")
    bounds = window(time_query, engine.now)
    topic = coordinate(query)
    words = tokens(query)
    ranks = []
    for mid, vector in engine.vectors.items():
        if vector["topic"] != topic:
            continue
        m = engine.graph[mid]
        if state_mode == "current" and not m.current(engine.now):
            continue
        timestamp = instant(m.timestamp)
        if bounds and not bounds[0] <= timestamp <= bounds[1]:
            continue
        age = max(0, (engine.now - timestamp).total_seconds() / DAY)
        content = set(tokens(m.content))
        overlap = sum(word in content for word in words) / len(words)
        # Exact within this synthetic channel (cosine 1, confidence 0.5,
        # no tags/metadata/context bonuses). No production candidate mixing.
        score = (
            0.35
            + 0.35 * overlap
            + 0.1 * (m.importance or 0)
            + 0.05 * 0.5
            + 0.1 * max(0, 1 - age / 180)
            + engine.settings.weight * (m.relevance_score or 0)
        )
        ranks.append((-score, -(m.importance or 0), -timestamp.timestamp(), mid))
    hits = []
    for negative, _, _, mid in sorted(ranks)[:limit]:
        m = engine.graph[mid]
        hits.append(
            {
                "id": mid,
                "content": m.content,
                "timestamp": m.timestamp,
                "available_at": m.available_at,
                "score": -negative,
                "relevance_score": m.relevance_score,
            }
        )
    return hits
