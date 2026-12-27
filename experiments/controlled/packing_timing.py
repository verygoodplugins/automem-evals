"""Warm, serial downstream latency on fixed default HTTP results. No response cache."""

import argparse
import gzip
import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import median
from time import perf_counter

from efficiency import spaced_sample
from live import percentile
from local_reader import Reader
from reader_policy import answer

POLICIES = {
    "baseline": {},
    "packing": {"packed": True},
    "warning": {"abstention": "warn"},
    "both": {"packed": True, "abstention": "warn"},
}


def sample(directory):
    groups = defaultdict(list)
    for name in ("locomo", "longmem"):
        with gzip.open(directory / (name + ".gz"), "rt") as lines:
            for i, line in enumerate(lines):
                trace = json.loads(line)
                docs = dict(trace["docs"])
                for q in trace["questions"]:
                    if q["dataset"] == "holdout":
                        continue
                    group = f"locomo_{i}" if name == "locomo" else q["dataset"]
                    groups[group].append(
                        (q["query"], [docs[key] for key in q["lists"]["default"]])
                    )
    if {k: len(v) for k, v in groups.items()} != {
        "locomo_1": 85,
        "locomo_2": 51,
        "longmemeval": 30,
        "longmemeval_abs": 29,
    }:
        raise ValueError("unexpected sample populations")
    return [q for questions in groups.values() for q in spaced_sample(questions, 6)]


def measure(reader, examples):
    rng = random.Random(0)
    latency = defaultdict(list)
    tokens = defaultdict(list)
    weak = defaultdict(int)
    # First query warms each policy and both CPU models.
    for i, (query, documents) in enumerate([examples[0], *examples]):
        order = list(POLICIES)
        rng.shuffle(order)
        for key in order:
            start = perf_counter()
            result = answer(reader, query, documents, **POLICIES[key])
            elapsed = 1000 * (perf_counter() - start)
            if i:
                latency[key].append(elapsed)
                tokens[key].append(result["input_tokens"])
                weak[key] += int(result["signal"] == "weak")
    report = {}
    for key in POLICIES:
        times = latency[key]
        differences = [t - b for t, b in zip(times, latency["baseline"], strict=True)]
        report[key] = dict(
            n=len(times),
            median_ms=round(median(times), 2),
            p95_ms=percentile(times, 0.95),
            median_change_ms=round(median(differences), 2),
            faster=sum(d < 0 for d in differences),
            mean_tokens=round(sum(tokens[key]) / len(times), 2),
            warnings=weak[key],
        )
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("directory", "base", "small", "output"):
        p.add_argument("--" + key, type=Path, required=True)
    args = p.parse_args()
    examples = sample(args.directory)
    report = {}
    for size in ("small", "base"):
        report[size] = measure(Reader(getattr(args, size), size), examples)
        print(size, report[size], flush=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
