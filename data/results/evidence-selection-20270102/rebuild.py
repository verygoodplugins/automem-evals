"""Verify the public dataset and rebuild the seven label-free replay inputs offline."""

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

from make_gate import timing_worker

HERE = Path(__file__).resolve().parent
DATA = "d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442"
RANKS = "eec499284e4cb93c67be563aed643a8abd858f6268a348789186f26b8cd7f219"
REDACT = re.compile(
    r"-----BEGIN .*PRIVATE KEY|\b(?:sk-|ghp_|github_pat_|pa-)[a-zA-Z0-9_-]{18,}|"
    r"""(?i:api[_-]?key|password|access_token)\s*["\x27]?\s*[:=]\s*["\x27][a-zA-Z0-9._-]{12,}"""
)


def checked(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected digest for {path.name}")
    return data


def cases(dataset, ranks_path):
    rankings = checked(ranks_path, RANKS)
    order = {
        row["id"]: list(map(int, row["ranks"].split()))
        for row in csv.DictReader(rankings.decode().splitlines())
        if row["suite"] == "lm" and row["arm"] == "dev"
    }
    for record in json.loads(checked(dataset, DATA)):
        ranks = order.pop(record["question_id"])
        assert len(set(ranks)) == len(ranks) == 10
        sessions = []
        for j in ranks:
            turns = record["haystack_sessions"][j]
            sessions.append(
                [
                    [
                        int(t["role"] == "assistant"),
                        REDACT.sub("[REDACTED]", t["content"]),
                    ]
                    for t in turns
                ]
            )
        yield [record["question"], sessions]
    assert not order


def rebuild(dataset, ranks_path, output):
    if not __debug__:
        raise RuntimeError("Enable assertions for the fixture checks")
    with (HERE / "receipts.csv").open(newline="", encoding="utf-8") as file:
        jobs = list(csv.DictReader(file))
    data = list(cases(dataset, ranks_path))
    assert len(data) == 500 and len(jobs) == 7
    if output:
        output.mkdir(parents=True, exist_ok=False)
    for i, job in enumerate(jobs):
        checked(HERE / "selector.py", job["script"])
        batch = data[i * 80 : (i + 1) * 80]
        assert len(batch) == int(job["queries"]) and job["job"] == f"part{i}"
        raw = json.dumps(batch, ensure_ascii=False, separators=(",", ":")).encode()
        assert (
            len(raw) < 15_000_000 and hashlib.sha256(raw).hexdigest() == job["fixture"]
        )
        if output:
            (output / f"part{i}.json").write_bytes(raw)
    with (HERE / "timing.csv").open(newline="", encoding="utf-8") as file:
        [control] = csv.DictReader(file)
    worker = timing_worker().encode()
    raw = json.dumps(
        [q for q, _ in data], ensure_ascii=False, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(worker).hexdigest() == control["script"]
    assert hashlib.sha256(raw).hexdigest() == control["fixture"]
    if output:
        (output / "gate.py").write_bytes(worker)
        (output / "gate.json").write_bytes(raw)
    print("Verified 500 questions, eight fixture hashes and both worker digests.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dataset", type=Path, help="longmemeval_s_cleaned.json")
    cli.add_argument(
        "--output",
        type=Path,
        help="New directory for local JSON fixtures. Omit to verify only.",
    )
    cli.add_argument("ranks", type=Path, help="Local overnight ranks.csv")
    args = cli.parse_args()
    rebuild(args.dataset, args.ranks, args.output)
