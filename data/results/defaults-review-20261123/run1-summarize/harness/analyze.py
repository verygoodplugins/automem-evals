"""Metrics and paired statistics for the summarize on/off A/B.
Usage: analyze.py RESULTS_DIR  (reads fixture.json, siblings.json, arm_*.json; writes metrics.json)
"""
import json
import math
import random
import statistics
import sys
from pathlib import Path

R = Path(sys.argv[1])
fx = json.load(open(R / "fixture.json"))
gold = {d["id"]: d for d in fx["documents"] if d["kind"] == "gold"}
ARMS = {"A_off": "arm_A_off.json", "B_on": "arm_B_on.json", "A2_off": "arm_A2_off.json", "B2_on": "arm_B2_on.json",
        "LA_off_local": "arm_LA_off.json", "LB_on_local": "arm_LB_on.json"}
arms = {k: json.load(open(R / v)) for k, v in ARMS.items() if (R / v).exists()}


def answer_scorable(doc):
    # answer string occurs exactly once in the original, inside the gold sentence
    a = doc["answer"].lower()
    return doc["content"].lower().count(a) == 1 and a in doc["gold_sentence"].lower()


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    i = (len(xs) - 1) * q
    lo, hi = math.floor(i), math.ceil(i)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (i - lo), 1)


def metrics(ev):
    out = {}
    for kind in ("identifier", "paraphrase"):
        rows = [r for r in ev if r["kind"] == kind]
        ranks = [r["rank"] or 11 for r in rows]
        out[kind] = {"n": len(rows), "R@1": sum(x == 1 for x in ranks), "R@5": sum(x <= 5 for x in ranks),
                     "R@10": sum(x <= 10 for x in ranks), "mean_rank_miss11": round(sum(ranks) / len(ranks), 3),
                     "MRR": round(sum(1 / x if x <= 10 else 0 for x in ranks) / len(ranks), 4)}
        vis = {"retrieved": 0, "gold_in_first400": 0, "gold_anywhere": 0, "scorable": 0,
               "by_position": {p: {"retrieved_scorable": 0, "in_first400": 0} for p in ("early", "middle", "late")}}
        for r in rows:
            if not r["rank"]:
                continue
            doc = gold[r["expected"]]
            content = (r["returned_content"] or "").lower()
            if kind == "identifier":
                needle, ok = doc["identifier"].lower(), True
            else:
                needle, ok = doc["answer"].lower(), answer_scorable(doc)
            vis["retrieved"] += 1
            if not ok:
                continue
            vis["scorable"] += 1
            hit400 = needle in content[:400]
            vis["gold_in_first400"] += hit400
            vis["gold_anywhere"] += needle in content
            bp = vis["by_position"][doc["position"]]
            bp["retrieved_scorable"] += 1
            bp["in_first400"] += hit400
        out[kind]["visibility"] = vis
    lat = [r["latency_ms"] for r in ev]
    out["recall_latency_ms"] = {"median": pct(lat, .5), "p90": pct(lat, .9)}
    return out


def sign_test(gained, lost):
    n = gained + lost
    if n == 0:
        return 1.0
    k = min(gained, lost)
    p = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n * 2
    return round(min(1.0, p), 4)


def paired(ev_a, ev_b, kind, k):
    a = {r["query_id"]: (r["rank"] or 11) <= k for r in ev_a if r["kind"] == kind}
    b = {r["query_id"]: (r["rank"] or 11) <= k for r in ev_b if r["kind"] == kind}
    keys = sorted(a)
    gained = sum(b[q] and not a[q] for q in keys)  # better in second arm
    lost = sum(a[q] and not b[q] for q in keys)
    diffs = [int(b[q]) - int(a[q]) for q in keys]
    rng = random.Random(7)
    boots = sorted(sum(rng.choice(diffs) for _ in diffs) / len(diffs) for _ in range(5000))
    return {"second_better": gained, "first_better": lost, "sign_test_p": sign_test(gained, lost),
            "diff_rate": round(sum(diffs) / len(diffs), 4),
            "bootstrap95": [round(boots[124], 4), round(boots[4874], 4)]}


