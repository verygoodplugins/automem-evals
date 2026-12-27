"""Aggregate complete, matched reader trials. Do not publish per-question receipts."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

from local_reader import LIMIT, REVISIONS
from metrics import paired
from packing_eval import MODES, SOURCES

# Replay order, corpus indices and counts are fixed by the pinned adapters.
EXPECTED = {
    "holdout": {0: 42},
    "locomo": {1: 85, 2: 51},
    "locomo_new": {0: 24, 1: 24},
    "longmemeval": dict.fromkeys(range(30), 1),
    "longmemeval_abs": dict.fromkeys(range(30, 59), 1),
}
FILE = {
    "holdout": "locomo",
    "locomo": "locomo",
    "locomo_new": "additional",
    "longmemeval": "longmem",
    "longmemeval_abs": "longmem",
}


def load(paths, size):
    groups = defaultdict(list)
    for path in paths:
        for line in path.read_text().splitlines():
            row = json.loads(line)
            if row["reader"] != size or row["revision"] != REVISIONS[size]:
                raise ValueError("unexpected reader revision")
            if set(row["sources"]) != set(SOURCES):
                raise ValueError("missing retrieval policy")
            for src in row["sources"].values():
                modes = src["modes"]
                if set(modes) != set(MODES):
                    raise ValueError("missing reader policy")
                for a, b, c in (
                    ("baseline", "warning", "veto"),
                    ("packing", "both", "packed_veto"),
                ):
                    v = modes[a]
                    if v["signal"] not in ("weak", "supported", "unscored"):
                        raise ValueError("missing support status")
                    for name in (b, c):
                        item = modes[name]
                        if (
                            item["visible"] != v["visible"]
                            or item["signal"] != v["signal"]
                        ):
                            raise ValueError("warning changed evidence")
                        if v["signal"] != "weak" and any(
                            item[k] != v[k]
                            for k in ("correct", "abstain", "tokens", "f1")
                        ):
                            raise ValueError("ungated answer change")
                    if v["signal"] == "weak" and not modes[c]["abstain"]:
                        raise ValueError("veto failed")
                if any(not 0 <= m["tokens"] <= LIMIT for m in modes.values()):
                    raise ValueError("reader budget exceeded")
            groups[row["dataset"]].append(row)
    if set(groups) != set(EXPECTED):
        raise ValueError("incomplete datasets")
    for name, rows in groups.items():
        rows.sort(key=lambda r: (r["corpus"], r["position"]))
        if [(r["corpus"], r["position"]) for r in rows] != [
            (i, j) for i, n in EXPECTED[name].items() for j in range(n)
        ]:
            raise ValueError("missing or duplicate question")
    return groups


def metrics(rows):
    positives = [r for r, pos in rows if pos]
    negatives = [r for r, pos in rows if not pos]
    return dict(
        exact=sum(r["correct"] for r in positives),
        f1=round(mean(r["f1"] for r in positives), 5) if positives else None,
        false_abstentions=sum(r["abstain"] for r in positives),
        correct_abstentions=sum(r["abstain"] for r in negatives),
        unsupported=sum(not (r["abstain"] or r["empty"]) for r in negatives),
        empty=sum(r["empty"] for r, _ in rows),
    )


def compare(items, baseline, variant, with_stats=False):
    a, b = (
        {i: r["modes"][name]["correct"] for i, r in enumerate(items)}
        for name in (baseline, variant)
    )
    if with_stats:
        return paired(a, b)
    return dict(
        wins=sum(b[i] and not v for i, v in a.items()),
        losses=sum(v and not b[i] for i, v in a.items()),
    )


def source_report(items, with_stats=False):
    positives = [s for s, p in items if p]
    negatives = [s for s, p in items if not p]
    overview = dict(
        covered=sum(s["covered"] for s in positives),
        literal=sum(s["literal"] for s in positives),
    )
    for k in MODES:
        trials = [(s["modes"][k], p) for s, p in items]
        overview[k] = dict(
            **metrics(trials),
            mean_tokens=round(mean(r["tokens"] for r, p in trials), 1),
        )
        if k in ("baseline", "packing"):
            overview[k].update(
                visible=sum(s["modes"][k]["visible"] for s in positives),
                lost_literal=sum(
                    s["literal"] and not s["modes"][k]["visible"] for s in positives
                ),
                weak_positive=sum(s["modes"][k]["signal"] == "weak" for s in positives),
                weak_negative=sum(s["modes"][k]["signal"] == "weak" for s in negatives),
                unscored=sum(r["signal"] == "unscored" for r, p in trials),
            )
        else:
            overview[k]["vs_baseline"] = compare(
                [s for s, _ in items],
                "baseline",
                k,
                with_stats and k in ("warning", "both"),
            )
    # Attribute answer changes even when both prompts contain the reference.
    for name, old, new in (
        ("recovered", False, True),
        ("displaced", True, False),
        ("retained", True, True),
        ("in_neither", False, False),
    ):
        changed = [
            s
            for s in positives
            if s["modes"]["baseline"]["visible"] == old
            and s["modes"]["packing"]["visible"] == new
        ]
        overview["packing"][name] = dict(
            n=len(changed), **compare(changed, "baseline", "packing")
        )
    overview["packing"]["vs_baseline"] = compare(
        [s for s, _ in items], "baseline", "packing", with_stats
    )
    overview["both"]["vs_packing"] = compare([s for s, _ in items], "packing", "both")
    overview["both"]["vs_warning"] = compare([s for s, _ in items], "warning", "both")
    return overview


def aggregate(rows, public=False):
    return dict(
        n=len(rows),
        positives=sum(r["positive"] for r in rows),
        decodes=sum(r["decodes"] for r in rows),
        no_memory=metrics([(r["no_memory"], r["positive"]) for r in rows]),
        sources={
            s: source_report(
                [(r["sources"][s], r["positive"]) for r in rows],
                public and s == "default",
            )
            for s in SOURCES
        },
    )


def summarize(groups, size, previous):
    results = {
        name: aggregate(rows, name == "longmemeval_abs")
        for name, rows in groups.items()
    }
    for name, r in results.items():
        old = json.loads((previous / f"{size}_{FILE[name]}.json").read_bytes())[
            "results"
        ][name]
        if (old["n"], old["positives"]) != (r["n"], r["positives"]):
            raise ValueError("mismatched populations")
        for arm in ("no_memory", *SOURCES):
            scores = (
                r["no_memory"] if arm == "no_memory" else r["sources"][arm]["baseline"]
            )
            baseline = old["overall"][arm]
            if any(scores[key] != baseline[key] for key in r["no_memory"]):
                raise ValueError(f"baseline drift for {size}/{name}/{arm}")
            if (
                arm != "no_memory"
                and baseline["covered"] != r["sources"][arm]["covered"]
            ):
                raise ValueError("coverage drift")
    results["public_positive"] = aggregate(
        [r for name in ("locomo", "locomo_new", "longmemeval") for r in groups[name]],
        True,
    )
    return dict(
        reader=size,
        revision=REVISIONS[size],
        prior_scores_matched=True,
        results=results,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--size", choices=REVISIONS, required=True)
    p.add_argument(
        "--previous",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "data/results/controlled/reader",
    )
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("receipts", type=Path, nargs="+")
    args = p.parse_args()
    result = summarize(load(args.receipts, args.size), args.size, args.previous)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
