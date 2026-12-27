"""Aggregate coverage and paired retrieval after freezing the field replay. Offline only."""

import argparse
import json
import os
import random
import sqlite3
import traceback
from collections import Counter, defaultdict
from contextlib import closing
from datetime import timedelta
from pathlib import Path

from ..briefing import require
from ..selective import DayTask, decide
from ..trace_inventory import inspect_backup
from .baseline import checksum
from .field_cache import checked_root
from .field_inputs import checkpoint, inventory, source_index
from .field_policy import ARMS, records, writer_dates
from .observed import compare, extract, linked, measure, private, question
from .restore import digest
from .sample import new_private_dir, save, utc
from .semantic_vectors import locator, offline


def read(path):
    return json.loads(private(path).read_text())


def original_gate(event, info):
    """Audit the original format gate only, without generating an extraction."""
    meta = info.get("metadata") or {}
    task = None
    fields = ("weekday", "project", "action")
    if all(isinstance(meta.get(k), str) for k in fields):
        task = DayTask(*(meta[k] for k in fields))
    return decide("selective_expiry", event["payload"]["content"], task, None).reason


def revisions(history):
    """Keep earlier bodies available for comparing recorded text after replay only."""
    versions = defaultdict(list)
    for event in history["events"]:
        payload = event["payload"]
        if event["kind"] in {"create", "edit"} and "content" in payload:
            versions[payload["id"]].append(
                (utc(event["available_at"]), event["sequence"], payload["content"])
            )
    return {k: sorted(v) for k, v in versions.items()}


def match_body(versions, key, clock, span):
    for time, _, body in reversed(versions.get(key, ())):
        if time >= clock:
            continue
        if body.strip() == span:
            return "full_text"
        # A clipped prefix is evidence only for the part actually shown.
        if span.endswith("…") and len(span) > 1 and body.startswith(span[:-1]):
            return "visible_prefix"
        if span and span in body:
            return "visible_excerpt"
        return "text_unmatched"
    return "no_prior_version"


def prior_coverage(indices, cases, original, baseline, source_maps, versions=None):
    out = Counter()
    for i in indices:
        if i not in original:
            continue
        clock = utc(cases[i]["clock"])
        slots = original[i]["ids"][:5]
        hits = Counter(baseline[i]["ids"][:5])
        out["paired"] += 1
        for rank, key in enumerate(slots):
            out["slots"] += 1
            for name, created in source_maps.items():
                out[name] += key in created and created[key] < clock
            if versions is not None:
                status = match_body(versions, key, clock, original[i]["spans"][rank])
                out[status] += 1
                if hits[key] and status in {
                    "full_text",
                    "visible_prefix",
                    "visible_excerpt",
                }:
                    out["recovered_text_supported"] += 1
            if hits[key]:
                require(
                    key in source_maps["expanded"] and source_maps["expanded"][key] < clock,
                    "hit without prior evidence",
                )
                hits[key] -= 1
                out["recovered"] += 1
    return dict(out)


def missing_reason(key, clock, archives, fetched):
    """Post-replay attribution only. Never return a body or alter source membership."""
    stamp = checkpoint(clock, archives)
    if key in fetched and fetched[key] < clock:
        return "prior_log_not_admitted"
    if stamp is not None and key in archives[stamp][3]:
        return "checkpoint_not_admitted"
    if any(key in ids and cut < clock for cut, _, _, ids in archives.values()):
        return "absent_from_newer_checkpoint"
    if any(key in ids for _, _, _, ids in archives.values()):
        return "checkpoint_too_late"
    if key in fetched:
        return "log_too_late"
    return "unobserved"


def audit_gaps(paths, manifest, missing, fetched):
    archives, provenance = inventory(paths)
    require(provenance == manifest["inventory"], "archive inventory changed")
    result = {}
    for name, slots in missing.items():
        reasons = Counter(missing_reason(k, t, archives, fetched) for k, t in slots)
        result[name] = {
            "slots": len(slots),
            "unique_ids": len({k for k, _ in slots}),
            "reasons": dict(reasons),
        }
    return result


def review_form(rows, frozen, output):
    """Private, outcome-selected loss audit. No identity keys or policy labels in the form."""
    rng = random.Random(42)
    entries = []
    for i, row in enumerate(rows):
        if row["split"] != "development":
            continue
        pair = frozen[i]
        left, right = pair["baseline"], pair["selective"]
        if left["observation"]["visible"] == right["observation"]["visible"]:
            continue
        for swap in (False, True):
            entries.append((i, swap))
    rng.shuffle(entries)
    forms = []
    for number, (i, swap) in enumerate(entries):
        arms = ("selective", "baseline") if swap else ("baseline", "selective")
        form = {
            "index": number,
            "clock": rows[i]["clock"],
            "request": rows[i]["cases"][0]["tool_args"],
            "verdict": None,
            "lost_evidence": [],
            "obsolete_material": [],
            "uncertain": [],
        }
        for side, arm in zip(("A", "B"), arms, strict=True):
            form[side] = "\n".join(b["text"] for b in frozen[i][arm]["packet"]["content"])
        forms.append(form)
    save(output / "review.json", forms)
    save(output / "order.json", entries)
    return len(entries) // 2


