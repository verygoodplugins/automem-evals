"""Paired as-of briefing interventions on fresh, local stores. No production endpoints."""

import argparse
import json
import os
import subprocess
import sys
import time
import traceback
from contextlib import ExitStack, contextmanager
from datetime import timedelta
from itertools import groupby
from pathlib import Path

from ..briefing import require
from ..clock import Event
from . import baseline
from .baseline import checksum
from .field_cache import checked_root
from .field_policy import ARMS, plan, writer_dates
from .isolated import connect, fresh
from .observed import private
from .replay import (
    COLLECTION,
    Replay,
    Vectors,
    VirtualTime,
    controlled_environment,
    instrument,
    store_id,
)
from .restore import chunks
from .sample import new_private_dir, save, utc
from .semantic import SearchCounter, dry
from .semantic_vectors import DIM, Encoder, bind_recall, locator, offline


def verify_overlay(engine, expected):
    for ids in chunks(list(expected), 128):
        rows = engine.graph.query(
            "MATCH (m:Memory) WHERE m.id IN $ids RETURN m.id,m.t_invalid,m.content,m.last_accessed",
            {"ids": ids},
        ).result_set
        points = engine.client.retrieve(COLLECTION, ids, with_payload=True, with_vectors=False)
        require(len(rows) == len(ids) == len(points), "missing source readback")
        graph = {k: (expiry, body, access) for k, expiry, body, access in rows}
        require(set(graph) == {p.id for p in points} == set(ids), "overlay ID mismatch")
        for p in points:
            source = engine.sources[p.id]
            require(
                graph[p.id]
                == (expected[p.id], source["content"], source["last_accessed"])
                == (
                    p.payload.get("t_invalid"),
                    p.payload["content"],
                    p.payload["last_accessed"],
                ),
                "overlay drift",
            )


def overlay(engine, previous, desired):
    """Change only the validity end. Abort the disposable project on any mismatch."""
    from qdrant_client import models

    keys = previous.keys() | desired.keys()
    changes = {k: desired.get(k) for k in sorted(keys) if previous.get(k) != desired.get(k)}
    for ids in chunks(list(changes), 128):
        rows = [{"id": k, "end": changes[k]} for k in ids]
        count = engine.graph.query(
            "UNWIND $rows AS row MATCH (m:Memory {id:row.id}) "
            "SET m.t_invalid=row.end RETURN count(m)",
            {"rows": rows},
        ).result_set
        require(count == [[len(rows)]], "partial overlay")
        ops = [
            models.SetPayloadOperation(
                set_payload=models.SetPayload(points=[k], payload={"t_invalid": changes[k]})
            )
            for k in ids
        ]
        replies = engine.client.batch_update_points(COLLECTION, ops, wait=True)
        require(
            len(replies) == len(ids)
            and all(r.status == models.UpdateStatus.COMPLETED for r in replies),
            "partial payloads",
        )
    verify_overlay(engine, {k: desired.get(k) for k in keys})


def visible_actions(engine, actions, clock, edits):
    visible = {}
    for key, when in actions.items():
        if utc(when) >= clock or (key in edits and edits[key] < clock):
            continue
        require(
            key in engine.sources
            and key == store_id(key)
            and not engine.sources[key].get("t_invalid"),
            "unknown validity",
        )
        visible[key] = when
    return visible


def sync_before(engine, when):
    while engine.cursor < len(engine.events):
        event = engine.events[engine.cursor]
        instant = utc(event.available_at)
        if instant >= when:
            break
        engine.now = instant
        engine._apply(event)
        engine.cursor += 1
    engine.now = VirtualTime.now = when
    engine.sync()


def dated_cases(rows, history):
    """Compare the exact same history question with and without its writer-supplied UTC day."""
    dates = writer_dates(history)
    original = [row for row in rows if row["split"] == "challenge" and row["mode"] == "history"]
    output = []
    for row in original:
        day = utc(dates[row["target"]] + "T00:00:00+00:00")
        query = row["cases"][0]["tool_args"]
        require(
            query["state_mode"] == "history" and not {"start", "end", "time_query"} & query.keys(),
            "expected unbounded history",
        )
        scoped = dict(
            query,
            start=day.isoformat(),
            end=(day + timedelta(days=1, microseconds=-1)).isoformat(),
        )
        output.append(
            {
                **row,
                "mode": "dated",
                "cases": [{**row["cases"][0], "tool_args": scoped}],
            }
        )
    return original + output


