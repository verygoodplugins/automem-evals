"""Sample explicit recall calls from a closed SQLite backup. Console output is counts only."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from ..trace_inventory import RANKED, RECALL_NAMES, SERVERS, inspect_backup, shape

SPLITS = {"calibration": 20, "development": 50, "sealed": 30}


def new_private_dir(path):
    dest = Path(path).expanduser().resolve()
    if any((p / ".git").exists() for p in (dest, *dest.parents)):
        raise ValueError("private output must be outside Git")
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    return dest


def save(path, data):
    with open(
        path,
        "x",
        encoding="utf-8",
        opener=lambda name, flags: os.open(name, flags, 0o600),
    ) as f:
        json.dump(data, f, ensure_ascii=False, sort_keys=True, allow_nan=False)
        f.write("\n")


def utc(value):
    if isinstance(value, (int, float)) or str(value).strip().isdigit():
        n = float(value)
        t = datetime.fromtimestamp(n / 1000 if n > 1e11 else n, tz=UTC)
    else:
        t = datetime.fromisoformat(str(value))
        if not t.tzinfo:
            raise ValueError("unknown timezone")
    if not 2000 <= t.year <= 2100:
        raise ValueError("invalid year")
    return t.astimezone(UTC)


def signature(args):
    """Collapse reordered filters, punctuation, dates, numeric slots and repeated query text."""
    text = [args.get("query") or "", *(args.get("queries") or [])]
    if not any(text):
        text = [
            *(args.get("tags") or []),
            *(args.get("priority_ids") or []),
            *(args.get(k) or "" for k in ("time_query", "start", "end")),
        ]
    raw = " ".join(sorted(s.casefold() for s in text))
    raw = re.sub(r"\b[\da-f-]{12,}\b|\d+", "#", raw)
    return tuple(re.findall(r"\w+|#", raw))


def eligible(db, excluded, roots):
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA temp_store=MEMORY")
    tables = {
        r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    parents = {}
    if "sessions" in tables and "parent_id" in {
        r[1] for r in db.execute("PRAGMA table_info(sessions)")
    }:
        parents = dict(
            db.execute("SELECT id, parent_id FROM sessions WHERE parent_id IS NOT NULL")
        )
    for name, server, session, raw, started in db.execute("""
        SELECT lower(trim(tool_name)), lower(trim(server_name)), session_id, input, started_at
        FROM tool_calls WHERE lower(tool_name) LIKE '%recall%' AND lower(status)='success'
        ORDER BY started_at, id
    """):
        if name not in RECALL_NAMES and not (name == "recall" and server in SERVERS):
            continue
        if name == "recall_memory" and server and server not in SERVERS:
            continue
        try:
            args = json.loads(raw)
            if not isinstance(args, dict) or shape(args) not in RANKED:
                continue
            if not session or any(
                k in args
                and (
                    not isinstance(args[k], list)
                    or not all(isinstance(s, str) for s in args[k])
                )
                for k in ("queries", "tags", "priority_ids", "exclude_tags")
            ):
                raise ValueError
            key = signature(args)
            when = utc(started)
            if not key or re.search(
                r"\b(redacted|truncated|omitted)\b|\*{4}", raw, re.IGNORECASE
            ):
                raise ValueError
            origin = session
            seen = set()
            while session in parents:
                if session in seen:
                    raise ValueError
                seen.add(session)
                session = parents[session]
        except (
            ValueError,
            TypeError,
            RecursionError,
            AttributeError,
            OSError,
            OverflowError,
        ):
            excluded["invalid_or_ambiguous"] += 1
            continue
        roots[origin] = session
        yield origin, key, when.isoformat(), args


def groups(rows):
    """Connected components link nested sessions and near duplicates transitively."""
    parent = list(range(len(rows)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    index = {}
    for i, (session, key, _, _) in enumerate(rows):
        keys = [("session", session), ("template", key)]
        if len(key) >= 6:
            # One substituted, inserted, or deleted word in a sufficiently long template.
            keys.extend(("template", key[:j] + key[j + 1 :]) for j in range(len(key)))
        for k in keys:
            parent[root(i)] = root(index.setdefault(k, i))
    return [root(i) for i in range(len(rows))]


def sample(db, seed, sizes=SPLITS):
    excluded = Counter()
    roots = {}
    rows = list(eligible(db, excluded, roots))
    by_group = defaultdict(list)
    for group, row in zip(groups([(roots[s], *rest) for s, *rest in rows]), rows):
        by_group[group].append(row)
    rng = random.Random(seed)
    choices = [rng.choice(options) for options in by_group.values()]
    rng.shuffle(choices)
    if len(choices) < sum(sizes.values()):
        raise ValueError("insufficient groups")
    batches = {}
    for split, count in sizes.items():
        batches[split] = choices[:count]
        del choices[:count]
    # Deliberately separate filter-only controls for a lab without a historical query encoder.
    # Take these only from groups wholly absent from the random sample.
    reserved = {s for batch in batches.values() for s, *_ in batch}
    candidates = []
    for options in by_group.values():
        if any(s in reserved for s, *_ in options):
            continue
        matches = [r for r in options if shape(r[3]) in {"tags_only", "time_only"}]
        candidates.extend(matches)
    rng.shuffle(candidates)
    used_sessions, used_args, controls = set(), set(), []
    for row in candidates:
        fingerprint = json.dumps(row[3], sort_keys=True)
        if roots[row[0]] in used_sessions or fingerprint in used_args:
            continue
        controls.append(row)
        used_sessions.add(roots[row[0]])
        used_args.add(fingerprint)
        if len(controls) == 15:
            break
    batches["filter_controls"] = controls
    data, summary = {}, {}
    can_link = "interactions" in {
        r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    for label, batch in batches.items():
        cases = []
        for session, key, when, args in batch:
            intent = None
            if can_link and session:
                # The linked assistant interaction and any later reply are excluded.
                candidates = []
                for created, content in db.execute(
                    "SELECT created_at, content FROM interactions WHERE session_id=? AND role='user'",
                    (session,),
                ):
                    try:
                        t = utc(created)
                    except (ValueError, OSError, OverflowError):
                        continue
                    if t < utc(when) and content:
                        candidates.append((t, content))
                if candidates:
                    intent = max(candidates, key=lambda x: x[0])[1]
            cases.append(
                {
                    "surface": "explicit_mcp",
                    "group": hashlib.sha256(str(roots[session]).encode()).hexdigest(),
                    "split": "development" if label == "filter_controls" else label,
                    "clock": when,
                    "timezone": None,
                    "source_versions": [],
                    "cases": [
                        {
                            "intent_before_call": intent,
                            "tool_args": args,
                            "review_only": None,
                        }
                    ],
                }
            )
        data[label] = cases
        summary[label] = {
            "cases": len(cases),
            "shapes": Counter(shape(row[3]) for row in batch),
            "with_prior_user_turn": sum(
                bool(c["cases"][0]["intent_before_call"]) for c in cases
            ),
        }
    return data, {
        "eligible": len(rows),
        "groups": len(choices) + sum(sizes.values()),
        "excluded": excluded,
        "samples": summary,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=20261227)
    opts = parser.parse_args()
    path = opts.db.expanduser().resolve(strict=True)
    stats = inspect_backup(path)
    with closing(
        sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        data, info = sample(db, opts.seed)
    dest = new_private_dir(opts.output)
    for label, cases in data.items():
        save(dest / (label + ".json"), cases)
    save(
        dest / "manifest.json", {"inventory": stats, "sample": info, "seed": opts.seed}
    )
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - prevent payload disclosure in errors
        raise SystemExit(f"Sampling failed ({type(exc).__name__})") from None
