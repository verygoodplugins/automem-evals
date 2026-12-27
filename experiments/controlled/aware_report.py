"""Calibrate on previously used conversations and compare policies on separate histories."""

import argparse
import json
import math
from itertools import product
from pathlib import Path
from statistics import mean

from aware_capture import CALIBRATION, TEST, POLICIES, cases
from aware_reader import should_decline
from aware_eval import PACKERS
from local_reader import LIMIT, REVISIONS, normalized
from policies import public_cases

GRID = (0, 0.0001, 0.001, 0.01, 0.05, 0.1, 0.2, 0.4, 0.6, 0.8)


def load(paths, size, scopes):
    found = {}
    for path in paths:
        for line in path.read_text().splitlines():
            row = json.loads(line)
            name = row["scope"]
            key = name, row["position"]
            if (
                name not in scopes
                or key in found
                or row["reader"] != size
                or row["revision"] != REVISIONS[size]
            ):
                raise ValueError("unexpected reader, split or duplicate question")
            if row["positive"] != (
                row["position"] < (24 if name in CALIBRATION else 16)
            ) or row["positive"] == (row["category"] == "5"):
                raise ValueError("unexpected category")
            if set(row["results"]) != set(POLICIES):
                raise ValueError("missing retrieval arm")
            for arm, source in row["results"].items():
                modes = source["modes"]
                if set(modes) != set(PACKERS) | (
                    {"warning"} if arm == "default" else set()
                ):
                    raise ValueError("missing packing arm")
                for k, v in modes.items():
                    if not 0 < v["tokens"] <= LIMIT or row["positive"] != (
                        v["f1"] is not None
                    ):
                        raise ValueError("invalid input or answer score")
                    if k == "warning":
                        if v["visible"] != modes["packing"]["visible"]:
                            raise ValueError("warning changed visible evidence")
                    elif v["support"] is not None:
                        score, idx = v["support"]
                        if (
                            v["empty"]
                            or v["abstain"]
                            or not 0 <= score <= 1
                            or not 0 <= idx < 10
                        ):
                            raise ValueError("invalid verification")
            found[key] = row
    expected = [(s, i) for s in scopes for i in range(32 if s in CALIBRATION else 24)]
    if set(found) != set(expected):
        raise ValueError("incomplete or unexpected questions")
    return [found[key] for key in expected]


def outcomes(rows, arm, packing, threshold=0, *, veto=False):
    for row in rows:
        mode = row["results"][arm]["modes"][packing]
        signal = mode.get("support")
        reject = (
            row["results"][arm]["modes"]["warning"]["weak"]
            if veto
            else signal and should_decline(signal[0], threshold)
        )
        if reject:
            yield dict(
                mode,
                abstain=True,
                correct=not row["positive"],
                f1=0 if row["positive"] else None,
                rejected=True,
            )
        else:
            yield dict(mode, rejected=False)


def stats(values):
    pos = [v for v in values if v["f1"] is not None]
    neg = [v for v in values if v["f1"] is None]
    return dict(
        exact=sum(v["correct"] for v in pos),
        f1=round(mean(v["f1"] for v in pos), 6) if pos else None,
        false_abstentions=sum(v["abstain"] for v in pos),
        correct_abstentions=sum(v["abstain"] for v in neg),
        unsupported=sum(not v["abstain"] and not v["empty"] for v in neg),
        empty=sum(v["empty"] for v in values),
        visible=sum(v["visible"] for v in pos),
        checked=sum(v.get("support") is not None for v in values),
        rejected=sum(v["rejected"] for v in values),
        mean_tokens=round(mean(v["tokens"] for v in values), 2),
    )


def calibrate(rows):
    if {r["scope"] for r in rows} != set(CALIBRATION):
        raise ValueError("calibration histories only")
    curve = [
        dict(threshold=t, **stats(list(outcomes(rows, "default", "packing", t))))
        for t in GRID
    ]
    # Require zero exact-match losses. Maximize true refusal rate minus false
    # refusal rate. There are exactly three positives per negative in calibration.
    eligible = [point for point in curve if point["exact"] == curve[0]["exact"]]
    best = max(
        eligible, key=lambda v: 3 * v["correct_abstentions"] - v["false_abstentions"]
    )
    return dict(threshold=best["threshold"], curve=curve)


def differences(a, b):
    pairs = list(zip(a, b, strict=True))
    wins = sum(y["correct"] and not x["correct"] for x, y in pairs)
    losses = sum(x["correct"] and not y["correct"] for x, y in pairs)
    n = wins + losses
    p = min(1, 2 * sum(math.comb(n, i) for i in range(min(wins, losses) + 1)) / 2**n)
    return dict(wins=wins, losses=losses, p=p)


def paired(rows, a, b, *, cluster=False):
    pos = [i for i, r in enumerate(rows) if r["positive"]]
    neg = [i for i, r in enumerate(rows) if not r["positive"]]

    def compare(indices):
        return differences([a[i] for i in indices], [b[i] for i in indices])

    result = dict(exact=compare(pos), abstention=compare(neg))
    if cluster:
        # Equal-sized held-out groups. Enumerate all six-conversation resamples.
        d = [
            mean(b[i]["f1"] - a[i]["f1"] for i in pos if rows[i]["scope"] == s)
            for s in TEST
        ]
        boot = sorted(sum(sample) / len(d) for sample in product(d, repeat=len(d)))
        result.update(
            f1_delta=round(mean(d), 6),
            f1_ci95=[round(boot[int(q * len(boot))], 6) for q in (0.025, 0.975)],
        )
    return result


