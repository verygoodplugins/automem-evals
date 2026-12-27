#!/usr/bin/env python3
"""defrev run4-gate-bge analysis. Usage: analyze.py RESULTS_DIR > analysis.md"""
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path

R = Path(sys.argv[1])


def load(name):
    p = R / name
    if not p.exists():
        return None
    d = {(row["sid"], row["qi"]): row for row in map(json.loads, p.open())}
    for row in d.values():  # probe stored memory.id (absent); dialog_id is unique per conversation
        for name in ("deep", "top10"):
            for r in row.get(name, []):
                r["id"] = r.get("id") or r["dia"]
    return d


def pct(vals, q):
    if not vals:
        return float("nan")
    s = sorted(vals)
    k = (len(s) - 1) * q
    f, c = math.floor(k), math.ceil(k)
    return s[f] if f == c else s[f] + (s[c] - s[f]) * (k - f)


def dist_line(label, vals):
    n = len(vals)
    if not n:
        return f"| {label} | 0 | | | | | | | | |"
    lt = lambda t: f"{100 * sum(v < t for v in vals) / n:.2f}% ({sum(v < t for v in vals)})"
    return (f"| {label} | {n} | {min(vals):.3f} | {pct(vals, .05):.3f} | {pct(vals, .10):.3f} | "
            f"{pct(vals, .25):.3f} | {pct(vals, .5):.3f} | {lt(0.40)} | {lt(0.30)} | {lt(0.20)} |")


HDR = ("| set | n | min | p5 | p10 | p25 | median | <0.40 | <0.30 | <0.20 |\n"
       "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")


def is_gold(row, gold):
    return row["dia"] in gold or any(d in gold for d in row.get("deduped_dias") or [])


def first_gold_rank(q):
    gold = set(q["gold"])
    for r in q["top10"]:
        if is_gold(r, gold):
            return r["rank"]
    return None


