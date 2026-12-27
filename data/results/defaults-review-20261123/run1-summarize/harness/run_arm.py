"""Ingest the fixture into one isolated stack via the real POST /memory path, then query.

Usage: run_arm.py ingest|evaluate|all PORT FIXTURE OUT_JSON
Stores carry an explicit type so the only LLM call per store is the summarizer.
"""
import json
import statistics
import sys
import time
import urllib.parse
import urllib.request

TOKEN = "defrev-local-token"
TAG = "defrev-sum"
TS = "2026-11-01T00:00:00Z"


def req(base, path, data=None, method=None, timeout=180):
    r = urllib.request.Request(base + path, data=None if data is None else json.dumps(data).encode(),
                               headers={"X-API-Key": TOKEN, "Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return json.load(resp)


def wait_synced(base, expected, limit=600):
    deadline = time.monotonic() + limit
    while True:
        h = req(base, "/health")
        emb = h.get("embedding", {}) or {}
        if (h.get("memory_count") == expected and h.get("vector_count") == expected
                and all((emb.get(k) or 0) == 0 for k in ("queue_depth", "pending", "inflight"))):
            return h
        if time.monotonic() > deadline:
            raise TimeoutError(json.dumps(h)[:2000])
        time.sleep(1)


def ingest(base, fixture, expected_total=None):
    rows = []
    for doc in fixture["documents"]:
        payload = {"content": doc["content"], "tags": [TAG], "type": "Context", "importance": 0.5,
                   "timestamp": TS, "metadata": {"fixture_key": doc["id"]}}
        t0 = time.perf_counter()
        resp = req(base, "/memory", payload, method="POST")
        ms = (time.perf_counter() - t0) * 1000
        rows.append({"key": doc["id"], "memory_id": resp.get("memory_id"), "store_ms": round(ms, 1),
                     "input_len": len(doc["content"])})
    health = wait_synced(base, expected_total or len(rows))
    for row in rows:
        mem = req(base, "/memory/" + row["memory_id"]).get("memory", {})
        md = mem.get("metadata") or {}
        row["stored_content"] = mem.get("content")
        row["stored_len"] = len(mem.get("content") or "")
        row["was_summarized"] = bool(md.get("was_summarized"))
        row["original_preserved"] = md.get("original_content") == next(
            d["content"] for d in fixture["documents"] if d["id"] == row["key"]) if md.get("was_summarized") else None
    return {"stores": rows, "health_after_ingest": health}


def evaluate(base, fixture, ids):
    inverse = {mid: key for key, mid in ids.items()}
    out = []
    for q in fixture["queries"]:
        params = urllib.parse.urlencode({"query": q["text"], "tags": TAG, "tag_match": "exact", "limit": 10,
                                         "adaptive_floor": "false", "current_only": "true",
                                         "expand_relations": "false", "auto_decompose": "false",
                                         "min_score": "0", "recency_bias": "off"})
        t0 = time.perf_counter()
        resp = req(base, "/recall?" + params)
        ms = (time.perf_counter() - t0) * 1000
        results = resp.get("results", [])
        ranked, contents = [], []
        for r in results:
            mem = r.get("memory") or {}
            mid = r.get("id") or mem.get("id")
            ranked.append(inverse.get(mid, "unknown"))
            contents.append(mem.get("content") or r.get("content") or "")
        rank = ranked.index(q["expected"]) + 1 if q["expected"] in ranked else None
        out.append({"query_id": q["id"], "kind": q["kind"], "expected": q["expected"], "rank": rank,
                    "ranked": ranked, "returned_content": contents[rank - 1] if rank else None,
                    "latency_ms": round(ms, 1),
                    "top_components": (results[rank - 1].get("score_components") if rank else None)})
    return out


def main():
    mode, port, fixture_path, out_path = sys.argv[1:5]
    base = f"http://127.0.0.1:{port}"
    fixture = json.load(open(fixture_path))
    result = {"port": port, "fixture_sha256": fixture["fixture_sha256"]}
    try:
        prev = json.load(open(out_path))
        result.update(prev)
    except (OSError, ValueError):
        pass
    if mode in ("ingest", "all"):
        t0 = time.perf_counter()
        result["ingest"] = ingest(base, fixture)
        result["ingest_wall_s"] = round(time.perf_counter() - t0, 1)
        st = [r["store_ms"] for r in result["ingest"]["stores"]]
        print(json.dumps({"stores": len(st), "median_ms": statistics.median(st),
                          "summarized": sum(r["was_summarized"] for r in result["ingest"]["stores"])}))
    if mode == "ingest2":
        sib = json.load(open(sys.argv[5]))
        t0 = time.perf_counter()
        result["ingest2"] = ingest(base, sib, expected_total=len(result["ingest"]["stores"]) + len(sib["documents"]))
        result["ingest2_wall_s"] = round(time.perf_counter() - t0, 1)
        result["siblings_sha256"] = sib["fixture_sha256"]
        print(json.dumps({"stores2": len(result["ingest2"]["stores"]),
                          "summarized2": sum(r["was_summarized"] for r in result["ingest2"]["stores"])}))
        mode = "evaluate2"
    if mode in ("evaluate", "all", "evaluate2"):
        ids = {r["key"]: r["memory_id"] for r in result["ingest"]["stores"]}
        for r in (result.get("ingest2") or {}).get("stores", []):
            ids[r["key"]] = r["memory_id"]
        key = "evaluations2" if mode == "evaluate2" else "evaluations"
        result.setdefault(key, []).append(evaluate(base, fixture, ids))
        print("evaluated", key, len(result[key][-1]))
    json.dump(result, open(out_path, "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
