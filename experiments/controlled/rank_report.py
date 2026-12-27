"""Reconcile question-level reader receipts and produce text-free, paired results."""

import argparse
import json
import random
from collections import Counter
from pathlib import Path
from statistics import mean

import aware_capture
from aware_report import differences
from local_reader import LIMIT, REVISIONS
from rank_capture import cases
from rank_eval import PACKERS

READERS = {
    "original": ("original", 0),
    "prior": ("prior", 0),
    "enriched": ("selective", 0),
    "reranked": ("prior", None),
    "both": ("selective", None),
    "alternate": ("prior", 1),
    "enriched_alternate": ("selective", 1),
}
PAIRS = (
    ("original", "prior"),
    ("prior", "enriched"),
    ("prior", "reranked"),
    ("prior", "both"),
    ("enriched", "both"),
)


def validate(row, size, previous):
    positive = row["split"] != "withheld"
    arms = {"combined"} if previous else {"default", "combined"}
    if row["reader"] != REVISIONS[size] or set(row["results"]) != arms:
        raise ValueError("unexpected reader or recall arm")
    for result in row["results"].values():
        modes = result["modes"]
        if set(modes) != set(PACKERS):
            raise ValueError("missing packing variant")
        for k, r in modes.items():
            n = 1 if k == "original" else 2
            if (
                len(r["drafts"]) != n
                or r["chosen"] not in range(n)
                or not 0 < r["tokens"] <= LIMIT
            ):
                raise ValueError("invalid drafts or input budget")
            if r["chosen"] and (
                not r["distinct"]
                or any(a["abstain"] or a["empty"] for a in r["drafts"])
            ):
                raise ValueError("invalid substitution")
            for answer in r["drafts"]:
                if positive != (answer["f1"] is not None) or (
                    positive and not 0 <= answer["f1"] <= 1
                ):
                    raise ValueError("invalid reference")
                if not positive and answer["correct"] != answer["abstain"]:
                    raise ValueError("invalid refusal score")
        if not modes["selective"]["changed"] and modes["selective"] != modes["prior"]:
            raise ValueError("unchanged prompt changed output")


def load(paths, size, previous, dataset):
    if previous:
        expected = [
            dict(split="previous", index=i * 16 + j, kind=probe[0], removed=0)
            for i, (case, _) in enumerate(
                (
                    v
                    for v in aware_capture.cases(dataset)
                    if v[0][0] in aware_capture.TEST
                )
            )
            for j, probe in enumerate(case[5])
            if probe[2]
        ]
    else:
        expected = [info for _, _, info in cases(dataset)]
    found = {}
    for path in paths:
        for line in path.read_text().splitlines():
            row = json.loads(line)
            validate(row, size, previous)
            key = row["split"], row["index"]
            if key in found:
                raise ValueError("duplicate receipt")
            found[key] = row
    ordered = []
    for info in expected:
        row = found.pop((info["split"], info["index"]), None)
        if not row or any(row[k] != v for k, v in info.items()):
            raise ValueError("incorrect or missing question")
        ordered.append(row)
    if found:
        raise ValueError("extra questions")
    return ordered


def answers(items, policy):
    method, index = READERS[policy]
    drafts = [x["modes"][method] for x in items]
    return [r["drafts"][r["chosen"] if index is None else index] for r in drafts]


def metrics(answers):
    positive = answers[0]["f1"] is not None
    return dict(
        correct=sum(a["correct"] for a in answers),
        f1=round(mean(a["f1"] for a in answers), 6) if positive else None,
        abstain=sum(a["abstain"] for a in answers),
        empty=sum(a["empty"] for a in answers),
    )


def paired(a, b, groups):
    result = differences(a, b)
    if a[0]["f1"] is not None:
        changes = [y["f1"] - x["f1"] for x, y in zip(a, b, strict=True)]
        units = [mean(changes[i] for i in indices) for indices in groups]
        rng = random.Random(0)
        boot = sorted(mean(rng.choices(units, k=len(units))) for _ in range(5000))
        result.update(
            delta_f1=round(mean(changes), 6),
            interval=[round(boot[i], 6) for i in (124, 4874)],
        )
    return result


