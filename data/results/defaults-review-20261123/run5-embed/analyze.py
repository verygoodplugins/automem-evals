#!/usr/bin/env python3
"""Paired analysis for run5-embed: arm A (baseline) vs arm B, BEAM retrieval proxy.

MRR@10 / hit@5 / hit@10 come from each question's top-10 memory IDs mapped to
source_chat_ids via that arm's own manifest (memory IDs differ between stores).
Denominator: non-abstention questions with at least one source_chat_id.
Pairs by question_id. Bootstrap: 10,000 resamples over questions, seed 20261123.

Usage: analyze.py A_results A_manifest B_results B_manifest [label_a label_b]
"""

import json
import random
import statistics
import sys
from collections import defaultdict


def load(res_path, man_path):
    res = json.load(open(res_path))
    man = json.load(open(man_path))
    id2src, id2key = {}, {}
    for conv in man["conversations"]:
        for ch in conv["chunks"]:
            id2src[ch["memory_id"]] = set(ch.get("source_chat_ids") or [])
            id2key[ch["memory_id"]] = ch["key"]
    rows = {}
    for e in res["evaluations"]:
        exp = set(e.get("source_chat_ids") or [])
        top = e["retrieval"]["top_ids"][:10]
        rank = None
        if exp and e["question_type"] != "abstention":
            for i, mid in enumerate(top, 1):
                if id2src.get(mid, set()) & exp:
                    rank = i
                    break
        rows[e["question_id"]] = {
            "type": e["question_type"],
            "conv": e.get("conversation_tag"),
            "scored_src": bool(exp) and e["question_type"] != "abstention",
            "mrr": (1.0 / rank) if rank else 0.0,
            "hit5": bool(rank and rank <= 5),
            "hit10": bool(rank and rank <= 10),
            "passed": bool(e["metrics"]["passed"]),
            "proxy": float(e["metrics"]["proxy_score"]),
            "src_hit50": e["metrics"]["source_chat_hit"],
            "keys": [id2key.get(m, m) for m in top],
            "lat": e.get("latency_ms"),
        }
    return rows


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    f = int(k)
    c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def boot(diffs, n=10000, seed=20261123):
    rnd = random.Random(seed)
    m = len(diffs)
    if m == 0:
        return (None, None)
    means = []
    for _ in range(n):
        s = 0.0
        for _ in range(m):
            s += diffs[rnd.randrange(m)]
        means.append(s / m)
    means.sort()
    return (means[int(0.025 * n)], means[int(0.975 * n) - 1])


def main():
    a = load(sys.argv[1], sys.argv[2])
    b = load(sys.argv[3], sys.argv[4])
    la = sys.argv[5] if len(sys.argv) > 5 else "A"
    lb = sys.argv[6] if len(sys.argv) > 6 else "B"
    qids = sorted(set(a) & set(b))
    src = [q for q in qids if a[q]["scored_src"]]
    out = {"n_questions": len(qids), "n_source_scored": len(src), "labels": [la, lb]}

    def mean(rows, key, qs):
        return statistics.mean(float(rows[q][key]) for q in qs) if qs else None

    for lbl, r in ((la, a), (lb, b)):
        lats = [r[q]["lat"] for q in qids if r[q]["lat"] is not None]
        out[lbl] = {
            "pass_rate": mean(r, "passed", qids),
            "mean_proxy": mean(r, "proxy", qids),
            "src_hit50": mean(r, "src_hit50", src),
            "mrr10": mean(r, "mrr", src),
            "hit5": mean(r, "hit5", src),
            "hit10": mean(r, "hit10", src),
            "lat_median_ms": statistics.median(lats) if lats else None,
            "lat_p90_ms": pct(lats, 0.9),
        }
    d_mrr = [b[q]["mrr"] - a[q]["mrr"] for q in src]
    d_pass = [float(b[q]["passed"]) - float(a[q]["passed"]) for q in qids]
    d_proxy = [b[q]["proxy"] - a[q]["proxy"] for q in qids]
    d_h5 = [float(b[q]["hit5"]) - float(a[q]["hit5"]) for q in src]
    out["paired"] = {
        "mrr10_diff": statistics.mean(d_mrr) if d_mrr else None,
        "mrr10_ci95": boot(d_mrr),
        "pass_diff": statistics.mean(d_pass),
        "pass_ci95": boot(d_pass),
        "proxy_diff": statistics.mean(d_proxy),
        "proxy_ci95": boot(d_proxy),
        "hit5_diff": statistics.mean(d_h5) if d_h5 else None,
        "hit5_ci95": boot(d_h5),
        "better_mrr": sum(1 for x in d_mrr if x > 1e-12),
        "worse_mrr": sum(1 for x in d_mrr if x < -1e-12),
        "pass_gained": sum(1 for x in d_pass if x > 0),
        "pass_lost": sum(1 for x in d_pass if x < 0),
        "lists_changed_top10_by_chunk_key": sum(1 for q in qids if a[q]["keys"] != b[q]["keys"]),
    }
    per_conv = defaultdict(list)
    for q in src:
        per_conv[a[q]["conv"]].append(b[q]["mrr"] - a[q]["mrr"])
    out["per_conversation_mrr10_diff"] = {
        k: {"n": len(v), "diff": round(statistics.mean(v), 4)} for k, v in sorted(per_conv.items())
    }
    per_type = defaultdict(list)
    for q in src:
        per_type[a[q]["type"]].append(b[q]["mrr"] - a[q]["mrr"])
    out["per_type_mrr10_diff"] = {
        k: {"n": len(v), "diff": round(statistics.mean(v), 4)} for k, v in sorted(per_type.items())
    }
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
