"""Fresh AutoMem HTTP capture on conversation-disjoint LoCoMo splits."""

import argparse
import gzip
import json
from pathlib import Path

from efficiency import replay, spaced_sample
from policies import locomo_adapter, public_cases
from reader_replay import ARMS, Capture
from tracks import validate

CALIBRATION = ("conv-41", "conv-42")
TEST = ("conv-43", "conv-44", "conv-47", "conv-48", "conv-49", "conv-50")
POLICIES = {k: ARMS[k] for k in ("default", "trigger", "selective", "combined")}


def cases(path):
    data = json.loads(path.read_bytes())
    for scopes, count in ((CALIBRATION, 24), (TEST, 16)):
        _, questions, _ = locomo_adapter.build(data, samples=scopes)
        for name, case in zip(
            scopes, public_cases(path, None, samples=scopes), strict=True
        ):
            raw = next(x["qa"] for x in data if x["sample_id"] == name)
            selected = spaced_sample(
                [q for q in questions if q["scope"] == name], count
            )
            labels = [raw[int(q["id"].rsplit("/q", 1)[1])]["answer"] for q in selected]
            positives = spaced_sample(case[5], count)
            if [q["text"] for q in selected] != [q[1] for q in positives]:
                raise ValueError("adapter drift")
            # Category 5 is an adversarial probe. Never supply the distractor answer.
            negatives = spaced_sample(
                [("5", q["question"], []) for q in raw if q["category"] == 5], 8
            )
            yield (name, *case[1:5], positives + negatives, case[6]), labels + [
                None
            ] * 8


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
        arms={
            k: dict(
                positive_hits=sum(r["positive"] and r[k]["hit"] for r in rows),
                changed=sum(r[k]["keys"] != r["default"]["keys"] for r in rows),
            )
            for k in POLICIES
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("cache", "model", "verifier", "locomo", "trace", "output"):
        p.add_argument("--" + key, type=Path, required=True)
    args = p.parse_args()
    args.timing = 0
    with gzip.open(args.trace, "xt") as stream:
        result = replay(
            args,
            enumerate(case for case, _ in cases(args.locomo)),
            POLICIES,
            validate,
            summary,
            capture=Trace(stream),
        )
    args.output.write_text(json.dumps(result, indent=2) + "\n")
