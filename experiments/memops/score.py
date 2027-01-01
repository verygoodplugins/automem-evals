"""Score observed top-level evidence IDs locally. No answer model or judge."""

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from statistics import mean

from worker import CLASSIFIER, LEGACY_REV, MODEL, REV, WRITERS, prior_reads

# Original four writer receipts, before restricting the Luna assertion to writer jobs.
ARCHIVED_WRITER = (
    "afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb",
    "d64d57007f5e5fbd85ce603f1c968e0f1527a725980fa336f166d6fc9f31888c",
)


def worker_matches(receipt, *, archived=False):
    live = hashlib.sha256(Path(__file__).with_name("worker.py").read_bytes()).hexdigest()
    return receipt["script_sha256"] == live or (
        archived and (receipt["sha"], receipt["script_sha256"]) == ARCHIVED_WRITER
    )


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


def compare(control, run, gold, replacements=None):
    bounded = 0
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
                before = control["scores"][i][a.index(item)]
                expected = before + run["weight"] * run["rel"][i][j]
                after = run["scores"][i][j]
                # Current-mode replacement IDs can win via a different predecessor.
                # max(base + bonus) lies between max(base) and max(base) + winning bonus.
                if replacements and item in replacements[i] and abs(expected - after) >= 1e-6:
                    assert before - 1e-6 <= after <= expected + 1e-6
                    bounded += 1
                else:
                    checks += 1
                    worst = max(worst, abs(expected - after))
    return {
        "top1": top,
        "top5_order": ordered,
        "top5_members": membership,
        "gain": sum(c > 0 for c in changes),
        "loss": sum(c < 0 for c in changes),
        "checks": checks,
        "replacement_bounds": bounded,
        "max_error": round(worst, 7),
    }


def followups(key):
    # Histories do not all contain five questions.
    trace = {next(i for i, k in enumerate(key) if k["group"] == g) for g in range(5)}
    assert all(key[i]["probe"] == "OperationTrace" for i in trace)
    return [i for i in range(len(key)) if i not in trace]


def writer_stages(m, groups, key):
    """Match each graph to its own control. Pool only identical controls at the same age."""
    cold, *passes = m["stages"]
    assert cold["age"] is None and len(passes) == 2 * len(WRITERS)
    assert m["classifier"] == CLASSIFIER and m["edges"] == 0
    assert m["retired"] == sum(len(g["invalid"]) for g in groups) == 5
    assert m["type_sources"] == Counter(c[2] for g in groups for c in g["classes"])
    assert m["type_sources"]["luna"] > 0
    stages = [cold]
    for index, age in enumerate((0, 30)):
        runs = []
        for writer, stage in zip(WRITERS, passes[index::2], strict=True):
            assert (stage["writer"], stage["age"], stage["mode"]) == (writer, age, "links")
            pairs = [g["writers"][writer] for g in groups]
            assert stage["edges"] == sum(map(len, pairs))
            assert stage["endpoints"] == sum(
                len({x for a, b, _ in es for x in (a, b)}) for es in pairs
            )
            assert 0 <= stage["increased"] <= stage["endpoints"]
            assert age or stage["increased"] == stage["endpoints"]
            assert stage["repeat_verified"] is True
            base, trial = stage["runs"]
            assert (base["weight"], trial["weight"]) == (0, 0.25)
            if not runs:
                runs.append(dict(base, mode="off"))
            assert base["ranks"] == runs[0]["ranks"] and base["scores"] == runs[0]["scores"]
            runs.append(dict(trial, mode=writer))
        assert cold["runs"][0]["ranks"] == runs[0]["ranks"]
        stages.append({"age": age, "range": None, "runs": runs})
    return stages, followups(key)


def signal_stages(m, groups, key):
    """Collapse passes by age, checking access selection and holding out the trace queries."""
    cold, *passes = m["stages"]
    assert cold["age"] is None and len(passes) == 14
    assert m["edges"] == sum(len(g["edges"]) for g in groups) > 0
    assert m["retired"] == sum(len(g["invalid"]) for g in groups) == 5
    ranks = cold["runs"][0]["ranks"]
    prior, placebo = prior_reads(groups, ranks)
    for name, expected in (("prior", prior), ("placebo", placebo)):
        assert sorted(map(tuple, m[name])) == sorted(expected)
    keep = followups(key)
    stages = [cold]
    for age in (0, 30):
        runs = []
        for mode in ("age", "stock", "links", "access", "placebo", "both", "full"):
            stage = passes.pop(0)
            assert (stage["age"], stage["mode"]) == (age, mode)
            for run in stage["runs"]:
                run["mode"] = mode if run["weight"] else "off"
                runs.append(run)
        stages.append({"age": age, "range": None, "runs": runs})
    assert ranks == stages[1]["runs"][0]["ranks"]
    return stages, keep


