"""Paired reader experiments on the actual results of reader_replay.py."""

import argparse
import gzip
import json
import random
from pathlib import Path
from time import perf_counter

from local_reader import Reader, abstains, score
from reader_policy import prepare
from reader_replay import ARMS
from reader_score import reference_cases
from reader_visibility import contains

SOURCES = ("default", "reuse", "trigger", "triggered_candidate", "combined")
MODES = ("baseline", "packing", "warning", "both", "veto", "packed_veto")


def evaluate_query(reader, query, docs, lists, rng):
    """Deduplicate identical evidence and prompts within one question. No labels available here."""
    prepared = {}
    prompts = {}
    for source in SOURCES:
        documents = tuple(docs[key] for key in lists[source])
        if documents in prepared:
            continue
        variants = {}
        prepared[documents] = variants
        for packed, plain, advised, veto in (
            (False, "baseline", "warning", "veto"),
            (True, "packing", "both", "packed_veto"),
        ):
            plan = prepare(reader, query, documents, packed=packed, check=True)
            prompt = plan["prompt"]
            for mode, ids in (
                (plain, prompt),
                (advised, plan["warning"]),
                (veto, None if plan["signal"] == "weak" else prompt),
            ):
                variants[mode] = dict(
                    prompt=ids,
                    passages=plan["passages"],
                    signal=plan["signal"],
                    pack_ms=plan["pack_ms"],
                    check_ms=0 if mode == plain else plan["check_ms"],
                )
                if ids is not None:
                    prompts[ids] = None
    no_memory = reader.prompt(query, [])
    prompts[no_memory] = None
    order = list(prompts)
    rng.shuffle(order)
    for ids in order:
        start = perf_counter()
        answer = reader.generate(ids)
        prompts[ids] = (answer, 1000 * (perf_counter() - start))
    result = {}
    for source in SOURCES:
        texts = tuple(docs[k] for k in lists[source])
        result[source] = {}
        for mode, item in prepared[texts].items():
            ids = item["prompt"]
            answer, elapsed = ("unknown", 0) if ids is None else prompts[ids]
            result[source][mode] = dict(
                **item,
                answer=answer,
                generate_ms=elapsed,
                tokens=len(ids) if ids else 0
            )
    return result, prompts[no_memory][0], len(prompts)


def rate(answer, label):
    correct, f1 = score(answer, label)
    return dict(
        correct=correct, f1=f1, abstain=abstains(answer), empty=not answer.strip()
    )


def measure(reader, case, labels, trace, rng, *, shard=0, shards=1):
    name, source, _, _, _, probes, limit = case
    docs = dict(trace["docs"])
    if any(
        k not in source or value.strip() != source[k].strip()
        for k, value in docs.items()
    ):
        raise ValueError("unexpected evidence")
    for j, (item, (_, query, gold), label) in enumerate(
        zip(trace["questions"], probes, labels, strict=True)
    ):
        if j % shards != shard:
            continue
        lists = item["lists"]
        if (
            item["dataset"] != name
            or item["query"] != query
            or bool(gold) != (label is not None)
        ):
            raise ValueError("reference mismatch")
        if set(lists) != set(ARMS) or any(
            len(ids) > limit or len(set(ids)) != len(ids) for ids in lists.values()
        ):
            raise ValueError("missing or invalid retrieval arm")
        predictions, empty, count = evaluate_query(reader, query, docs, lists, rng)
        row = dict(
            dataset=name,
            position=j,
            positive=bool(gold),
            decodes=count,
            no_memory=rate(empty, label),
            sources={},
        )
        for arm, variants in predictions.items():
            returned = [docs[k] for k in lists[arm]]
            report = dict(
                covered=bool(gold) and set(gold) <= set(lists[arm]),
                literal=bool(gold) and contains(label, returned),
                modes={},
            )
            for mode, data in variants.items():
                answer = data.pop("answer")
                passages = data.pop("passages")
                data.pop("prompt")
                report["modes"][mode] = dict(
                    **rate(answer, label),
                    visible=bool(gold) and contains(label, passages),
                    **data
                )
            row["sources"][arm] = report
        yield row


def run(args):
    reader = Reader(args.model, args.size)
    rng = random.Random(0)
    with gzip.open(args.trace, "rt") as lines, args.output.open("x") as stream:
        n = 0
        for i, (line, (case, labels)) in enumerate(
            zip(lines, reference_cases(args.kind, args.dataset), strict=True)
        ):
            for row in measure(
                reader,
                case,
                labels,
                json.loads(line),
                rng,
                shard=args.shard,
                shards=args.shards,
            ):
                row.update(corpus=i, reader=args.size, revision=reader.revision)
                stream.write(json.dumps(row, allow_nan=False) + "\n")
                stream.flush()
                n += 1
                if n % 10 == 0:
                    print(args.kind, args.size, n, flush=True)
        print("completed", n, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("model", "dataset", "trace", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument(
        "--kind", choices=("locomo", "additional", "longmem"), required=True
    )
    parser.add_argument("--size", choices=("small", "base"), required=True)
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--shards", type=int, default=1)
    args = parser.parse_args()
    if not 0 <= args.shard < args.shards:
        parser.error("shard index out of bounds")
    run(args)
