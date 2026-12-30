"""Verify a local CPU lab result against the reviewed pilot files, then summarize it."""

import hashlib
import json
import statistics
import sys
from pathlib import Path

import pilot

HERE = Path(__file__).resolve().parent
KINDS = ("dependency", "absence", "durable", "repair", "detail", "history")


def validate(result):
    receipt = result["receipt"]
    assert (
        receipt["cleaned"] is True
        and receipt["state"] == "passed"
        and not receipt["error"]
    )
    assert receipt["sha"] == pilot.REV
    for field, name in (("script", "pilot.py"), ("fixture", "projects.json")):
        assert (
            receipt[field + "_sha256"]
            == hashlib.sha256((HERE / name).read_bytes()).hexdigest()
        )
    metrics = result["metrics"]
    assert metrics["controls"] == pilot.controls()
    projects = json.loads((HERE / "projects.json").read_text())
    assert set(metrics["splits"]) == set(projects) == {"dev", "holdout"}
    for split, arms in metrics["splits"].items():
        assert set(arms) == set(pilot.ARMS)
        assert len({a["vector_digest"] for a in arms.values()}) == 1
        labels = [
            kind
            for day in pilot.DAYS
            for _, kind, _, _ in pilot.events(projects[split], split, day)[3]
        ]
        for arm, data in arms.items():
            n = len(projects[split])
            assert data["model"] == pilot.MODEL
            counts = data["counts"]
            assert (
                not counts.get("unexpected_embeddings")
                and counts["vector_matches"] == 17 * n
            )
            assert counts["api_calls"] == 17 * n
            assert [data["days"][str(day)]["documents"] for day in pilot.DAYS] == [
                i * n for i in (6, 12, 14, 15)
            ]
            assert set(data["days"]) == set(map(str, pilot.DAYS))
            last = data["days"]["90"]
            if arm in ("written", "inline", "cluster", "decay"):
                assert last["written"] == last["dependency_links"] == 3 * n
            if arm == "native":
                assert last["native"] > 0
            if arm == "decay":
                assert counts["decay_writes"] == 47 * n and last["hot"] > last["idle"]
            if arm in ("cluster", "decay"):
                assert last["summaries"] > 0
            assert len(data["hits"]) == 17 * n
            assert len(data["raw"]) == (17 * n if arm == "cold" else 0)
            for kind, total in (("dependency", 3 * n), ("absence", n)):
                top = counts[kind + "_route_top"] + counts[kind + "_target_top"]
                assert (
                    top - counts[kind + "_both_top"] + counts[kind + "_neither_top"]
                    == total
                )
                assert (
                    0
                    <= counts[kind + "_budget_losses"]
                    <= counts[kind + "_both_uncapped"]
                    <= total
                )
                capped = sum(
                    row[0]
                    for label, row in zip(labels, data["hits"], strict=True)
                    if label == kind
                )
                assert (
                    counts[kind + "_both_uncapped"] - counts[kind + "_budget_losses"]
                    == capped
                )
            for hit, stale, words in data["hits"] + data["raw"]:
                assert hit in (0, 1) and stale in (0, 1) and 0 <= words <= pilot.BUDGET
    return projects


def summarize(result):
    projects = validate(result)
    print("Job", result["receipt"]["id"])
    for split, arms in result["metrics"]["splits"].items():
        labels = [
            (day, name, kind)
            for day in pilot.DAYS
            for name, kind, _, _ in pilot.events(projects[split], split, day)[3]
        ]
        scores = {
            "raw": arms["cold"]["raw"],
            **{arm: arms[arm]["hits"] for arm in pilot.ARMS},
        }
        print("\n", split, "\n")
        print("| Arm |", " | ".join(KINDS), "| All | Stale | Mean words |")
        print("|---|" + "---:|" * (len(KINDS) + 3))
        for arm, values in scores.items():
            row = []
            for key in (*KINDS, None):
                hits = [
                    v[0]
                    for (_, _, kind), v in zip(labels, values, strict=True)
                    if key is None or key == kind
                ]
                row.append(f"{sum(hits)}/{len(hits)}")
            print(
                "|",
                arm,
                "|",
                " | ".join(row),
                "|",
                sum(v[1] for v in values),
                "|",
                round(statistics.mean(v[2] for v in values), 1),
                "|",
            )
        for a, b in (
            ("raw", "cold"),
            ("cold", "native"),
            ("cold", "inline"),
            ("inline", "written"),
            ("written", "cluster"),
            ("cluster", "decay"),
        ):
            changes = [v[0] - u[0] for u, v in zip(scores[a], scores[b], strict=True)]
            deltas = [
                sum(
                    x
                    for x, (_, name, _) in zip(changes, labels, strict=True)
                    if name == p[0]
                )
                for p in projects[split]
            ]
            print(
                a,
                "->",
                b,
                "wins",
                changes.count(1),
                "losses",
                changes.count(-1),
                "per project",
                deltas,
            )
        for arm, data in arms.items():
            print(
                arm, "median ms", data["median_ms"], data["counts"], data["days"]["90"]
            )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Verification requires assertions")
    summarize(json.loads(Path(sys.argv[1]).read_text()))
