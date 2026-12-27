"""Offline agreement with recorded development responses. No relevance labels or generation."""

import argparse
import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from itertools import combinations
from pathlib import Path

from ..trace_inventory import RECALL_NAMES, SERVERS
from .coverage import development
from .sample import new_private_dir, save, utc

UUID = r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}"
ID = re.compile(rf"^( *)ID: ({UUID})$", re.MULTILINE)
ITEM = re.compile(rf"^\[({UUID})\] ", re.MULTILINE)
HEADER = re.compile(r"^Found (\d+) memor(?:y|ies)(?: \(showing (\d+)\))?[^\n]*\n+")
BUDGET = re.compile(
    r"\n\[(?:Notes: [^\n]+ )?Response budget: showing (\d+) of (\d+) results; "
    r"(\d+) omitted\.[^\n]*\]\s*\Z"
)
TEXT_META = re.compile(r"(?: \[[^\]\n]+\])?(?: \(importance: [\d.]+\))? score=-?[\d.]+[^\n]*$")
EMPTY = "No memories found matching your query."
STOP = {
    "the",
    "and",
    "that",
    "this",
    "with",
    "for",
    "what",
    "where",
    "when",
    "from",
    "was",
    "how",
    "can",
    "you",
    "are",
    "our",
    "about",
    "have",
    "who",
    "why",
}


def private(path):
    if path.is_symlink() or path.stat().st_mode & 0o077:
        raise ValueError("use owner-only files")
    return path.resolve(strict=True)


def signature(args):
    return json.dumps(args, sort_keys=True, allow_nan=False)


def linked(db, cases):
    """Select only outputs linked by exact sampled root, instant and canonical arguments."""
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA temp_store=MEMORY")
    parents = {}
    if "parent_id" in {r[1] for r in db.execute("PRAGMA table_info(sessions)")}:
        parents = dict(db.execute("SELECT id,parent_id FROM sessions WHERE parent_id IS NOT NULL"))
    groups = {c["group"]: n for n, c in enumerate(cases)}
    if len(groups) != len(cases):
        raise ValueError("duplicate development group")
    matches = defaultdict(list)
    success = "lower(status)='success' AND lower(tool_name) LIKE '%recall%'"
    for (session,) in db.execute(f"SELECT DISTINCT session_id FROM tool_calls WHERE {success}"):
        root, seen = session, set()
        while root in parents:
            if root in seen:
                raise ValueError("cyclic sessions")
            seen.add(root)
            root = parents[root]
        n = groups.get(hashlib.sha256(str(root).encode()).hexdigest())
        if n is None:
            continue
        row = cases[n]
        clock, args = utc(row["clock"]), signature(row["cases"][0]["tool_args"])
        for key, name, server, started, raw in db.execute(
            "SELECT id, lower(trim(tool_name)), lower(trim(server_name)), started_at, input "
            f"FROM tool_calls WHERE session_id=? AND {success}",
            (session,),
        ):
            if name not in RECALL_NAMES and not (name == "recall" and server in SERVERS):
                continue
            if name == "recall_memory" and server and server not in SERVERS:
                continue
            try:
                if utc(started) == clock and signature(json.loads(raw)) == args:
                    matches[n].append(key)
            except (TypeError, ValueError, RecursionError, OSError, OverflowError):
                continue
    statuses, packets = Counter(), {}
    for n in range(len(cases)):
        keys = matches[n]
        if len(keys) != 1:
            statuses["ambiguous" if keys else "unlinked"] += 1
            continue
        statuses["unique"] += 1
        (raw,) = db.execute("SELECT output FROM tool_calls WHERE id=?", (keys[0],)).fetchone()
        if not raw:
            statuses["missing_output"] += 1
            continue
        try:
            packets[n] = json.loads(raw)
        except (ValueError, RecursionError, TypeError):
            statuses["malformed_output"] += 1
    return packets, dict(statuses)


