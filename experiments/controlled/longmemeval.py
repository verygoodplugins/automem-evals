"""Experimental, retrieval-only LongMemEval-S canary. Never submits prompts to a model API."""

import argparse
import hashlib
import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from stack import stack
from live import controlled, embedder, link, percentile, raw_rank, recall, write
from metrics import paired, fuse

SHA = "d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442"
REV = "98d7416c24c778c2fee6e6f3006e7a073259d48f"
K = 10


def instant(date):
    return (
        datetime.strptime(date, "%Y/%m/%d (%a) %H:%M")
        .replace(tzinfo=timezone.utc)
        .isoformat()
    )


def history(r):
    cutoff = instant(r["question_date"])
    pairs = [
        (key, instant(date), session)
        for key, date, session in zip(
            r["haystack_session_ids"],
            r["haystack_dates"],
            r["haystack_sessions"],
            strict=True,
        )
        if instant(date) <= cutoff
    ]
    dates = {key: date for key, date, _ in pairs}
    if len(pairs) != len(dates):
        return None  # duplicate session IDs make provenance ambiguous
    docs = {
        key: "\n".join(turn["role"] + ": " + turn["content"] for turn in session)
        for key, _, session in sorted(pairs, key=lambda p: p[1])
    }
    return cutoff, docs, dates


def select(rows, n):
    counts = Counter()
    for r in rows:
        kind = r["question_type"]
        if counts[kind] >= n or r["question_id"].endswith("_abs"):
            continue
        eligible = history(r)
        if not eligible:
            continue
        cutoff, docs, dates = eligible
        gold = set(r["answer_session_ids"])
        if not gold or not gold <= dates.keys():
            continue
        counts[kind] += 1
        yield kind, cutoff, r["question"], docs, dates, gold
    if len(counts) != 6 or min(counts.values()) != n:
        raise ValueError("incomplete category block")


def run(args):
    if hashlib.sha256(args.dataset.read_bytes()).hexdigest() != SHA:
        raise ValueError("dataset checksum mismatch")
    cases = list(select(json.loads(args.dataset.read_bytes()), args.per_type))
    vector = embedder(args.cache)
    scores = {
        name: {}
        for name in (
            "no-memory",
            "verbatim-rag",
            "C0",
            "C1",
            "C2",
            "fused",
            "full-context",
        )
    }
    timings = {name: [] for name in ("C0", "C1", "C2")}
    costs = Counter()
    kinds = {}
    extras = 0
    with stack("cold", args.cache) as call:
        for i, (kind, cutoff, q, docs, dates, gold) in enumerate(cases):
            print(f"question {i+1}/{len(cases)}", flush=True)
            scope = f"case-{i}"
            kinds[i] = kind
            raw = raw_rank(q, docs, vector)
            arms = {
                "no-memory": [],
                "verbatim-rag": list(raw)[:K],
                "full-context": list(docs),
            }
            start = time.perf_counter()
            ids = write(call, vector, docs, dates, scope)
            costs["writes"] += len(ids)
            costs["ms"] += 1000 * (time.perf_counter() - start)
            edges = [(a, b, "OCCURRED_BEFORE") for a, b in zip(ids, list(ids)[1:])]
            for arm in timings:
                if arm == "C1":
                    start = time.perf_counter()
                    link(call, ids, edges)
                    costs["links"] += len(edges)
                    costs["edge_ms"] += 1000 * (time.perf_counter() - start)
                ranked, ms = recall(
                    call, vector, q, ids, scope, cutoff, K, expand=arm == "C2"
                )
                arms[arm] = list(ranked)
                timings[arm].append(ms)
            extras += len(set(arms["C2"]) - set(arms["C1"]))
            arms["fused"] = fuse(arms["verbatim-rag"], arms["C2"], raw, dates, K)
            for name, keys in arms.items():
                scores[name][i] = gold.issubset(keys)
            for mid in ids.values():
                call("/memory/" + mid, method="DELETE")
            health = call("/health")
            if health["memory_count"] or health["vector_count"]:
                raise RuntimeError("cleanup failed")

    def group(indices):
        return {name: sum(s[j] for j in indices) for name, s in scores.items()}

    blocks = {}
    for arm, values in timings.items():
        edges = arm != "C0"
        cost = dict(
            ms=costs["ms"] + (costs["edge_ms"] if edges else 0),
            writes=costs["writes"],
            links=costs["links"] if edges else 0,
            enrichment=0,
        )
        blocks[arm] = dict(
            p50_ms=percentile(values, 0.5),
            p95_ms=percentile(values, 0.95),
            metadata=dict(
                controlled_evaluation=controlled(
                    cost,
                    ["OCCURRED_BEFORE"] if edges else [],
                    arm == "C2",
                    extras if arm == "C2" else 0,
                )
            ),
        )
    return dict(
        dataset_sha256=SHA,
        dataset_revision=REV,
        maturation="cold",
        k=K,
        n=len(cases),
        metric="complete labelled session coverage; full-context is uncapped ceiling",
        counts=group(kinds),
        per_type={
            kind: group([i for i in kinds if kinds[i] == kind])
            for kind in sorted(set(kinds.values()))
        },
        pairs={
            a + " to " + b: paired(scores[a], scores[b])
            for a, b in [
                ("verbatim-rag", "C0"),
                ("C0", "C1"),
                ("C1", "C2"),
                ("verbatim-rag", "C2"),
                ("C2", "fused"),
            ]
        },
        blocks=blocks,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--per-type", type=int, default=5)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(run(args), indent=2) + "\n")