def opportunity(items, method):
    data = [x["modes"][method] for x in items]
    return dict(
        distinct=sum(x["distinct"] for x in data),
        eligible=sum(
            x["distinct"] and all(not (d["abstain"] or d["empty"]) for d in x["drafts"])
            for x in data
        ),
        switched=sum(x["chosen"] for x in data),
        alternate_only_correct=sum(
            not x["drafts"][0]["correct"] and x["drafts"][1]["correct"] for x in data
        ),
        incumbent_only_correct=sum(
            x["drafts"][0]["correct"] and not x["drafts"][1]["correct"] for x in data
        ),
    )


def summarize(rows, *, detail=False, previous=False):
    results = dict(n=len(rows), decodes=sum(r["decodes"] for r in rows), arms={})
    # Prior replay uses six complete conversations. Fresh rows are separate histories.
    stride = 16 if previous else 1
    groups = [range(i, i + stride) for i in range(0, len(rows), stride)]
    outputs = {}
    for arm in rows[0]["results"]:
        items = [r["results"][arm] for r in rows]
        m = {k: answers(items, k) for k in READERS}
        outputs[arm] = m
        report = dict(
            covered=sum(x["covered"] for x in items),
            visible={k: sum(x["modes"][k]["visible"] for x in items) for k in PACKERS},
            tokens={
                k: round(mean(x["modes"][k]["tokens"] for x in items), 1)
                for k in PACKERS
            },
            changed=sum(x["modes"]["selective"]["changed"] for x in items),
            policies={k: metrics(v) for k, v in m.items()},
            candidates={k: opportunity(items, k) for k in ("prior", "selective")},
        )
        if detail:
            report["paired"] = {
                a + " to " + b: paired(m[a], m[b], groups) for a, b in PAIRS
            }
        results["arms"][arm] = report
    if detail and not previous:
        results["vs_default_original"] = {
            key: paired(
                outputs["default"]["original"], outputs["combined"][key], groups
            )
            for key in ("prior", "enriched", "reranked", "both")
        }
    return results


def report(rows, size, previous):
    result = dict(reader=size, revision=REVISIONS[size])
    if previous:
        result["previous"] = summarize(rows, detail=True, previous=True)
        prior = json.loads(
            (
                Path(__file__).resolve().parents[2]
                / "data/results/controlled/aware"
                / (size + ".json")
            ).read_text()
        )["test"]["sources"]["combined"]
        current = result["previous"]["arms"]["combined"]
        if current["covered"] != prior["covered"]:
            raise ValueError("prior graph coverage changed")
        for k, v in (("original", "baseline"), ("prior", "packing")):
            new = current["policies"][k]
            old = prior["modes"][v]
            if (
                new["correct"] != old["exact"]
                or new["f1"] != old["f1"]
                or new["abstain"] != old["false_abstentions"]
                or current["visible"][k] != old["visible"]
            ):
                raise ValueError("previous benchmark drift")
        return dict(result, previous_matched=True)
    positives = [r for r in rows if r["split"] != "withheld"]
    if Counter(r["split"] for r in rows) != {
        "intact": 24,
        "filtered": 24,
        "withheld": 12,
    }:
        raise ValueError("incorrect split sizes")
    result["removed"] = sum(r["removed"] for r in positives)
    result["positive"] = summarize(positives, detail=True)
    for k in ("intact", "filtered", "withheld"):
        result[k] = summarize([r for r in rows if r["split"] == k], detail=True)
    result["types"] = {
        k: summarize([r for r in positives if r["kind"] == k])
        for k in sorted({r["kind"] for r in positives})
    }
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--size", choices=("base", "large"), required=True)
    p.add_argument("--dataset", type=Path, required=True)
    p.add_argument("--previous", action="store_true")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("receipts", type=Path, nargs="+")
    args = p.parse_args()
    rows = load(args.receipts, args.size, args.previous, args.dataset)
    args.output.write_text(
        json.dumps(report(rows, args.size, args.previous), allow_nan=False, indent=2)
        + "\n"
    )
