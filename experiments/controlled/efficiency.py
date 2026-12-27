"""Paired comparisons of adaptive retrieval cost and independent verification."""

import argparse
import json
import os
import random
import sys
from collections import Counter
from itertools import chain
from pathlib import Path
from statistics import median

from tracks import (
    ARMS as PREVIOUS,
    SELECT,
    beam_case,
    link_corpus,
    measure,
    summarize,
    validate,
)
from live import embedder, write
from metrics import paired
from policies import fixtures, public_cases
from stack import REVISION, stack

ARMS = {
    **{
        key: PREVIOUS[key]
        for key in ("default", "selective", "advisory", "adaptive", "combined")
    },
    "independent": {"evidence_check": "independent"},
    "fast": {"evidence_check": "fast"},
    "verified": {"evidence_check": "verified"},
    "graph_fast": {**SELECT, "evidence_check": "fast"},
    "graph_verified": {**SELECT, "evidence_check": "verified"},
}
REUSE = {"evidence_check": "reuse"}
CONTRASTS = [
    ("default", "adaptive"),
    ("default", "combined"),
    ("default", "fast"),
    ("default", "verified"),
    ("default", "graph_fast"),
    ("default", "graph_verified"),
    ("adaptive", "fast"),
    ("combined", "graph_fast"),
    ("adaptive", "verified"),
    ("combined", "graph_verified"),
    ("fast", "verified"),
    ("graph_fast", "graph_verified"),
    ("advisory", "independent"),
]


def validate_fast(row):
    validate(row)
    if row["independent"]["keys"] != row["default"]["keys"]:
        raise RuntimeError("standalone verifier modified results")
    for key in ("independent", "fast", "verified", "graph_fast", "graph_verified"):
        result = row[key]
        t = result["telemetry"]
        if t["retrieval_count"] != 1 or t["verification_count"] not in (0, 1):
            raise RuntimeError("unexpected extra search or verification")
        if result["status"] not in (
            "weak",
            "supported",
            "skipped",
            "inconclusive",
            "empty",
        ):
            raise RuntimeError("missing evidence status")
        if key == "independent":
            if (
                result["status"] in ("weak", "supported")
                and t["verification_count"] != 1
            ):
                raise RuntimeError("standalone score without verification")
            continue
        base = row["selective" if key.startswith("graph_") else "default"]["keys"]
        if result["adopted"]:
            if (
                not result["attempted"]
                or result["keys"][:1] != base[:1]
                or result["status"] != "supported"
            ):
                raise RuntimeError("invalid adaptive change")
        elif base != result["keys"]:
            raise RuntimeError("unapproved change")
        if key.endswith("verified"):
            fast = row[key.replace("verified", "fast")]
            if t["verification_count"] != int(fast["adopted"]):
                raise RuntimeError("verifier must check exactly the proposed adoptions")
            if result["adopted"] and (
                not t["verified"] or result["keys"] != fast["keys"]
            ):
                raise RuntimeError("unverified substitution")


def validate_reuse(row):
    check = row["reuse"]
    telemetry = check["telemetry"]
    if telemetry["retrieval_count"] != 1 or telemetry["verification_count"]:
        raise RuntimeError("unexpected extra search or verification")
    if telemetry["initial_status"] != row["adaptive"]["telemetry"]["initial_status"]:
        raise RuntimeError("primary assessment changed")
    validate({"adaptive": check, "default": row["default"]})


def assess(rows, arm):
    """Report support classification separately from retrieval. Never assign a label to skipped items."""
    counts = Counter()
    for r in rows:
        result = r[arm]
        if result["status"] not in ("weak", "supported"):
            counts["unscored"] += 1
            continue
        covered = r["positive"] and result["hit"]
        counts[("covered" if covered else "uncovered") + "_" + result["status"]] += 1
    return dict(counts)


def compare(rows, a, b, timing):
    deltas = [r[b]["ms"] - r[a]["ms"] for r in rows]
    result = dict(
        median_delta_ms=round(median(deltas), 3), faster=sum(d < 0 for d in deltas)
    )
    if not timing:
        result.update(
            paired(*[{i: r[k]["hit"] for i, r in enumerate(rows)} for k in (a, b)])
        )
    return result


