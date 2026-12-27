"""Count observed inputs and outputs on closed backups without treating them as event truth."""

import argparse
import json
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from ..trace_inventory import RECALL_NAMES, SERVERS, inspect_backup
from .restore import digest, read_archive
from .sample import save, utc
from .semantic_vectors import locator, offline

VECTOR = re.compile(
    r'"(?:query_embedding|query_vector|embedding|vector)"\s*:\s*\[\s*[-.\d]'
)
MODEL_FIELDS = (
    "embedding_model",
    "embedding_provider",
    "embedding_revision",
    "encoder",
    "embedding_version",
)


def archived_response(raw):
    """Only structured rows with explicit count or validated results qualify for comparisons."""
    try:
        envelope = json.loads(raw)
    except (TypeError, ValueError, RecursionError):
        return "missing_or_malformed", None
    if not isinstance(envelope, dict) or envelope.get("isError"):
        return "unknown_or_error", None
    result = envelope.get("structuredContent")
    if not isinstance(result, dict):
        return "text_only", None
    results = result.get("results")
    if not isinstance(results, list):
        return "unsupported", None
    ids = []
    for row in results:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("memory_id"), str)
            or not row["memory_id"]
        ):
            return "unsupported", None
        ids.append(row["memory_id"])
    if not ids and result.get("count") != 0:
        return "unsupported", None
    return ("structured" if ids else "structured_empty"), ids


def development(path):
    cases = json.loads((path / "development.json").read_text())
    if not isinstance(cases, list) or len(cases) != 50:
        raise ValueError("expected full development split")
    if any(
        c["split"] != "development"
        or c["surface"] != "explicit_mcp"
        or len(c["cases"]) != 1
        for c in cases
    ):
        raise ValueError("expected development MCP calls only")
    if len({c["group"] for c in cases}) != len(cases):
        raise ValueError("duplicate development group")
    return cases


def archive_index(db, cases):
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    keys = {
        (utc(c["clock"]), digest(c["cases"][0]["tool_args"])): n
        for n, c in enumerate(cases)
    }
    if len(keys) != len(cases):
        raise ValueError("ambiguous request identities")
    all_outputs = Counter()
    observed = defaultdict(list)
    for tool, server, raw, output, created in db.execute("""
        SELECT lower(trim(tool_name)),lower(trim(server_name)),input,output,started_at
        FROM tool_calls WHERE lower(status)='success' AND lower(tool_name) LIKE '%recall%'
    """):
        if tool not in RECALL_NAMES and not (tool == "recall" and server in SERVERS):
            continue
        if tool == "recall_memory" and server and server not in SERVERS:
            continue
        status, ids = archived_response(output)
        all_outputs[status] += 1
        all_outputs["vector_like_inputs"] += int(bool(VECTOR.search(str(raw))))
        all_outputs["vector_like_outputs"] += int(bool(VECTOR.search(str(output))))
        try:
            k = (utc(created), digest(json.loads(raw)))
        except (ValueError, TypeError, OverflowError, OSError, RecursionError):
            continue
        if k in keys:
            observed[keys[k]].append((status, ids))
    sampled = Counter()
    labels = {}
    for i in range(len(cases)):
        if len(observed[i]) != 1:
            sampled["ambiguous_or_missing"] += 1
            continue
        status, ids = observed[i][0]
        sampled[status] += 1
        if ids is not None:
            labels[i] = ids
    return {"recognized_successes": all_outputs, "development_outputs": sampled}, labels


def events(db):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='events'"
    ).fetchone():
        return {}
    if {"type", "data"} - {r[1] for r in db.execute("PRAGMA table_info(events)")}:
        return {}
    counts = Counter()
    for kind, body in db.execute("""
        SELECT lower(type),data FROM events
        WHERE type LIKE '%memory%' OR type LIKE '%recall%' OR type LIKE '%automem%'
    """):
        counts["matched"] += 1
        for token in (
            "recall",
            "prefetch",
            "cache",
            "access",
            "store",
            "edit",
            "update",
            "delete",
            "consolidat",
            "association",
            "decay",
        ):
            if token in kind:
                counts[token] += 1
        counts["vector_like"] += int(bool(VECTOR.search(str(body))))
        try:
            data = json.loads(body)
        except (ValueError, TypeError, RecursionError):
            continue
        counts["result_fields"] += int(
            isinstance(data, dict)
            and bool(
                set(data)
                & {"results", "result_ids", "memory_ids", "memory_id", "memoryId"}
            )
        )
    return counts


def metadata(props):
    meta = props.get("metadata")
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except (ValueError, RecursionError):
            return {}
    return meta if isinstance(meta, dict) else {}


def snapshots(paths):
    counts = Counter()
    versions = defaultdict(set)
    dates = set()
    for path in paths:
        g, v = read_archive(path)
        counts["archives"] += 1
        dates.add(g["timestamp"])
        for n in g["nodes"]:
            if "Memory" not in n["labels"]:
                continue
            props = n["properties"]
            versions[props["id"]].add(digest(props["content"]))
            counts["history_like_fields"] += int(
                bool(set(props) & {"history", "access_log", "revisions", "versions"})
            )
            counts["node_encoder_hints"] += int(
                bool(set(MODEL_FIELDS) & (props.keys() | metadata(props).keys()))
            )
        for point in v["points"]:
            payload = point["payload"]
            counts["vector_encoder_hints"] += int(
                bool(set(MODEL_FIELDS) & (payload.keys() | metadata(payload).keys()))
            )
    counts["distinct_snapshot_times"] = len(dates)
    counts["unique_memories"] = len(versions)
    counts["multiple_text_versions"] = sum(len(v) > 1 for v in versions.values())
    return counts


def run(inputs, out, all_snapshots=False):
    paths = locator(inputs)
    cases = development(paths["sample"])
    backup = paths["db"].resolve(strict=True)
    stats = inspect_backup(backup)
    with closing(
        sqlite3.connect(backup.as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        coverage, _ = archive_index(db, cases)
        coverage["events"] = events(db)
    coverage["ranked_candidates"] = stats["counts"]["ranked_candidates"]
    latest = paths["archive"].resolve(strict=True)
    archives = [latest]
    if all_snapshots:
        index = paths["archives_index"]
        if index.is_symlink() or index.stat().st_mode & 0o077:
            raise ValueError("use a private snapshot index")
        archives = [Path(s).resolve(strict=True) for s in json.loads(index.read_text())]
    if latest not in archives or len(archives) != len(set(archives)):
        raise ValueError("unexpected snapshot inventory")
    coverage["snapshots"] = snapshots(archives)
    save(out, coverage)
    print(json.dumps(coverage, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--all-snapshots", action="store_true")
    args = parser.parse_args()
    offline()
    try:
        if (
            any((p / ".git").exists() for p in args.output.resolve().parents)
            or args.output.parent.stat().st_mode & 0o077
        ):
            raise ValueError("private output required")
        run(args.inputs, args.output, args.all_snapshots)
    except Exception as exc:  # noqa: BLE001 - prevent payload disclosure
        raise SystemExit(f"Coverage failed ({type(exc).__name__})") from None
