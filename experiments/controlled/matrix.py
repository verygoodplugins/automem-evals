"""Fixed-budget graph, abstention and maturation probes on the real HTTP service."""

import argparse
import json
import time
from pathlib import Path

from fixture import CUTOFF, DATES, DOCS, EDGES, QUERIES
from live import controlled, embedder, link, percentile, recall, write
from metrics import gates, graph_rank, paired
from stack import mature, stack

K = 3
PROFILES = {
    "cold": ("cold", 0),
    "enriched": ("enriched", 0),
    "matured": ("matured", 0),
    "consolidated": ("consolidated", 0),
    "weighted": ("consolidated", 0.25),
    "matured-full": ("matured-full", 0.25),
}


def summarize(outputs):
    counts = {}
    for i, (category, _, gold) in enumerate(QUERIES):
        keys = outputs[i]
        hits = len(set(keys) & set(gold))
        entry = counts.setdefault(
            category, dict(n=0, passed=0, relevant=0, returned=0, expected=0)
        )
        entry["n"] += 1
        entry["passed"] += int(hits == len(gold) if gold else not keys)
        entry["relevant"] += hits
        entry["returned"] += len(keys)
        entry["expected"] += len(gold)
    return counts


def outcomes(outputs):
    return {
        i: set(gold) <= set(outputs[i]) if gold else not outputs[i]
        for i, (_, _, gold) in enumerate(QUERIES)
    }


def evaluate(name, cache, vector):
    profile, weight = PROFILES[name]
    outputs = {}
    latency = []
    extras = 0
    displaced = 0
    with stack(profile, cache, weight) as call:
        start = time.perf_counter()
        ids = write(call, vector, DOCS, DATES, "controlled", "old", "foreign")
        link(call, ids, EDGES)
        cost = dict(
            ms=1000 * (time.perf_counter() - start), writes=len(ids), links=len(EDGES)
        )
        maintenance = mature(call, profile, CUTOFF)
        valid = {k: v for k, v in ids.items() if k not in ("old", "foreign")}
        for i, (_, query, gold) in enumerate(QUERIES):

            def get(k, **opts):
                result, ms = recall(
                    call,
                    vector,
                    query,
                    valid,
                    "controlled",
                    CUTOFF,
                    k,
                    weight=weight,
                    **opts
                )
                return result, ms

            direct, _ = get(K)
            expanded, ms = get(K, expand=True)
            latency.append(ms)
            extras += len(expanded.keys() - direct.keys())
            displaced += len((direct.keys() - expanded.keys()) & set(gold))
            candidates, _ = get(20)
            policies = {
                "direct": list(direct),
                "expanded": list(expanded),
                "adaptive": list(get(K, adaptive=True)[0]),
                "candidate-control": list(candidates),
                **gates(query, candidates, DOCS),
            }
            for policy in ("typed", "degree", "ppr", "selective"):
                policies[policy] = graph_rank(query, candidates, EDGES, policy)
            for key, order in policies.items():
                outputs.setdefault(key, {})[i] = order[:K]
    summary = {k: summarize(out) for k, out in outputs.items()}
    return (
        dict(
            profile=profile,
            weight=weight,
            maintenance=maintenance,
            policies=summary,
            expansion_p50_ms=percentile(latency, 0.5),
            expansion_p95_ms=percentile(latency, 0.95),
            displaced_labelled=displaced,
            metadata={
                "controlled_evaluation": controlled(
                    cost, [e[2] for e in EDGES], True, extras
                )
            },
        ),
        outputs,
    )


def run(cache, names):
    vector = embedder(cache)
    report = dict(k=K, cutoff=CUTOFF, profiles={}, paired={})
    baseline = None
    for name in names:
        print(name, flush=True)
        result, outputs = evaluate(name, cache, vector)
        report["profiles"][name] = result
        if name == "cold":
            baseline = outcomes(outputs["expanded"])
            for p in (
                "adaptive",
                "margin",
                "confidence",
                "fixed",
                "rerank",
                "ppr",
                "degree",
                "typed",
                "selective",
            ):
                control = "direct" if p == "adaptive" else "candidate-control"
                report["paired"][control + " to " + p] = paired(
                    outcomes(outputs[control]), outcomes(outputs[p])
                )
        elif baseline:
            report["paired"]["cold expanded to " + name] = paired(
                baseline, outcomes(outputs["expanded"])
            )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument(
        "--profiles", choices=PROFILES, nargs="+", default=list(PROFILES)
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(run(args.cache, args.profiles), indent=2) + "\n")