def delta(base, other, query):
    a, b = base["ids"], other["ids"]
    result = {
        "ranks_changed": int(a != b),
        "top5_changed": int(a[:5] != b[:5]),
        "visible_changed": int(base["visible_digest"] != other["visible_digest"]),
        "head_changed": int(a[:1] != b[:1]),
        "became_empty": int(bool(a) and not b),
    }
    if query:
        left, right = base["reader"]["quote"], other["reader"]["quote"]
        result.update(
            questions=1,
            answered=int(bool(right)),
            quote_changed=int(left != right),
            quote_lost=int(bool(left) and not right),
            quote_gained=int(bool(right) and not left),
            prior_quote_absent=int(bool(left) and not any(left in span for span in other["spans"])),
        )
    return result


def summarize(indices, cases, observations, raw, original, briefings):
    summary = {}
    for arm in ARMS:
        counts = Counter()
        for i in indices:
            when = utc(cases[i]["clock"])
            item = observations[arm][i]
            ref = observations["baseline"][i]
            top = item["ids"][:5]
            old = {k for k, t in briefings.items() if t + timedelta(days=7) < when}
            counts.update(delta(ref, item, question(cases[i]["cases"][0])))
            counts.update(
                cases=1,
                shown=len(item["ids"]),
                empty=int(not top),
                top5=len(top),
                old_top5=sum(k in old for k in top),
                brief_top5=sum(k in briefings for k in top),
                old_any=sum(k in old for k in item["ids"]),
                other_top5=sum(k not in briefings for k in top),
                expired_returned=raw[i][arm]["expired_returned"],
                exposed=int(raw[i][arm]["expired"] > 0),
                tokens=raw[i][arm]["observation"]["tokens"],
            )
        paired = {i: observations[arm][i] for i in indices}
        summary[arm] = {"stats": dict(counts), "recorded": compare(original, paired)}
    return summary


def challenge(indices, cases, observations, actions, *, modes=("current", "history"), arms=ARMS):
    """Keep the original-ID and literal evidence targets separate for each arm."""
    output = {}
    for mode in modes:
        mode_indices = [i for i in indices if cases[i]["mode"] == mode]
        output[mode] = {}
        for arm in arms:
            counters = {"all": Counter(), "selected": Counter(), "others": Counter()}
            for i in mode_indices:
                mid = cases[i]["target"]
                target = cases[i]["cases"][0]["tool_args"]["query"]
                item = observations[arm][i]
                ids = item["ids"][:5]
                baseline = observations["baseline"][i]["ids"][:5]
                metrics = {
                    "n": 1,
                    "top5": int(mid in ids),
                    "first": int(ids[:1] == [mid]),
                    "literal": int(any(target in s for s in item["spans"])),
                    "exact_in_source": int(mid in ids and target in item["spans"][ids.index(mid)]),
                    "source_lost": int(mid in baseline and mid not in ids),
                    "source_gained": int(mid not in baseline and mid in ids),
                }
                counters["all"].update(metrics)
                counters["selected" if mid in actions["selective"] else "others"].update(metrics)
            output[mode][arm] = {k: dict(v) for k, v in counters.items()}
    return output


def reuse(history, actions):
    result = {}
    for arm, deadlines in actions.items():
        direct, ranked, linked_ids = set(), set(), set()
        for e in history["events"]:
            p = e["payload"]
            if e["kind"] == "access":
                key = p["id"]
                if key not in deadlines or utc(e["available_at"]) <= utc(deadlines[key]):
                    continue
                origin = history["event_metadata"][str(e["sequence"])]["origin"]
                if origin == "direct_id":
                    direct.add(key)
                if origin == "ranked_return":
                    ranked.add(key)
            if (
                e["kind"] == "link"
                and history["event_metadata"][str(e["sequence"])]["origin"] != "archive_at_cutoff"
            ):
                for key in (p["source"], p["target"]):
                    if key in deadlines and utc(e["available_at"]) > utc(deadlines[key]):
                        linked_ids.add(key)
        result[arm] = {
            "expired": len(deadlines),
            "direct": len(direct),
            "ranked": len(ranked),
            "linked": len(linked_ids),
        }
    return result


