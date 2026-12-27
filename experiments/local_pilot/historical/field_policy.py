"""Source-only, time-bounded expiry challenges. No model or recall output inputs."""

import json
import re
from collections import Counter
from datetime import timedelta

from ..briefing import require
from .sample import utc

ARMS = ("baseline", "day", "week", "selective")
HEADER = re.compile(r"^Daily context briefing for ([\w'-]+)\b", re.IGNORECASE)
TODAY = re.compile(r"\b(today|tonight)\b", re.IGNORECASE)
HOLD = re.compile(
    r"\b(decided|decision[s]?|prefer\w*|confirmed|remember|always|never|agreed|important|critical|"
    r"changed|shipped|completed|fixed|deployed|released|resolved|permanent|deadline[s]?|until|"
    r"next (week|month|year)|cancel\w*|correction|instead|no longer|must|do not|not|password|token)\b",
    re.IGNORECASE,
)
LOGGED = {"text_ack", "structured", "ordered_batch"}


def candidate(e, meta):
    """Match only identified daily-context stores. Require aligned UTC capture date."""
    row = e["payload"]
    fields = meta.get("metadata")
    if (
        e["kind"] != "create"
        or meta.get("origin") not in LOGGED
        or not isinstance(fields, dict)
        or fields.get("type") != "daily-context"
        or fields.get("date") != utc(e["available_at"]).date().isoformat()
        or any(row.get(k) for k in ("archived", "t_valid", "t_invalid"))
    ):
        return None
    match = HEADER.match(row["content"])
    return match[1].casefold() if match else None


def records(history):
    return [
        (e, feed)
        for e in history["events"]
        if e["kind"] == "create"
        and (feed := candidate(e, history["event_metadata"][str(e["sequence"])]))
    ]


def writer_dates(history):
    return {
        e["payload"]["id"]: history["event_metadata"][str(e["sequence"])]["metadata"]["date"]
        for e, _ in records(history)
    }


def plan(history, arm, until):
    """Freeze each intervention using only observations strictly before its deadline."""
    require(arm in ARMS, "unknown treatment")
    delay = timedelta(days=1 if arm == "day" else 7)
    candidates = records(history)
    actions = {}
    reasons = Counter()
    changed = {}
    for e in history["events"]:
        if e["kind"] in {"edit", "delete", "invalidate"}:
            key = e["payload"]["id"]
            when = utc(e["available_at"])
            changed[key] = min(when, changed.get(key, when))
    for e, feed in candidates:
        stamp = utc(e["available_at"])
        deadline = stamp + delay
        mid = e["payload"]["id"]
        text = e["payload"]["content"]
        if arm == "baseline":
            reasons["untouched"] += 1
        elif deadline >= until:
            reasons["pending"] += 1
        elif mid in changed and changed[mid] <= deadline:
            reasons["changed"] += 1
        elif arm == "selective" and not TODAY.search(text):
            reasons["no_today"] += 1
        elif arm == "selective" and HOLD.search(text):
            reasons["protected_cue"] += 1
        elif arm == "selective" and not any(
            feed == other
            and stamp.date() < utc(n["available_at"]).date()
            and utc(n["available_at"]) < deadline
            and (n["payload"]["id"] not in changed or changed[n["payload"]["id"]] > deadline)
            for n, other in candidates
        ):
            reasons["no_successor"] += 1
        else:
            actions[mid] = deadline.isoformat()
            reasons["expire"] += 1
    return actions, dict(reasons)


def checks(history):
    """Known-source challenge. Choose the first near-front phrase without using results."""
    # Stay inside the first preview and exclude the repeated header. An overlap
    # query deliberately favors retrieval and is never counted as natural traffic.
    bodies = {
        e["payload"]["id"]: e["payload"]["content"]
        for e in history["events"]
        if e["kind"] == "create"
    }
    for e in history["events"]:
        if e["kind"] == "edit" and "content" in e["payload"]:
            bodies[e["payload"]["id"]] = e["payload"]["content"]
    phrases = {}
    for e, _ in records(history):
        mid = e["payload"]["id"]
        text = bodies[mid]
        matches = list(re.finditer(r"\b\w+\b", text[70:340]))
        if len(matches) >= 7:
            phrases[mid] = text[70 + matches[0].start() : 70 + matches[6].end()]
    return phrases


def cases_with_checks(root, manifest):
    rows = json.loads((root / "cases.json").read_text())
    final = manifest["phases"][-1]
    history = json.loads((root / f"phase-{final['index']}.json").read_text())
    time = (utc(history["end"]) + timedelta(microseconds=1)).isoformat()
    for mid, phrase in checks(history).items():
        for mode in ("current", "history"):
            args = {
                "query": phrase,
                "limit": 5,
                "state_mode": mode,
                "format": "detailed",
            }
            rows.append(
                {
                    "clock": time,
                    "split": "challenge",
                    "target": mid,
                    "mode": mode,
                    "cases": [{"tool_args": args, "intent_before_call": None}],
                }
            )
    return rows
