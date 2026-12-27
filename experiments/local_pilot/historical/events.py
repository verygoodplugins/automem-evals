"""Reconstruct conservative version events from a closed local tool log, with no recall probes."""

from __future__ import annotations

import argparse
import json
import random
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime
from pathlib import Path

from ..clock import Event
from ..trace_inventory import RANKED, SERVERS, inspect_backup, shape
from .sample import SPLITS, eligible, groups, save, utc

OPERATIONS = {
    "store_memory": "create",
    "update_memory": "edit",
    "associate_memories": "link",
    "delete_memory": "delete",
    "recall_memory": "access",
}
PREFIXES = {
    "memory.",
    "memory__",
    "memory_",
    "mcp__memory__",
    "automem.",
    "automem__",
    "automem_",
    "mcp__automem__",
}
UUID = r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"
STORE_TEXT = re.compile(
    rf"^memory stored(?: successfully!\s+memory id)?:\s*({UUID})\b", re.IGNORECASE
)
UPDATE_TEXT = re.compile(rf"^updated\s+({UUID})\b", re.IGNORECASE)
MISSING = re.compile(r"\[(?:redacted|truncated|omitted)\]|\*{4,}|<redacted>", re.IGNORECASE)
MAIN_FIELDS = {"content", "importance", "type", "t_valid", "t_invalid", "archived"}
EXTRA_FIELDS = {"tags", "metadata", "confidence", "scope", "strength", "description"}


def operation(name, server):
    for suffix, kind in OPERATIONS.items():
        if name.endswith(suffix):
            prefix = name.removesuffix(suffix)
            if prefix in PREFIXES or (not prefix and (not server or server in SERVERS)):
                return kind
    return None


def held_out(db, manifest):
    """Repeat the sampler's split without opening sealed/calibration cases or labels."""
    roots = {}
    rows = list(eligible(db, Counter(), roots))
    components = defaultdict(list)
    for group, row in zip(groups([(roots[s], *rest) for s, *rest in rows]), rows, strict=True):
        components[group].append(row)
    if (
        len(rows) != manifest["sample"]["eligible"]
        or len(components) != manifest["sample"]["groups"]
    ):
        raise ValueError("backup and sampling manifest differ")
    rng = random.Random(manifest["seed"])
    selected = [(g, rng.choice(options)) for g, options in components.items()]
    rng.shuffle(selected)
    excluded = set()
    for split, count in SPLITS.items():
        if len(selected) < count:
            raise ValueError("incomplete split")
        if split != "development":
            for g, _ in selected[:count]:
                excluded.update(roots[s] for s, *_ in components[g])
        del selected[:count]
    # Propagate to non-recall siblings and descendants of the selected roots.
    if "parent_id" in {r[1] for r in db.execute("PRAGMA table_info(sessions)")}:
        children = defaultdict(list)
        for child, parent in db.execute(
            "SELECT id, parent_id FROM sessions WHERE parent_id IS NOT NULL"
        ):
            children[parent].append(child)
        pending = list(excluded)
        while pending:
            for child in children[pending.pop()]:
                if child not in excluded:
                    excluded.add(child)
                    pending.append(child)
    return excluded


def valid_id(value):
    return isinstance(value, str) and bool(re.fullmatch(UUID, value, re.IGNORECASE))


