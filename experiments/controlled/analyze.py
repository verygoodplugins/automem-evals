"""Analyze independent judged receipts. Never translate evidence coverage into answer accuracy."""

import argparse
import json
from collections import Counter
from pathlib import Path
from metrics import paired


def census(records, edges):
    return dict(
        memories=len(records),
        archived=sum(bool(r.get("archived")) for r in records),
        invalidated=sum(bool(r.get("t_invalid")) for r in records),
        summarized=sum(
            bool((r.get("metadata") or {}).get("was_summarized")) for r in records
        ),
        edge_types=dict(Counter(e["type"] for e in edges)),
    )


def cause(trace):
    # Callers must supply fresh history/expansion-off probes. Do not remove expanded
    # entries from an existing context, as that cannot recover displaced results.
    if trace["write_drop"]:
        return "write_drop"
    missing = set(trace["gold"]) - set(trace["current"])
    if missing:
        if missing.intersection(trace["history"]):
            return "invalidation_hiding"
        if trace["expanded"] and missing.intersection(trace["expansion_off"]):
            return "graph_noise"
        return "retrieval_other"
    return "abstention" if trace["abstention_error"] else "reader_noise"


def compare(rows):
    by_id = {r["id"]: r for r in rows}
    if not rows or len(by_id) != len(rows):
        raise ValueError("empty or duplicate questions")
    arms = {
        arm: {i: r[arm] for i, r in by_id.items()}
        for arm in ("raw", "automem", "fused")
    }
    result = paired(arms["raw"], arms["automem"])
    result["fusion"] = paired(arms["automem"], arms["fused"])
    result["stable_tax"] = 0
    result["recovered"] = 0
    causes = Counter()
    for r in rows:
        if r["raw"] and not r["automem"]:
            repeats = r["repeats"]
            if len(repeats) < 2 or any(
                type(x[k]) is not bool for x in repeats for k in ["raw", "automem"]
            ):
                raise ValueError(
                    "at least two matched repeat verdicts required for tax cases"
                )
            if all(x["raw"] and not x["automem"] for x in repeats):
                result["stable_tax"] += 1
                causes[cause(r["trace"])] += 1
            result["recovered"] += int(r["fused"])
    result["stable_causes"] = dict(causes)
    return result


def analyze(rows):
    if len({r["block"] for r in rows}) != 1:
        raise ValueError(
            "supply one frozen reader, judge, embedding and maturation block"
        )
    overall = compare(rows)
    by_type = {
        kind: compare([r for r in rows if r["type"] == kind])
        for kind in sorted(set(r["type"] for r in rows))
    }
    adjusted = 0.0
    for i, group in enumerate(sorted(by_type.values(), key=lambda g: g["p"])):
        adjusted = max(adjusted, min(1.0, group["p"] * (len(by_type) - i)))
        group["holm_p"] = adjusted
    return dict(block=rows[0]["block"], overall=overall, by_type=by_type)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    args.output.write_text(
        json.dumps(analyze(json.loads(args.input.read_text())), indent=2) + "\n"
    )
