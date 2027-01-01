"""Score observed top-level evidence IDs locally. No answer model or judge."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

from worker import MODEL, REV


def metrics(rows, gold):
    match = [[x in support for x in found] for found, support in zip(rows, gold, strict=True)]
    assert all(len(set(row)) == len(row) and 0 < len(row) <= 10 for row in rows)
    out = {}
    for k in (1, 5, 10):
        count = [sum(flags[:k]) for flags in match]
        out[str(k)] = {
            "sources": sum(count),
            "any": sum(bool(v) for v in count),
            "all": sum(n == len(s) for n, s in zip(count, gold)),
            "recall": round(mean(n / len(s) for n, s in zip(count, gold)), 5),
        }

    def dcg(flags):
        return sum(v / math.log2(i + 2) for i, v in enumerate(flags))

    out["ndcg10"] = round(
        mean(dcg(flags) / dcg([True] * min(len(s), 10)) for flags, s in zip(match, gold)), 5
    )
    return out


def compare(control, run, gold):
    changes = []
    top, membership, ordered, checks = 0, 0, 0, 0
    worst = 0.0
    for i, (a, b, targets) in enumerate(zip(control["ranks"], run["ranks"], gold, strict=True)):
        ordered += a[:5] != b[:5]
        membership += set(a[:5]) != set(b[:5])
        top += a[0] != b[0]
        changes.append(len(targets.intersection(b[:5])) - len(targets.intersection(a[:5])))
        for j, item in enumerate(b):
            if item in a:
                checks += 1
                expected = control["scores"][i][a.index(item)] + run["weight"] * run["rel"][i][j]
                worst = max(worst, abs(expected - run["scores"][i][j]))
    return {
        "top1": top,
        "top5_order": ordered,
        "top5_members": membership,
        "gain": sum(c > 0 for c in changes),
        "loss": sum(c < 0 for c in changes),
        "checks": checks,
        "max_error": round(worst, 7),
    }


def score(data, key):
    if not __debug__:
        raise ValueError("assertions are required for result validation")
    r, m = data["receipt"], data["metrics"]
    assert r["state"] == "passed" and r["cleaned"] and r["sha"] == REV
    assert m["model"] == MODEL and m["unexpected_embeddings"] == 0
    assert len(key) == m["queries"] == 25
    assert len({(k["group"], k["pair"]) for k in key}) == len(key)
    assert [s["age"] for s in m["stages"]] in ([None], [None, 0, 30])
    gold = [set(k["gold"]) for k in key]
    assert all(gold)
    result = {
        "id": r["id"],
        "script": r["script_sha256"],
        "fixture": r["fixture_sha256"],
        "model": m["model"],
        "vectors": m["digest"],
        "writes": m["writes"],
        "questions": len(key),
        "sources": sum(map(len, gold)),
        "stages": [],
    }
    for stage in m["stages"]:
        base = stage["runs"][0]
        assert base["weight"] == 0
        weights = [run["weight"] for run in stage["runs"]]
        assert weights in (
            [[0]] if stage["age"] is None else [[0, 0.05, 0.1, 0.2, 0.35, 0], [0, 0.25, 0]]
        )
        if stage["age"] is not None:
            repeat = stage["runs"][-1]
            assert repeat["weight"] == 0 and base["ranks"] == repeat["ranks"]
        summary = {"age": stage["age"], "range": stage["range"], "runs": []}
        for run in stage["runs"]:
            assert len(run["ranks"]) == len(run["rel"]) == len(run["scores"]) == len(gold)
            for ids, rel, totals in zip(run["ranks"], run["rel"], run["scores"]):
                assert len(ids) == len(rel) == len(totals)
                assert all(isinstance(i, int) and i >= 0 for i in ids)
                assert all(math.isfinite(x) for x in rel + totals)
            values = [v for row in run["rel"] for v in row]
            summary["runs"].append(
                dict(
                    weight=run["weight"],
                    observed=[min(values), max(values)],
                    **metrics(run["ranks"], gold),
                    **compare(base, run, gold),
                )
            )
        result["stages"].append(summary)
    return result


def read(path):
    return json.loads(path.read_text())


def validated(stem):
    data = read(stem.with_suffix(".result"))
    key = read(stem.with_suffix(".key.json"))
    path = stem.with_suffix(".json")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == data["receipt"]["fixture_sha256"]
    fixture = read(path)
    groups = fixture["groups"]
    assert len(groups) == 5 and sum(len(g["turns"]) for g in groups) == data["metrics"]["writes"]
    assert all(q["limit"] == 10 for g in groups for q in g["queries"])
    assert data["metrics"]["stages"][0]["range"] == [0, 0]
    assert len(data["metrics"]["stages"]) == (3 if fixture["sweep"] else 1)
    for stage in data["metrics"]["stages"][1:]:
        assert (fixture["sweep"] == "proposed") == (stage["runs"][1]["weight"] == 0.25)
    group_ids = [i for i, g in enumerate(groups) for _ in g["queries"]]
    assert group_ids == [k["group"] for k in key]
    for g, k in zip(group_ids, key):
        assert all(0 <= i < len(groups[g]["turns"]) for i in k["gold"])
    for stage in data["metrics"]["stages"]:
        for run in stage["runs"]:
            for g, row in zip(group_ids, run["ranks"], strict=True):
                assert len(row) == 10 and all(0 <= i < len(groups[g]["turns"]) for i in row)
    return score(data, key)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prefix", type=Path)
    print(json.dumps(validated(p.parse_args().prefix), indent=2))
