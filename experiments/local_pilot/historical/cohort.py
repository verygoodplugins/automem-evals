"""Supplement an observed timeline at a conservative backup boundary. Offline only."""

import argparse
import json
import os
import time
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ..briefing import require
from .baseline import checksum
from .replay import Vectors, development
from .restore import digest, identifier, read_archive
from .sample import save, utc
from .semantic_vectors import Encoder, locator, offline


def boundary(graph):
    # The archive has a calendar day without an explicit offset. Start *after*
    # every timezone's end of that day. Earlier source dates affect scoring only.
    day = datetime.strptime(graph["timestamp"], "%Y%m%d_%H%M%S").date()
    return datetime.combine(day + timedelta(days=2), datetime.min.time(), UTC)


def assemble(history, graph, *, add):
    cutoff = boundary(graph)
    require(utc(history["start"]) < cutoff < utc(history["end"]), "archive outside log")
    events = history["events"].copy()
    meta = history["event_metadata"].copy()
    sequence = max((e["sequence"] for e in events), default=-1)
    prior = {
        e["payload"]["id"]
        for e in events
        if e["kind"] == "create" and utc(e["available_at"]) <= cutoff
    }
    candidates = {}
    refs = {}
    for node in graph["nodes"]:
        if "Memory" not in node["labels"]:
            continue
        r = node["properties"]
        mid = r["id"]
        refs[node["id"]] = mid
        if mid in prior or not r.get("content") or r.get("archived"):
            continue
        try:
            if any(
                utc(r[k]) > cutoff for k in ("timestamp", "last_accessed", "updated_at") if r.get(k)
            ):
                continue
            stamp = utc(r["timestamp"])
        except (ValueError, TypeError, OverflowError, KeyError):
            continue
        candidates[mid] = (r, stamp)
    # Choose the supplement without queries, later IDs, later access or ratings.
    if add is None:
        add = len(candidates)
    chosen = sorted(candidates, key=lambda k: digest([42, k]))[:add]
    require(len(chosen) == add and add > 0, "not enough archived sources")
    known = prior | set(chosen)
    require(
        not any(
            e["kind"] == "create"
            and utc(e["available_at"]) > cutoff
            and e["payload"]["id"] in known
            for e in events
        ),
        "later create collides with an admitted record",
    )

    def append(kind, payload, extra, timestamp=None):
        nonlocal sequence
        sequence += 1
        events.append(
            {
                "kind": kind,
                "payload": payload,
                "sequence": sequence,
                "available_at": cutoff.isoformat(),
                "timestamp": timestamp,
            }
        )
        meta[str(sequence)] = {"origin": "archive_at_cutoff", **extra}

    for mid in chosen:
        row, stamp = candidates[mid]
        info = {
            k: row[k]
            for k in ("confidence", "tags", "metadata", "updated_at")
            if row.get(k) is not None
        }
        if isinstance(info.get("metadata"), str):
            info["metadata"] = json.loads(info["metadata"])
        payload = {
            k: row[k]
            for k in ("id", "content", "type", "importance", "t_valid", "t_invalid")
            if k in row
        }
        for field in ("t_valid", "t_invalid"):
            if payload.get(field):
                payload[field] = utc(payload[field]).isoformat()
        append("create", payload, info, stamp.isoformat())
        if row.get("last_accessed") and utc(row["last_accessed"]) > stamp:
            append("access", {"id": mid}, {}, utc(row["last_accessed"]).isoformat())
    seen = set()
    counts = Counter()
    for edge in graph["relationships"]:
        a, b = (refs.get(edge[k]) for k in ("source_id", "target_id"))
        if a not in known or b not in known or (a in prior and b in prior):
            continue
        key = (a, b, identifier(edge["type"]))
        if a == b or key in seen:
            counts["duplicate_or_self"] += 1
            continue
        seen.add(key)
        append(
            "link",
            {"source": a, "target": b, "relation": key[2]},
            {"strength": edge["properties"].get("strength")},
        )
    counts.update(e["kind"] for e in events[len(history["events"]) :])
    return {
        **history,
        "event_metadata": meta,
        "events": events,
        "counts": dict(Counter(e["kind"] for e in events)),
        "supplement": {"cutoff": cutoff.isoformat(), "counts": dict(counts), "seed": 42},
    }


def prime(paths, timeline, directory):
    start = time.monotonic()
    history = json.loads(timeline.read_text())
    cases = paths["sample"] / "development.json"
    scope = digest([checksum(timeline), checksum(cases)])
    require(directory.resolve().stat().st_mode & 0o077 == 0, "private directory required")
    cache = directory.resolve() / "vectors.sqlite"
    require(not cache.is_symlink(), "unsafe destination")
    with (
        closing(Encoder(paths["models"], cache=paths.get("bge_cache"), threads=2)) as encoder,
        closing(Vectors(cache, encoder, scope, True)) as vectors,
    ):
        for e in history["events"]:
            if e["kind"] in {"create", "edit"} and "content" in e["payload"]:
                vectors.document(e["payload"]["content"])
        for row in development(cases):
            args = row["cases"][0]["tool_args"]
            parts = [part for q in args.get("queries", []) for part in q.split(",")]
            for q in [args.get("query"), *parts]:
                if q and q.strip() not in ("", "*"):
                    vectors.query(q.strip())
        return {
            "cache": dict(vectors.stats),
            "encoder": dict(encoder.stats),
            "seconds": time.monotonic() - start,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--timeline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--add", type=int)
    args = parser.parse_args()
    from .sample import new_private_dir

    paths = locator(args.inputs)
    root = new_private_dir(args.output)
    timeline = args.timeline
    if args.add:
        require(
            checksum(paths["archive"]) == json.loads(paths["manifest"].read_text())["snapshot"],
            "unexpected source",
        )
        graph, _ = read_archive(paths["archive"])
        history = assemble(json.loads(timeline.read_text()), graph, add=args.add)
        timeline = root / "combined.json"
        save(timeline, history)
        print(
            json.dumps({"events": history["counts"], "additions": history["supplement"]["counts"]}),
            flush=True,
        )
    stats = prime(paths, timeline, root)
    save(root / "preparation.json", stats)
    print(json.dumps(stats), flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    offline()
    try:
        main()
    except Exception as error:  # noqa: BLE001 - prevent payload disclosure
        import traceback

        lines = [
            f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == __file__
        ]
        raise SystemExit(f"Preparation failed ({type(error).__name__}) at {lines}") from None