def report(rows, graph, timing, beam):
    arms = [k for k in rows[0] if k in ARMS or k == "reuse"]
    contrasts = [(a, b) for a, b in CONTRASTS if a in arms and b in arms]
    if "reuse" in arms:
        contrasts.extend(
            [("default", "reuse"), ("adaptive", "reuse"), ("fast", "reuse")]
        )
    overall = summarize(rows, arms)
    for name, result in overall.items():
        if not beam and name not in ("default", "selective"):
            result["classification"] = assess(rows, name)
        for key in ("retrieval_count", "inference_count", "verification_count"):
            if key in rows[0][name]["telemetry"]:
                result[key] = sum(r[name]["telemetry"][key] for r in rows)
    return dict(
        graph=dict(graph),
        overall=overall,
        paired={f"{a} to {b}": compare(rows, a, b, timing) for a, b in contrasts},
        model_agreement=(
            dict(
                Counter(
                    f'{r["advisory"]["status"]} to {r["independent"]["status"]}'
                    for r in rows
                )
            )
            if "advisory" in arms
            else {}
        ),
        by_category={
            cat: {
                key: sum(r[key]["hit"] for r in rows if r["category"] == cat)
                for key in arms
            }
            for cat in sorted({r["category"] for r in rows})
        },
    )


def spaced_sample(questions, count=12):
    """Evenly spaced, fixed before examining outputs. Repeat on the same stores."""
    if len(questions) < count:
        raise ValueError("insufficient questions for a distinct sample")
    return [questions[i * len(questions) // count] for i in range(count)]


def additional_cases(path):
    if path:
        for _, docs, dates, cutoff, edges, questions, k in public_cases(
            path, None, samples=("conv-41", "conv-42")
        ):
            yield "locomo_new", docs, dates, cutoff, edges, spaced_sample(
                questions, 24
            ), k


def audit_report(rows, graph):
    """Filter the older adaptive proposals offline, independently of the shorter windows."""
    output = {"graph": dict(graph), "n": len(rows), "policies": {}}
    for arm, base in (("adaptive", "default"), ("combined", "selective")):
        counts = Counter()
        for row in rows:
            before, after = row[base], row[arm]
            counts["before"] += before["hit"]
            counts["after"] += after["hit"]
            kept = before
            if after["adopted"]:
                score = after["verification_score"]
                if score is None or not 0 <= score <= 1:
                    raise RuntimeError("no valid verifier score for an adoption")
                if score > 0.5:
                    kept = after
                outcome = "gain" if after["hit"] else "loss"
                if not row["positive"]:
                    outcome = "negative_promotion"
                elif before["hit"] == after["hit"]:
                    outcome = "unchanged"
                decision = "accepted" if kept is after else "rejected"
                counts[f"{decision}_{outcome}"] += 1
                counts["adopted"] += 1
            counts["after_verification"] += kept["hit"]
        output["policies"][arm] = dict(counts)
    return output


def run(args):
    verify = None
    arms = ARMS
    if args.reuse:
        arms = {k: ARMS[k] for k in ("default", "adaptive", "fast")}
        arms["reuse"] = REUSE
    elif args.timing:
        arms = {**ARMS, "reuse": REUSE}
    if args.audit:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "automem"))
        from automem.search.evidence_verifier import verify

        os.environ["AUTOMEM_VERIFIER_MODEL_DIR"] = str(args.verifier.resolve())
        arms = {k: ARMS[k] for k in ("default", "selective", "adaptive", "combined")}

    def aggregate(data, counts, previous):
        return (
            audit_report(data, counts)
            if args.audit
            else report(data, counts, args.timing, previous == "beam")
        )

    def check(row):
        if "reuse" in row:
            validate_reuse(row)
        if args.audit or args.reuse:
            validate(row)
        else:
            validate_fast(row)

    cases = inputs(args)
    if args.audit:
        # Keep the original corpus numbers when skipping the split with no adoptions.
        cases = ((i, case) for i, case in cases if case[0] != "longmemeval")
    return replay(args, cases, arms, check, aggregate, verify=verify)