def accepted(kind, args, response):
    """Yield (kind, source arguments, memory id, observation mode) with explicit success evidence."""
    if not isinstance(response, dict) or response.get("isError") or response.get("error"):
        return
    structured = response.get("structuredContent", {})
    if (
        not isinstance(structured, dict)
        or structured.get("error")
        or structured.get("success") is False
    ):
        return
    for packet in (response, structured):
        if str(packet.get("status", "")).lower() in {"error", "failed", "failure", "partial"}:
            return
        if str(packet.get("message", "")).strip().lower().startswith(("error", "failed")):
            return
    blocks = response.get("content")
    text = ""
    if isinstance(blocks, list) and blocks and isinstance(blocks[0], dict):
        text = str(blocks[0].get("text", "")).strip()
    if text.lower().startswith(("error", "failed")):
        return
    if kind == "create":
        if "memories" in args:
            items, ids = args["memories"], structured.get("memory_ids")
            if (
                isinstance(items, list)
                and isinstance(ids, list)
                and type(structured.get("stored")) is int
                and len(ids) == len(items) == structured.get("stored")
                and all(map(valid_id, ids))
                and len(set(ids)) == len(ids)
            ):
                for entry, mid in zip(items, ids, strict=True):
                    yield kind, entry, mid, "ordered_batch"
        else:
            mid = structured.get("memory_id")
            match = STORE_TEXT.match(text)
            if match and mid and match[1] != mid:
                return
            if valid_id(mid) or match:
                yield kind, args, mid or match[1], "structured" if mid else "text_ack"
    elif kind == "edit":
        mid = args.get("memory_id")
        match = UPDATE_TEXT.match(text)
        if valid_id(mid) and (
            structured.get("memory_id") == mid or (not structured and match and match[1] == mid)
        ):
            yield kind, args, mid, "update_ack"
    elif kind == "delete":
        mid = args.get("memory_id")
        if (
            valid_id(mid)
            and structured.get("success") is True
            and structured.get("memory_id") == mid
        ):
            yield kind, args, mid, "delete_ack"
    elif kind == "link":
        if "associations" in args:
            if (
                isinstance(args["associations"], list)
                and structured.get("success") is True
                and structured.get("failed") == []
            ):
                for pair in args["associations"]:
                    yield kind, pair, None, "batch_ack"
        elif structured.get("success") is True or (
            not structured
            and text.lower().startswith("association created")
            and re.findall(UUID, text, re.IGNORECASE)
            == [args.get("memory1_id"), args.get("memory2_id")]
        ):
            yield kind, args, None, "link_ack"
    else:
        results = structured.get("results")
        if not isinstance(results, list):
            return
        if shape(args) == "direct_id" and structured.get("mode") == "id_fetch":
            if (
                len(results) == 1
                and isinstance(results[0], dict)
                and results[0].get("memory_id") == args["memory_id"]
            ):
                yield kind, {}, args["memory_id"], "direct_id"
        elif (
            shape(args) in RANKED
            and structured.get("mode") in (None, "ranked")
            and not args.get("expand_relations")
            and not args.get("expand_entities")
        ):
            seen = set()
            for item in results:
                if isinstance(item, dict) and item.get("match_type") not in {"relation", "entity"}:
                    mid = item.get("memory_id")
                    if valid_id(mid) and mid not in seen:
                        seen.add(mid)
                        yield kind, {}, mid, "ranked_return"


def event_row(kind, row, mid, active, end):
    stamp = None
    if not isinstance(row, dict):
        raise TypeError("invalid input")
    if kind == "link":
        a, b = row.get("memory1_id"), row.get("memory2_id")
        relation = row.get("type")
        if not isinstance(relation, str) or not re.fullmatch(r"[a-zA-Z_]{1,60}", relation):
            raise ValueError("invalid relation")
        if a == b or a not in active or b not in active:
            return None
        payload = {"source": a, "target": b, "relation": relation}
    else:
        if (
            not valid_id(mid)
            or (kind == "create" and mid in active)
            or (kind != "create" and mid not in active)
        ):
            return None
        payload = {"id": mid}
        if kind in {"create", "edit"}:
            payload.update({k: row[k] for k in MAIN_FIELDS if k in row})
            if kind == "create" or "content" in row:
                body = row.get("content")
                if not isinstance(body, str) or not body.strip() or MISSING.search(body):
                    raise ValueError("missing content")
            if "type" in row and not isinstance(row["type"], str):
                raise ValueError("invalid type")
            if "archived" in row and not isinstance(row["archived"], bool):
                raise ValueError("invalid archived flag")
            if "importance" in row and not (
                isinstance(row["importance"], (int, float)) and 0 <= row["importance"] <= 1
            ):
                raise ValueError("invalid importance")
            for key in ("t_valid", "t_invalid"):
                if row.get(key) is not None:
                    payload[key] = utc(row[key]).isoformat()
            if kind == "create" and row.get("timestamp") is not None:
                stamp = row["timestamp"]
                if utc(stamp) > end:
                    raise ValueError("future timestamp")
                if not isinstance(stamp, str) or stamp.isdigit():
                    stamp = utc(stamp).isoformat()
    return payload, stamp


def probe_key(start, args):
    return utc(start), json.dumps(args, sort_keys=True, separators=(",", ":"), allow_nan=False)