def alignment(values):
    """Rank exact drafts against other non-empty, non-abstained scored drafts."""
    scored = [v for v in values if v["support"] is not None]
    correct = [v["support"][0] for v in scored if v["correct"]]
    missed = [v["support"][0] for v in scored if not v["correct"]]
    auc = None
    if correct and missed:
        auc = round(mean((a > b) + 0.5 * (a == b) for a in correct for b in missed), 4)
    return dict(correct=len(correct), incorrect=len(missed), auc=auc)


def summarize(rows, threshold, *, details=False):
    result = dict(
        positives=sum(r["positive"] for r in rows),
        negatives=sum(not r["positive"] for r in rows),
        decodes=sum(r["decodes"] for r in rows),
        sources={},
    )
    for arm in POLICIES:
        modes = {}
        for k in PACKERS:
            modes[k] = list(outcomes(rows, arm, k))
            modes[k + "_verified"] = list(outcomes(rows, arm, k, threshold))
        if arm == "default":
            modes["warning"] = list(outcomes(rows, arm, "warning"))
            modes["veto"] = list(outcomes(rows, arm, "packing", veto=True))
            for k in PACKERS:
                modes[k + "_fixed"] = list(outcomes(rows, arm, k, 0.1))
        source = dict(
            covered=sum(r["results"][arm]["covered"] for r in rows),
            literal=sum(r["results"][arm]["literal"] for r in rows),
            modes={k: stats(v) for k, v in modes.items()},
        )
        if details and arm == "default":
            source["alignment"] = {k: alignment(modes[k]) for k in PACKERS}
            comparisons = [
                ("baseline", "packing"),
                ("baseline", "aware"),
                ("baseline", "baseline_verified"),
                ("baseline", "aware_verified"),
                ("packing", "aware"),
                ("packing", "packing_verified"),
                ("aware", "aware_verified"),
                ("packing", "warning"),
                ("baseline", "baseline_fixed"),
                ("packing", "packing_fixed"),
                ("aware", "aware_fixed"),
            ]
            source["paired"] = {
                a + " to " + b: paired(rows, modes[a], modes[b], cluster=True)
                for a, b in comparisons
            }
            source["visibility_changes"] = {}
            for key, old, new in (
                ("recovered", False, True),
                ("displaced", True, False),
                ("retained", True, True),
                ("neither", False, False),
            ):
                group = [
                    (a, b)
                    for a, b in zip(modes["packing"], modes["aware"], strict=True)
                    if a["f1"] is not None
                    and a["visible"] == old
                    and b["visible"] == new
                ]
                source["visibility_changes"][key] = dict(
                    n=len(group),
                    **differences([a for a, b in group], [b for a, b in group])
                )
        result["sources"][arm] = source
    return result


def audit_split(path):
    seen = set()
    duplicates = set()
    old_questions, old_docs = set(), set()
    for case in public_cases(path, None):
        old_questions.update(normalized(q) for _, q, _ in case[5])
        old_docs.update(map(normalized, case[1].values()))
    for case, labels in cases(path):
        if case[0] in CALIBRATION:
            old_questions.update(normalized(q) for _, q, _ in case[5])
            old_docs.update(map(normalized, case[1].values()))
            continue
        if old_docs.intersection(map(normalized, case[1].values())):
            raise ValueError("held-out document overlaps development")
        for i, ((_, q, gold), label) in enumerate(zip(case[5], labels, strict=True)):
            if normalized(q) in old_questions:
                raise ValueError("held-out question overlaps development")
            key = case[0], q, tuple(gold), label
            if key in seen:
                duplicates.add((case[0], i))
            seen.add(key)
    return duplicates


def report(cal, held, duplicates):
    tune = calibrate(cal)
    t = tune["threshold"]
    return dict(
        reader=cal[0]["reader"],
        revision=cal[0]["revision"],
        calibration=tune,
        development=summarize(cal, t),
        test=summarize(held, t, details=True),
        category_sizes={
            k: sum(r["category"] == k for r in held)
            for k in sorted({r["category"] for r in held})
        },
        deduplicated=summarize(
            [r for r in held if (r["scope"], r["position"]) not in duplicates], t
        ),
        conversations={
            s: summarize([r for r in held if r["scope"] == s], t)["sources"]["default"]
            for s in TEST
        },
        categories={
            k: summarize([r for r in held if r["category"] == k], t)["sources"][
                "default"
            ]
            for k in sorted({r["category"] for r in held})
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--size", choices=("base", "large"), required=True)
    p.add_argument("--locomo", type=Path, required=True)
    p.add_argument("--calibration", type=Path, nargs="+", required=True)
    p.add_argument("--test", type=Path, nargs="+", required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    cal = load(args.calibration, args.size, CALIBRATION)
    held = load(args.test, args.size, TEST)
    args.output.write_text(
        json.dumps(
            report(cal, held, audit_split(args.locomo)), allow_nan=False, indent=2
        )
        + "\n"
    )