def verify_day(args, entries, day):
    start = utc(day + "T00:00:00+00:00")
    end = start + timedelta(days=1, microseconds=-1)
    require(
        utc(args["start"]) == start and utc(args["end"]) == end,
        "unexpected time window",
    )
    require(all(start <= utc(r["created_at"]) <= end for r in entries), "out-of-day result")


def dated_control(directory, initial, rows, results, actions, original, history):
    """Verify unchanged source state and count paired gains and losses with a known day."""
    audit = read(directory / "verified.json")
    for key in (
        "state",
        "images",
        "model",
        "product",
        "mcp",
        "plan_sha",
        "requests_sha",
        "decisions_sha",
    ):
        require(audit[key] == initial[key], "dated trial provenance changed")
    for field in ("results", "dated", "decisions"):
        require(
            checksum(directory / (field + ".json")) == audit[field + "_sha"],
            "dated receipt mismatch",
        )
    inputs = read(directory / "dated.json")
    packets = read(directory / "results.json")
    dates = writer_dates(history)
    controls = {row["target"]: i for i, row in enumerate(rows) if row.get("mode") == "history"}
    require(
        len(packets) == len(inputs) == audit["cases"] == audit["rechecked"] == 2 * len(controls)
        and Counter(row["target"] for row in inputs) == Counter({k: 2 for k in controls}),
        "missing dated trial",
    )
    arms = ("baseline", "selective")
    outcomes = {arm: {} for arm in arms}
    pairs = Counter()
    old = {}
    for i, case in enumerate(inputs):
        mid = case["target"]
        ref = controls[mid]
        args = case["cases"][0]["tool_args"]
        question_text = args["query"]
        require(
            case["clock"] == rows[ref]["clock"]
            and {k: v for k, v in args.items() if k not in {"start", "end"}}
            == rows[ref]["cases"][0]["tool_args"],
            "changed history request",
        )
        for arm in arms:
            response = packets[str(i)][arm]
            parsed = extract(response["packet"], question_text)
            outcomes[arm][i] = parsed
            require(
                response["observation"]["index"] == i
                and digest(parsed["ids"]) == response["observation"]["ranks"]
                and digest("\n".join(b["text"] for b in response["packet"]["content"]))
                == response["observation"]["visible"],
                "dated packet drift",
            )
            hit = mid in parsed["ids"][:5]
            if case["mode"] == "history":
                require(args == rows[ref]["cases"][0]["tool_args"], "bounded control")
                require((mid, arm) not in old, "duplicate history query")
                old[mid, arm] = hit
                pairs[arm + "_changed_on_repeat"] += parsed["ids"] != original[arm][ref]["ids"]
                pairs[arm + "_text_changed_on_repeat"] += (
                    parsed["visible_digest"] != original[arm][ref]["visible_digest"]
                )
                require(
                    results[ref][arm]["observation"]["available"]
                    == response["observation"]["available"],
                    "changed corpus size",
                )
            else:
                require(case["mode"] == "dated", "unknown control")
                entries = response["packet"]["structuredContent"]["results"]
                verify_day(args, entries, dates[mid])
                pairs[arm + "_rows_checked"] += len(entries)
                pairs[arm + "_only_one_result"] += len(entries) == 1
                was = old.pop((mid, arm))
                pairs[arm + "_gained"] += hit and not was
                pairs[arm + "_lost"] += was and not hit
        if case["mode"] == "dated":
            pairs["between_arm_differences"] += (
                outcomes["baseline"][i]["ids"] != outcomes["selective"][i]["ids"]
            )
    require(not old, "missing dated pair")
    return {
        "stats": challenge(
            range(len(inputs)),
            inputs,
            outcomes,
            actions,
            modes=("history", "dated"),
            arms=arms,
        ),
        "differences": dict(pairs),
        "rechecked": audit["rechecked"],
        "distinct_days": len({dates[k] for k in controls}),
    }