def sign_test(up, down):
    n = up + down
    if n == 0:
        return 1.0
    k = min(up, down)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def main():
    g0 = load("probe-gate0-top10.jsonl")
    deep = load("probe-gate0-deep.jsonl") or {}
    for k, q in deep.items():
        g0[k]["deep"] = q["deep"]
    out = []
    # ---------- Measurement 1 ----------
    stored = set()
    fp = {}
    if (R / "fullpool-out.json").exists():
        fp = json.load(open(R / "fullpool-out.json"))
    if (R / "dia_index.json").exists():
        dia_index = json.load(open(R / "dia_index.json"))  # "sid|dia" -> memory id
        stored = set(dia_index)
    else:
        dia_index = {}
    gold_comp = {k: [] for k in ("evidence", "vector", "keyword", "metadata", "exact")}
    nongold_comp = {k: [] for k in ("evidence", "vector", "keyword", "metadata", "exact")}
    gold_supplier, nongold_supplier = Counter(), Counter()
    gold_by_mt, gold_ev_by_mt = Counter(), {}
    total_pairs = found_pairs = unmatched = 0
    gold_below = []
    deep_qs = {k: q for k, q in g0.items() if "deep" in q}
    for key, q in deep_qs.items():
        gold = set(q["gold"])
        seen = set()
        for r in q["deep"]:
            hit = [d for d in [r["dia"], *(r.get("deduped_dias") or [])] if d in gold]
            c = r["c"]
            ev = c.get("evidence")
            if ev is None:
                continue
            comps = {k: (c.get(k) or 0.0) for k in ("vector", "keyword", "metadata", "exact")}
            supplier = max(comps, key=comps.get) if ev > 0 else "none"
            if hit:
                for d in hit:
                    if d in seen:
                        continue
                    seen.add(d)
                    gold_comp["evidence"].append(ev)
                    for k, v in comps.items():
                        gold_comp[k].append(v)
                    gold_supplier[supplier] += 1
                    gold_by_mt[r["match_type"]] += 1
                    gold_ev_by_mt.setdefault(r["match_type"], []).append(ev)
                    if ev < 0.40:
                        gold_below.append((q["question"], d, r["rank"], round(ev, 3), r["match_type"]))
            elif r["rank"] <= 10:
                nongold_comp["evidence"].append(ev)
                for k, v in comps.items():
                    nongold_comp[k].append(v)
                nongold_supplier[supplier] += 1
        for d in gold:
            total_pairs += 1
            if stored and f"{q['sid']}|{d}" not in stored:
                unmatched += 1
            elif d in seen:
                found_pairs += 1
    out.append("## Measurement 1: component distributions (gate0, deep pass at harness limits 50/75/100)\n")
    out.append(f"Questions with a deep pass: {len(deep_qs)} of {len(g0)} (random sample, seed 7). (question, gold dialog) pairs: {total_pairs}; "
               f"gold IDs with no stored memory (malformed in dataset): {unmatched}; "
               f"retrieved in deep pass: {found_pairs} ({100 * found_pairs / max(1, total_pairs - unmatched):.1f}% of matchable).\n")
    out.append("### Gold-evidence memories returned by /recall\n")
    out.append(HDR)
    for k in ("evidence", "vector", "keyword", "metadata", "exact"):
        out.append(dist_line(f"gold {k}", gold_comp[k]))
    out.append("\n### Non-gold results at ranks 1-10 (same queries)\n")
    out.append(HDR)
    for k in ("evidence", "vector", "keyword", "metadata", "exact"):
        out.append(dist_line(f"non-gold {k}", nongold_comp[k]))
    out.append(f"\nComponent supplying max(evidence): gold {dict(gold_supplier)}; non-gold top-10 {dict(nongold_supplier)}\n")
    out.append("Gold evidence by match_type:\n")
    out.append(HDR)
    for mt, vals in sorted(gold_ev_by_mt.items()):
        out.append(dist_line(f"gold evidence [{mt}]", vals))
    if fp:
        allv = []
        retrieved_v = []
        missing_v = []
        found_ids = set()
        for key, q in deep_qs.items():
            for r in q["deep"]:
                for d in [r["dia"], *(r.get("deduped_dias") or [])]:
                    if d in set(q["gold"]):
                        found_ids.add((f"{q['sid']}|{q['qi']}", dia_index.get(f"{q['sid']}|{d}")))
        deep_keys = {f"{q['sid']}|{q['qi']}" for q in deep_qs.values()}
        for k, scores in fp.items():
            for mid, s in scores.items():
                allv.append(s)
                if k not in deep_keys:
                    continue
                (retrieved_v if (k, mid) in found_ids else missing_v).append(s)
        out.append("\n### Full-pool raw cosine (Qdrant, server's bge-base query embedding) for EVERY stored gold memory\n")
        out.append(HDR)
        out.append(dist_line("all gold cosine", allv))
        out.append(dist_line("gold cosine, retrieved in deep pass", retrieved_v))
        out.append(dist_line("gold cosine, not retrieved in deep pass", missing_v))
    out.append(f"\nGold memories with evidence < 0.40 (first 15 of {len(gold_below)}):\n")
    for row in gold_below[:15]:
        out.append(f"- {row}")

    # ---------- Measurement 2 ----------
    arms = [("gate0", g0), ("gate040", load("probe-gate040-top10.jsonl")), ("gate0_repeat", load("probe-gate0_repeat-top10.jsonl"))]
    out.append("\n## Measurement 2: gold rank at limit 10\n")
    out.append("| arm | questions | gold@5 | gold@10 | MRR(first gold) | results relevance_gated | lists changed vs gate0 |")
    out.append("|---|---:|---:|---:|---:|---:|---:|")
    ranks = {}
    for name, d in arms:
        if not d:
            continue
        rk = {k: first_gold_rank(q) for k, q in d.items()}
        ranks[name] = rk
        n = len(rk)
        at5 = sum(1 for v in rk.values() if v and v <= 5) / n
        at10 = sum(1 for v in rk.values() if v) / n
        mrr = sum(1 / v for v in rk.values() if v) / n
        gated = sum(1 for q in d.values() for r in q["top10"] if r["c"].get("relevance_gated"))
        changed = sum(1 for k, q in d.items() if [r["id"] for r in q["top10"]] != [r["id"] for r in g0[k]["top10"]])
        out.append(f"| {name} | {n} | {100 * at5:.2f}% | {100 * at10:.2f}% | {mrr:.4f} | {gated} | {changed} |")
    out.append("\nPaired vs gate0 (first-gold rank; missing = rank 11):\n")
    out.append("| arm | moved up | moved down | same | sign-test p | ΔMRR | ΔMRR 95% bootstrap CI | gold@5 gained/lost | gold@10 gained/lost |")
    out.append("|---|---:|---:|---:|---:|---:|---|---|---|")
    keys = sorted(g0)
    for name in ("gate040", "gate0_repeat"):
        if name not in ranks:
            continue
        a, b = ranks["gate0"], ranks[name]
        ra = {k: a[k] or 11 for k in keys}
        rb = {k: b[k] or 11 for k in keys}
        up = sum(rb[k] < ra[k] for k in keys)
        down = sum(rb[k] > ra[k] for k in keys)
        diffs = [((1 / rb[k]) if rb[k] <= 10 else 0) - ((1 / ra[k]) if ra[k] <= 10 else 0) for k in keys]
        rng = random.Random(7)
        boots = sorted(sum(rng.choice(diffs) for _ in diffs) / len(diffs) for _ in range(2000))
        g5 = (sum(rb[k] <= 5 < ra[k] for k in keys), sum(ra[k] <= 5 < rb[k] for k in keys))
        g10 = (sum(rb[k] <= 10 < ra[k] for k in keys), sum(ra[k] <= 10 < rb[k] for k in keys))
        out.append(f"| {name} | {up} | {down} | {len(keys) - up - down} | {sign_test(up, down):.3f} | "
                   f"{sum(diffs) / len(diffs):+.4f} | ({boots[50]:+.4f}, {boots[1949]:+.4f}) | {g5[0]}/{g5[1]} | {g10[0]}/{g10[1]} |")
    print("\n".join(out))


if __name__ == "__main__":
    main()
