"""Paired black-box HTTP retrieval on automatically linked corpora."""

import argparse
import hashlib
import json
import random
import time
from collections import Counter
from itertools import chain
from pathlib import Path
from statistics import mean

import beam
from fixture import CUTOFF
from live import embedder, percentile, write
from metrics import paired
from policies import fixtures, public_cases
from semantic_graph import semantic_graph
from stack import REVISION, stack

SELECT = {"expand_relations": "selective", "expand_similarity": "true"}
ARMS = {
    "default": {},
    "always": {"expand_relations": "true", "expand_similarity": "true"},
    "selective": SELECT,
    "advisory": {"evidence_check": "advisory"},
    "adaptive": {"evidence_check": "adaptive"},
    "combined": {**SELECT, "evidence_check": "adaptive"},
    "hard": {"evidence_check": "excerpt"},
}


def beam_case(path, limit):
    import pyarrow.parquet as pq

    if hashlib.sha256(path.read_bytes()).hexdigest() != beam.SHA:
        raise ValueError("unexpected BEAM data")
    row = pq.read_table(path).slice(0, 1).to_pylist()[0]
    c = beam.beam.normalize_conversation(row, tier="100K", conversation_idx=0)
    chunks = beam.beam.build_memory_chunks(c, run_id="controlled")
    docs = {d.key: d.content for d in chunks}
    if len(docs) != len(chunks) or len(c.questions) != 20:
        raise ValueError("invalid BEAM fixture")
    probes = [(q.question_type, q.question, q) for q in c.questions]
    yield "beam", docs, dict.fromkeys(docs, CUTOFF), CUTOFF, [], probes, limit


def link_corpus(call, ids, docs, vector, profile):
    if profile == "native":
        return call("/lab/semantic", {"ids": list(ids.values())})
    edges = semantic_graph(
        docs, vector, prune_hubs=profile == "mutual", min_cosine=0.65
    )
    incident = set()
    for a, b, kind, strength in edges:
        call(
            "/associate",
            dict(memory1_id=ids[a], memory2_id=ids[b], type=kind, strength=strength),
        )
        incident.update([a, b])
    return {"edges": len(edges), "incident": len(incident)}


def measure(
    call, params, inverse, arm, flags, dataset, gold, *, verifier=None, observe=None
):
    start = time.perf_counter()
    res = call("/recall", **params, **flags)
    elapsed = 1000 * (time.perf_counter() - start)
    rows = res["results"]
    keys = [inverse[r["id"]] for r in rows]
    if (
        len(keys) > params["limit"]
        or len(set(keys)) != len(keys)
        or len(keys) != res["count"]
    ):
        raise RuntimeError("limit, duplicate or count violation")
    for row in rows:
        for rel in row.get("relations", []):
            target = rel.get("memory") or {}
            if (target.get("content") or target.get("summary")) and target.get(
                "id"
            ) not in inverse:
                raise RuntimeError("foreign inline evidence")
    if observe is not None:
        observe(keys, rows)
    expansion = res.get("expansion", {})
    check = res.get("evidence_check", {})
    if check.get("unavailable") or check.get("mode") != flags.get("evidence_check"):
        raise RuntimeError("missing model or incompatible evidence mode")
    if flags.get("expand_similarity") and not expansion.get("similarity"):
        raise RuntimeError("missing semantic policy")
    if not flags.get("expand_relations") and expansion:
        raise RuntimeError("unrequested expansion")
    if flags.get("expand_relations") == "selective" and (
        expansion.get("mode") != "selective" or expansion["expanded_count"] > 1
    ):
        raise RuntimeError("invalid selective expansion")
    if dataset == "beam":
        hit = beam.beam.score_question(gold, res)["metrics"]["passed"]
    else:
        hit = set(gold) <= set(keys) if gold else not keys
    confidence = check.get("confidence")
    if (
        check.get("status") in ("supported", "weak")
        and arm != "hard"
        and not (confidence is not None and 0 <= confidence <= 1)
    ):
        raise RuntimeError("invalid confidence")
    return dict(
        hit=hit,
        verification_score=(
            verifier(params["query"], rows)
            if verifier and check.get("adopted")
            else None
        ),
        keys=keys,
        ms=elapsed,
        enabled=int(expansion.get("enabled", False)),
        candidates=expansion.get("candidate_count", 0),
        expanded=expansion.get("expanded_count", 0),
        chars=sum(len(r["memory"].get("content") or "") for r in rows),
        status=check.get("status", "unchecked"),
        confidence=confidence,
        attempted=check.get("attempted", False),
        adopted=check.get("adopted", False),
        telemetry={
            k: check[k]
            for k in (
                "retrieval_count",
                "inference_count",
                "verification_count",
                "verified",
                "verification_confidence",
                "initial_status",
                "trigger_reason",
            )
            if k in check
        },
    )


def validate(row):
    base = row["default"]["keys"]
    if "advisory" in row and base != row["advisory"]["keys"]:
        raise RuntimeError("advisory changed baseline")
    for arm, reference in [("adaptive", "default"), ("combined", "selective")]:
        if arm not in row:
            continue
        variant = row[arm]
        old = row[reference]["keys"]
        if variant["adopted"]:
            if (
                not variant["attempted"]
                or variant["status"] != "supported"
                or variant["keys"][:1] != old[:1]
            ):
                raise RuntimeError("invalid adoption")
        elif variant["keys"] != old:
            raise RuntimeError("unexpected reranking")


