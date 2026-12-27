#!/usr/bin/env python3
"""run5-embed BEAM 100K ingest with time_anchor timestamps (as the 2026-11-13 sweep did).

Reuses runners/beam_retrieval_eval.py from the evals checkout for loading,
chunking (with_timestamps=True), batching and associations. Differences from the
stock `ingest` subcommand: timestamps on, smaller /memory/batch size with a long
timeout (CPU embedding inside the request), per-batch timing, and the manifest is
rewritten after every conversation so a time-capped run still leaves a usable
prefix of whole conversations.

Usage: ingest_ts.py --endpoint http://127.0.0.1:8440 --run-id run5-bge768 --out DIR
"""

import argparse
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
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--batch-size", type=int, default=100)
    ap.add_argument("--max-conversations", type=int, default=None)
    ap.add_argument("--start-idx", type=int, default=0, help="resume: append conversations with idx >= this to the existing manifest")
    args = ap.parse_args()

    b.assert_endpoint_allowed(args.endpoint, False)
    rows, dataset_info = b.load_beam_rows("100k", dataset_json=None, no_download=True)
    convs = b.select_conversations(rows, tier="100k", sample_conversations=args.max_conversations)
    client = b.AutoMemClient(args.endpoint, "test-token")
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "manifest.json"

    manifest = {
        "schema": "automem-evals.beam-retrieval-manifest.v1",
        "run_id": args.run_id,
        "run_tag": b.run_tag(args.run_id),
        "dataset": dataset_info,
        "runner": "beam-retrieval-proxy",
        "official_beam_score": False,
        "ingest_variant": "run5-embed ingest_ts.py (time_anchor timestamps)",
        "memory_count": 0,
        "association_count": 0,
        "conversations": [],
    }
    if args.start_idx:
        manifest = json.loads(manifest_path.read_text())
        convs = [c for c in convs if c.conversation_idx >= args.start_idx]
    t_start = time.time()
    total = 0
    for conv in convs:
        chunks = b.build_memory_chunks(conv, run_id=args.run_id, with_timestamps=True)
        ids: list[str] = []
        for start in range(0, len(chunks), args.batch_size):
            batch = chunks[start : start + args.batch_size]
            body = {
                "memories": [
                    {
                        "content": c.content,
                        "tags": c.tags,
                        "importance": 0.7,
                        "type": "Context",
                        "confidence": 0.9,
                        "metadata": c.metadata,
                        **({"timestamp": c.timestamp} if c.timestamp else {}),
                    }
                    for c in batch
                ]
            }
            t0 = time.time()
            resp = client.request_json(
                client.endpoint, client.token, "POST", "/memory/batch", body=body, timeout=900
            )
            dt_s = time.time() - t0
            got = resp.get("memory_ids") or resp.get("ids") or []
            if len(got) != len(batch):
                raise RuntimeError(f"batch returned {len(got)} ids for {len(batch)}")
            ids.extend(str(x) for x in got)
            total += len(batch)
            print(
                json.dumps(
                    {
                        "ev": "batch",
                        "conv_idx": conv.conversation_idx,
                        "n": len(batch),
                        "sec": round(dt_s, 3),
                        "rate": round(len(batch) / dt_s, 2),
                        "total": total,
                        "elapsed": round(time.time() - t_start, 1),
                    }
                ),
                flush=True,
            )
        assoc = client.associate_sequential_chunks(ids)
        manifest["conversations"].append(b._manifest_conversation(conv, chunks=chunks, memory_ids=ids))
        manifest["memory_count"] += len(ids)
        manifest["association_count"] += assoc
        manifest["ingest_elapsed_seconds"] = round(time.time() - t_start, 1)
        tmp = manifest_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(manifest, indent=1))
        tmp.replace(manifest_path)
        print(
            json.dumps(
                {
                    "ev": "conv_done",
                    "conv_idx": conv.conversation_idx,
                    "memories": len(ids),
                    "total": total,
                    "elapsed": round(time.time() - t_start, 1),
                }
            ),
            flush=True,
        )
    print(json.dumps({"ev": "done", "total": total, "elapsed": round(time.time() - t_start, 1)}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
