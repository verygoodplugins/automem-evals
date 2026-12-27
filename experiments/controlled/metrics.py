"""Shared paired statistics and deterministic retrieval policies. No model dependencies."""

import math
import random
import re
from collections import Counter


def paired(a, b):
    if (
        not a
        or set(a) != set(b)
        or any(type(v) is not bool for v in [*a.values(), *b.values()])
    ):
        raise ValueError("two complete matched binary arms required")
    diffs = [int(b[k]) - int(a[k]) for k in sorted(a)]
    wins, losses = diffs.count(1), diffs.count(-1)
    n = wins + losses
    p = min(1, 2 * sum(math.comb(n, i) for i in range(min(wins, losses) + 1)) / 2**n)
    rng = random.Random(0)
    boot = sorted(
        sum(rng.choices(diffs, k=len(diffs))) / len(diffs) for _ in range(10000)
    )
    return dict(
        n=len(a),
        both=sum(a.values()) - losses,
        neither=len(a) - sum(a.values()) - wins,
        wins=wins,
        losses=losses,
        delta=sum(diffs) / len(a),
        p=p,
        ci95=[boot[249], boot[9749]],
    )


def fuse(raw, system, scores, dates, k):
    total = Counter()
    for arm in (raw, system):
        for rank, key in enumerate(dict.fromkeys(arm), 1):
            total[key] += 1 / (60 + rank)
    return sorted(total, key=lambda x: (-total[x], -scores[x], dates[x], x))[:k]


def words(text):
    return set(re.findall(r"\w+", text.casefold())) - set(
        "the a is does what for who which that to of in at how my do are was i".split()
    )


def gates(query, rows, docs):
    """Fixed policies. Never consume labels or fit on the evaluation examples."""
    if not rows:
        return {name: [] for name in ("fixed", "margin", "confidence", "rerank")}
    keys = list(rows)
    scores = [rows[k] for k in keys]
    gap = scores[0] - scores[1] if len(scores) > 1 else 0
    tokens = words(query)
    names = {
        x.casefold()
        for x in query.split()[1:]
        if x[0].isupper() or any(c.isdigit() for c in x)
    }

    def confidence(k):
        terms = words(docs[k])
        return (
            0.55 * rows[k]
            + 0.3 * len(terms & tokens) / max(len(tokens), 1)
            + 0.15 * len(terms & names) / max(len(names), 1)
        )

    ranked = sorted(keys, key=lambda k: -confidence(k))
    return {
        "fixed": [k for k in keys if rows[k] >= 0.35],
        "margin": keys if gap >= 0.05 else [],
        "confidence": keys if confidence(keys[0]) + min(0.1, gap) >= 0.35 else [],
        "rerank": [k for k in ranked if confidence(k) >= 0.31],
    }


def graph_rank(query, rows, edges, policy):
    """Rerank only scoped, current candidates. The graph is the declared write manifest."""
    if not rows:
        return []
    if policy == "selective":
        if not words(query) & {"linked", "depends", "using", "through", "via", "uses"}:
            return list(rows)
        policy = "degree"
    links = {key: set() for key in rows}
    for a, b, kind in edges:
        if a in links and b in links and (policy != "typed" or kind == "PART_OF"):
            links[a].add(b)
            links[b].add(a)
    start = {k: float(k == next(iter(rows))) for k in rows}
    mass = start
    for _ in range(20 if policy == "ppr" else 1):
        next_mass = Counter()
        for key, adj in links.items():
            for dest in adj or {key}:
                next_mass[dest] += mass[key] / max(1, len(adj))
        mass = {k: 0.2 * start[k] + 0.8 * next_mass[k] for k in rows}

    def score(key):
        penalty = max(1, len(links[key])) if policy == "degree" else 1
        return rows[key] + 0.5 * mass[key] / penalty

    return sorted(rows, key=lambda key: -score(key))


def chunks(text, mode, width=32, overlap=8):
    if mode == "sentence":
        return re.split(r"(?<=[.!?])\s+", text)
    if not 0 <= overlap < width:
        raise ValueError("invalid window")
    tokens = text.split()
    out = []
    for i in range(0, len(tokens), width - overlap):
        out.append(" ".join(tokens[i : i + width]))
        if i + width >= len(tokens):
            break
    return out