def apply_probes(engine, rows, indices, actions, edits, ordinal, *, dated=False):
    when = utc(rows[indices[0]]["clock"])
    sync_before(engine, when)
    active = {}
    output = {}
    order = ["selective"] if dated else list(ARMS[1:])
    if ordinal % 2:
        order.reverse()
    for arm in ["baseline", *order, "restore"]:
        desired = visible_actions(engine, actions.get(arm, {}), when, edits)
        overlay(engine, active, desired)
        active = desired
        for index in reversed(indices) if arm == "restore" else indices:
            args = rows[index]["cases"][0]["tool_args"]
            engine._apply(Event(when.isoformat(), index, "probe", {"index": index, "args": args}))
            obs = engine.probes.pop()
            packet = engine.packets.pop()["packet"]
            ids = {r["memory_id"] for r in packet["structuredContent"]["results"]}
            require(ids <= engine.sources.keys(), "returned unavailable ID")
            if arm == "restore":
                reference = output[index]["baseline"]["observation"]
                require(
                    all(obs[k] == v for k, v in reference.items() if k != "seconds"),
                    "A/A drift",
                )
                continue
            output.setdefault(index, {})[arm] = {
                "packet": packet,
                "observation": obs,
                "expired": len(desired),
                "expired_returned": len(ids & desired.keys()),
            }
    return output


@contextmanager
def open_replay(
    repo,
    root,
    paths,
    directory,
    start,
    events,
    metadata,
    *,
    revision=baseline.PRODUCT,
    prepare=instrument,
    vectors=Vectors,
):
    """One trusted export and one disposable pair of stores per worker process."""
    VirtualTime.now = start
    with controlled_environment(), ExitStack() as stack:
        from qdrant_client import models
        from tokenizers import Tokenizer

        tok = Tokenizer.from_file(str(paths["tokenizer"]))
        ports = stack.enter_context(fresh())
        offline({("127.0.0.1", p) for p in ports[:2]})
        app = baseline.product(repo, directory, prepare=prepare, revision=revision)
        graph, client = connect(ports, reuse=True)
        stack.callback(client.close)
        graph.query("CREATE INDEX FOR (m:Memory) ON (m.id)")
        client.create_collection(
            COLLECTION,
            vectors_config=models.VectorParams(size=DIM, distance=models.Distance.COSINE),
        )
        encoder = Encoder(paths["models"], cache=paths.get("bge_cache"), threads=2)
        stack.callback(encoder.close)
        frozen = vectors(
            (root / "vectors.sqlite").resolve(),
            encoder,
            checksum(root / "plan.json"),
            False,
        )
        stack.callback(frozen.close)
        client = SearchCounter(client)
        recall = bind_recall(app, graph, client, frozen)
        mcp = stack.enter_context(baseline.bridge(paths["mcp"]))
        dry(mcp)
        engine = Replay(
            start,
            events,
            0.01,
            metadata,
            graph,
            client,
            frozen,
            recall,
            mcp,
            tok,
        )
        yield engine, encoder, frozen, client, ports[2]


