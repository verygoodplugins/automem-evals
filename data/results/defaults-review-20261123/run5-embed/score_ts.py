#!/usr/bin/env python3
"""Score a run5-embed manifest with the stock BEAM retrieval-proxy scorer, plus per-question latency.

Same recall call (runner AutoMemClient.recall_question, top_k=50, tags run+conv, tag_mode=all)
and same score_question / aggregate_results as runners/beam_retrieval_eval.py. Adds wall-clock
latency per /recall and keeps only conversations listed in --conv-idx (default: all in manifest).

Usage: score_ts.py --endpoint URL --manifest PATH --out results.json [--conv-idx 0,1,2]
"""

import argparse
import datetime as dt
import json
import pathlib
import sys
import time

EVALS = pathlib.Path("/Users/jgarturo/Projects/OpenAI/automem-evals")
sys.path.insert(0, str(EVALS / "runners"))
import beam_retrieval_eval as b  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--conv-idx", default=None)
    ap.add_argument("--top-k", type=int, default=50)
    args = ap.parse_args()
    b.assert_endpoint_allowed(args.endpoint, False)
    manifest = json.loads(pathlib.Path(args.manifest).read_text())
    if args.conv_idx:
        keep = {int(x) for x in args.conv_idx.split(",")}
        manifest["conversations"] = [c for c in manifest["conversations"] if c["conversation_idx"] in keep]
    client = b.AutoMemClient(args.endpoint, "test-token")
    evals = []
    for conv_tag, q in b.manifest_questions(manifest):
        t0 = time.perf_counter()
        resp = client.recall_question(q, run_id=manifest["run_id"], conv_tag=conv_tag, limit=args.top_k)
        lat = (time.perf_counter() - t0) * 1000.0
        s = b.score_question(q, resp)
        s["conversation_tag"] = conv_tag
        s["latency_ms"] = round(lat, 2)
        evals.append(s)
    out = {
        "schema": "automem-evals.beam-retrieval-results.v1",
        "run_id": manifest["run_id"],
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "endpoint": args.endpoint,
        "conversation_idx": [c["conversation_idx"] for c in manifest["conversations"]],
        "memory_count": sum(c["memory_count"] for c in manifest["conversations"]),
        "recall_limit": args.top_k,
        "evaluations": evals,
        "aggregate": b.aggregate_results(evals),
    }
    pathlib.Path(args.out).write_text(json.dumps(out, indent=1))
    print(f"wrote {args.out}: {len(evals)} questions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
