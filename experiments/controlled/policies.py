"""Paired live comparisons. Defaults leave all recall policy flags unset."""

import argparse
import hashlib
import json
import random
import sys
import time
from collections import Counter
from itertools import chain
from pathlib import Path

from fixture import CUTOFF, DATES, DOCS, EDGES, QUERIES
from holdout import CASES, UNRELATED
from live import embedder, link, percentile, write
from longmemeval import SHA, history, select
from metrics import paired
from stack import REVISION, stack

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_index_eval import locomo_adapter

LOCOMO = "79fa87e90f04081343b8c8debecb80a9a6842b76a7aa537dc9fdf651ea698ff4"
ARMS = {
    "default": {},
    "always": {"expand_relations": "true"},
    "selective": {"expand_relations": "selective"},
    "evidence": {"evidence_check": "true"},
    "both": {"expand_relations": "selective", "evidence_check": "true"},
}


def fixtures():
    docs = {i: row[0] for i, row in enumerate(CASES)}
    probes = [
        (category, case[j], [i] if j != 3 else [])
        for i, case in enumerate(CASES)
        for j, category in enumerate(["literal", "paraphrase", "near-miss"], 1)
    ]
    probes.extend(("unrelated", q, []) for q in UNRELATED)
    yield "holdout", docs, dict.fromkeys(docs, CUTOFF), CUTOFF, [], probes, 5
    # Default expansion does not enforce tags. Keep the scope adversary in a separate test.
    docs = {key: v for key, v in DOCS.items() if key != "foreign"}
    yield "graph", docs, DATES, CUTOFF, [
        e for e in EDGES if "foreign" not in e
    ], QUERIES, 3

    # New transfer set: each record has a typed dependency and a generic shared hub.
    # No test-specific names or expected IDs are passed to either policy.
    docs = {
        "hub": "The shared directory lists all operating procedures and contact names."
    }
    probes = []
    edges = []
    for i, (project, process, person, channel) in enumerate(
        [
            ("Brass", "release review", "Nina Hall", "voicemail"),
            ("Pine", "cost estimate", "Chen Liu", "email"),
            ("Saffron", "customs filing", "Andy Cox", "pager"),
            ("Linen", "warranty claim", "Marta Diaz", "telephone"),
            ("Jet", "security audit", "Josef Novak", "text message"),
            ("Beryl", "equipment rental", "Salma Farah", "video call"),
            ("Tide", "supply order", "Milo Smith", "post"),
            ("Mint", "license renewal", "Bea Wong", "chat"),
        ]
    ):
        source, target = f"project-{i}", f"owner-{i}"
        docs[source] = f"The {project} team depends on the {process} procedure."
        docs[target] = f"{person} owns the {process} procedure and prefers {channel}."
        edges.extend([(source, target, "PART_OF"), (source, "hub", "RELATES_TO")])
        probes.extend(
            [
                (
                    "dependency",
                    f"Who owns the procedure that {project} depends on?",
                    [source, target],
                ),
                (
                    "contact",
                    f"How can I reach the owner of the procedure for {project}?",
                    [source, target],
                ),
                ("direct", f"How does {person} prefer to be contacted?", [target]),
                ("unsupported", f"When did {person} join the company?", []),
            ]
        )
    yield "transfer", docs, dict.fromkeys(docs, CUTOFF), CUTOFF, edges, probes, 3


def chronological_edges(docs):
    return [(a, b, "OCCURRED_BEFORE") for a, b in zip(docs, list(docs)[1:])]


def public_cases(locomo, longmem, *, turns=False, samples=locomo_adapter.SAMPLES):
    if locomo:
        if hashlib.sha256(locomo.read_bytes()).hexdigest() != LOCOMO:
            raise ValueError("unexpected LoCoMo data")
        # A one-character grouping budget starts a new record for every dialogue turn.
        rows, questions, _ = locomo_adapter.build(
            json.loads(locomo.read_bytes()),
            doc_chars=1 if turns else locomo_adapter.DOC_CHARS,
            samples=samples,
        )
        label = "locomo_turns" if turns else "locomo"
        for scope in samples:
            docs = {r["id"]: r["original_content"] for r in rows if r["scope"] == scope}
            probes = [
                (str(q["category"]), q["text"], q["expected"])
                for q in questions
                if q["scope"] == scope
            ]
            edges = chronological_edges(docs)
            yield label, docs, dict.fromkeys(docs, CUTOFF), CUTOFF, edges, probes, 5
    if longmem:
        if hashlib.sha256(longmem.read_bytes()).hexdigest() != SHA:
            raise ValueError("unexpected LongMemEval-S data")
        dataset = json.loads(longmem.read_bytes())
        for kind, cutoff, query, docs, dates, gold in select(dataset, 5):
            edges = chronological_edges(docs)
            yield "longmemeval", docs, dates, cutoff, edges, [(kind, query, gold)], 10

        yield from abstentions(dataset)


def abstentions(dataset):
    for r in dataset:
        if not r["question_id"].endswith("_abs"):
            continue
        eligible = history(r)
        if not eligible:
            continue
        cutoff, docs, dates = eligible
        if not docs:
            raise ValueError("empty history")
        edges = chronological_edges(docs)
        yield "longmemeval_abs", docs, dates, cutoff, edges, [
            (r["question_type"], r["question"], [])
        ], 10


