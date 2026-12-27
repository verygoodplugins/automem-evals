#!/usr/bin/env python3
"""Paired comparison of two beam_retrieval_eval.py results.json files.

Source-chat MRR@10 / hit@5 are computed from the runner's top-10 IDs, mapping each
memory ID to its chunk's source_chat_ids via the run manifest. Usage:
  compare_arms.py MANIFEST BASE_RESULTS ARM_RESULTS [--seed 0] [--n 10000] [--json OUT]
"""
import argparse, json, random, math

def load_map(manifest):
    m = json.load(open(manifest))
    out = {}
    for conv in m["conversations"]:
        for ch in conv["chunks"]:
            out[ch["memory_id"]] = set(ch.get("source_chat_ids") or [])
    return out

def per_q(results, mid2src):
    d = json.load(open(results))
    rows = {}
    for e in d["evaluations"]:
        exp = set(e.get("source_chat_ids") or [])
        top = e["retrieval"]["top_ids"][:10]
        rr = None; h5 = None
        if exp:
            rr = 0.0
            for i, mid in enumerate(top):
                if mid2src.get(mid, set()) & exp:
                    rr = 1.0 / (i + 1); break
            h5 = 1.0 if any(mid2src.get(mid, set()) & exp for mid in top[:5]) else 0.0
        rows[e["question_id"]] = dict(rr=rr, h5=h5, proxy=e["metrics"]["proxy_score"],
                                      passed=bool(e["metrics"]["passed"]), top=top)
    return rows

def boot(deltas, n, seed):
    rnd = random.Random(seed); k = len(deltas); means = []
    for _ in range(n):
        s = 0.0
        for _ in range(k):
            s += deltas[rnd.randrange(k)]
        means.append(s / k)
    means.sort()
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]

def sign_p(b, w):
    n = b + w
    if n == 0: return 1.0
    k = min(b, w)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest"); ap.add_argument("base"); ap.add_argument("arm")
    ap.add_argument("--seed", type=int, default=0); ap.add_argument("--n", type=int, default=10000)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    mp = load_map(a.manifest)
    A = per_q(a.base, mp); B = per_q(a.arm, mp)
    qids = sorted(set(A) & set(B))
    assert len(qids) == len(A) == len(B), (len(A), len(B), len(qids))
    src = [q for q in qids if A[q]["rr"] is not None]
    d_rr = [B[q]["rr"] - A[q]["rr"] for q in src]
    d_px = [B[q]["proxy"] - A[q]["proxy"] for q in qids]
    better = sum(1 for x in d_rr if x > 1e-12); worse = sum(1 for x in d_rr if x < -1e-12)
    lo, hi = boot(d_rr, a.n, a.seed) if any(d_rr) else (0.0, 0.0)
    plo, phi = boot(d_px, a.n, a.seed) if any(d_px) else (0.0, 0.0)
    res = dict(
        n_questions=len(qids), n_source=len(src),
        pass_base=sum(A[q]["passed"] for q in qids) / len(qids),
        pass_arm=sum(B[q]["passed"] for q in qids) / len(qids),
        pass_gained=sum(1 for q in qids if B[q]["passed"] and not A[q]["passed"]),
        pass_lost=sum(1 for q in qids if A[q]["passed"] and not B[q]["passed"]),
        proxy_delta=sum(d_px) / len(d_px), proxy_ci=[plo, phi],
        mrr_base=sum(A[q]["rr"] for q in src) / len(src), mrr_arm=sum(B[q]["rr"] for q in src) / len(src),
        mrr_delta=sum(d_rr) / len(d_rr), mrr_ci=[lo, hi],
        hit5_base=sum(A[q]["h5"] for q in src) / len(src), hit5_arm=sum(B[q]["h5"] for q in src) / len(src),
        hit5_gained=sum(1 for q in src if B[q]["h5"] > A[q]["h5"]), hit5_lost=sum(1 for q in src if B[q]["h5"] < A[q]["h5"]),
        better=better, worse=worse, sign_p=sign_p(better, worse),
        lists_changed=sum(1 for q in qids if A[q]["top"] != B[q]["top"]),
        changed_better=[q for q in src if B[q]["rr"] > A[q]["rr"]],
        changed_worse=[q for q in src if B[q]["rr"] < A[q]["rr"]],
    )
    print(json.dumps({k: v for k, v in res.items() if not k.startswith("changed_")}, indent=1))
    if a.json:
        json.dump(res, open(a.json, "w"), indent=1)

if __name__ == "__main__":
    main()
