"""Audit replay receipts, pair probes, and print changes at the original context budget."""

import hashlib
import json
import statistics
import sys
from pathlib import Path

import blind
import bundle
import challenge
import pilot

BASE = "6c00f6207b33dbee"


def receipt(path, script, fixture):
    result = json.loads(path.read_text())
    r = result["receipt"]
    assert r["state"] == "passed" and r["cleaned"] is True and not r["error"]
    assert r["sha"] == pilot.REV
    assert r["script_sha256"] == hashlib.sha256(script).hexdigest()
    data = (bundle.HERE / fixture).read_bytes()
    assert r["fixture_sha256"] == hashlib.sha256(data).hexdigest()
    assert result["metrics"]["controls"] == pilot.controls()
    projects = json.loads(data)
    assert set(result["metrics"]["splits"]) == set(projects)
    return projects, result["metrics"]["splits"]


def pairs(study, baseline, labels):
    records = study["pairs"]
    assert len(records) == len(labels) == len(baseline["hits"])
    assert len(study["wide"]) == len(study["extra_ms"]) == sum(r[5] for r in records)
    for (day, name, kind, before, after, retry, changed, n), label, hit in zip(
        records, labels, baseline["hits"], strict=True
    ):
        assert (day, name, kind) == label and hit == before
        assert retry in (0, 1) and changed in (0, 1) and changed <= retry
        assert 1 <= n <= 5 and 0 <= after[2] <= before[2] <= 100
        assert after[1] == before[1] == 0
        assert after[0] in (0, 1) and before[0] in (0, 1)
        if not changed:
            assert after == before
    for indirect in (True, False):
        rows = [r for r in records if (r[2] in ("dependency", "absence")) == indirect]
        changes = [r[4][0] - r[3][0] for r in rows]
        print(
            "linked" if indirect else "controls",
            len(rows),
            "hits",
            sum(r[3][0] for r in rows),
            "->",
            sum(r[4][0] for r in rows),
            "wins",
            changes.count(1),
            "losses",
            changes.count(-1),
            "retries",
            sum(r[5] for r in rows),
            "changed",
            sum(r[6] for r in rows),
            "words",
            sum(r[3][2] for r in rows),
            "->",
            sum(r[4][2] for r in rows),
        )
    if study["extra_ms"]:
        print(
            "retried hits using first five of 25",
            sum(r[0] for r in study["wide"]),
            "median additional ms",
            statistics.median(study["extra_ms"]),
        )


def verify(directory, jobs):
    def path(job):
        return directory / (job + ".json")

    _, original = receipt(
        path(BASE), (bundle.HERE / "pilot.py").read_bytes(), "projects.json"
    )
    configs = [
        ("gateway_trace.py", "projects.json", pilot),
        ("gateway_trial.py", "projects.json", pilot),
        ("gateway_trial.py", "challenge.json", challenge),
        ("gateway_trial.py", "blind.json", blind),
    ]
    for job, (ext, fixture, module) in zip(jobs, configs, strict=True):
        code = bundle.build(ext, module is challenge, module is blind)
        projects, splits = receipt(path(job), code.encode(), fixture)
        for key, arms in splits.items():
            assert set(arms) == {"inline"}
            run = arms["inline"]
            print(job, fixture, key)
            labels = [
                (day, name, kind)
                for day in pilot.DAYS
                for name, kind, _, _ in module.events(projects[key], key, day)[3]
            ]
            assert run["model"] == pilot.MODEL and not run["counts"].get(
                "unexpected_embeddings"
            )
            assert (
                run["counts"]["api_calls"]
                == run["counts"]["vector_matches"]
                == len(labels)
            )
            if module is pilot:
                prior = original[key]["inline"]
                assert all(
                    run[k] == prior[k] for k in ("hits", "days", "vector_digest")
                )
            study = run["study"]
            if "ranks" in study:
                assert [(r[0], r[1]) for r in study["ranks"]] == [
                    (d, n) for d, n, k in labels if k in ("dependency", "absence")
                ]
                missed = [r for r in study["ranks"] if r[3] is None]
                print(
                    "misses",
                    len(missed),
                    "raw outside 20",
                    sum(r[2] > 20 for r in missed),
                    "available at 12/20/50",
                    [sum(r[i] is not None for r in missed) for i in [4, 5, 6]],
                )
            else:
                pairs(study, run, labels)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Verification requires assertions")
    verify(Path(sys.argv[1]), sys.argv[2:])
