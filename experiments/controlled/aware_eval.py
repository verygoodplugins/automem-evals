"""Generate once per distinct prompt and evaluate on fixed top-level HTTP texts."""

import argparse
import gzip
import json
from pathlib import Path
from time import perf_counter

from answer_verification import verify_answer
from aware_capture import CALIBRATION, TEST, POLICIES, cases
from aware_reader import prompt
from local_reader import Reader
from packing_eval import rate
from reader_visibility import contains

PACKERS = ("baseline", "packing", "aware")


def predict(reader, query, documents, generate, *, warning=False):
    for k in PACKERS:
        plan = prompt(reader, query, documents, k, check=warning and k == "packing")
        passages = plan["passages"]
        draft = generate(plan["prompt"])
        start = perf_counter()
        signal = verify_answer(query, draft, passages)
        elapsed = 1000 * (perf_counter() - start)
        yield k, draft, passages, dict(
            tokens=len(plan["prompt"]), support=signal, check_ms=elapsed
        )
        if warning and k == "packing":
            yield "warning", generate(plan["warning"]), passages, dict(
                tokens=len(plan["warning"]), weak=plan["signal"] == "weak"
            )


def evaluate(reader, query, docs, lists, label, gold):
    decoded = {}

    def generate(ids):
        if ids not in decoded:
            decoded[ids] = reader.generate(ids)
        return decoded[ids]

    values = {}
    results = {}
    for arm in POLICIES:
        keys = tuple(lists[arm])
        if keys not in values:
            texts = [docs[k] for k in keys]
            predictions = list(
                predict(reader, query, texts, generate, warning=arm == "default")
            )
            modes = {}
            for mode, draft, passages, info in predictions:
                modes[mode] = dict(
                    **rate(draft, label),
                    **info,
                    visible=bool(gold) and contains(label, passages)
                )
            values[keys] = dict(
                modes=modes,
                covered=bool(gold) and set(gold) <= set(keys),
                literal=bool(gold) and contains(label, texts),
            )
        result = values[keys]
        results[arm] = dict(
            result,
            modes={
                k: v
                for k, v in result["modes"].items()
                if arm == "default" or k != "warning"
            },
        )
    return dict(results=results, decodes=len(decoded))


def rows(case, labels, trace):
    name, source, _, _, _, probes, limit = case
    docs = dict(trace["docs"])
    if len(docs) != len(trace["docs"]) or any(
        k not in source or source[k].strip() != v.strip() for k, v in docs.items()
    ):
        raise ValueError("invalid captured text")
    for j, (item, (category, query, gold), label) in enumerate(
        zip(trace["questions"], probes, labels, strict=True)
    ):
        if (
            item["dataset"] != name
            or item["query"] != query
            or (label is not None) != bool(gold)
        ):
            raise ValueError("misaligned reference")
        lists = item["lists"]
        if set(lists) != set(POLICIES) or any(
            len(keys) > limit
            or len(set(keys)) != len(keys)
            or not set(keys) <= docs.keys()
            for keys in lists.values()
        ):
            raise ValueError("invalid retrieval lists")
        yield j, category, query, docs, lists, label, gold


def run(args):
    if not 0 <= args.shard < args.shards:
        raise ValueError("invalid shard")
    reader = Reader(args.model, args.size)
    with gzip.open(args.trace, "rt") as src, args.output.open("x") as dest:
        expected = iter(cases(args.locomo))
        for name in CALIBRATION + TEST:
            case, labels = next(expected)
            trace = json.loads(next(src))
            if name not in args.scopes:
                continue
            for j, cat, query, docs, lists, label, gold in rows(case, labels, trace):
                if j % args.shards != args.shard:
                    continue
                row = evaluate(reader, query, docs, lists, label, gold)
                row.update(
                    scope=name,
                    position=j,
                    category=cat,
                    positive=bool(gold),
                    reader=args.size,
                    revision=reader.revision,
                )
                print(json.dumps(row, allow_nan=False), file=dest, flush=True)
                print(name, j, row["decodes"], flush=True)
            if name == args.scopes[-1]:
                break


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("locomo", "trace", "model", "output"):
        p.add_argument("--" + key, type=Path, required=True)
    p.add_argument("--size", choices=("base", "large"), default="large")
    p.add_argument(
        "--scopes", nargs="+", choices=CALIBRATION + TEST, default=CALIBRATION + TEST
    )
    p.add_argument("--shard", type=int, default=0)
    p.add_argument("--shards", type=int, default=1)
    args = p.parse_args()
    args.scopes = sorted(set(args.scopes))
    run(args)