def measure(call, params, inverse, arm, *, policies=ARMS):
    start = time.perf_counter()
    res = call("/recall", **params, **policies[arm])
    ms = 1000 * (time.perf_counter() - start)
    expansion = res.get("expansion", {})
    check = res.get("evidence_check", {}).get("status")
    if arm in ("selective", "both") and expansion.get("mode") != "selective":
        raise RuntimeError("selective policy unavailable")
    if arm in ("both", "evidence") and check not in {
        "abstained",
        "supported",
        "skipped",
        "inconclusive",
        "empty",
    }:
        raise RuntimeError("evidence policy unavailable")
    if (
        policies[arm].get("evidence_check") == "excerpt"
        and res["evidence_check"].get("mode") != "excerpt"
    ):
        raise RuntimeError("excerpt mode unavailable")
    if arm == "default" and (expansion or check):
        raise RuntimeError("unexpected policy in baseline")
    if arm == "always" and not expansion.get("enabled"):
        raise RuntimeError("unconditional expansion unavailable")
    keys = []
    for row in res["results"]:
        keys.append(inverse[row["id"]])
        for rel in row.get("relations", []):
            target = rel.get("memory") or {}
            if target.get("content") or target.get("summary"):
                if target.get("id") not in inverse:
                    raise RuntimeError("unscoped or stale inline evidence")
    if len(keys) > params["limit"] or len(set(keys)) != len(keys):
        raise RuntimeError("limit or duplicate violation")
    if check in {"abstained", "empty"} and (keys or res.get("entities")):
        raise RuntimeError("evidence on abstention")
    expanded = expansion.get("expanded_count", 0)
    if arm in ("selective", "both") and expanded > 1:
        raise RuntimeError("selective expansion exceeded one slot")
    return keys, ms, check, expanded


def summarize(rows):
    results = {}
    for name in ARMS:
        counts = Counter()
        times = []
        for row in rows:
            outcome = row[name]
            counts["n"] += 1
            counts["passed"] += int(outcome["pass"])
            counts["returned"] += outcome["count"]
            counts["expanded"] += outcome["expanded"]
            counts[outcome["status"] or "unchecked"] += 1
            times.append(outcome["ms"])
        results[name] = dict(
            counts, p50=percentile(times, 0.5), p95=percentile(times, 0.95)
        )
    return results


def report(rows):
    return dict(
        overall=summarize(rows),
        categories={
            key: summarize([r for r in rows if r["category"] == key])
            for key in sorted({r["category"] for r in rows})
        },
        paired={
            f"{a} to {b}": paired(
                *[{i: r[name]["pass"] for i, r in enumerate(rows)} for name in (a, b)]
            )
            for a, b in [
                ("default", "always"),
                ("default", "selective"),
                ("default", "evidence"),
                ("default", "both"),
                ("always", "selective"),
            ]
        },
    )


def run(args):
    policies = {name: dict(flags) for name, flags in ARMS.items()}
    if args.excerpt:
        for flags in policies.values():
            if "evidence_check" in flags:
                flags["evidence_check"] = "excerpt"
    vector = embedder(args.cache)
    rng = random.Random(0)
    data = {}
    with stack("cold", args.cache, evidence_model=args.model) as call:
        if args.turns_only:
            cases = public_cases(args.locomo, None, turns=True)
        else:
            cases = chain(fixtures(), public_cases(args.locomo, args.longmem))
        for i, (name, docs, dates, cutoff, edges, questions, k) in enumerate(cases):
            print(i, name, len(questions), flush=True)
            scope = f"policy-{i}"
            ids = write(
                call,
                vector,
                docs,
                dates,
                scope,
                stale="old" if name == "graph" else None,
            )
            link(call, ids, edges)
            inverse = {
                v: key for key, v in ids.items() if name != "graph" or key != "old"
            }
            for cat, q, gold in questions:
                params = dict(
                    query=q,
                    tags=scope,
                    tag_match="exact",
                    end=cutoff,
                    limit=k,
                    embedding=",".join(map(str, vector(q))),
                )
                row = {"category": cat}
                arms = list(ARMS)
                rng.shuffle(arms)
                for arm in arms:
                    keys, ms, status, added = measure(
                        call, params, inverse, arm, policies=policies
                    )
                    row[arm] = {
                        "pass": set(gold) <= set(keys) if gold else not keys,
                        "ms": ms,
                        "status": status,
                        "expanded": added,
                        "count": len(keys),
                    }
                data.setdefault(name, []).append(row)
            for mid in ids.values():
                call("/memory/" + mid, method="DELETE")
            health = call("/health")
            if health["memory_count"] != 0 or health["vector_count"] != 0:
                raise RuntimeError("cleanup failed")
    return dict(
        arms=policies,
        embedding_revision=REVISION,
        results={k: report(rows) for k, rows in data.items()},
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("cache", "model", "output", "locomo", "longmem"):
        p.add_argument(
            "--" + key, type=Path, required=key in ("cache", "model", "output")
        )
    p.add_argument(
        "--turns-only",
        action="store_true",
        help="Run the same LoCoMo probes with one memory per turn",
    )
    p.add_argument(
        "--excerpt",
        action="store_true",
        help="Use the experimental partial-context veto for both evidence arms",
    )
    args = p.parse_args()
    if args.turns_only and (not args.locomo or args.longmem):
        p.error("--turns-only requires --locomo and excludes --longmem")
    args.output.write_text(json.dumps(run(args), indent=2) + "\n")
