"""One fixed development corpus and two locally reviewed exports. Never run on hosted CI."""

import argparse
import os
import platform
import re
import subprocess
import sys
import time
import traceback
from collections import Counter
from contextlib import closing
from datetime import timedelta
from functools import partial
from pathlib import Path

from ..briefing import require
from ..clock import Event
from . import baseline
from .field_cache import checked_root
from .field_policy import checks, writer_dates
from .field_report import read
from .field_run import open_replay, sync_before
from .observed import private
from .packet_diff import describe
from .regression_review import review
from .replay import Vectors, controlled_environment, development, instrument, store_id
from .restore import digest
from .sample import new_private_dir, save, utc
from .semantic_vectors import Encoder, locator, offline, source_text, verified

DAY = timedelta(days=1)


def slice_events(history, dates, size):
    """Keep the briefing cohort plus a deterministic background and its induced edges."""
    events = history["events"]
    require(
        all(e["kind"] in {"create", "edit", "access", "link", "invalidate"} for e in events),
        "unsupported timeline mutation",
    )
    ids = {e["payload"]["id"] for e in events if e["kind"] == "create"}
    require(dates.keys() <= ids and (size is None or len(dates) <= size <= len(ids)), "bad slice")
    other = sorted(ids - dates.keys(), key=lambda key: digest([42, key]))
    kept = ids if size is None else set(dates) | set(other[: size - len(dates)])

    def retain(e):
        p = e["payload"]
        if e["kind"] == "link":
            return {p["source"], p["target"]} <= kept
        return p["id"] in kept

    return [Event(**e) for e in events if retain(e)]


def requests(rows, history, limit=12):
    """Independent of retrieval results. Never put source text, target IDs or labels in a query."""
    result = [{"kind": "logged", "args": r["cases"][0]["tool_args"]} for r in rows]
    natural = []
    for row in rows:
        text = (row["cases"][0]["intent_before_call"] or "").strip()
        if 20 <= len(text) <= 240 and text.endswith("?") and "\n" not in text:
            natural.append((text, utc(row["clock"])))
    for text, when in natural[:limit]:
        args = {
            "query": text,
            "limit": 5,
            "format": "detailed",
            "state_mode": "history",
            "end": (when - timedelta(microseconds=1)).isoformat(),
        }
        result.extend(
            [
                {"kind": "question", "args": args},
                {"kind": "recent", "args": dict(args, start=(when - 7 * DAY).isoformat())},
            ]
        )
    dates, hidden = writer_dates(history), checks(history)
    counts = Counter(dates.values())
    candidates = []
    for key, stamp in dates.items():
        day = utc(stamp + "T00:00:00+00:00")
        if counts[stamp] == 1 and key in hidden and day + 6 * DAY < utc(history["end"]):
            candidates.append((day, key))
    require(candidates, "no unambiguous date controls")
    labels = []
    for i, (day, key) in enumerate(sorted(candidates, key=digest_date)[:limit]):
        approx = day + (2 if i % 2 else -2) * DAY
        query = f"What was in my daily briefing on the {day:%A} around {approx:%B %d, %Y}?"
        args = {"query": query, "limit": 5, "format": "detailed", "state_mode": "history"}
        bounded = dict(
            args,
            start=(approx - 3 * DAY).isoformat(),
            end=(approx + 4 * DAY - timedelta(microseconds=1)).isoformat(),
        )
        labels.append(
            {
                "index": len(result),
                "target": store_id(key),
                "span": hidden[key],
                "day": day.date().isoformat(),
            }
        )
        result.extend([{"kind": "unbounded", "args": args}, {"kind": "week", "args": bounded}])
    return result, labels


def digest_date(item):
    return digest([42, item[0].isoformat()])


def prepare(opts):
    offline()
    paths = locator(opts.inputs)
    plan = checked_root(opts.root)
    rows = development(private(paths["sample"] / "development.json"))
    require(rows == read(opts.root / "cases.json")[:50], "sample mismatch")
    history = read(opts.root / f"phase-{plan['phases'][-1]['index']}.json")
    cases, labels = requests(rows, history)
    save(opts.output / "requests.json", cases)
    save(opts.output / "labels.json", labels)
    # Only new questions need encoding. Keep the existing field cache immutable.
    with closing(Encoder(paths["models"], threads=2)) as encoder:
        bank = {
            source_text(q): encoder.query(q)
            for r in cases
            if r["kind"] != "logged"
            for q in [r["args"]["query"]]
        }
        save(opts.output / "extra.json", {"model": encoder.config, "vectors": bank})


class TrialVectors(Vectors):
    def __init__(self, *args, bank):
        super().__init__(*args)
        require(bank["model"] == self.encoder.config, "query model drift")
        self.extra = bank["vectors"]

    def query(self, text):
        key = source_text(text)
        if key not in self.extra:
            return super().query(text)
        self.stats["query_hits"] += 1
        return verified(self.extra[key])


def normalized(packet):
    structured = dict(packet["structuredContent"])
    structured.pop("query_time_ms", None)
    return digest({**packet, "structuredContent": structured})


