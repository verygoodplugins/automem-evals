"""Prepare, run or rescore a pinned MemOps sample outside normal offline CI."""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from score import read, validated, worker_matches
from worker import REV

HERE = Path(__file__).resolve().parent
WORKER = HERE / "worker.py"
BENCH = Path.home() / ".local/bin/automem-bench"
TOPICS = ("A02", "B01", "C10", "D05")
PROFILES = {
    "smoke": [],
    "long": ["--long", "--proposed"],
    "signals": ["--long", "--signals"],
    "writers": ["--long", "--writers"],
}


def prepare(upstream, stem, profile, verify):
    # Rebuild from the pin before submission. Never upload an edited file or a key.
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / stem.name
        subprocess.run(
            [
                sys.executable,
                "-B",
                HERE / "prepare.py",
                upstream,
                target,
                "--topic",
                stem.name,
                *PROFILES[profile],
            ],
            check=True,
        )
        for suffix in (".json", ".key.json"):
            path, raw = stem.with_suffix(suffix), target.with_suffix(suffix).read_bytes()
            if verify or path.exists():
                if path.read_bytes() != raw:
                    raise ValueError(f"{path} differs from pinned inputs. Use a fresh directory.")
            else:
                with path.open("xb") as out:
                    out.write(raw)
        return target.with_suffix(".json").read_bytes()


def run_job(stem, public_fixture, *, offline=False):
    request = stem.with_suffix(".submit")
    result = stem.with_suffix(".result")
    if offline and not (result.is_file() and request.is_file()):
        raise ValueError(f"Offline scoring requires both the submission and result for {stem.name}")
    if result.exists() and not request.exists():
        raise ValueError(f"Missing submission ID for {result}")
    if not offline and not request.exists():
        # Keep the marker even on transport failure. Check the lab before retrying.
        with tempfile.TemporaryDirectory() as tmp:
            upload = Path(tmp) / "public.json"
            upload.write_bytes(public_fixture)
            with request.open("xb") as handle:
                subprocess.run(
                    [
                        BENCH,
                        "submit",
                        REV,
                        WORKER,
                        "--fixture",
                        upload,
                        "--reviewed-public",
                        "--seconds",
                        "1200",
                        "--notify",
                    ],
                    stdout=handle,
                    check=True,
                )
    job = read(request)
    print(stem.name, job["id"], flush=True)
    cached = offline or result.exists()
    raw = result.read_bytes() if cached else subprocess.check_output([BENCH, "watch", job["id"]])
    receipt = json.loads(raw)["receipt"]
    for field in ("id", "sha", "fixture_sha256", "script_sha256"):
        if job[field] != receipt[field]:
            raise ValueError(f"Job mismatch for {stem.name} ({field})")
    if not worker_matches(
        receipt, archived=offline and json.loads(public_fixture).get("sweep") == "writers"
    ):
        raise ValueError("Worker changed. Use a fresh directory for this revision.")
    if (
        receipt["sha"] != REV
        or receipt["fixture_sha256"] != hashlib.sha256(public_fixture).hexdigest()
    ):
        raise ValueError("Receipt does not match the reviewed revision and inputs")
    if receipt["state"] != "passed" or not receipt["cleaned"]:
        raise ValueError("Incomplete benchmark or cleanup")
    if not cached:
        with tempfile.TemporaryDirectory(dir=result.parent) as tmp:
            candidate = Path(tmp) / "result"
            candidate.write_bytes(raw)
            candidate.replace(result)


def table(reports):
    print(
        f"\n{sum(r['questions'] for r in reports)} scored questions, "
        f"{sum(r['sources'] for r in reports)} citations\n"
    )
    print(
        "| Days idle | Component | Weight | Hit at 1 | Cited in 5 | Cited in 10 | Any in 10 | All in 10 | Better / worse in 5 |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    for stages in zip(*(r["stages"] for r in reports), strict=True):
        age = stages[0]["age"]
        assert all(s["age"] == age for s in stages)
        if age is None and len(reports[0]["stages"]) > 1:
            continue
        for i, runs in enumerate(zip(*(s["runs"] for s in stages), strict=True)):
            mode, weight = runs[0]["mode"], runs[0]["weight"]
            assert all((r["mode"], r["weight"]) == (mode, weight) for r in runs)
            if i and weight == 0:
                continue
            counts = [
                sum(r[str(k)][field] for r in runs)
                for k, field in [
                    (1, "any"),
                    (5, "sources"),
                    (10, "sources"),
                    (10, "any"),
                    (10, "all"),
                ]
            ]
            gains, losses = (sum(r[key] for r in runs) for key in ("gain", "loss"))
            print(
                "| "
                + " | ".join(
                    map(
                        str,
                        [
                            "cold" if age is None else age,
                            mode,
                            weight,
                            *counts,
                            f"{gains} / {losses}",
                        ],
                    )
                )
                + " |"
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=PROFILES)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("output", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--reviewed-public",
        action="store_true",
        help="Submit previously reviewed fixtures and worker",
    )
    action.add_argument(
        "--report",
        action="store_true",
        help="Validate and score existing local results without contacting the VPS",
    )
    args = parser.parse_args()
    if not __debug__:
        parser.error("assertions are required")
    args.output.mkdir(parents=True, exist_ok=True)
    stems = [args.output / topic for topic in (TOPICS[:1] if args.profile == "smoke" else TOPICS)]
    inputs = {
        stem: prepare(args.upstream, stem, args.profile, args.reviewed_public or args.report)
        for stem in stems
    }
    if not (args.reviewed_public or args.report):
        print(f"Prepared {len(stems)} fixtures for review against {REV}. Nothing submitted.")
        return
    reports = []
    for stem in stems:
        run_job(stem, inputs[stem], offline=args.report)
        reports.append(validated(stem))
    if len({r["script"] for r in reports}) != 1:
        raise ValueError("Mixed workers in the same comparison")
    table(reports)


if __name__ == "__main__":
    main()
