"""Rebuild frozen MemOps inputs without hosted calls. Never upload *.key files."""

import csv
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MEMOPS = HERE.parents[2] / "experiments" / "memops"
sys.path.insert(0, str(MEMOPS))
import prepare


def require_digest(raw, expected, name):
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"{name} hash mismatch")
    return raw


def inputs(upstream, row, predictions):
    topic = row["topic"]
    groups, key = prepare.load(upstream, topic, True, "state")
    model = "gpt-6-luna"
    for g in groups:
        del g["tracked"]
    if row["cohort"] == "original":
        archive = json.loads((MEMOPS / "replay" / (topic + ".json")).read_bytes())
        for g, saved in zip(groups, archive["histories"], strict=True):
            del g["edges"]
            g.update(classes=saved["classes"], edges=[])
        data = dict(groups=groups, days=50, sweep="writers", classifier=model)
    else:
        for i, g in enumerate(groups):
            by_turn = dict(g["insights"])
            g["classes"] = [
                ["Insight", by_turn[j], "reflection"] if j in by_turn
                else predictions[topic, i, j]
                for j in range(len(g["turns"]))
            ]
        data = dict(days=50, classifier=model, sweep="writers", groups=groups)
    data["all_luna"] = False
    return json.dumps(data, ensure_ascii=False).encode(), key


def main(upstream, target):
    target.mkdir()
    with (HERE.parent / "luna-holdout-20270101/classes.csv").open(encoding="utf-8") as f:
        predictions = {
            (r["topic"], int(r["history"]), int(r["turn"])): [
                r["current_type"], float(r["current_confidence"]), r["source"]
            ] for r in csv.DictReader(f)
        }
    with (HERE / "jobs.csv").open(encoding="utf-8") as f:
        jobs = list(csv.DictReader(f))
    for job in jobs:
        name = job["topic"] + "mixed"
        fixture, key = inputs(upstream, job, predictions)
        worker = (HERE / "memops.py").read_bytes()
        if job["cohort"] == "original":
            # The original A02 fixture includes two caller-supplied reflections.
            worker = worker.replace(b"len(explicit)==1 and scoring.",
                                    b'len(explicit)==sources["reflection"]>0 and scoring.')
        for suffix, raw, field in [(".py", worker, "script"), (".json", fixture, "fixture")]:
            path = target / (name + suffix)
            path.write_bytes(require_digest(raw, job[field + "_sha256"], path))
        (target / (name + ".key")).write_text(json.dumps(key), encoding="utf-8")
        print(name, "verified")


if __name__ == "__main__":
    main(*(Path(p).resolve() for p in sys.argv[1:]))
