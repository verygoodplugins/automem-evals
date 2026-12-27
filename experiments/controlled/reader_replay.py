"""Paired retrieval for the trigger, single-candidate verifier and downstream reader."""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from efficiency import REUSE, assess, compare, inputs, replay, validate_reuse
from tracks import ARMS as PREVIOUS, SELECT, summarize, validate

ARMS = {
    **{k: PREVIOUS[k] for k in ("default", "selective", "adaptive", "combined")},
    "reuse": REUSE,
    **{
        k: {"evidence_check": k}
        for k in ("fast", "verified", "trigger", "candidate", "triggered_candidate")
    },
    "graph_both": {**SELECT, "evidence_check": "triggered_candidate"},
}
PAIRS = [
    *(("default", k) for k in ARMS if k != "default"),
    ("adaptive", "reuse"),
    ("reuse", "trigger"),
    ("reuse", "candidate"),
    ("reuse", "triggered_candidate"),
    ("candidate", "triggered_candidate"),
    ("trigger", "triggered_candidate"),
    ("verified", "candidate"),
    ("combined", "graph_both"),
    ("selective", "graph_both"),
]


def check(row):
    validate(row)
    validate_reuse(row)
    for k in (
        "fast",
        "verified",
        "trigger",
        "candidate",
        "triggered_candidate",
        "graph_both",
    ):
        val = row[k]
        base = row["selective" if k == "graph_both" else "default"]
        validate({"adaptive": val, "default": base})
        t = val["telemetry"]
        if t["retrieval_count"] != 1:
            raise RuntimeError("unexpected extra search")
        if "trigger" in k or k == "graph_both":
            ran = t["trigger_reason"] in ("new_term", "close_scores")
            if ran != bool(t["inference_count"]) or (
                not ran and (val["attempted"] or t["verification_count"])
            ):
                raise RuntimeError("trigger mismatch")
        if k in ("verified", "candidate", "triggered_candidate"):
            parent = row[
                {
                    "verified": "fast",
                    "candidate": "reuse",
                    "triggered_candidate": "trigger",
                }[k]
            ]
            if t["verification_count"] != int(parent["adopted"]):
                raise RuntimeError("unchecked or extra proposal")
            if val["adopted"] and val["keys"] != parent["keys"]:
                raise RuntimeError("changed proposal")
        if (
            k in ("verified", "candidate", "triggered_candidate", "graph_both")
            and val["adopted"] != t["verified"]
        ):
            raise RuntimeError("invalid verification")
    if row["trigger"]["adopted"] and row["trigger"]["keys"] != row["reuse"]["keys"]:
        raise RuntimeError("trigger changed proposal")


class Capture:
    """Temporary reader input. Only public/synthetic text, no scores, answers or labels."""

    def __init__(self, stream):
        self.stream = stream
        self.docs = {}
        self.questions = []

    def observe(self, keys, rows):
        for key, row in zip(keys, rows, strict=True):
            text = row["memory"]["content"]
            if self.docs.setdefault(key, text) != text:
                raise RuntimeError("inconsistent evidence")

    def record(self, name, query, row):
        self.questions.append(
            dict(dataset=name, query=query, lists={a: row[a]["keys"] for a in ARMS})
        )

    def flush(self):
        # Use pairs to preserve integer keys in the short-fact corpus.
        self.stream.write(
            json.dumps(dict(docs=list(self.docs.items()), questions=self.questions))
            + "\n"
        )
        self.docs.clear()
        self.questions.clear()


def aggregate(rows, graph, name, timing):
    overall = summarize(rows, ARMS)
    for arm, v in overall.items():
        stats = [row[arm]["telemetry"] for row in rows]
        for k in ("retrieval_count", "inference_count", "verification_count"):
            if k in stats[0]:
                v[k] = sum(t[k] for t in stats)
        if "trigger_reason" in stats[0]:
            v["reasons"] = dict(Counter(t["trigger_reason"] for t in stats))
        if "inference_count" in stats[0]:
            v["scored_queries"] = sum(t["inference_count"] > 0 for t in stats)
        if name != "beam" and arm not in ("default", "selective"):
            v["classification"] = assess(rows, arm)
    return dict(
        graph=dict(graph),
        overall=overall,
        paired={f"{a} to {b}": compare(rows, a, b, timing) for a, b in PAIRS},
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in (
        "cache",
        "model",
        "verifier",
        "output",
        "locomo",
        "longmem",
        "additional",
        "beam",
        "trace",
    ):
        p.add_argument(
            "--" + key,
            type=Path,
            required=key in ("cache", "model", "verifier", "output"),
        )
    p.add_argument("--synthetic", action="store_true")
    p.add_argument("--beam-limit", choices=(10, 100), type=int, default=100)
    p.add_argument("--timing", type=int, default=0)
    args = p.parse_args()
    if not any((args.synthetic, args.locomo, args.longmem, args.additional, args.beam)):
        p.error("select an input")
    if args.timing < 0 or (
        args.timing and (args.longmem or args.additional or args.beam or args.trace)
    ):
        p.error("time only synthetic or original LoCoMo without capture")
    if args.beam and args.trace:
        p.error("BEAM has rubric labels only")

    def run(capture=None):
        return replay(
            args,
            inputs(args),
            ARMS,
            check,
            lambda rows, counts, k: aggregate(rows, counts, k, args.timing),
            capture=capture,
        )

    if args.trace:
        with gzip.open(args.trace, "xt") as stream:
            output = run(Capture(stream))
    else:
        output = run()
    args.output.write_text(json.dumps(output, indent=2) + "\n")