def score(data, key, groups=None, *, writers=False):
    if not __debug__:
        raise ValueError("assertions are required for result validation")
    r, m = data["receipt"], data["metrics"]
    assert r["state"] == "passed" and r["cleaned"] and r["sha"] in {REV, LEGACY_REV}
    assert m["model"] == MODEL and m["unexpected_embeddings"] == 0
    assert len(key) == m["queries"] == 25
    assert len({(k["group"], k["pair"]) for k in key}) == len(key)
    if writers:
        assert r["sha"] == REV
        stages, keep = writer_stages(m, groups, key)
    elif groups is not None:
        stages, keep = signal_stages(m, groups, key)
    else:
        stages, keep = m["stages"], list(range(len(key)))
    assert [s["age"] for s in stages] in ([None], [None, 0, 30])
    gold = [set(key[i]["gold"]) for i in keep]
    assert all(gold)
    replacements = None
    if groups is not None and not writers:
        queries = [(g, q) for g in groups for q in g["queries"]]
        replacements = [
            {
                b
                for a, b, kind in queries[i][0]["edges"]
                if kind == "INVALIDATED_BY" and queries[i][1]["state_mode"] == "current"
            }
            for i in keep
        ]
    result = {
        "id": r["id"],
        "script": r["script_sha256"],
        "fixture": r["fixture_sha256"],
        "model": m["model"],
        "vectors": m["digest"],
        "writes": m["writes"],
        "questions": len(keep),
        "sources": sum(map(len, gold)),
        "stages": [],
    }
    for stage in stages:
        base = stage["runs"][0]
        assert base["weight"] == 0
        weights = [run["weight"] for run in stage["runs"]]
        if stage["age"] is None:
            assert weights == [0]
        elif writers:
            assert weights == [0] + [0.25] * len(WRITERS)
        elif groups is not None:
            assert weights == [0, 0.25, 0.25, 0.25, 0.25, 0.25, 0.05, 0.25, 0.25, 0]
            assert [r["mode"] for r in stage["runs"]] == [
                "off",
                "age",
                "stock",
                "links",
                "access",
                "placebo",
                "both",
                "both",
                "full",
                "off",
            ]
        else:
            assert weights in [[0, 0.05, 0.1, 0.2, 0.35, 0], [0, 0.25, 0]]
        if stage["age"] is not None and not writers:
            repeat = stage["runs"][-1]
            assert repeat["weight"] == 0 and base["ranks"] == repeat["ranks"]
        summary = {"age": stage["age"], "range": stage["range"], "runs": []}
        for run in stage["runs"]:
            for name in ("ranks", "scores", "rel"):
                assert len(run[name]) == len(key)
                run[name] = [run[name][i] for i in keep]
            assert len(run["ranks"]) == len(run["rel"]) == len(run["scores"]) == len(gold)
            for ids, rel, totals in zip(run["ranks"], run["rel"], run["scores"]):
                assert len(ids) == len(rel) == len(totals)
                assert all(isinstance(i, int) and i >= 0 for i in ids)
                assert all(math.isfinite(x) for x in rel + totals)
            values = [v for row in run["rel"] for v in row]
            summary["runs"].append(
                dict(
                    weight=run["weight"],
                    mode=run.get("mode", "standard"),
                    observed=[min(values), max(values)],
                    **metrics(run["ranks"], gold),
                    **compare(base, run, gold, replacements),
                )
            )
            delta = summary["runs"][-1]
            assert delta["checks"] and delta["max_error"] < 1e-6
        result["stages"].append(summary)
    return result


def read(path):
    return json.loads(path.read_text())


def key_for(stem):
    key = read(stem.with_suffix(".key.json"))
    digest = hashlib.sha256(stem.with_suffix(".json").read_bytes()).hexdigest()
    if not isinstance(key, dict) or key.get("fixture_sha256") != digest:
        raise ValueError(f"Unbound or mismatched answer key for {stem.name}. Rebuild from the pin.")
    return key["questions"]


def validated(stem):
    data = read(stem.with_suffix(".result"))
    key = key_for(stem)
    path = stem.with_suffix(".json")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == data["receipt"]["fixture_sha256"]
    fixture = read(path)
    groups = fixture["groups"]
    assert len(groups) == 5 and sum(len(g["turns"]) for g in groups) == data["metrics"]["writes"]
    assert all(q["limit"] == 10 for g in groups for q in g["queries"])
    assert data["metrics"]["stages"][0]["range"] == [0, 0]
    signals = fixture["sweep"] == "signals"
    writers = fixture["sweep"] == "writers"
    if writers:
        assert fixture["classifier"] == CLASSIFIER
        assert worker_matches(data["receipt"], archived=True)
    if not (signals or writers):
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
    return score(data, key, groups if signals or writers else None, writers=writers)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prefix", type=Path)
    print(json.dumps(validated(p.parse_args().prefix), indent=2))
