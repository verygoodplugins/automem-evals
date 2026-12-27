"""Paired reader trial with fresh references and an optional previous LoCoMo replay."""

import argparse
import gzip
import json
from pathlib import Path

import aware_capture
from answer_rerank import rerank
from local_reader import Reader, normalized
from packing_eval import rate
from rank_capture import POLICIES, cases
from rank_reader import plan
from reader_visibility import contains

PACKERS = ("original", "prior", "selective")


def predict(reader, query, docs, dates, lists):
    """No references or source IDs supplied to packing, generation or ranking."""
    decoded = {}
    selections = {}
    predictions = {}

    def generate(ids):
        if ids not in decoded:
            decoded[ids] = reader.generate(ids)
        return decoded[ids]

    for arm, keys in lists.items():
        texts = [docs[k] for k in keys]
        stamps = [dates[k] for k in keys] if dates is not None else None
        variants = {}
        previous = None
        for packing in PACKERS:
            ids, alt, parts = plan(reader, query, texts, packing=packing, dates=stamps)
            drafts = [generate(ids)]
            if packing == "prior":
                previous = ids
            index = 0
            if packing != "original":
                drafts.append(generate(alt))
                key = tuple(drafts), tuple(parts)
                if key not in selections:
                    selections[key] = rerank(query, drafts, parts)
                index = selections[key]
            variants[packing] = dict(
                drafts=drafts,
                parts=parts,
                index=index,
                tokens=len(ids),
                changed=packing == "selective" and ids != previous,
            )
        predictions[arm] = variants
    return predictions, len(decoded)


def evaluate(reader, query, docs, dates, lists, label, gold):
    predictions, n = predict(reader, query, docs, dates, lists)
    results = {}
    for arm, variants in predictions.items():
        modes = {}
        for packing, variant in variants.items():
            drafts = variant["drafts"]
            scored = [rate(draft, label) for draft in drafts]
            modes[packing] = dict(
                tokens=variant["tokens"],
                changed=variant["changed"],
                visible=label is not None and contains(label, variant["parts"]),
                distinct=len(set(map(normalized, drafts))) > 1,
                chosen=variant["index"],
                drafts=scored,
            )
        results[arm] = dict(
            covered=bool(gold) and set(gold) <= set(lists[arm]), modes=modes
        )
    return dict(decodes=n, results=results, reader=reader.revision)


def examples(dataset, trace, previous=False):
    if previous:
        samples = (
            (case, labels, None) for case, labels in aware_capture.cases(dataset)
        )
    else:
        samples = ((case, [label], info) for case, label, info in cases(dataset))
    for (case, labels, info), line in zip(samples, trace, strict=True):
        name, source, dates, cutoff, _, probes, limit = case
        if previous and name not in aware_capture.TEST:
            continue
        data = json.loads(line)
        docs = dict(data["docs"])
        if len(docs) != len(data["docs"]) or any(
            k not in source or v.strip() != source[k].strip() for k, v in docs.items()
        ):
            raise ValueError("unrecognized or changed text")
        for j, (item, (kind, query, gold), label) in enumerate(
            zip(data["questions"], probes, labels, strict=True)
        ):
            if previous and not gold:
                continue
            if (
                item["dataset"] != name
                or item["query"] != query
                or (label is not None) != bool(gold)
            ):
                raise ValueError("incorrect query or reference")
            expected = aware_capture.POLICIES if previous else POLICIES
            if set(item["lists"]) != set(expected):
                raise ValueError("missing retrieval method")
            arms = ("combined",) if previous else ("default", "combined")
            lists = {a: item["lists"][a] for a in arms}
            if any(
                len(v) > limit or len(set(v)) != len(v) or not set(v) <= docs.keys()
                for v in lists.values()
            ):
                raise ValueError("invalid results")
            meta = (
                info
                if not previous
                else dict(
                    split="previous",
                    index=aware_capture.TEST.index(name) * 16 + j,
                    kind=kind,
                    removed=0,
                )
            )
            yield meta, (query, docs, None if previous else dates, lists, label, gold)


def run(args, stream):
    if not 0 <= args.shard < args.shards:
        raise ValueError("invalid shard")
    reader = Reader(args.model, args.size)
    with args.output.open("x") as dest:
        for i, (meta, inputs) in enumerate(
            examples(args.dataset, stream, args.previous)
        ):
            if i % args.shards != args.shard:
                continue
            result = evaluate(reader, *inputs)
            print(
                json.dumps(dict(result, **meta), allow_nan=False), file=dest, flush=True
            )
            print(i, meta["split"], result["decodes"], flush=True)


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("dataset", "trace", "model", "output"):
        p.add_argument("--" + key, type=Path, required=True)
    p.add_argument("--size", choices=("base", "large"), default="large")
    p.add_argument("--previous", action="store_true")
    p.add_argument("--shard", type=int, default=0)
    p.add_argument("--shards", type=int, default=1)
    return p.parse_args()


if __name__ == "__main__":
    args = arguments()
    with gzip.open(args.trace, "rt") as stream:
        run(args, stream)
