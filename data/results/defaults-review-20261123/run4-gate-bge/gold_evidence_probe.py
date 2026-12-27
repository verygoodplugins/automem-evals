#!/usr/bin/env python3
"""defrev run4-gate-bge: probe /recall directly for LoCoMo gold-evidence memories.

For each LoCoMo cat 1-4 question with gold evidence dialog IDs, issue the same
primary /recall the harness's recall_for_question issues (query + temporal
hints, tags [scope, conversation:X] tag_mode=all exact, auto_decompose /
expand_entities for multi-evidence questions). Two passes per question:
  - deep:  limit 50/75/100 (harness limits)  -> component distributions (M1)
  - top10: limit 10                          -> gold rank metrics (M2)
Writes one JSONL row per question.

Usage: gold_evidence_probe.py BASE_URL OUT_JSONL [--workers N]
Needs PYTHONPATH pointing at an automem worktree (for the harness helpers).
"""
import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import requests

from tests.benchmarks.test_locomo import LoCoMoConfig, LoCoMoEvaluator

DATA = "/Users/jgarturo/Projects/OpenAI/automem/tests/benchmarks/locomo/data/locomo10.json"
SCOPE_PREFIX = "defrev-bge"
COMP_KEYS = ("vector", "keyword", "metadata", "exact", "evidence", "importance",
             "recency", "tag", "confidence", "relevance_gated")


def split_ev(ev):
    out = []
    for e in ev or []:
        for part in re.split(r"[;,\s]+", str(e)):
            part = part.strip()
            if part:
                out.append(part)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base_url")
    ap.add_argument("out")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--qdrant", default="http://127.0.0.1:6430")
    ap.add_argument("--passes", default="deep,top10")
    ap.add_argument("--shuffle-seed", type=int, default=None)
    args = ap.parse_args()

    cfg = LoCoMoConfig(base_url=args.base_url, api_token="test-token", scope_prefix=SCOPE_PREFIX)
    cfg.data_file = DATA
    ev = LoCoMoEvaluator(cfg)
    headers = {"Authorization": "Bearer test-token"}
    data = json.load(open(DATA))

    # id -> dialog_id map from Qdrant payloads (/recall is clamped to RECALL_MAX_LIMIT=100)
    id2dia = {}
    offset = None
    while True:
        body = {"limit": 1000, "with_payload": ["metadata", "tags"], "with_vector": False}
        if offset:
            body["offset"] = offset
        r = requests.post(f"{args.qdrant}/collections/memories/points/scroll", json=body, timeout=60)
        r.raise_for_status()
        res = r.json()["result"]
        for pt in res["points"]:
            id2dia[str(pt["id"])] = (pt["payload"].get("metadata") or {}).get("dialog_id")
        offset = res.get("next_page_offset")
        if not offset:
            break
    print(f"id map: {len(id2dia)} memories", file=sys.stderr)

    jobs = []
    for conv in data:
        sid = conv["sample_id"]
        for qi, qa in enumerate(conv["qa"]):
            cat = qa.get("category")
            gold = split_ev(qa.get("evidence"))
            if cat not in (1, 2, 3, 4) or not gold:
                continue
            jobs.append((sid, qi, qa, cat, gold))

    if args.shuffle_seed is not None:
        import random
        random.Random(args.shuffle_seed).shuffle(jobs)

    def run(job):
        sid, qi, qa, cat, gold = job
        q = qa["question"]
        is_multi = len(qa.get("evidence") or []) > 1
        is_temp = ev.is_temporal_question(q)
        deep_limit = 100 if is_multi else (75 if is_temp else 50)
        query = q
        if is_temp:
            hints = ev.extract_temporal_hints(q)
            if hints:
                query = f"{q} {' '.join(hints)}"
        base = {"query": query, "tags": [f"{SCOPE_PREFIX}:{sid}", f"conversation:{sid}"],
                "tag_mode": "all", "tag_match": "exact"}
        if is_multi:
            base["auto_decompose"] = "true"
            base["expand_entities"] = "true"
        out = {"sid": sid, "qi": qi, "cat": cat, "question": q, "query": query,
               "gold": gold, "multi": is_multi, "deep_limit": deep_limit}
        for name, lim in (("deep", deep_limit), ("top10", 10)):
            if name not in args.passes.split(","):
                continue
            r = requests.get(f"{args.base_url}/recall", headers=headers, timeout=120,
                             params={**base, "limit": lim})
            r.raise_for_status()
            rows = []
            for rank, it in enumerate(r.json().get("results", []), 1):
                m = it.get("memory") or it
                dia = (m.get("metadata") or {}).get("dialog_id")
                deduped = [id2dia.get(x) for x in (it.get("deduped_from") or []) if x != m.get("id")]
                sc = it.get("score_components") or {}
                rows.append({"rank": rank, "id": m.get("id"), "dia": dia,
                             "deduped_dias": [d for d in deduped if d],
                             "score": it.get("final_score", it.get("score")),
                             "match_type": it.get("match_type"),
                             "c": {k: sc.get(k) for k in COMP_KEYS}})
            out[name] = rows
        return out

    with ThreadPoolExecutor(args.workers) as pool, open(args.out, "w") as fh:
        for i, row in enumerate(pool.map(run, jobs), 1):
            fh.write(json.dumps(row) + "\n")
            if i % 200 == 0:
                print(f"{i}/{len(jobs)}", file=sys.stderr)
    print(f"done {len(jobs)} questions", file=sys.stderr)


if __name__ == "__main__":
    main()
