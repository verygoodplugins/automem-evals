"""Counts only. Inspect a closed, consistent SQLite tool-call backup locally."""

import argparse
from collections import Counter
import contextlib
import datetime as dt
import json
from pathlib import Path
import sqlite3

# These are explicit tool calls. Prefetch and warm-cache hits are separate paths.
RECALL_NAMES = {
    "recall_memory",
    "memory.recall_memory",
    "memory__recall_memory",
    "memory_recall_memory",
    "mcp__memory__recall_memory",
    "automem.recall_memory",
    "automem__recall_memory",
    "automem_recall_memory",
    "mcp__automem__recall_memory",
    "memory_recall",
    "memory.recall",
}
SERVERS = {"automem", "memory", "mcp-automem"}
RANKED = {"text", "multi_query", "tags_only", "time_only", "priority_only"}
REQUIRED = {
    "id",
    "session_id",
    "tool_name",
    "server_name",
    "input",
    "output",
    "status",
    "started_at",
    "interaction_id",
}


def nonempty(x):
    return isinstance(x, str) and bool(x.strip())


def array(x):
    return isinstance(x, list) and bool(x) and all(nonempty(i) for i in x)


def shape(args):
    if nonempty(args.get("memory_id")):
        return "direct_id"
    if args.get("exhaustive") is True:
        return "enumeration"
    if args.get("embedding"):
        return "provided_vector"
    if array(args.get("queries")):
        return "multi_query"
    if nonempty(args.get("query")):
        return "text"
    if array(args.get("tags")):
        return "tags_only"
    if any(nonempty(args.get(k)) for k in ["time_query", "start", "end"]):
        return "time_only"
    if array(args.get("priority_ids")):
        return "priority_only"
    return "other_or_empty"


def month(value):
    """Recognize common SQLite Unix seconds, milliseconds and ISO dates."""
    try:
        if isinstance(value, (int, float)) or str(value).strip().isdigit():
            number = float(value)
            if number > 1e11:
                number /= 1000
            d = dt.datetime.fromtimestamp(number, tz=dt.timezone.utc)
        else:
            d = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if d.tzinfo:
                d = d.astimezone(dt.timezone.utc)
        if 2000 <= d.year <= 2100:
            return d.strftime("%Y-%m")
    except (ValueError, OverflowError, OSError):
        pass
    return "unparsed"


def inventory(db):
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tool_calls'"
    ).fetchone():
        raise ValueError("tool_calls table not found")
    if REQUIRED - {row[1] for row in db.execute("PRAGMA table_info(tool_calls)")}:
        raise ValueError("unexpected tool_calls schema")
    counts, statuses, shapes, features, months = (Counter() for _ in range(5))
    sessions, distinct, by_session = set(), set(), set()
    # Avoid reading outputs into Python. Nonempty output only measures availability.
    rows = db.execute("""
        SELECT lower(trim(tool_name)), lower(trim(server_name)), status, input, session_id,
               interaction_id, started_at,
               CASE WHEN output IS NULL OR lower(trim(output)) IN ('', 'null') THEN 0 ELSE 1 END
        FROM tool_calls WHERE lower(tool_name) LIKE '%recall%'
    """)
    for tool, server, status, raw, session, interaction, started, has_output in rows:
        counts["recall_like_rows"] += 1
        if tool not in RECALL_NAMES and not (tool == "recall" and server in SERVERS):
            counts["unrecognized_name"] += 1
            continue
        if tool == "recall_memory" and server and server not in SERVERS:
            counts["ambiguous_server"] += 1
            continue
        status = str(status).lower()
        statuses[
            (
                status
                if status in {"success", "skipped", "running", "error", "failed"}
                else "other"
            )
        ] += 1
        if status != "success":
            continue
        if raw is None or raw in ("", "null", b""):
            counts["missing_input"] += 1
            continue
        try:
            args = json.loads(raw)
        except (ValueError, TypeError, RecursionError):
            counts["invalid_json"] += 1
            continue
        if not isinstance(args, dict):
            counts["non_object_input"] += 1
            continue
        kind = shape(args)
        shapes[kind] += 1
        if kind not in RANKED:
            continue
        counts["ranked_candidates"] += 1
        counts["with_nonempty_output"] += has_output
        counts["with_interaction_link"] += int(bool(interaction))
        key = json.dumps(args, sort_keys=True, ensure_ascii=True)
        distinct.add(key)
        if session:
            sessions.add(session)
            by_session.add((session, key))
        months[month(started)] += 1
        for flag, present in {
            "tag_filter": bool(args.get("tags") or args.get("exclude_tags")),
            "time_filter": bool(
                args.get("time_query") or args.get("start") or args.get("end")
            ),
            "expand_relations": args.get("expand_relations") is True,
            "expand_entities": args.get("expand_entities") is True,
            "auto_decompose": args.get("auto_decompose") is True,
            "history": args.get("current_only") is False
            or (
                args.get("current_only") is None and args.get("state_mode") == "history"
            ),
        }.items():
            if present:
                features[flag] += 1
    counts.update(
        {
            "ranked_sessions": len(sessions),
            "distinct_ranked_inputs": len(distinct),
            "distinct_session_input_pairs": len(by_session),
        }
    )
    counts.setdefault("ranked_candidates", 0)
    return dict(
        counts=counts,
        recognized_statuses=statuses,
        success_shapes=shapes,
        ranked_features=features,
        ranked_months=months,
    )


def inspect_backup(path):
    # immutable is valid for a static, self-contained backup only.
    path = path.expanduser().resolve(strict=True)
    if not path.is_file():
        raise ValueError("expected an SQLite backup file")
    for suffix in ("-wal", "-journal"):
        sidecar = Path(str(path) + suffix)
        if sidecar.exists() and sidecar.stat().st_size:
            raise ValueError("use a closed SQLite backup without pending sidecars")
    with contextlib.closing(
        sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        return inventory(db)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db", type=Path, required=True, help="Closed, standalone SQLite backup"
    )
    opts = parser.parse_args()
    try:
        result = inspect_backup(opts.db)
    except (ValueError, OSError, sqlite3.Error) as err:
        parser.exit(
            2,
            f"Inventory failed ({type(err).__name__}). Check the SQLite backup, sidecars and schema.\n",
        )
    print(json.dumps(result, indent=2, sort_keys=True))
