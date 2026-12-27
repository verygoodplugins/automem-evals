#!/usr/bin/env python3
"""Sample /recall score_components.evidence for the top-10 results (base config).
Usage: gate_fire_sample.py MANIFEST RESULTS_JSON_FOR_SAME_ARM OUT_JSON  (token via AUTOMEM_API_TOKEN env)"""
import json, os, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
man, res, out = sys.argv[1:4]
EP = "http://localhost:8303"; TOK = os.environ["AUTOMEM_API_TOKEN"]
m = json.load(open(man)); run_tag = m["run_tag"]
top_by_q = {e["question_id"]: e["retrieval"]["top_ids"][:10] for e in json.load(open(res))["evaluations"]}
jobs = []
for conv in m["conversations"]:
    for q in conv["questions"]:
        jobs.append((q["question_id"], q["question"], conv["conversation_tag"]))
def one(j):
    qid, text, ctag = j
    qs = urllib.parse.urlencode([("query", text), ("tags", run_tag), ("tags", ctag), ("tag_mode", "all"), ("tag_match", "exact"), ("limit", 50)])
    req = urllib.request.Request(f"{EP}/recall?{qs}", headers={"Authorization": f"Bearer {TOK}"})
    d = json.load(urllib.request.urlopen(req, timeout=120))
    rows = d.get("results") or []
    top = []
    for r in rows[:10]:
        mid = r.get("id") or (r.get("memory") or {}).get("id")
        sc = r.get("score_components") or {}
        top.append({"id": mid, "evidence": sc.get("evidence")})
    return qid, top
with ThreadPoolExecutor(6) as ex:
    got = dict(ex.map(one, jobs))
ev = [t["evidence"] for v in got.values() for t in v if t["evidence"] is not None]
n_missing = sum(1 for v in got.values() for t in v if t["evidence"] is None)
below = sum(1 for x in ev if x < 0.40)
q_any = sum(1 for v in got.values() if any(t["evidence"] is not None and t["evidence"] < 0.40 for t in v))
same = sum(1 for q, v in got.items() if [t["id"] for t in v] == top_by_q.get(q))
summ = dict(questions=len(got), top10_results=len(ev), evidence_missing=n_missing, below_040=below,
            share_below_040=(below / len(ev) if ev else None), questions_with_any_below_040=q_any,
            top10_identical_to_eval_run=same)
print(json.dumps(summ, indent=1))
json.dump(dict(summary=summ, per_question=got), open(out, "w"))