def parse_visible(text):
    """Parse only the user-visible text. Never supplement a clipped span from metadata."""
    if text.strip() in (EMPTY, "No memories found."):
        return []
    items = list(ITEM.finditer(text))
    if items and items[0].start() == 0:
        results = []
        for i, m in enumerate(items):
            end = items[i + 1].start() if i + 1 < len(items) else len(text)
            span = text[m.end() : end].split("\n[Notes: ")[0].split("\n[Response budget:")[0]
            span = span.split("\n[Content shown as previews")[0].strip()
            results.append((m[1], span))
        return results
    header = HEADER.match(text)
    marks = list(ID.finditer(text))
    if not header or not marks or int(header[2] or header[1]) != len(marks):
        raise ValueError("uncertain header or ranks")
    indent = marks[0][1]
    required = {"": "Score:", "  ": "Created:", "   ": "Created:"}
    if indent not in required or required[indent] not in text[marks[-1].end() :]:
        raise ValueError("unrecognized or incomplete layout")
    result = []
    pos = header.end()
    for rank, m in enumerate(marks, 1):
        if m[1] != indent or pos >= m.start():
            raise ValueError("malformed mixed layout")
        body = text[pos : m.start()].strip()
        if indent == "  ":  # Current detailed layout, metadata follows each ID.
            if rank > 1:
                meta, sep, body = body.partition("\n\n")
                if not sep or "Created: " not in meta:
                    raise ValueError("uncertain detailed boundary")
        elif not indent:  # The old client returned each numbered detailed memory as a block.
            prefix = f"{rank}. "
            if rank > 1:
                marker = "\n" + prefix
                if body.count(marker) != 1 or "Score:" not in body.partition(marker)[0]:
                    raise ValueError("ambiguous detailed ordinal")
                body = body.partition(marker)[2]
            elif body.startswith(prefix):
                body = body[len(prefix) :]
            else:
                raise ValueError("missing first ordinal")
        else:
            if rank > 1:
                meta, sep, body = body.partition("\n\n")
                if not sep or "Created:" not in meta:
                    raise ValueError("uncertain numbered boundary")
            prefix = f"{rank}. "
            if not body.startswith(prefix):
                raise ValueError("ambiguous ordinal")
            body = body[len(prefix) :]
            body = TEXT_META.sub("", body)
        result.append((m[2], body.strip()))
        pos = m.end()
    return result


def terms(value):
    return {t for t in re.findall(r"\w{3,}", value.casefold()) if t not in STOP}


def read(question, visible):
    """A fixed sentence selector with an exact-citation contract and explicit abstention."""
    words = terms(question)
    rows = parse_visible(visible)
    best = None
    if words:
        for rank, (_, body) in enumerate(rows, 1):
            for sentence in re.split(r"(?<=[.!?])\s+|\n+", body):
                span = sentence.strip()
                overlap = len(words & terms(span))
                if overlap >= min(2, len(words)) and (best is None or overlap > best[0]):
                    best = overlap, rank, span
    if best is None:
        return {"abstain": True, "quote": "", "rank": None}
    if best[2] not in visible:
        raise ValueError("citation absent")
    return {"abstain": False, "quote": best[2], "rank": best[1]}


def question(case):
    args = case["tool_args"]
    queries = [args.get("query"), *args.get("queries", [])]
    return " ".join(q for q in queries if q) or case["intent_before_call"] or ""


def omitted_rows(text, shown, info):
    """Some client versions keep the pre-budget total in structuredContent.count."""
    header = HEADER.match(text)
    trailer = BUDGET.search(text)
    dropped = int(trailer[3]) if trailer else 0
    total = shown + dropped
    if trailer and (not dropped or int(trailer[1]) != shown or int(trailer[2]) != total):
        raise ValueError("ambiguous response budget")
    if header and (int(header[1]) != total or int(header[2] or header[1]) != shown):
        raise ValueError("header and budget disagree")
    if info is not None:
        cuts = info.get("truncation", {})
        count = info.get("count", shown)
        if type(count) is not int or count not in (shown, total):
            raise ValueError("inconsistent result count")
        omitted = cuts.get("omitted_results", 0)
        if type(omitted) is not int or omitted != dropped:
            raise ValueError("structured and visible omissions disagree")
        if dropped and (
            cuts.get("applied") is not True or cuts.get("reason") != "response_token_budget"
        ):
            raise ValueError("unverified truncation")
    return dropped


def extract(packet, query):
    if packet.get("isError") or packet.get("error"):
        raise ValueError("tool failure")
    if not all(b["type"] == "text" and isinstance(b["text"], str) for b in packet["content"]):
        raise ValueError("mixed channels")
    text = "\n".join(b["text"] for b in packet["content"])
    rows = parse_visible(text)
    ids = [r[0] for r in rows]
    if any(not body for _, body in rows):
        raise ValueError("empty evidence")
    if "structuredContent" in packet:
        info = packet["structuredContent"]
        if (
            info.get("error")
            or info.get("success") is False
            or ids != [r["memory_id"] for r in info["results"]]
        ):
            raise ValueError("metadata and visible rows disagree")
    omitted = omitted_rows(text, len(ids), packet.get("structuredContent"))
    return {
        "ids": ids,
        "omitted_rows": omitted,
        "visible_digest": hashlib.sha256(text.encode()).hexdigest(),
        "spans": [body for _, body in rows],
        "reader": read(query, text),
        "structured": "structuredContent" in packet,
    }