def summarize(rows, arms):
    reports = {}
    for arm in arms:
        runs = [r[arm] for r in rows]
        ms = [v["ms"] for v in runs]
        changed = sum(v["keys"] != r["default"]["keys"] for r, v in zip(rows, runs))
        reports[arm] = dict(
            n=len(rows),
            passed=sum(v["hit"] for v in runs),
            changed=changed,
            status=dict(Counter(v["status"] for v in runs)),
            **{
                key: sum(v[key] for v in runs)
                for key in ("enabled", "candidates", "expanded", "attempted", "adopted")
            },
            mean_chars=round(mean(v["chars"] for v in runs), 1),
            p50_ms=percentile(ms, 0.5),
            p95_ms=percentile(ms, 0.95),
        )
    return reports


def confidence_audit(rows):
    # Source coverage is a proxy for available evidence, not answer correctness.
    # This audit is only for the public positive and negative retrieval sets.
    bins = {}
    for row in rows:
        result = row["advisory"]
        confidence = result["confidence"]
        if confidence is None:
            continue
        band = min(3, int(confidence * 4))
        key = f"{band/4:.2f}-{(band+1)/4:.2f}"
        counts = bins.setdefault(key, Counter())
        counts["n"] += 1
        counts["covered"] += int(bool(row["positive"]) and result["hit"])
        counts["sum"] += confidence
    return {
        k: dict(n=v["n"], covered=v["covered"], mean=round(v["sum"] / v["n"], 4))
        for k, v in sorted(bins.items())
    }


def report(rows, arms, graph, *, audit=False):
    contrasts = [("default", b) for b in arms if b != "default"] + [
        ("always", "selective")
    ]
    if "combined" in arms:
        contrasts.append(("selective", "combined"))
    audit_results = {"advisory_bins": confidence_audit(rows)} if audit else {}
    return dict(
        **audit_results,
        graph=dict(graph),
        overall=summarize(rows, arms),
        categories={
            c: summarize([r for r in rows if r["category"] == c], arms)
            for c in sorted({r["category"] for r in rows})
        },
        paired={
            f"{a} to {b}": paired(
                *[{i: r[k]["hit"] for i, r in enumerate(rows)} for k in (a, b)]
            )
            for a, b in contrasts
        },
    )


def run(args):
    vector = embedder(args.cache)
    rng = random.Random(0)
    arms = ARMS
    if args.profile != "native":
        arms = {name: ARMS[name] for name in ("default", "always", "selective")}
        if args.audit:
            arms["advisory"] = ARMS["advisory"]
    cases = chain(
        (r for r in fixtures() if r[0] == "holdout" and args.synthetic),
        public_cases(args.locomo, args.longmem),
        beam_case(args.beam, args.beam_limit) if args.beam else (),
    )
    output = dict(
        embedding_revision=REVISION, profile=args.profile, arms=arms, results={}
    )
    with stack("semantic", args.cache, evidence_model=args.model) as call:
        previous = None
        for i, (name, docs, dates, cutoff, _, questions, k) in enumerate(cases):
            if previous != name:
                if previous:
                    output["results"][previous] = report(
                        data, arms, counts, audit=args.audit
                    )
                data = []
                counts = Counter()
                previous = name
            print(i, name, len(docs), len(questions), flush=True)
            scope = f"track-{i}"
            ids = write(call, vector, docs, dates, scope)
            stats = link_corpus(call, ids, docs, vector, args.profile)
            counts.update(stats)
            counts.update(documents=len(docs), corpora=1)
            counts["k"] = k
            inverse = {v: key for key, v in ids.items()}
            for cat, q, gold in questions:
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
                for arm in order:
                    row[arm] = measure(
                        call, params, inverse, arm, arms[arm], name, gold
                    )
                validate(row)
                data.append(row)
            if args.beam and name == "beam":
                break  # last corpus in the disposable namespace
            for mid in ids.values():
                call("/memory/" + mid, method="DELETE")
            health = call("/health")
            if health["memory_count"] != 0 or health["vector_count"] != 0:
                raise RuntimeError("cleanup failed")
        if previous:
            output["results"][previous] = report(data, arms, counts, audit=args.audit)
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("cache", "model", "output", "locomo", "longmem", "beam"):
        p.add_argument(
            "--" + key, type=Path, required=key in ("cache", "model", "output")
        )
    p.add_argument("--profile", choices=["native", "union", "mutual"], default="native")
    p.add_argument("--beam-limit", type=int, choices=[10, 100], default=100)
    p.add_argument("--synthetic", action="store_true")
    p.add_argument(
        "--audit",
        action="store_true",
        help="Include advisory confidence bins in a projection run",
    )
    args = p.parse_args()
    if args.audit and (args.profile == "native" or args.beam):
        p.error("--audit requires a projection run without BEAM")
    if not any((args.synthetic, args.longmem, args.locomo, args.beam)):
        p.error("select an input")
    args.output.write_text(json.dumps(run(args), indent=2) + "\n")