def inputs(args):
    cases = chain(
        (r for r in fixtures() if r[0] == "holdout" and args.synthetic),
        public_cases(args.locomo, args.longmem),
        additional_cases(args.additional),
        beam_case(args.beam, args.beam_limit) if args.beam else (),
    )
    return enumerate(cases)


def replay(args, cases, arms, check, aggregate, *, verify=None, capture=None):
    """Run interleaved arms on shared, isolated corpora. Hooks run outside HTTP timers."""
    vector = embedder(args.cache)
    rng = random.Random(0)
    output = dict(
        embedding_revision=REVISION, arms=arms, timing_repeats=args.timing, results={}
    )
    with stack(
        "semantic", args.cache, evidence_model=args.model, verifier_model=args.verifier
    ) as call:
        previous = None
        for i, (name, docs, dates, cutoff, _, questions, k) in cases:
            if previous != name:
                if previous:
                    output["results"][previous] = aggregate(data, counts, previous)
                data = []
                counts = Counter()
                previous = name
            print(i, name, len(docs), len(questions), flush=True)
            scope = f"efficiency-{i}"
            ids = write(call, vector, docs, dates, scope)
            counts.update(link_corpus(call, ids, docs, vector, "native"))
            counts.update(documents=len(docs), corpora=1)
            counts["k"] = k
            inverse = {v: key for key, v in ids.items()}
            if args.timing:
                questions = spaced_sample(questions)
            for repeat in range(args.timing or 1):
                for j, (cat, q, gold) in enumerate(questions):
                    params = dict(
                        query=q,
                        tags=scope,
                        tag_match="exact",
                        end=cutoff,
                        limit=k,
                        embedding=",".join(map(str, vector(q))),
                    )
                    row = {"category": cat, "positive": bool(gold)}
                    order = list(arms)
                    rng.shuffle(order)
                    if args.timing and not j and not repeat:
                        for arm in order:
                            measure(call, params, inverse, arm, arms[arm], name, gold)
                    for arm in order:
                        row[arm] = measure(
                            call,
                            params,
                            inverse,
                            arm,
                            arms[arm],
                            name,
                            gold,
                            verifier=verify,
                            observe=capture.observe if capture else None,
                        )
                    check(row)
                    if capture:
                        capture.record(name, q, row)
                    data.append(row)
                    if j % 20 == 19:
                        print(" measured", j + 1, flush=True)
            if capture:
                capture.flush()
            if name == "beam":
                break
            for mid in ids.values():
                call("/memory/" + mid, method="DELETE")
            health = call("/health")
            if health["memory_count"] != 0 or health["vector_count"] != 0:
                raise RuntimeError("cleanup failed")
        if previous:
            output["results"][previous] = aggregate(data, counts, previous)
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in (
        "cache",
        "model",
        "verifier",
        "output",
        "locomo",
        "additional",
        "longmem",
        "beam",
    ):
        p.add_argument(
            "--" + key,
            type=Path,
            required=key in ("cache", "model", "verifier", "output"),
        )
    p.add_argument("--synthetic", action="store_true")
    p.add_argument("--beam-limit", choices=[10, 100], type=int, default=100)
    p.add_argument(
        "--timing",
        type=int,
        default=0,
        help="warm repetitions of 12 fixed questions per corpus, no significance test",
    )
    p.add_argument(
        "--audit",
        action="store_true",
        help="recheck prior wider retries on LoCoMo and unanswerable LongMemEval-S",
    )
    p.add_argument(
        "--reuse",
        action="store_true",
        help="compare cached candidates with full-size windows",
    )
    args = p.parse_args()
    if args.reuse and (args.audit or args.timing or args.beam):
        p.error("reuse requires a separate quality run on source coverage sets")
    if args.audit and (args.timing or args.additional or args.beam or args.synthetic):
        p.error("audit supports only --locomo and --longmem")
    if args.timing < 0 or (
        args.timing and (args.longmem or args.beam or args.additional)
    ):
        p.error("timing mode supports LoCoMo and synthetic corpora only")
    if not any((args.synthetic, args.longmem, args.locomo, args.beam, args.additional)):
        p.error("select an input")
    args.output.write_text(json.dumps(run(args), indent=2) + "\n")