def report(inputs, root, trial, output, dated=None, *, audit_sources=False):
    manifest = checked_root(root)
    rows = read(root / "requests.json")
    n = 50 + manifest["supplemental"]
    require(rows[:n] == read(root / "cases.json"), "incorrect sample")
    paths = locator(inputs)
    require(
        rows[:50] == read(paths["sample"] / "development.json"),
        "development set changed",
    )
    location = paths["db"].resolve(strict=True)
    inspect_backup(location)
    with closing(sqlite3.connect(location.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        history, status = linked(db, rows[:n])
    prior, observed = measure(rows[:n], history)
    log, fetch = [{k: utc(v) for k, v in m.items()} for m in read(root / "source-times.json")]
    verified = []
    frozen = {}
    review = {arm: {} for arm in ARMS}
    coverage = {"development": Counter(), "briefing": Counter()}
    missing = {name: [] for name in coverage}
    for phase in manifest["phases"]:
        d = trial / f"phase-{phase['index']}"
        audit = read(d / "verified.json")
        raw = read(d / "results.json")
        actions = read(d / "decisions.json")
        h = read(root / f"phase-{phase['index']}.json")
        expected = set(phase["indices"])
        if phase == manifest["phases"][-1]:
            expected.update(range(n, len(rows)))
        require(
            audit["cases"] == audit["rechecked"] == len(expected)
            and checksum(d / "results.json") == audit["results_sha"]
            and checksum(d / "decisions.json") == audit["decisions_sha"]
            and checksum(root / "plan.json") == audit["plan_sha"]
            and checksum(root / "requests.json") == audit["requests_sha"]
            and set(map(int, raw)) == expected
            and not frozen.keys() & expected,
            "phase drift",
        )
        if verified:
            require(
                all(audit[k] == verified[0][k] for k in ("images", "model", "product", "mcp")),
                "pin drift",
            )
        for key, body in raw.items():
            i = int(key)
            require(set(body) == set(ARMS), "missing arm")
            for arm, record in body.items():
                parsed = extract(record["packet"], question(rows[i]["cases"][0]))
                metrics = record["observation"]
                require(
                    metrics["index"] == i
                    and digest(parsed["ids"]) == metrics["ranks"]
                    and digest("\n".join(b["text"] for b in record["packet"]["content"]))
                    == metrics["visible"],
                    "packet drift",
                )
                review[arm][i] = parsed
            frozen[i] = body
        maps = {"log": log, "fetch": fetch, "expanded": source_index(h)}
        versions = revisions(h)
        for name, interval in (("development", range(50)), ("briefing", range(50, n))):
            for i in expected.intersection(interval, prior):
                clock = utc(rows[i]["clock"])
                for key in prior[i]["ids"][:5]:
                    if maps["expanded"].get(key, clock) >= clock:
                        missing[name].append((key, clock))
            coverage[name].update(
                prior_coverage(
                    expected.intersection(interval),
                    rows,
                    prior,
                    review["baseline"],
                    maps,
                    versions,
                )
            )
        verified.append(audit)
    require(set(frozen) == set(range(len(rows))), "incomplete field trial")
    briefings = {e["payload"]["id"]: utc(e["available_at"]) for e, _ in records(h)}
    strict = sum(
        original_gate(e, h["event_metadata"][str(e["sequence"])]) == "unknown_format"
        for e, _ in records(h)
    )
    result = {
        "development": summarize(range(50), rows, review, frozen, prior, briefings),
        "briefing": summarize(range(50, n), rows, review, frozen, prior, briefings),
        "challenge": challenge(range(n, len(rows)), rows, review, actions),
        "coverage": coverage,
        "reference": observed,
        "links": status,
        "reuse": reuse(h, actions),
        "decisions": audit["decisions"],
        "no_structured_task": strict,
        "aa": sum(t["rechecked"] for t in verified),
        "queries": sum(t["cache"].get("query_hits", 0) for t in verified),
        "source_vectors": sum(t["affected"]["verified_source_vectors"] for t in verified),
        "edges": sum(t["affected"]["edges"] for t in verified),
        "worker_s": sum(t["wall_s"] for t in verified),
    }
    if dated:
        result["dated"] = dated_control(
            dated / f"phase-{manifest['phases'][-1]['index']}",
            audit,
            rows,
            frozen,
            actions,
            review,
            h,
        )
    if audit_sources:
        result["missing"] = audit_gaps(paths, manifest, missing, fetch)
    dest = new_private_dir(output)
    result["review_pairs"] = review_form(rows, frozen, dest)
    save(dest / "observations.json", {**review, "recorded": prior})
    save(dest / "summary.json", result)
    print(json.dumps({k: result[k] for k in ("coverage", "aa", "queries", "reuse")}))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("inputs", "root", "trial", "output"):
        p.add_argument("--" + key, required=True, type=Path)
    p.add_argument("--dated", type=Path)
    p.add_argument("--audit-sources", action="store_true", help="trace missing IDs after replay")
    args = p.parse_args()
    os.umask(0o077)
    offline()
    try:
        report(
            args.inputs,
            args.root,
            args.trial,
            args.output,
            args.dated,
            audit_sources=args.audit_sources,
        )
    except Exception as exc:  # noqa: BLE001 - prevent payload disclosure
        frames = [
            (Path(f.filename).name, f.lineno) for f in traceback.extract_tb(exc.__traceback__)
        ]
        raise SystemExit(f"Field report failed ({type(exc).__name__}) {frames[-10:]}") from None
