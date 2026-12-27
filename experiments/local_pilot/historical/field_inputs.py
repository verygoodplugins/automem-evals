"""Private, chronological checkpoint selection and outcome-blind briefing probes."""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import traceback
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from ..briefing import require
from ..trace_inventory import inspect_backup
from .baseline import checksum
from .cohort import boundary
from .events import held_out, operation, probe_key, probe_keys, reconstruct
from .observed import private
from .replay import development
from .restore import digest, inspect, read_archive
from .sample import eligible, new_private_dir, save, utc
from .semantic import valid_args
from .semantic_vectors import locator, offline

TOPIC = re.compile(r"\b(?:briefings?|daily[-_ ]context)\b", re.IGNORECASE)


def requested(args):
    fields = [args.get("query", ""), *args.get("queries", []), *args.get("tags", [])]
    return (
        any(TOPIC.search(s) for s in fields)
        and args.get("format") != "json"
        and args.get("state_mode") != "history"
        and args.get("current_only") is not False
    )


def select(pool, limit=60):
    """Fixed order, one extra probe per day and root session. Do not rank by output."""
    sessions, days, result = set(), set(), []
    for group, when, args in sorted(pool, key=lambda x: digest([42, *x])):
        day = utc(when).date()
        if group in sessions or day in days:
            continue
        result.append(
            {
                "split": "development",
                "surface": "explicit_mcp",
                "clock": when,
                "group": group,
                "cases": [{"tool_args": args, "intent_before_call": None}],
            }
        )
        sessions.add(group)
        days.add(day)
        if len(result) == limit:
            break
    return result


def additional(db, excluded, reserved, controls):
    roots = {}
    ok = set()
    for name, server, session, start, end in db.execute("""
        SELECT lower(trim(tool_name)),lower(trim(server_name)),session_id,started_at,completed_at
        FROM tool_calls WHERE lower(status)='success' AND lower(tool_name) LIKE '%recall%'
    """):
        if operation(name, server) != "access" or not session or session in excluded:
            continue
        try:
            if utc(start) <= utc(end):
                ok.add((session, utc(start)))
        except (ValueError, TypeError, OSError, OverflowError):
            pass
    pool = []
    for session, _, when, args in eligible(db, Counter(), roots):
        group = hashlib.sha256(str(roots[session]).encode()).hexdigest()
        if (
            group in reserved
            or session in excluded
            or roots[session] in excluded
            or (session, utc(when)) not in ok
            or not valid_args(args)
            or not requested(args)
            or probe_key(when, args) in controls
        ):
            continue
        pool.append((group, when, args))
    return select(pool), len(pool)


def source_index(history):
    return {
        e["payload"]["id"]: utc(e["available_at"])
        for e in history["events"]
        if e["kind"] == "create"
    }


def inventory(paths):
    files = json.loads(private(paths["archives_index"]).read_text())
    archives = {}
    prev = set()
    chosen = paths["archive"].resolve()
    require(chosen in {Path(p).resolve() for p in files}, "missing pinned snapshot")
    require(
        checksum(chosen) == json.loads(paths["manifest"].read_text())["snapshot"],
        "snapshot mismatch",
    )
    for value in files:
        p = Path(value).resolve(strict=True)
        graph, vectors = read_archive(p)
        summary = inspect(graph, vectors)
        require(
            not any(summary[k] for k in ("graph_only", "vector_only", "dangling"))
            and not summary["unequal"]["content"],
            "inconsistent checkpoint",
        )
        stamp = graph["timestamp"]
        require(stamp not in archives, "ambiguous snapshot")
        archives[stamp] = (
            boundary(graph),
            p,
            checksum(p),
            {point["id"] for point in vectors["points"]},
        )
        del graph, vectors
    provenance = []
    for stamp, (cut, _, sha, ids) in sorted(archives.items()):
        provenance.append(
            {
                "stamp": stamp,
                "boundary": cut.isoformat(),
                "sha": sha,
                "size": len(ids),
                "absent_since_previous": len(prev - ids),
            }
        )
        prev = ids
    return archives, provenance


def checkpoint(when, archives):
    return max((stamp for stamp, data in archives.items() if data[0] < utc(when)), default=None)


def prepare(inputs, destination):
    paths = locator(inputs)
    root = new_private_dir(destination)
    sample = paths["sample"]
    base = development(private(sample / "development.json"))
    reserved = {
        row["group"] for row in base + json.loads((sample / "filter_controls.json").read_text())
    }
    controls = probe_keys(sample)
    path = paths["db"].resolve(strict=True)
    inspect_backup(path)
    archives, provenance = inventory(paths)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA temp_store=MEMORY")
        excluded = held_out(db, json.loads((sample / "manifest.json").read_text()))
        extra, eligible_count = additional(db, excluded, reserved, controls)
        require(extra, "no related calls")
        controls.update(probe_key(r["clock"], r["cases"][0]["tool_args"]) for r in extra)
        cases = base + extra
        save(root / "cases.json", cases)
        plain = reconstruct(db, excluded, controls)
        fetched = reconstruct(db, excluded, controls, full_fetches=True)
        report = {
            "inventory": provenance,
            "eligible": eligible_count,
            "supplemental": len(extra),
            "log": plain["counts"],
            "fetch": fetched["counts"],
            "phases": [],
        }
        save(
            root / "source-times.json",
            [{k: v.isoformat() for k, v in source_index(h).items()} for h in (plain, fetched)],
        )
        parts = defaultdict(list)
        for i, row in enumerate(cases):
            parts[checkpoint(row["clock"], archives)].append(i)
        # Keep the terminal period even if its only probes are the audit controls.
        parts[checkpoint(plain["end"], archives)]
        for n, key in enumerate(sorted(parts, key=lambda k: k or "")):
            graph = None
            if key:
                _, p, sha, _ = archives[key]
                require(checksum(p) == sha, "archive changed")
                graph, _vectors = read_archive(p)
                del _vectors
            h = (
                reconstruct(db, excluded, controls, full_fetches=True, archive=graph)
                if graph
                else fetched
            )
            dest = root / f"phase-{n}.json"
            save(dest, h)
            stats = {
                "index": n,
                "checkpoint": key,
                "indices": parts[key],
                "counts": h["counts"],
                "sha": checksum(dest),
                "origins": h["coverage"]["origins"],
                "omissions": h["coverage"]["omissions"],
            }
            report["phases"].append(stats)
            print(
                json.dumps({"phase": n, "cases": len(parts[key]), "events": h["counts"]}),
                flush=True,
            )
            del graph, h
    report["cases_sha"] = checksum(root / "cases.json")
    report["source_sha"] = checksum(root / "source-times.json")
    save(root / "plan.json", report)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    os.umask(0o077)
    offline()
    try:
        prepare(args.inputs, args.output)
    except Exception as exc:  # noqa: BLE001 - prevent private payload disclosure
        frames = [
            (Path(f.filename).name, f.lineno) for f in traceback.extract_tb(exc.__traceback__)
        ]
        raise SystemExit(f"Input preparation failed ({type(exc).__name__}) {frames[-8:]}") from None
