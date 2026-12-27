"""Explain paired differences in frozen historical MCP packets. No service or model calls."""

import argparse
import json
import re
from collections import Counter
from itertools import combinations
from pathlib import Path

from ..briefing import require
from ..clock.model import instant
from .baseline import checksum
from .observed import private
from .replay import POLICIES, development, store_id
from .restore import digest
from .semantic_vectors import locator

# renderTextBlock in the pinned client emits this decoration before the ID.
# Classify it only when structured results (including source text) are identical.
RELATIONS = re.compile(r" relations=\d+(?=\n   ID: )")


def describe(left, right):
    counts = Counter()
    require(left.keys() == right.keys(), "different probe indices")
    for index, a in left.items():
        b = right[index]
        x, y = a["structuredContent"], b["structuredContent"]
        u, v = x["results"], y["results"]
        ids, other = [[row["memory_id"] for row in rows] for rows in (u, v)]
        text, after = ["\n".join(part["text"] for part in p["content"]) for p in (a, b)]
        common = min(len(ids), len(other))
        cuts = [p.get("truncation", {}).get("omitted_results", 0) for p in (x, y)]
        counts["cases"] += 1
        counts["visible_changed"] += text != after
        counts["relation_count_only"] += (
            text != after
            and u == v
            and RELATIONS.sub("", text) == RELATIONS.sub("", after)
        )
        counts["ranks_changed"] += ids != other
        counts["first_changed"] += ids[:1] != other[:1]
        counts["top_five_changed"] += ids[:5] != other[:5]
        counts["changed_shared_prefix"] += ids[:common] != other[:common]
        counts["budget_prefix_only"] += (
            len(ids) != len(other)
            and ids[:common] == other[:common]
            and max(cuts) > 0
            and len(ids) + cuts[0] == len(other) + cuts[1]
        )
        counts["omitted_left"] += cuts[0]
        counts["omitted_right"] += cuts[1]
        counts["score_changed_at_same_rank_and_id"] += any(
            l["memory_id"] == r["memory_id"]
            and l.get("final_score") != r.get("final_score")
            for l, r in zip(u, v)
        )
    return dict(counts)


def load(root, arm):
    path = root / ("arm-" + arm)
    result = json.loads(private(path / "result.json").read_text())
    saved = json.loads(private(path / "packets.json").read_text())
    require(result["stats"]["arm"] == arm, "unexpected policy")
    records = {}
    for packet, obs in zip(saved, result["observations"], strict=True):
        index = packet["index"]
        body = packet["packet"]
        rows = body["structuredContent"]["results"]
        require(
            index == obs["index"]
            and index not in records
            and digest([r["memory_id"] for r in rows]) == obs["ranks"]
            and digest([r.get("content", "") for r in rows]) == obs["evidence"]
            and digest("\n".join(p["text"] for p in body["content"])) == obs["visible"],
            "frozen packet mismatch",
        )
        records[index] = body
    require(set(records) == set(range(50)), "incomplete packet inventory")
    return result, records


def source_coverage(events, cases, recorded, returned):
    """Partition prior top-five slots by source availability before each probe."""
    created = {}
    for event in events:
        require(event["kind"] != "delete", "coverage requires a no-deletes replay")
        if event["kind"] == "create":
            key = store_id(event["payload"]["id"])
            require(key not in created, "duplicate source ID")
            created[key] = instant(event["available_at"])
    counts = Counter(dict.fromkeys(("slots", "absent", "late", "present", "shared"), 0))
    for key, observed in recorded.items():
        index = int(key)
        require(index in returned, "unknown reference case")
        now = instant(cases[index]["clock"])
        rows = returned[index]["structuredContent"]["results"]
        replayed = Counter(r["memory_id"] for r in rows[:5])
        for mid in observed["ids"][:5]:
            counts["slots"] += 1
            if mid not in created:
                counts["absent"] += 1
            elif created[mid] >= now:  # probes precede completions at equal timestamps
                counts["late"] += 1
            else:
                counts["present"] += 1
                if replayed[mid]:
                    counts["shared"] += 1
                    replayed[mid] -= 1
    return dict(counts)


def compare(root, repeat=None, *, inputs=None, timeline=None):
    """Compare policies within one run, or each policy with an independent repeat."""
    roots = (root,) if repeat is None else (root, repeat)
    loaded = {(d, a): load(d, a) for d in roots for a in POLICIES}
    if repeat is None:
        pairs = [
            (a + "_to_" + b, (root, a), (root, b)) for a, b in combinations(POLICIES, 2)
        ]
    else:
        require(root.resolve() != repeat.resolve(), "use different runs")
        pairs = [(a, (root, a), (repeat, a)) for a in POLICIES]
    output = {}
    if inputs or timeline:
        require(
            inputs and timeline and not repeat, "provide both inputs for a single run"
        )
        sample = private(locator(inputs)["sample"] / "development.json")
        result, packets = loaded[root, "stock"]
        require(
            result["input_digest"]
            == digest([checksum(private(timeline)), checksum(sample)]),
            "timeline or sample changed",
        )
        observed = json.loads(
            private(root / "evaluation/observations.json").read_text()
        )
        output["prior_top_five"] = source_coverage(
            json.loads(timeline.read_text())["events"],
            development(sample),
            observed["observed"],
            packets,
        )
    for label, left, right in pairs:
        a, x = loaded[left]
        b, y = loaded[right]
        for field in (
            "input_digest",
            "product",
            "model",
            "mcp",
            "images",
            "start",
            "end",
        ):
            require(a[field] == b[field], "provenance mismatch")
        for field in ("events", "jobs"):
            require(a["stats"][field] == b["stats"][field], "schedule mismatch")
        output[label] = describe(x, y)
        if repeat is not None:
            require(a["stats"]["rate"] == b["stats"]["rate"], "different rates")
            output[label]["same_score_trace"] = (
                a["stats"]["score_trace"] == b["stats"]["score_trace"]
            )
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--repeat", type=Path)
    parser.add_argument("--inputs", type=Path)
    parser.add_argument("--timeline", type=Path)
    args = parser.parse_args()
    try:
        report = compare(
            args.root, args.repeat, inputs=args.inputs, timeline=args.timeline
        )
        print(json.dumps(report, sort_keys=True))
    except Exception as exc:  # noqa: BLE001 - prevent disclosure of private error context
        raise SystemExit(f"Packet comparison failed ({type(exc).__name__})") from None
