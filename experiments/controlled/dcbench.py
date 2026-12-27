"""Exploratory evidence coverage on changed facts only. No fixed reader or acting agent."""

import argparse
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from live import embedder, recall, write
from stack import stack

REV = "52512929c51b722a80d0b452dd6af67c07d3f8c7"
PAIRS = "60195c2cabba0677ee851d21334950dc774d90ba99efe87d4129b6ddb16e735a"


def checked(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"{path.name} checksum mismatch")
    with path.open() as f:
        yield from map(json.loads, f)


def preflight(index, root):
    rows = list(checked(index, PAIRS))
    digests = json.loads(Path(__file__).with_name("dc_checksums.json").read_text())
    if len({r["pair_id"] for r in rows}) != 800 or len(digests) != 8:
        raise ValueError("incomplete DC-Bench")
    for d, sha in digests.items():
        # Omit and fail arms can lack the decisive step. Do not treat absence as a miss.
        row = next(r for r in rows if r["domain"] == d and r["change_type"] == "fact")
        pair = next(
            p
            for p in checked(root / (d + ".jsonl"), sha)
            if p["pair_id"] == row["pair_id"]
        )
        target = row["differs_at_step"]
        for arm in ("A", "B"):
            history = pair["arms"][arm]
            if (
                len(history) != row["steps_" + arm.lower()]
                or history[target]["index"] != target
                or row[f"history_{arm.lower()}_at_that_step"]
                not in history[target]["text"]
            ):
                raise ValueError(f"{d} step mapping mismatch")
        yield d, pair, target


def run(args):
    samples = list(preflight(args.index, args.histories))
    result = dict(
        revision=REV,
        pairs_verified=len(samples),
        paper_comparable=False,
        l1=None,
        l2=None,
        evidence_hit_at_5=None,
    )
    if args.preflight:
        return result
    vector = embedder(args.cache)
    scores = {}
    with stack("cold", args.cache) as call:
        for domain, pair, target in samples:
            print(domain, flush=True)
            hits = []
            for arm in ("A", "B"):
                steps = pair["arms"][arm]
                docs = {
                    s["index"]: f"Step {s['index']}\n{s['action']}\n{s['text']}"
                    for s in steps
                }
                if len(docs) != len(steps):
                    raise ValueError("duplicate step ID")
                start = datetime(2024, 1, 1, tzinfo=timezone.utc)
                dates = {k: (start + timedelta(seconds=k)).isoformat() for k in docs}
                scope = domain + "-" + arm.lower()
                ids = write(call, vector, docs, dates, scope)
                keys, _ = recall(
                    call, vector, pair["question"], ids, scope, max(dates.values()), 5
                )
                hits.append(target in keys)
                for mid in ids.values():
                    call("/memory/" + mid, method="DELETE")
                health = call("/health")
                if health["memory_count"] != 0 or health["vector_count"] != 0:
                    raise RuntimeError("foreign arm residue")
            scores[domain] = dict(arms_hit=sum(hits), both=all(hits))
    result["evidence_hit_at_5"] = scores
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--index", required=True, type=Path)
    p.add_argument("--histories", required=True, type=Path)
    p.add_argument("--cache", type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--preflight", action="store_true")
    args = p.parse_args()
    if not args.preflight and not args.cache:
        p.error("--cache required for live replay")
    args.output.write_text(json.dumps(run(args), indent=2) + "\n")
