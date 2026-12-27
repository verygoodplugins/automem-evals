"""Structural audit of the actual packed inputs. No answer generation required."""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from aware_capture import TEST, cases
from aware_eval import PACKERS, rows
from aware_reader import prompt
from local_reader import Reader
from reader_visibility import contains


def prefixes(texts):
    """Require the original, complete date and an original speaker label together."""
    headers = set()
    for doc in texts:
        first, *rest = doc.splitlines()
        if not first.startswith("Session date:"):
            raise ValueError("missing session date")
        for line in rest:
            name, sep, _ = line.partition(":")
            if sep and name.strip():
                headers.add(first.strip() + " " + name.strip() + ":")
    return headers


def audit(reader, locomo, trace):
    counters = {k: Counter() for k in PACKERS}

    def canonical(text):
        return " ".join(text.split())

    with gzip.open(trace, "rt") as src:
        for (case, labels), line in zip(cases(locomo), src, strict=True):
            if case[0] not in TEST:
                continue
            for _, _, q, docs, lists, label, gold in rows(
                case, labels, json.loads(line)
            ):
                if not gold:
                    continue
                texts = [docs[k] for k in lists["default"]]
                tags = tuple(
                    canonical(
                        reader.tokenizer.decode(
                            reader.tokenizer.encode(h, add_special_tokens=False).ids
                        )
                    )
                    for h in prefixes(texts)
                )
                for k, counts in counters.items():
                    plan = prompt(reader, q, texts, k)
                    parts = plan["passages"]
                    attributed = [p for p in parts if canonical(p).startswith(tags)]
                    counts.update(
                        questions=1,
                        passages=len(parts),
                        attributed=len(attributed),
                        all_attributed=int(
                            bool(parts) and len(attributed) == len(parts)
                        ),
                        visible=int(contains(label, parts)),
                        visible_with_header=int(contains(label, attributed)),
                    )
    return counters


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("locomo", "trace", "base", "output"):
        p.add_argument("--" + key, type=Path, required=True)
    args = p.parse_args()
    result = audit(Reader(args.base, "base"), args.locomo, args.trace)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
