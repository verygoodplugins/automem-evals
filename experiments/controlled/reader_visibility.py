"""Audit whether the normalized reference string survived packing, after retrieval."""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from local_reader import Reader, normalized, score
from reader_score import reference_cases
from reader_replay import ARMS


def contains(label, texts):
    needle = " " + normalized(label) + " "
    return any(needle in (" " + normalized(text) + " ") for text in texts)


def score_transition(reader, query, docs, lists, label):
    def predict(arm):
        prompt = reader.prompt(query, [docs[k] for k in lists[arm]])
        return score(reader.generate(prompt), label)

    prior, before = predict("default")
    now, after = predict("trigger")
    return dict(
        n=1,
        default_exact=int(prior),
        trigger_exact=int(now),
        exact_gain=int(now and not prior),
        exact_loss=int(prior and not now),
        f1_gain=int(after > before),
        f1_loss=int(after < before),
    )


def audit(reader, base, directory, locomo, longmem):
    # Both pinned models use the same tokenizer and prompt budget.
    result = defaultdict(lambda: defaultdict(Counter))
    changes = defaultdict(lambda: defaultdict(lambda: defaultdict(Counter)))
    for kind, path in (
        ("locomo", locomo),
        ("additional", locomo),
        ("longmem", longmem),
    ):
        with gzip.open(directory / (kind + ".gz"), "rt") as lines:
            for line, (case, labels) in zip(
                lines, reference_cases(kind, path), strict=True
            ):
                trace = json.loads(line)
                docs = dict(trace["docs"])
                for item, (_, question, gold), label in zip(
                    trace["questions"], case[5], labels, strict=True
                ):
                    if (
                        item["query"] != question
                        or item["dataset"] != case[0]
                        or set(item["lists"]) != set(ARMS)
                    ):
                        raise ValueError("unmatched reader trace")
                    if label is None:
                        continue
                    lists = item["lists"]
                    before = set(gold) <= set(lists["default"])
                    after = set(gold) <= set(lists["trigger"])
                    if before != after:
                        # Audit only source transitions, without passing references to either reader.
                        for size, model in (("small", reader), ("base", base)):
                            changes[case[0]]["gain" if after else "loss"][size].update(
                                score_transition(model, question, docs, lists, label)
                            )
                    cache = {}
                    for arm, keys in item["lists"].items():
                        key = tuple(keys)
                        if key not in cache:
                            texts = [docs[k] for k in keys]
                            _, parts, _ = reader.pack(question, texts)
                            packed = [reader.tokenizer.decode(part) for part in parts]
                            cache[key] = contains(label, texts), contains(label, packed)
                        full, excerpt = cache[key]
                        result[case[0]][arm].update(
                            n=1,
                            full=int(full),
                            packed=int(excerpt),
                            lost=int(full and not excerpt),
                            only_packed=int(excerpt and not full),
                        )
    return dict(visibility=result, trigger_transitions=changes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("directory", "locomo", "longmem", "model", "base", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    result = audit(
        Reader(args.model, "small"),
        Reader(args.base, "base"),
        args.directory,
        args.locomo,
        args.longmem,
    )
    args.output.write_text(json.dumps(result, indent=2) + "\n")
