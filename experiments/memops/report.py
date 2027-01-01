"""Reproduce the evidence tables from local VPS receipts. No hosted grading."""

import argparse
from datetime import datetime
from pathlib import Path
from statistics import mean, median

from score import key_for, read, validated
from worker import START

LONG = ["long", "B01", "C10", "D05"]
LABELS = {
    "long": "A02",
    "adj": "A02 short",
    "short": "Wiring",
    "state": "A02 with corrections and reflections",
    "linked": "A02 with corrections, reflections and links",
}


def check_revisions(folder, names):
    revisions = {read(folder / (n + ".result"))["receipt"]["sha"] for n in names}
    if len(revisions) != 1:
        raise ValueError("Mixed AutoMem revisions in one report")


def matched(folder, name, stage):
    x, y = [read(folder / (n + ".json")) for n in (name, name + "25")]
    assert x.pop("sweep") is True and y.pop("sweep") == "proposed"
    assert x == y and key_for(folder / name) == key_for(folder / (name + "25"))
    a, b = [read(folder / (n + ".result"))["metrics"] for n in (name, name + "25")]
    assert a["digest"] == b["digest"]
    assert a["stages"][stage]["runs"][0]["ranks"] == b["stages"][stage]["runs"][0]["ranks"]
    x, y = [validated(folder / n)["stages"][stage]["runs"] for n in (name, name + "25")]
    return x[:4] + [y[1]] + x[4:]


