"""Verify the frozen selectors, graph receipts, regression replays and per-probe limits."""

import statistics
import sys
from pathlib import Path

import blind
import challenge
import path_bundle
import path_cases
import pilot
from gateway_report import receipt

# Prior jobs are the final selector from the first study, in fixture order.
CONFIGS = (
    ("paths", path_cases, None),
    ("projects", pilot, "7345d6b97ba9a991"),
    ("challenge", challenge, "26d869e266d88a0a"),
    ("blind", blind, "c1e51ef00bda717a"),
)


def audit(run, labels, prior=None):
    rows = run["study"]["pairs"]
    times = run["study"]["extra_ms"]
    counts = run["counts"]
    assert run["model"] == pilot.MODEL and not counts.get("unexpected_embeddings")
    assert (
        len(rows)
        == len(labels)
        == len(run["hits"])
        == counts["api_calls"]
        == counts["vector_matches"]
    )
    assert len(times) == sum(any(r[3]) or r[5] for r in rows)
    if prior:
        assert all(run[k] == prior[k] for k in ("hits", "days", "vector_digest"))
        assert len(prior["study"]["pairs"]) == len(rows)
        assert counts["hierarchy"] == 0
    else:
        assert counts["hierarchy"] == 20
        assert run["days"]["90"]["written"] == 70
        assert run["days"]["90"]["documents"] == 200
    for i, (r, label, base) in enumerate(zip(rows, labels, run["hits"], strict=True)):
        day, project, kind, retries, scores, stress = r
        assert (day, project, kind) == label
        assert len(scores) == 4 and len(retries) == 3
        assert all(type(f) is bool for f in [*retries, stress])
        assert base[1] == 0 and 0 < base[2] <= 100
        for arm, (hit, words, changed, other) in enumerate(scores):
            assert hit in (0, 1) and changed in (0, 1) and other in (0, 1)
            assert 0 < words <= scores[0][1] <= base[2]
            if not changed:
                assert scores[arm] == scores[0]
            else:
                assert arm and (retries[arm] if arm < 3 else stress)
        if not retries[0]:
            assert scores[0][:2] == [base[0], base[2]]
        if prior:
            ref = prior["study"]["pairs"][i]
            assert ref[:4] == [day, project, kind, base]
            assert ref[4] == [scores[0][0], 0, scores[0][1]] and retries[0] == ref[5]
    print(
        "verified",
        len(rows),
        "shared retries",
        len(times),
        "median ms",
        round(statistics.median(times), 2) if times else None,
    )
    return rows


def summary(label, rows):
    print(label, len(rows), "retries", [sum(r[3][i] for r in rows) for i in range(3)])
    for i, policy in enumerate(("previous", "any link", "PART_OF", "corrupted")):
        scores = [r[4][i] for r in rows]
        print(
            policy,
            "changed",
            sum(s[2] for s in scores),
            "words",
            sum(s[1] for s in scores),
            end=" ",
        )
        if label == "ambiguous":
            print()
            continue
        deltas = [s[0] - r[4][0][0] for s, r in zip(scores, rows, strict=True)]
        print(
            "hits",
            sum(s[0] for s in scores),
            "wins",
            deltas.count(1),
            "losses",
            deltas.count(-1),
            "both",
            sum(s[0] and s[3] for s in scores),
            "competitor only",
            sum(not s[0] and s[3] for s in scores),
        )


def verify(directory, jobs):
    controls, legacy = [], []
    for job, (name, module, reference) in zip(jobs, CONFIGS, strict=True):
        fixture = name + ".json"
        data, splits = receipt(
            directory / (job + ".json"), path_bundle.build(name).encode(), fixture
        )
        if reference:
            script = path_bundle.bundle.build(
                "gateway_trial.py", module is challenge, module is blind
            )
            _, prior = receipt(
                directory / (reference + ".json"), script.encode(), fixture
            )
        for key, arms in splits.items():
            assert set(arms) == {"inline"}
            labels = [
                (day, p, k)
                for day in pilot.DAYS
                for p, k, _, _ in module.events(data[key], key, day)[3]
            ]
            print(job, name, key)
            rows = audit(
                arms["inline"], labels, prior[key]["inline"] if reference else None
            )
            controls.extend(
                r
                for r in rows
                if r[2]
                not in ("dependency", "absence", "literal", "paraphrase", "ambiguous")
            )
            if reference:
                legacy.extend(r for r in rows if r[2] in ("dependency", "absence"))
                continue
            simple = {p[0] for p in data[key][:5]}
            for kind in ("literal", "paraphrase"):
                for cross in (False, True):
                    group = [
                        r
                        for r in rows
                        if r[2] == kind and (r[1] not in simple) == cross
                    ]
                    assert len(group) == 40
                    summary(kind + (" cross" if cross else " simple"), group)
            summary("ambiguous", [r for r in rows if r[2] == "ambiguous"])
    summary("previous indirect", legacy)
    summary("direct and historical", controls)
    assert len(legacy) == 160 and len(controls) == 1010
    assert not any(any(r[3]) or r[4][2][2] for r in controls)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Verification requires assertions")
    verify(Path(sys.argv[1]), sys.argv[2:])
