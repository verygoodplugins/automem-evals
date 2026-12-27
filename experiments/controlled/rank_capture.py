"""Fresh LongMemEval-S histories and matched, isolated AutoMem HTTP retrieval."""

import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import median

from efficiency import replay
from longmemeval import SHA, history, select
from policies import abstentions
from reader_replay import Capture
from tracks import ARMS, validate

POLICIES = {k: ARMS[k] for k in ("default", "selective", "combined")}


def fresh(rows):
    # Exclude every previously evaluated LongMemEval-S session, including distractors.
    old = list(select(rows, 5))
    prior = [d for _, _, _, d, _, _ in old] + [r[1] for r in abstentions(rows)]
    used_ids = {k for docs in prior for k in docs}
    used_text = {v.strip() for docs in prior for v in docs.values()}
    old_questions = {q for _, _, q, *_ in old}
    eligible = []
    for row in rows:
        if row["question_id"].endswith("_abs") or row["question"] in old_questions:
            continue
        data = history(row)
        if data is None:
            continue
        cutoff, docs, dates = data
        gold = set(row["answer_session_ids"])
        if not gold or not gold <= docs.keys():
            continue
        stale = {
            k for k, text in docs.items() if k in used_ids or text.strip() in used_text
        }
        if stale & gold:
            continue
        eligible.append((bool(stale), row, cutoff, docs, dates, gold))
    counts = Counter()
    for _, row, cutoff, docs, dates, gold in sorted(eligible, key=lambda v: v[0]):
        kind = row["question_type"]
        if counts[kind] >= 8:
            continue
        clean = {
            k: v
            for k, v in docs.items()
            if k not in used_ids and v.strip() not in used_text
        }
        if len(clean) < 12 or not gold <= clean.keys():
            continue
        counts[kind] += 1
        split = "intact" if len(clean) == len(docs) else "filtered"
        yield row, cutoff, clean, dates, gold, split, len(docs) - len(clean)
    if len(counts) != 6 or set(counts.values()) != {8}:
        raise ValueError("incomplete question types")


def cases(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA:
        raise ValueError("unexpected LongMemEval-S revision")
    selections = list(fresh(json.loads(path.read_bytes())))
    count = Counter()
    controls = []
    for index, (row, cutoff, docs, dates, gold, split, removed) in enumerate(
        selections
    ):
        kind = row["question_type"]
        count[kind] += 1
        probe = (kind, row["question"], sorted(gold))
        info = dict(index=index, kind=kind, split=split, removed=removed)
        yield (split, docs, {k: dates[k] for k in docs}, cutoff, [], [probe], 10), row[
            "answer"
        ], info
        if count[kind] <= 2:
            reduced = {k: v for k, v in docs.items() if k not in gold}
            controls.append(
                (
                    (
                        "withheld",
                        reduced,
                        {k: dates[k] for k in reduced},
                        cutoff,
                        [],
                        [(kind, row["question"], [])],
                        10,
                    ),
                    None,
                    dict(info, split="withheld"),
                )
            )
    yield from controls


class Trace(Capture):
    def record(self, name, query, row):
        self.questions.append(
            dict(dataset=name, query=query, lists={a: row[a]["keys"] for a in POLICIES})
        )

    def flush(self):
        super().flush()
        self.stream.flush()


def summary(rows, counts, name):
    return dict(
        graph=dict(counts),
        n=len(rows),
        arms={
            k: dict(
                hits=sum(r["positive"] and r[k]["hit"] for r in rows),
                changed=sum(r[k]["keys"] != r["default"]["keys"] for r in rows),
                median_http_ms=median(r[k]["ms"] for r in rows),
            )
            for k in POLICIES
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("cache", "model", "verifier", "longmem", "trace", "output"):
        p.add_argument("--" + key, type=Path, required=True)
    args = p.parse_args()
    args.timing = 0
    with gzip.open(args.trace, "xt") as stream:
        result = replay(
            args,
            enumerate(c for c, _, _ in cases(args.longmem)),
            POLICIES,
            validate,
            summary,
            capture=Trace(stream),
        )
    args.output.write_text(json.dumps(result, indent=2) + "\n")