def aggregate(folder, names, stage):
    reports = [validated(folder / n) for n in names]
    blocks = (
        [matched(folder, n, stage) for n in names]
        if names == LONG
        else [r["stages"][stage]["runs"] for r in reports]
    )
    n = sum(r["questions"] for r in reports)
    sources = sum(r["sources"] for r in reports)
    print(f"\n{n} questions · {sources} cited turns\n")
    print(
        "| Weight | Hit at 1 | Cited in 5 | Hit at 5 | Cited in 10 | All in 10 | Hit at 10 | nDCG@10 | Better / worse at 5 |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    for runs in list(zip(*blocks, strict=True))[:-1]:
        assert len({r["weight"] for r in runs}) == 1

        def count(k, field, runs=runs):
            return sum(run[str(k)][field] for run in runs)

        ndcg = sum(run["ndcg10"] * r["questions"] for run, r in zip(runs, reports)) / n
        gains = sum(run["gain"] for run in runs)
        losses = sum(run["loss"] for run in runs)
        print(
            f"| {runs[0]['weight']:.2f} | {count(1, 'any')} | {count(5, 'sources')} | {count(5, 'any')} "
            f"| {count(10, 'sources')} | {count(10, 'all')} | {count(10, 'any')} | {ndcg:.3f} | {gains} / {losses} |"
        )


def displacement(folder, names, index):
    promoted, displaced = [], []
    for name in names:
        fixture = read(folder / (name + ".json"))
        cases = key_for(folder / name)
        runs = read(folder / (name + ".result"))["metrics"]["stages"][1]["runs"]
        for q, a, b in zip(cases, runs[0]["ranks"], runs[index]["ranks"], strict=True):
            turns = fixture["groups"][q["group"]]["turns"]

            def age(i, turns=turns, days=fixture["days"]):
                stamp = datetime.fromisoformat(turns[i][0].replace("Z", "+00:00"))
                return days - (stamp - START).total_seconds() / 86400

            promoted.extend(age(i) for i in set(b[:5]) - set(a[:5]))
            displaced.extend(age(i) for i in set(a[:5]) - set(b[:5]))
    assert len(promoted) == len(displaced)
    if not promoted:
        print(f"0 swaps at weight {runs[index]['weight']}.")
        return
    print(
        f"{len(promoted)} swaps at weight {runs[index]['weight']}. Median age of entering turns was {median(promoted):.1f} days, "
        f"compared with {median(displaced):.1f} days for displaced turns."
    )


def receipt(folder, name):
    report = validated(folder / name)
    data = read(folder / (name + ".result"))
    r = data["receipt"]
    m = data["metrics"]
    assert (
        name == "short" or m["stages"][0]["runs"][0]["ranks"] == m["stages"][1]["runs"][0]["ranks"]
    )
    checks = [run for stage in report["stages"][1:] for run in stage["runs"] if run["weight"]]
    err = max((x["max_error"] for x in checks), default=0)
    sample = LABELS.get(name, name)
    if name.endswith("25"):
        sample = LABELS.get(name[:-2], name[:-2]) + " at 0.25"
    assert all(x["checks"] and x["max_error"] < 1e-6 for x in checks)
    print(
        f"| {sample} | `{report['id']}` | {report['writes']} | {sum(len(s['runs']) for s in m['stages']) * 25} | {r['elapsed_s']} | {sum(x['checks'] for x in checks)} | {err:g} |"
    )


def check_links(folder, stage):
    state, linked = [read(folder / (n + ".json")) for n in ("state", "linked")]
    for x, y in zip(state["groups"], linked["groups"], strict=True):
        assert not x.pop("edges")
        y.pop("edges")
        assert x == y
    assert key_for(folder / "state") == key_for(folder / "linked")
    a, b = [read(folder / (n + ".result"))["metrics"] for n in ("state", "linked")]
    assert a["digest"] == b["digest"]
    assert a["retired"] == b["retired"] == 5 and a["edges"] == 0 and b["edges"] == 10
    x, y = [{(g, i): v for g, i, v in m["stages"][stage]["connected"]} for m in (a, b)]
    assert len(x) == 14 and x.keys() == y.keys()
    print(
        f"\nFor the 14 link endpoints, mean stored relevance went from {mean(x.values()):.3f} "
        f"to {mean(y.values()):.3f}. {sum(y[i] > x[i] for i in x)} increased."
    )


def split_results(folder, stage):
    paired = []
    for name in LONG:
        prefix = name + "25"
        key = key_for(folder / prefix)
        groups = read(folder / (prefix + ".json"))["groups"]
        queries = [q for g in groups for q in g["queries"]]
        base, proposed, _ = read(folder / (prefix + ".result"))["metrics"]["stages"][stage]["runs"]
        for q, params, a, b in zip(key, queries, base["ranks"], proposed["ranks"], strict=True):
            support = set(q["gold"])
            paired.append(
                (
                    (LABELS.get(name, name), q["task"], params["state_mode"]),
                    len(support),
                    len(support.intersection(a[:5])),
                    len(support.intersection(b[:5])),
                )
            )
    print("\nEach breakdown groups the same 100 questions. Counts use the first five results.\n")
    print("| Group | Questions | Cited turns | Found at 0 | Found at 0.25 | Better / worse |")
    print("|---|---|---|---|---|---|")
    for pos, by in enumerate(["Topic", "Operation", "State mode"]):
        for label in sorted({p[0][pos] for p in paired}):
            rows = [(n, a, b) for group, n, a, b in paired if group[pos] == label]
            total, original, changed = map(sum, zip(*rows))
            better = sum(b > a for _, a, b in rows)
            worse = sum(b < a for _, a, b in rows)
            print(
                f"| {by} · {label} | {len(rows)} | {total} | {original} | {changed} | {better} / {worse} |"
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    folder = p.parse_args().folder
    names = ["short", "adj", *LONG, "state", "linked", *(n + "25" for n in LONG)]
    check_revisions(folder, names)
    print("# MemOps evidence retrieval on the VPS\n\n## Verified jobs\n")
    print(
        "All jobs passed and cleaned up. Matched scores count results shared with the zero-weight "
        "control. Max error is the largest difference between the observed score and the predicted "
        "score after adding the weighted relevance component.\n"
    )
    print("| Sample | Job | Writes | Queries | Worker seconds | Matched scores | Max error |")
    print("|---|---|---|---|---|---|---|")
    for n in names:
        receipt(folder, n)
    pilot = validated(folder / "short")["stages"][0]["runs"][0]
    assert pilot["10"] == validated(folder / "adj")["stages"][0]["runs"][0]["10"]
    print(
        f"\nThe short pilot found evidence for {pilot['10']['any']} of 25 questions, "
        f"including all cited turns for {pilot['10']['all']}."
    )
    for i, stage in enumerate(["End of history", "After 30 more days"], 1):
        print(f"\n## {stage}")
        print(
            "\nHit counts questions with at least one cited turn in the prefix. All counts questions with every cited turn "
            "in the first ten results. Better and worse count questions that gained or lost cited "
            "turns compared with zero. Each question contributes its own citations."
        )
        aggregate(folder, LONG, i)
        split_results(folder, i)
        if i == 1:
            print()
            displacement(folder, [n + "25" for n in LONG], 1)
        for group in [["adj"], ["state"], ["linked"]]:
            print("\n### " + LABELS[group[0]])
            aggregate(folder, group, i)
        check_links(folder, i)