def probe_keys(sample_dir):
    keys = set()
    for name in ("development", "filter_controls"):
        cases = json.loads((sample_dir / (name + ".json")).read_text())
        for group in cases:
            if group["split"] != "development":
                raise ValueError("unexpected held-out cases")
            for case in group["cases"]:
                keys.add(probe_key(group["clock"], case["tool_args"]))
    if not keys:
        raise ValueError("missing development cases")
    return keys


def fetched_source(response, mid, finish):
    """Only a successful, explicit ID fetch may supply a new source body."""
    data = response["structuredContent"]
    if data.get("mode") != "id_fetch" or data.get("truncation") or len(data["results"]) != 1:
        return None
    r = data["results"][0]
    if (
        r.get("memory_id") != mid
        or not valid_id(mid)
        or r.get("content_truncated")
        or r.get("truncated")
        or not isinstance(r.get("content"), str)
        or not r["content"].strip()
        or MISSING.search(r["content"])
        or r["content"].rstrip().endswith(("…", "..."))
        or r.get("content_chars", len(r["content"])) != len(r["content"])
        or r.get("archived")
    ):
        return None
    try:
        created = utc(r["created_at"])
        changed = utc(r["updated_at"])
        if not created <= changed <= finish:
            return None
    except (ValueError, KeyError, TypeError, OSError, OverflowError):
        return None
    return {**r, "timestamp": created.isoformat(), "updated_at": changed.isoformat()}


def reconstruct(db, excluded_sessions, probes, *, full_fetches=False, archive=None):
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA temp_store=MEMORY")
    calls, omitted, modes, accepted_calls = Counter(), Counter(), Counter(), Counter()
    pending, starts, ends = [], [], []
    suppressed = set()
    for order, (name, server, session, raw, output, start, end) in enumerate(
        db.execute("""
        SELECT lower(trim(tool_name)), lower(trim(server_name)), session_id, input, output,
               started_at, completed_at FROM tool_calls
        WHERE lower(status) = 'success'
          AND (lower(tool_name) LIKE '%memory%' OR lower(tool_name) LIKE '%memories%')
        ORDER BY started_at, id
    """)
    ):
        kind = operation(name, server)
        if not kind:
            continue
        if not session or session in excluded_sessions:
            omitted["held_out_or_no_session"] += 1
            continue
        calls[kind] += 1
        try:
            begin, finish = utc(start), utc(end)
            if finish < begin:
                raise ValueError("invalid duration")
        except (ValueError, TypeError, OSError, OverflowError):
            omitted["bad_time"] += 1
            continue
        starts.append(begin)
        ends.append(finish)
        try:
            args = json.loads(raw)
            if not isinstance(args, dict) or not args:
                raise ValueError("missing arguments")
            if kind == "access" and (key := probe_key(start, args)) in probes:
                suppressed.add(key)
                omitted["development_probe_calls"] += 1
                continue
            response = json.loads(output)
            observed = list(accepted(kind, args, response))
        except (ValueError, TypeError, RecursionError):
            observed = []
        if not observed:
            omitted[f"{kind}_unverified_calls"] += 1
        for offset, (action, item, mid, origin) in enumerate(observed):
            if full_fetches and origin == "direct_id":
                source = fetched_source(response, mid, finish)
                if source:
                    pending.append((finish, order, -1, "create", source, mid, "full_fetch"))
            pending.append((finish, order, offset, action, item, mid, origin))
    active, ever, call_keys = set(), set(), set()
    events, metadata, kinds = [], {}, Counter()
    supplement = None
    additions = set()
    if archive is not None:
        from .cohort import assemble, boundary

        cutoff = boundary(archive)
        pending.append((cutoff, -1, -1, "checkpoint", None, None, None))
    for end, order, _, kind, item, mid, origin in sorted(pending):
        if kind == "checkpoint":
            merged = assemble(
                {
                    "events": events,
                    "event_metadata": metadata,
                    "start": min(starts).isoformat(),
                    "end": max(ends).isoformat(),
                },
                archive,
                add=None,
            )
            extra = merged["events"][len(events) :]
            additions = {e["payload"]["id"] for e in extra if e["kind"] == "create"}
            if ever & additions or any(
                e["sequence"] != n for n, e in enumerate(extra, len(events))
            ):
                raise ValueError("archive collision")
            active.update(additions)
            ever.update(additions)
            kinds.update(e["kind"] for e in extra)
            modes["archive_at_cutoff"] += len(extra)
            events, metadata, supplement = (
                merged["events"],
                merged["event_metadata"],
                merged["supplement"],
            )
            continue
        if kind == "create" and mid in ever:
            if origin == "full_fetch":
                continue
            if archive is not None and mid in additions:
                raise ValueError("post-checkpoint creation conflicts with archive")
            omitted["repeat_store_id"] += 1
            continue
        try:
            result = event_row(kind, item, mid, active, end)
            if not result:
                omitted[f"{kind}_unknown_source"] += 1
                continue
            payload, stamp = result
            seq = len(events)
            event = {
                "kind": kind,
                "sequence": seq,
                "available_at": end.isoformat(),
                "payload": payload,
            }
            if stamp:
                event["timestamp"] = stamp
            Event(**event)
            meta = {k: item[k] for k in EXTRA_FIELDS if k in item}
            if origin == "full_fetch":
                meta["updated_at"] = item["updated_at"]
            json.dumps(meta, allow_nan=False)
        except (ValueError, TypeError, RecursionError, OverflowError, OSError):
            omitted[f"{kind}_invalid_row"] += 1
            continue
        if kind == "create":
            active.add(mid)
            ever.add(mid)
        elif kind == "delete":
            active.remove(mid)
        metadata[str(seq)] = {"origin": origin, **meta}
        modes[origin] += 1
        if origin != "full_fetch" and order not in call_keys:
            accepted_calls[kind] += 1
            call_keys.add(order)
        kinds[kind] += 1
        events.append(event)
    if probes - suppressed:
        raise ValueError("development requests did not match the backup")
    if not events:
        raise ValueError("no usable observations")
    return {
        "version": 1,
        "start": min(starts).isoformat(),
        "end": max(ends).isoformat(),
        "events": events,
        "event_metadata": metadata,
        "counts": dict(kinds),
        **({"supplement": supplement} if supplement else {}),
        "coverage": {
            "nonsealed_calls": dict(calls),
            "accepted_calls": dict(accepted_calls),
            "origins": dict(modes),
            "omissions": dict(omitted),
        },
    }