def ingest_stats(stores):
    st = [r["store_ms"] for r in stores]
    long_rows = [r for r in stores if r["input_len"] > 500]
    gold_rows = [r for r in stores if r["key"] in gold]
    return {"n": len(stores), "summarized": sum(r["was_summarized"] for r in stores),
            "long_inputs": len(long_rows),
            "original_preserved_when_summarized": sum(bool(r["original_preserved"]) for r in stores if r["was_summarized"]),
            "mean_stored_len_all": round(statistics.mean(r["stored_len"] for r in stores), 1),
            "mean_stored_len_long_inputs": round(statistics.mean(r["stored_len"] for r in long_rows), 1) if long_rows else None,
            "store_ms_median": pct(st, .5), "store_ms_p90": pct(st, .9),
            "gold_stored_has_identifier": sum(gold[r["key"]]["identifier"].lower() in (r["stored_content"] or "").lower() for r in gold_rows),
            "gold_stored_has_answer_scorable": sum(gold[r["key"]]["answer"].lower() in (r["stored_content"] or "").lower()
                                                   for r in gold_rows if answer_scorable(gold[r["key"]])),
            "gold_answer_scorable_n": sum(answer_scorable(gold[r["key"]]) for r in gold_rows)}


def paired_vis(ev_a, ev_b, kind):
    def vis(ev):
        res = {}
        for r in ev:
            if r["kind"] != kind or not r["rank"]:
                continue
            doc = gold[r["expected"]]
            if kind == "identifier":
                needle, ok = doc["identifier"].lower(), True
            else:
                needle, ok = doc["answer"].lower(), answer_scorable(doc)
            if ok:
                res[r["query_id"]] = needle in (r["returned_content"] or "").lower()[:400]
        return res
    a, b = vis(ev_a), vis(ev_b)
    both = sorted(set(a) & set(b))
    g = sum(b[q] and not a[q] for q in both)
    l = sum(a[q] and not b[q] for q in both)
    return {"n_both_retrieved": len(both), "first_visible": sum(a[q] for q in both), "second_visible": sum(b[q] for q in both),
            "second_better": g, "first_better": l, "sign_test_p": sign_test(g, l)}


out = {"arms": {}, "paired": {}, "paired_visibility400": {}}
for name, d in arms.items():
    entry = {"ingest_phase1": ingest_stats(d["ingest"]["stores"])}
    if d.get("evaluations"):
        entry["phase1_easy"] = metrics(d["evaluations"][-1])
    if d.get("ingest2"):
        entry["ingest_phase2"] = ingest_stats(d["ingest2"]["stores"])
    if d.get("evaluations2"):
        entry["phase2_hard"] = metrics(d["evaluations2"][-1])
    out["arms"][name] = entry
pairs = [("A_off", "B_on"), ("A_off", "A2_off"), ("B_on", "B2_on"), ("A2_off", "B2_on"), ("A_off", "B2_on"), ("A2_off", "B_on"), ("LA_off_local", "LB_on_local")]
for phase, key in (("phase1_easy", "evaluations"), ("phase2_hard", "evaluations2")):
    for x, y in pairs:
        if x in arms and y in arms and arms[x].get(key) and arms[y].get(key):
            for kind in ("identifier", "paraphrase"):
                for k in (1, 5):
                    out["paired"][f"{phase}|{x}->{y}|{kind}|R@{k}"] = paired(arms[x][key][-1], arms[y][key][-1], kind, k)
                out["paired_visibility400"][f"{phase}|{x}->{y}|{kind}"] = paired_vis(arms[x][key][-1], arms[y][key][-1], kind)
(R / "metrics.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1)[:200])
