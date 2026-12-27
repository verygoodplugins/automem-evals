"""Run three fresh, serial, cache-only historical replays and compare the frozen evidence."""

import argparse
import json
import math
import os
import subprocess
import sys
import time
from itertools import combinations
from pathlib import Path

from ..briefing import require
from .baseline import checksum
from .replay import POLICIES
from .restore import digest
from .sample import save
from .semantic_vectors import locator, offline


def checked(records, target):
    require(set(records) == set(POLICIES), "missing arms")
    reference = records["stock"]
    base = reference["stats"]
    require(
        base["events"]["create"] == target and base["events"]["probe"] == 50,
        "wrong size or missing cases",
    )
    require(base["duration_days"] >= 365, "less than one year")
    require(
        len({record["stats"]["score_trace"] for record in records.values()}) == 3,
        "decay control did not reach scoring",
    )
    summary = {}
    ordered = {}
    for arm, rate in POLICIES.items():
        record = records[arm]
        stats = record["stats"]
        require(stats["arm"] == arm and stats["rate"] == rate, "arm mismatch")
        for field in ("input_digest", "start", "end", "model", "product", "mcp", "images"):
            require(record[field] == reference[field], "input provenance mismatch")
        for field in ("events", "jobs", "duration_days", "scores"):
            require(stats[field] == base[field], "schedule or selection drift")
        require(stats["affected"]["scored"] == base["affected"]["scored"], "scored count drift")
        require(stats["generative_requests"] == stats["paid_usd"] == 0, "model work")
        if target == 5000:
            year = stats["last_year"]
            require(
                year["jobs"] == base["last_year"]["jobs"]
                and year["jobs"]["decay"] == 365
                and year["events"] == base["last_year"]["events"],
                "annual job mismatch",
            )
            require(
                not stats["encoder"]
                and not any(k.endswith("_misses") and v for k, v in stats["cache"].items()),
                "cache miss",
            )
            require(
                stats["cache"]["document_hits"] == stats["affected"]["upserts"]
                and stats["cache"]["query_hits"] == stats["affected"]["searches"],
                "uncached operation",
            )
            require(stats["skip_equal"] == base["skip_equal"], "inconsistent write path")
            require(
                stats["affected"]["verified_source_vectors"] == target
                and stats["affected"]["verified_explicit_links"]
                == base["affected"]["verified_explicit_links"]
                and stats["affected"]["edges"] >= stats["affected"]["verified_explicit_links"],
                "incomplete graph or vector readback",
            )
        rows = record["observations"]
        require(sorted(r["index"] for r in rows) == list(range(50)), "wrong cases")
        ordered[arm] = sorted(rows, key=lambda r: r["index"])
        times = sorted(r["seconds"] * 1000 for r in rows)
        summary[arm] = {
            **{k: v for k, v in stats.items() if k not in {"state", "score_trace"}},
            "p50_ms": times[24],
            "p95_ms": times[math.ceil(0.95 * len(times)) - 1],
            "packet_counts": {
                k: sum(r[k] for r in rows)
                for k in (
                    "bytes",
                    "clipped",
                    "previews",
                    "duplicate_ids",
                    "repeated_previews",
                    "outside_tag_scope",
                )
            },
        }
    differences = {}
    for a, b in combinations(ordered, 2):
        pairs = list(zip(ordered[a], ordered[b], strict=True))
        require(all(x["available"] == y["available"] for x, y in pairs), "availability mismatch")
        differences[f"{a}_to_{b}"] = {
            k: sum(x[k] != y[k] for x, y in pairs)
            for k in ("ranks", "evidence", "visible", "tokens", "bytes")
        }
    return {"arms": summary, "differences": differences}


def report(inputs, root, timeline, target, destination):
    from .observed import score

    paths = locator(inputs)
    records = {}
    files = {}
    for arm in POLICIES:
        folder = root / ("arm-" + arm)
        records[arm] = json.loads((folder / "result.json").read_text())
        files[arm] = folder / "packets.json"
        saved = json.loads(files[arm].read_text())
        expected = records[arm]["observations"]
        for row, obs in zip(saved, expected, strict=True):
            packet = row["packet"]
            text = "\n".join(part["text"] for part in packet["content"])
            ids = [r["memory_id"] for r in packet["structuredContent"]["results"]]
            require(
                row["index"] == obs["index"]
                and digest(text) == obs["visible"]
                and digest(ids) == obs["ranks"],
                "frozen packet mismatch",
            )
    result = checked(records, target)
    require(
        records["stock"]["input_digest"]
        == digest([checksum(timeline), checksum(paths["sample"] / "development.json")]),
        "stale source",
    )
    result["observed"] = score(inputs, files, destination)
    require(
        all(result["observed"]["channels"][arm]["usable"] == 50 for arm in POLICIES),
        "unparsed replay packet",
    )
    result["arm_wall_s"] = sum(a["wall_s"] for a in result["arms"].values())
    return result


def launch(opts):
    root = opts.root.resolve(strict=True)
    require(
        not any((p / ".git").exists() for p in (root, *root.parents))
        and root.stat().st_mode & 0o077 == 0,
        "private parent required",
    )
    require(not os.environ.get("DOCKER_HOST"), "local Docker only")
    if opts.measure:
        require(
            (root / "vectors.sqlite").is_file()
            and not any((root / ("arm-" + k)).exists() for k in POLICIES),
            "use a new prepared campaign",
        )
        for arm in POLICIES:
            print(f"Starting {arm}", flush=True)
            cmd = [
                sys.executable,
                "-B",
                "-m",
                "experiments.local_pilot.historical.replay",
                "--repo",
                str(opts.repo),
                "--inputs",
                str(opts.inputs),
                "--timeline",
                str(opts.timeline),
                "--output",
                str(root / ("arm-" + arm)),
                "--arm",
                arm,
                "--skip-equal",
            ]
            env = {k: v for k, v in os.environ.items() if k in {"HOME", "PATH", "TMPDIR"}}
            env["PYTHONHASHSEED"] = "42"
            subprocess.run(cmd, check=True, env=env)
    start = time.monotonic()
    destination = root / "evaluation"
    result = report(opts.inputs, root, opts.timeline, opts.sources, destination)
    result["report_s"] = time.monotonic() - start
    if opts.measure:
        result["measured_s"] = time.monotonic() - opts.started
    save(destination / "benchmark.json", result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"arms", "observed"}}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs", "timeline", "root", "repo"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--measure", action="store_true", help="launch fresh runs before scoring")
    parser.add_argument("--sources", type=int, default=5000)
    args = parser.parse_args()
    args.started = time.monotonic()
    os.umask(0o077)
    offline()
    try:
        launch(args)
    except Exception as exc:  # noqa: BLE001 - prevent payload disclosure
        import traceback

        lines = [
            f.lineno for f in traceback.extract_tb(exc.__traceback__) if f.filename == __file__
        ]
        raise SystemExit(f"Benchmark failed ({type(exc).__name__}) at {lines}") from None