def measure(cases, packets):
    observations = {}
    for i, packet in packets.items():
        try:
            observations[i] = extract(packet, question(cases[i]["cases"][0]))
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    rows = list(observations.values())
    counts = {
        "packets": len(packets),
        "usable": len(rows),
        "unparsed": len(packets) - len(rows),
        "structured": sum(r["structured"] for r in rows),
        "empty": sum(not r["ids"] for r in rows),
        "ranked_rows": sum(len(r["ids"]) for r in rows),
        "clipped_packets": sum(r["omitted_rows"] > 0 for r in rows),
        "omitted_rows": sum(r["omitted_rows"] for r in rows),
        "answered": sum(not r["reader"]["abstain"] for r in rows),
        "abstained": sum(r["reader"]["abstain"] for r in rows),
    }
    return observations, counts


def compare(left, right):
    """Paired, directional counts. Empty successes are separate from missing cases."""
    keys = sorted(left.keys() & right.keys())
    out = Counter({"paired": len(keys)})
    for n in keys:
        a, b = left[n], right[n]
        x, y = a["ids"], b["ids"]
        out["same_visible"] += int(a["visible_digest"] == b["visible_digest"])
        out["both_empty"] += int(not x and not y)
        out["both_nonempty"] += int(bool(x and y))
        out["left_nonempty"] += int(bool(x))
        out["right_nonempty"] += int(bool(y))
        out["same_first"] += int(bool(x and y and x[0] == y[0]))
        out["same_nonempty_ranks"] += int(bool(x) and x == y)
        out["same_nonempty_spans"] += int(bool(x) and a["spans"] == b["spans"])
        out["left_top5"] += len(x[:5])
        out["right_top5"] += len(y[:5])
        out["common_top5"] += sum((Counter(x[:5]) & Counter(y[:5])).values())
        out["left_spans"] += len(a["spans"])
        out["same_spans_any_rank"] += sum((Counter(a["spans"]) & Counter(b["spans"])).values())
        u, v = a["reader"]["quote"], b["reader"]["quote"]
        out["both_answered"] += int(bool(u and v))
        out["both_abstained"] += int(not u and not v)
        out["lost_answer"] += int(bool(u) and not v)
        out["gained_answer"] += int(bool(v) and not u)
        out["same_answer"] += int(bool(u) and u == v)
        out["left_quote_in_right_evidence"] += int(bool(u) and any(u in s for s in b["spans"]))
    return dict(out)


def score(locator, packets_files, destination):
    """Score only the fixed development sample, writing per-case data to a new private directory."""
    paths = json.loads(private(locator).read_text())
    sample = Path(paths["sample"])
    private(sample / "development.json")
    cases = development(sample)
    path = private(Path(paths["db"]).resolve(strict=True))
    for suffix in ("-wal", "-journal"):
        side = Path(str(path) + suffix)
        if side.exists() and side.stat().st_size:
            raise ValueError("requires standalone database")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        history, status = linked(db, cases)
    records, summaries = {}, {}
    records["observed"], summaries["observed"] = measure(cases, history)
    for name, file in packets_files.items():
        if name not in {"stock", "slow", "fast"}:
            raise ValueError("unknown arm")
        packets = {}
        for row in json.loads(private(file).read_text()):
            i = row["index"]
            if type(i) is not int or i in packets or not 0 <= i < len(cases):
                raise ValueError("invalid or duplicate case index")
            packets[i] = row["packet"]
        records[name], summaries[name] = measure(cases, packets)
    pairs = {f"{a}_to_{b}": compare(records[a], records[b]) for a, b in combinations(records, 2)}
    report = {"development": len(cases), "linkage": status, "channels": summaries, "pairs": pairs}
    out = new_private_dir(destination)
    save(out / "observations.json", records)
    save(out / "counts.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    for arm in ("stock", "slow", "fast"):
        parser.add_argument("--" + arm, type=Path)
    opts = parser.parse_args()
    files = {k: getattr(opts, k) for k in ("stock", "slow", "fast") if getattr(opts, k)}
    try:
        print(json.dumps(score(opts.inputs, files, opts.output), indent=2))
    except Exception as exc:  # noqa: BLE001 - prevent disclosure of private error context
        raise SystemExit(f"Observation failed ({type(exc).__name__})") from None