def phase(opts, directory, number):
    started = time.monotonic()
    root = opts.root
    manifest = checked_root(root)
    cache = json.loads(private(root / "query-cache.json").read_text())
    require(
        cache["vectors_sha"] == checksum(private(root / "vectors.sqlite"))
        and cache["requests_sha"] == checksum(private(root / "requests.json")),
        "modified cache or cases",
    )
    paths = locator(opts.inputs)
    spec = manifest["phases"][number]
    h = json.loads((root / f"phase-{number}.json").read_text())
    rows = json.loads((root / "requests.json").read_text())
    indices = spec["indices"].copy()
    boundaries = []
    if opts.dated:
        require(number == len(manifest["phases"]) - 1, "dated audit needs the final phase")
        boundaries = sorted({utc(rows[i]["clock"]) for i in indices})
        rows = dated_cases(rows, h)
        indices = list(range(len(rows)))
        save(directory / "dated.json", rows)
    elif number == len(manifest["phases"]) - 1:
        indices.extend(range(50 + manifest["supplemental"], len(rows)))
    indices.sort(key=lambda i: utc(rows[i]["clock"]))
    start = utc(h["start"])
    stop = utc(rows[indices[-1]]["clock"])
    events = [Event(**e) for e in h["events"] if utc(e["available_at"]) < stop]
    del h["coverage"]
    changes = {}
    for e in events:
        if e.kind in ("delete", "edit", "invalidate"):
            key = e.payload["id"]
            when = utc(e.available_at)
            changes[key] = min(changes.get(key, when), when)
    actions, decisions = {}, {}
    for arm in ARMS:
        actions[arm], decisions[arm] = plan(h, arm, stop)
    with open_replay(opts.repo, root, paths, directory, start, events, h["event_metadata"]) as (
        engine,
        encoder,
        frozen,
        client,
        images,
    ):
        # Drive only observed events. Never advance the maintenance scheduler.
        results = {}
        for when in boundaries:
            sync_before(engine, when)
        for ordinal, (_, group) in enumerate(groupby(indices, key=lambda i: utc(rows[i]["clock"]))):
            results.update(
                apply_probes(
                    engine,
                    rows,
                    list(group),
                    actions,
                    changes,
                    ordinal,
                    dated=opts.dated,
                )
            )
            if ordinal % 15 == 0:
                print(
                    json.dumps(
                        {
                            "phase": number,
                            "cases": len(results),
                            "sources": len(engine.sources),
                        }
                    ),
                    flush=True,
                )
        require(
            engine.cursor == len(events) and set(results) == set(indices),
            "dropped events or requests",
        )
        state = engine.verify()
        require(
            not encoder.stats
            and client.completed == frozen.stats["query_hits"]
            and engine.affected["upserts"] == frozen.stats["document_hits"],
            "unfrozen calls",
        )
        require(not any(engine.jobs.values()), "unexpected maintenance")
        report = {
            "state": state,
            "images": images,
            "model": encoder.config,
            "product": baseline.PRODUCT,
            "mcp": baseline.MCP,
            "cases": len(results),
            "plan_sha": checksum(root / "plan.json"),
            "requests_sha": cache["requests_sha"],
            "affected": dict(engine.affected),
            "cache": dict(frozen.stats),
            "decisions": decisions,
            "rechecked": len(results),
        }
        save(directory / "results.json", results)
        save(directory / "decisions.json", actions)
        if opts.dated:
            report["dated_sha"] = checksum(directory / "dated.json")
    report["wall_s"] = time.monotonic() - started
    report["results_sha"] = checksum(directory / "results.json")
    report["decisions_sha"] = checksum(directory / "decisions.json")
    save(directory / "verified.json", report)
    print(
        json.dumps(
            {
                "phase": number,
                "complete": len(results),
                "wall_s": round(report["wall_s"], 2),
            }
        ),
        flush=True,
    )


def launch(opts):
    require(not os.getenv("DOCKER_HOST"), "local only")
    if opts.phase is not None:
        phase(opts, new_private_dir(opts.output / f"phase-{opts.phase}"), opts.phase)
        return
    phases = checked_root(opts.root)["phases"]
    new_private_dir(opts.output)
    for item in phases[-1:] if opts.dated else phases:
        env = {k: v for k, v in os.environ.items() if k in {"HOME", "PATH", "TMPDIR"}}
        env["PYTHONHASHSEED"] = "42"
        subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                __spec__.name,
                *sys.argv[1:],
                "--phase",
                str(item["index"]),
            ],
            env=env,
            check=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "inputs", "repo", "output"):
        p.add_argument("--" + key, type=Path, required=True)
    p.add_argument("--phase", type=int)
    p.add_argument("--dated", action="store_true", help="paired, known-day history control only")
    args = p.parse_args()
    os.umask(0o077)
    try:
        launch(args)
    except Exception as exc:  # noqa: BLE001 - prevent private payload disclosure
        frames = [
            (Path(f.filename).name, f.lineno) for f in traceback.extract_tb(exc.__traceback__)
        ]
        raise SystemExit(f"Field replay failed ({type(exc).__name__}) {frames[-10:]}") from None
