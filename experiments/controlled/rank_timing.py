"""Measure serial reader time on twelve fresh queries after quality evaluation."""

import argparse
import gzip
import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import median
from time import perf_counter

from answer_rerank import rerank
from live import percentile
from local_reader import Reader
from rank_eval import examples
from rank_reader import plan


def sample(dataset, trace):
    # Even spacing within each of the two 24-question splits.
    with gzip.open(trace, "rt") as src:
        for i, (_, inputs) in enumerate(examples(dataset, src)):
            if i >= 48 or i % 4:
                continue
            q, docs, dates, lists, _, _ = inputs
            keys = lists["combined"]
            yield q, [docs[k] for k in keys], [dates[k] for k in keys]


def measure(reader, examples):
    times = defaultdict(list)
    checks = defaultdict(list)
    rng = random.Random(0)
    changed = 0
    for i, (query, texts, dates) in enumerate([examples[0], *examples]):
        order = ["original", "prior", "selective"]
        rng.shuffle(order)
        prompts = {}
        for packing in order:
            start = perf_counter()
            ids, alt, parts = plan(reader, query, texts, packing=packing, dates=dates)
            prompts[packing] = ids
            first = reader.generate(ids)
            decoded = perf_counter()
            if i:
                times[packing].append(1000 * (decoded - start))
            if packing == "original":
                continue
            second = reader.generate(alt)
            checking = perf_counter()
            rerank(query, [first, second], parts)
            end = perf_counter()
            if i:
                times[packing + "_rank"].append(1000 * (end - start))
                checks[packing].append(1000 * (end - checking))
        if i:
            changed += prompts["prior"] != prompts["selective"]
    return dict(
        n=len(examples),
        changed=changed,
        results={
            k: dict(
                median_ms=round(median(v), 2),
                p95_ms=percentile(v, 0.95),
                delta_vs_prior_ms=round(
                    median(b - a for a, b in zip(times["prior"], v, strict=True)), 2
                ),
            )
            for k, v in times.items()
        },
        median_selection_ms={k: round(median(v), 2) for k, v in checks.items()},
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("trace", "dataset", "model", "output"):
        p.add_argument("--" + key, type=Path, required=True)
    args = p.parse_args()
    examples = list(sample(args.dataset, args.trace))
    result = measure(Reader(args.model, "large"), examples)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
