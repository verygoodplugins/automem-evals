"""Small real-store diagnostics with generated synthetic evidence and a deterministic reader."""

import argparse
import json
import re
from pathlib import Path
from time import perf_counter

from fixture import CUTOFF, DOCS, QUERIES
from lifecycle import action_score, compound_trial, dependency_trial, exact_id
from live import embedder, percentile, recall, write
from metrics import chunks
from stack import stack


def seed(call, vector, scope, docs):
    return write(
        call, vector, docs, {k: "2024-01-01T00:00:00+00:00" for k in docs}, scope
    )


def chunk_trial(call, vector):
    # Distractors are shared by all arms. Each parent has a unique, queryable detail.
    parents = {}
    for i, (key, text) in enumerate(DOCS.items()):
        if key in {"foreign", "old"}:
            continue
        lead = (
            f"Record {i} describes the archive review by the company operations team."
        )
        filler = "The office reviews the open questions at monthly team meetings and distributes the minutes."
        parents[key] = f"{lead} {filler} {filler} {text} {filler}"
    out = {}
    for mode in ("parent", "window", "sentence", "combined"):
        docs = {}
        for number, (key, text) in enumerate(parents.items()):
            segments = (
                []
                if mode == "parent"
                else chunks(text, "window" if mode == "window" else "sentence")
            )
            if mode in ("parent", "combined"):
                segments.insert(0, text)
            for i, segment in enumerate(segments):
                docs[f"{key}:{i}"] = f"Record {number}. {segment}"
        start = perf_counter()
        ids = seed(call, vector, mode, docs)
        write_ms = 1000 * (perf_counter() - start)
        latencies = []
        complete = negatives = 0
        for category, q, gold in QUERIES:
            candidates, ms = recall(call, vector, q, ids, mode, CUTOFF, 20)
            latencies.append(ms)
            keys = list(dict.fromkeys(k.split(":")[0] for k in candidates))[:3]
            if gold:
                complete += int(set(gold) <= set(keys))
            else:
                negatives += int(bool(keys))
        # Invalidate every child of one parent and verify no orphan is returned.
        keep = {}
        for key, mid in ids.items():
            if key.startswith("opal:"):
                call("/memory/" + mid, method="DELETE")
            else:
                keep[key] = mid
        recall(call, vector, DOCS["opal"], keep, mode, CUTOFF, 100)
        out[mode] = dict(
            complete=complete,
            nonempty_negatives=negatives,
            records=len(ids),
            vector_bytes=len(ids) * 384 * 4,
            write_ms=round(write_ms, 2),
            p50=percentile(latencies, 0.5),
            p95=percentile(latencies, 0.95),
        )
    return out


def action_trial(call, vector):
    # Counterfactual worlds use identical queries and private evidence scopes.
    outputs = {k: [] for k in ("none", "full", "oracle", "automem", "raw")}
    from live import raw_rank

    for i, subject in enumerate(["Opal", "Pebble", "Harbor", "Shard"]):
        q = f"Route the delivery for {subject}. Which depot should receive it?"
        pair = {k: [] for k in outputs}
        for j, depot in enumerate(["Oslo", "Lima"]):
            scope = f"action-{i}-{j}"
            docs = {
                "other": f"Default depot for all other customers: Paris.",
                "noise": f"{subject} uses a courier for delivery.",
                "fact": f"The assigned depot for {subject} is {depot}.",
            }
            ids = seed(call, vector, scope, docs)
            ranked, _ = recall(call, vector, q, ids, scope, CUTOFF, 2)
            for arm, order in {
                "none": [],
                "full": list(docs),
                "oracle": ["fact"],
                "automem": list(ranked),
                "raw": list(raw_rank(q, docs, vector))[:2],
            }.items():
                m = re.search(
                    r"assigned depot for " + subject + r" is (\w+)",
                    " ".join(docs[k] for k in order),
                )
                value = m[1] if m else None
                pair[arm].append(
                    dict(
                        target="fact",
                        returned=order,
                        read=value,
                        fact=depot,
                        call={"route": value} if value else None,
                        expected_call={"route": depot},
                    )
                )
        for arm in pair:
            outputs[arm].append(pair[arm])
    return {k: action_score(v) for k, v in outputs.items()}


def identifier_trial(call, vector):
    docs = {
        "short": "Ticket TKT-100 assigned.",
        "long": "Ticket TKT-1000 assigned.",
        "accent": "Zürich Prüfnummer ZK-922.",
        "han": "上海 项目 部署 时间 星期五",
    }
    ids = seed(call, vector, "identifier", docs)
    tally = {"substring": 0, "exact": 0}
    for query, key in [
        ("TKT-100", "short"),
        ("TKT-1000", "long"),
        ("Zu\u0308rich", "accent"),
        ("上海", "han"),
    ]:
        rows, _ = recall(call, vector, query, ids, "identifier", CUTOFF, 4)
        tally["substring"] += int(
            {k for k in rows if query.lower() in docs[k].lower()} == {key}
        )
        tally["exact"] += int({k for k in rows if exact_id(query, docs[k])} == {key})
    return tally


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    vector = embedder(args.cache)
    with stack("cold", args.cache) as call:
        result = dict(
            chunks=chunk_trial(call, vector),
            actions=action_trial(call, vector),
            identifiers=identifier_trial(call, vector),
            structured_updates=compound_trial(),
            dependency=dependency_trial(),
        )
    args.output.write_text(json.dumps(result, indent=2) + "\n")
