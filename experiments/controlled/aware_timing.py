"""Serial downstream timing. Measure verification after the same generated draft."""

import argparse
import gzip
import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import median
from time import perf_counter

from answer_verification import verify_answer
from aware_capture import TEST
from aware_eval import PACKERS
from aware_reader import prompt
from live import percentile
from local_reader import Reader


def sample(path):
    with gzip.open(path, "rt") as stream:
        traces = [json.loads(line) for line in stream]
    for scope, trace in zip(TEST, traces[2:], strict=True):
        docs = dict(trace["docs"])
        for i in (0, 16):
            item = trace["questions"][i]
            if item["dataset"] != scope:
                raise ValueError("unexpected held-out history")
            yield item["query"], [docs[k] for k in item["lists"]["default"]]


def measure(reader, examples):
    rng = random.Random(0)
    times = defaultdict(list)
    checks = defaultdict(list)
    for i, (query, docs) in enumerate([examples[0], *examples]):
        order = list(PACKERS)
        rng.shuffle(order)
        for k in order:
            start = perf_counter()
            plan = prompt(reader, query, docs, k)
            draft = reader.generate(plan["prompt"])
            split = perf_counter()
            signal = verify_answer(query, draft, plan["passages"])
            end = perf_counter()
            if i:
                times[k].append(1000 * (split - start))
                times[k + "_verified"].append(1000 * (end - start))
                if signal:
                    checks[k].append(1000 * (end - split))
    return dict(
        generation={
            k: dict(
                n=len(v),
                median_ms=round(median(v), 2),
                p95_ms=percentile(v, 0.95),
                paired_delta_ms=round(
                    median(a - b for a, b in zip(v, times["baseline"], strict=True)), 2
                ),
            )
            for k, v in times.items()
        },
        scored_drafts={
            k: dict(n=len(v), median_check_ms=round(median(v), 2))
            for k, v in checks.items()
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("trace", "large", "base", "output"):
        p.add_argument("--" + key, type=Path, required=True)
    args = p.parse_args()
    examples = list(sample(args.trace))
    result = {}
    for size in ("large", "base"):
        result[size] = measure(Reader(getattr(args, size), size), examples)
        print(size, result[size], flush=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
