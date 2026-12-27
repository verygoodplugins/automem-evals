"""Diagnose literal retention if each question spends at most its old context length."""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from context_packing import pack_evidence
from local_reader import LIMIT, Reader
from reader_score import reference_cases
from reader_visibility import contains


def compare_budget(reader, query, texts, label):
    def encode(text):
        return reader.tokenizer.encode(text, add_special_tokens=False).ids

    prefix, previous, suffix = reader.pack(query, texts)
    spent = sum(map(len, previous))
    matched = pack_evidence(query, texts, spent, encode)
    full = pack_evidence(query, texts, LIMIT - len(prefix) - len(suffix), encode)
    if sum(map(len, matched)) > spent:
        raise ValueError("matched budget exceeded")
    figures = dict(n=1)
    for k, parts in (("previous", previous), ("matched", matched), ("full", full)):
        figures[k + "_tokens"] = sum(map(len, parts))
        figures[k + "_visible"] = int(
            contains(label, [reader.tokenizer.decode(part) for part in parts])
        )
    return figures


def audit(reader, directory, locomo, longmem):
    reports = defaultdict(Counter)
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
                for item, (_, question, _), label in zip(
                    trace["questions"], case[5], labels, strict=True
                ):
                    if item["query"] != question or item["dataset"] != case[0]:
                        raise ValueError("mismatched reader trace")
                    if label is None or case[0] == "holdout":
                        continue
                    texts = [docs[k] for k in item["lists"]["default"]]
                    reports[case[0]].update(
                        compare_budget(reader, question, texts, label)
                    )
    reports["public_positive"] = sum(reports.values(), Counter())
    return reports


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("directory", "locomo", "longmem", "small", "output"):
        p.add_argument("--" + key, type=Path, required=True)
    args = p.parse_args()
    result = audit(
        Reader(args.small, "small"), args.directory, args.locomo, args.longmem
    )
    args.output.write_text(json.dumps(result, indent=2) + "\n")
