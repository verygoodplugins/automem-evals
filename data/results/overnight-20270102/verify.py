"""Recount the January 2 comparisons from local tables. No network or provider calls."""

import argparse
import csv
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(name, root=HERE):
    with (root / f"{name}.csv").open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def compare(rows, before, after):
    pairs = [(int(r[before]), int(r[after])) for r in rows]
    return (
        sum(x for x, _ in pairs),
        sum(y for _, y in pairs),
        sum(y > x for x, y in pairs),
        sum(y < x for x, y in pairs),
    )


def main():
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    for line in (HERE / "SHA256SUMS").read_text().splitlines():
        expected, file = line.split("  ", 1)
        assert hashlib.sha256((HERE / file).read_bytes()).hexdigest() == expected, file

    records = read("jobs")
    jobs = {r["job"]: r for r in records}
    ids = {r["id"] for r in records}
    assert len(records) == len(jobs) == len(ids) == 146
    assert all(r["cleaned"] == "True" and r["fallback"] == "0" for r in records)
    by_id = {r["id"]: r["job"] for r in records}
    for row in read("excluded"):
        assert row["cleaned"] == "True" and row["id"] not in ids and row["rerun"] in ids
        expected_job = "projects2" if row["job"] == "projects" else row["job"]
        assert by_id[row["rerun"]] == expected_job, row["job"]
    for name in jobs:
        if name.startswith("prior-"):
            pair = jobs[name], jobs["dev-" + name[6:]]
            for key in (
                "worker",
                "script_sha256",
                "fixture_sha256",
                "vectors",
                "writes",
                "questions",
            ):
                assert pair[0][key] == pair[1][key], (name, key)
            assert pair[0]["revision"].startswith("e8e556f")
            assert pair[1]["revision"].startswith("a598b41")

    for side, expected in (("prior", 6), ("dev", 0)):
        cycle = [r for r in read("cycle") if r["revision"] == side]
        assert sum(int(r["questions"]) for r in cycle) == 2040
        assert sum(int(r["repeat_added"] or 0) for r in cycle) == expected
        assert sum(int(r["stale"]) for r in cycle) == 0
    usage = read("usage")
    assert sum(int(r["conservative_nusd"]) for r in usage) < 5_000_000_000
    assert (
        sum(
            int(r["conservative_nusd"])
            for r in usage
            if r["label"] == "public-classifier"
        )
        < 500_000_000
    )
    assert all(int(r["incomplete"]) == 0 for r in usage)
    for row in read("comparison"):
        if row["metric"] == "proxy100":
            continue
        prior, dev, wins, losses, n = (
            int(row[k]) for k in ("prior", "dev", "wins", "losses", "n")
        )
        assert 0 <= losses <= prior <= n and 0 <= wins <= n - prior
        assert dev == prior + wins - losses
    assert {
        r["dataset"]: int(r["dev"])
        for r in read("comparison")
        if r["metric"] == "correct" and r["subset"] == "all"
    } == {"lc": 1773, "lm": 352}
    print(f"Verified {len(jobs)} job records and the aggregate tables.")


def verify_inputs(root):
    paths = set()
    for row in read("jobs"):
        job = row["job"]
        folder = root / ("queue" if "-" in job else "latest")
        fixture = job.split("-", 1)[-1] + ".json"
        for name, key in [
            (row["worker"], "script_sha256"),
            (fixture, "fixture_sha256"),
        ]:
            path = folder / name
            assert hashlib.sha256(path.read_bytes()).hexdigest() == row[key], name
            paths.add(path)
    print(f"Verified {len(paths)} distinct local worker and input files.")


def recount(root):
    for line in (HERE / "LOCAL-SHA256SUMS").read_text().splitlines():
        expected, file = line.split("  ", 1)
        assert hashlib.sha256((root / file).read_bytes()).hexdigest() == expected, file
    ranks = read("ranks", root)
    for suite, size in (("lc", 1986), ("lm", 500), ("b1", 400), ("b5", 20), ("bm", 20)):

        def index(arm):
            return {
                r["id"]: r for r in ranks if r["suite"] == suite and r["arm"] == arm
            }

        a, b = index("prior"), index("dev")
        assert len(a) == len(b) == size and a.keys() == b.keys()
        for row in read("comparison"):
            if row["dataset"] != suite or row["subset"] != "all":
                continue
            key = row["metric"]
            if key == "proxy100":
                for side, source in (("prior", a), ("dev", b)):
                    assert (
                        abs(
                            sum(float(x[key]) for x in source.values())
                            - float(row[side])
                        )
                        < 1e-4
                    )
                continue
            key = "first" if key == "any1" else key
            pairs = [
                {"a": a[k][key], "b": b[k][key]}
                for k in a
                if key == "correct" or b[k]["labelled"] == "1"
            ]
            assert len(pairs) == int(row["n"])
            expected = tuple(int(row[x]) for x in ("prior", "dev", "wins", "losses"))
            assert compare(pairs, "a", "b") == expected, row
        if suite == "lc":
            absent = [
                r
                for r in b.values()
                if r["labelled"] == "1" and r["missing"] == "0" and r["full"] == "0"
            ]
            assert len(absent) == 498 and sum(int(r["correct"]) for r in absent) == 368

    assert compare(read("focus", root), "all_results", "cited_only") == (
        317,
        345,
        50,
        22,
    )
    assert compare(read("short", root), "all_results", "top_three") == (
        352,
        338,
        36,
        50,
    )
    assert compare(read("typed", root), "prior_first", "dev_first") == (418, 433, 15, 0)
    memops = read("memops", root)
    assert len(memops) == 160
    assert compare(memops, "prior_first", "dev_first") == (67, 71, 4, 0)
    assert compare(memops, "prior_any5", "dev_any5") == (132, 136, 8, 4)
    assert compare(memops, "prior_any10", "dev_any10") == (147, 154, 7, 0)
    revisions = [
        r
        for r in read("reflection-revisions", root)
        if r["judge"].startswith("gpt-5.4")
    ]
    assert len(revisions) == 32
    assert compare(revisions, "prior_pass", "dev_pass") == (9, 14, 5, 0)
    labels = [r for r in read("beam-labels", root) if r["dataset"] == "100K"]
    assert len(labels) == 355 and not any(int(r["missing"]) for r in labels)
    assert sum(r["found10"] == r["sources"] for r in labels) == 97
    assert sum(r["found10"] == "0" and r["found100"] != "0" for r in labels) == 90
    for judge, expected in (
        ("gpt-5.4-mini-2026-03-17", [14, 15, 20]),
        ("gpt-6-luna", [14, 17, 22]),
    ):
        grades = [r for r in read("reflection", root) if r["judge"] == judge]
        assert len(grades) == 96 and len({r["alias"] for r in grades}) == 72
        assert [
            sum(int(r["strict"]) for r in grades if r["mode"] == mode)
            for mode in ("current", "zero", "explicit")
        ] == expected
    for mode, expected in (("current", 198), ("zero", 197), ("explicit", 162)):
        rows = [r for r in read("controls", root) if r["mode"] == mode]
        assert len(rows) == 1233
        assert (
            sum(int(r["first"]) for r in rows if r["suite"] == "projects") == expected
        )

    print(f"Recounted {len(ranks)} full-suite question rows and the local diagnostics.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--details",
        type=Path,
        help="Directory containing the optional original question tables",
    )
    cli.add_argument(
        "--inputs",
        type=Path,
        help="Local archive of the submitted workers and fixtures",
    )
    args = cli.parse_args()
    main()
    if args.inputs:
        verify_inputs(args.inputs)
    if args.details:
        recount(args.details)