def worker(opts):
    root, out = opts.root, opts.output
    revision = getattr(opts, "reviewed_" + opts.arm)
    target = new_private_dir(out / opts.arm)
    plan = checked_root(root)
    cache = read(root / "query-cache.json")
    require(
        baseline.checksum(private(root / "vectors.sqlite")) == cache["vectors_sha"], "cache changed"
    )
    history = read(root / f"phase-{plan['phases'][-1]['index']}.json")
    cases = read(out / "requests.json")
    events = slice_events(history, writer_dates(history), None if opts.full else 512)
    stop = utc(history["end"]) + timedelta(microseconds=1)
    bank = read(out / "extra.json")
    with open_replay(
        opts.repo,
        root,
        locator(opts.inputs),
        target,
        utc(history["start"]),
        events,
        history["event_metadata"],
        revision=revision,
        prepare=partial(instrument, maintenance=False),
        vectors=partial(TrialVectors, bank=bank),
    ) as (engine, encoder, frozen, client, images):
        sync_before(engine, stop)
        require(engine.cursor == len(events) and not any(engine.jobs.values()), "incomplete replay")
        before = engine.verify()
        frozen_packets = {}
        order = list(range(len(cases)))
        if opts.arm == "candidate":
            order.reverse()
        for indices in (order, reversed(order)):
            for i in indices:
                engine._apply(
                    Event(stop.isoformat(), i, "probe", {"index": i, "args": cases[i]["args"]})
                )
                packet = engine.packets.pop()["packet"]
                info = engine.probes.pop()
                require(not packet.get("isError") and info["index"] == i, "invalid response")
                if i in frozen_packets:
                    require(normalized(frozen_packets[i]) == normalized(packet), "repeat changed")
                else:
                    frozen_packets[i] = packet
        require(
            engine.verify() == before
            and not encoder.stats
            and client.completed == frozen.stats["query_hits"]
            and engine.affected["upserts"] == frozen.stats["document_hits"],
            "source or cache drift",
        )
        save(target / "packets.json", frozen_packets)
        receipt = {
            "revision": revision,
            "state": before,
            "clock": stop.isoformat(),
            "images": images,
            "model": encoder.config,
            "mcp": baseline.MCP,
            "cases": digest(cases),
            "queries": digest(bank),
            "tokenizer": baseline.checksum(locator(opts.inputs)["tokenizer"]),
            "plan": baseline.checksum(root / "plan.json"),
            "vectors": cache["vectors_sha"],
            "requests": len(cases),
            "sources": len(engine.sources),
            "verified_edges": engine.affected["edges"],
            "searches": client.completed,
            "packets": baseline.checksum(target / "packets.json"),
        }
    save(target / "receipt.json", receipt)


def compare(out, revisions):
    pins, packets = [], []
    for arm, revision in zip(("base", "candidate"), revisions, strict=True):
        report = read(out / arm / "receipt.json")
        path = out / arm / "packets.json"
        require(
            report.pop("revision") == revision and report.pop("packets") == baseline.checksum(path),
            "revision or packet mismatch",
        )
        saved = read(path)
        require(
            set(saved) == {str(i) for i in range(report["requests"])} and saved, "incomplete run"
        )
        pins.append(report)
        packets.append(saved)
    require(
        pins[0] == pins[1]
        and pins[0]["cases"] == digest(read(out / "requests.json"))
        and pins[0]["queries"] == digest(read(out / "extra.json")),
        "unmatched environment or input state",
    )
    left, right = packets
    changed = [int(i) for i in left if normalized(left[i]) != normalized(right[i])]
    return {
        "status": "review" if changed else "matched",
        "changed": changed,
        "revisions": revisions,
        "sources": pins[0]["sources"],
        "requests": len(left),
        "differences": describe(left, right),
    }


def run(opts):
    require(not os.getenv("DOCKER_HOST") and not os.getenv("CI"), "local trusted machine only")
    revisions = [opts.reviewed_base, opts.reviewed_candidate]
    require(
        all(re.fullmatch("[0-9a-f]{40}", v) for v in revisions), "full reviewed commits required"
    )
    if opts.arm:
        private(opts.output)
        require(
            not any((p / ".git").exists() for p in opts.output.resolve().parents),
            "private root required",
        )
        worker(opts)
        return 0
    start = time.monotonic()
    new_private_dir(opts.output)
    with controlled_environment():
        prepare(opts)
        labels = baseline.checksum(opts.output / "labels.json")
        for arm in ("base", "candidate"):
            env = {**os.environ, "PYTHONHASHSEED": "42"}
            with (opts.output / (arm + ".log")).open("x") as log:
                subprocess.run(
                    [sys.executable, "-B", "-m", __spec__.name, *sys.argv[1:], "--arm", arm],
                    env=env,
                    stdout=log,
                    stderr=log,
                    check=True,
                )
            print(arm + " verified", flush=True)
    summary = compare(opts.output, revisions)
    require(labels == baseline.checksum(opts.output / "labels.json"), "labels changed")
    summary["labels"] = labels
    summary["python"] = platform.python_version()
    pilot = Path(__file__).resolve().parents[1]
    summary["harness"] = digest(
        {
            str(p.relative_to(pilot)): baseline.checksum(p)
            for p in pilot.rglob("*")
            if p.suffix in {".py", ".mjs", ".yaml"}
        }
    )
    review(opts.output, summary["status"] == "matched")
    summary["elapsed_s"] = round(time.monotonic() - start, 2)
    save(opts.output / "comparison.json", summary)
    print(summary["status"])
    return 0 if summary["status"] == "matched" else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("repo", "inputs", "root", "output"):
        p.add_argument("--" + key, required=True, type=Path)
    p.add_argument("--reviewed-base", required=True)
    p.add_argument("--reviewed-candidate", required=True)
    p.add_argument("--full", action="store_true")
    p.add_argument("--arm", choices=("base", "candidate"), help=argparse.SUPPRESS)
    os.umask(0o077)
    try:
        raise SystemExit(run(p.parse_args()))
    except Exception as exc:  # noqa: BLE001 - conceal private payloads
        frames = [
            (Path(f.filename).name, f.lineno) for f in traceback.extract_tb(exc.__traceback__)
        ]
        print(f"Regression failed ({type(exc).__name__}) {frames[-8:]}", file=sys.stderr)
        raise SystemExit(2) from None