def archive_coverage(events, graph):
    """Compare visible versions before the offset-free backup day without importing state."""
    cutoff = datetime.strptime(graph["timestamp"], "%Y%m%d_%H%M%S").date()
    latest = {}
    for event in events:
        if utc(event["available_at"]).date() >= cutoff:
            continue
        row = event["payload"]
        if event["kind"] == "delete":
            latest.pop(row["id"], None)
        elif event["kind"] in {"create", "edit"} and "content" in row:
            latest[row["id"]] = row["content"]
    archived = {}
    for node in graph["nodes"]:
        if "Memory" in node["labels"]:
            props = node["properties"]
            if props["id"] in archived:
                raise ValueError("duplicate archive memory")
            archived[props["id"]] = props.get("content")
    shared = latest.keys() & archived.keys()
    return {
        "observed_before_archive_day": len(latest),
        "archived": len(archived),
        "shared": len(shared),
        "same_content": sum(latest[key] == archived[key] for key in shared),
    }


def build(inputs, output, *, audit_archive=False):
    spec = json.loads(inputs.read_text())
    path = Path(spec["db"]).resolve(strict=True)
    manifest = json.loads((Path(spec["sample"]) / "manifest.json").read_text())
    dest = output.resolve()
    if output.is_symlink() or any((p / ".git").exists() for p in dest.parents):
        raise ValueError("output must be outside Git")
    inspect_backup(path)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        result = reconstruct(db, held_out(db, manifest), probe_keys(Path(spec["sample"])))
    report = {k: result[k] for k in ("counts", "coverage")}
    if audit_archive:
        from .restore import read_archive

        graph, _ = read_archive(Path(spec["archive"]))
        report["archive_coverage"] = archive_coverage(result["events"], graph)
    save(dest, result)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--audit-archive", action="store_true")
    opts = parser.parse_args()
    try:
        print(json.dumps(build(opts.inputs, opts.output, audit_archive=opts.audit_archive)))
    except Exception as exc:  # noqa: BLE001 - prevent payload disclosure in errors
        raise SystemExit(f"Timeline creation failed ({type(exc).__name__})") from None
