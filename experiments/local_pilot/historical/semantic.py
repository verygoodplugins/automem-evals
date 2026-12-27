"""Static private development A/A with the same offline BGE proxy for documents and queries."""

import argparse
import json
import logging
import math
import os
import sqlite3
import time
import traceback
from collections import Counter
from contextlib import ExitStack, closing
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from ..trace_inventory import inspect_backup, shape
from .baseline import MCP, PRODUCT, bridge, checksum, metrics, product
from .coverage import archive_index, development
from .isolated import connect, fresh
from .restore import FidelityError, fingerprint, inspect, read_archive, restore
from .sample import new_private_dir, save, utc
from .semantic_vectors import DIM, Encoder, bind_recall, locator, offline


def valid_args(args):
    strings = {
        "query",
        "time_query",
        "start",
        "end",
        "context",
        "language",
        "active_path",
    }
    arrays = {
        "queries",
        "tags",
        "exclude_tags",
        "context_tags",
        "context_types",
        "priority_ids",
    }
    flags = {
        "current_only",
        "expand_relations",
        "expand_entities",
        "expand_respect_tags",
        "adaptive_floor",
        "scope_fallback",
        "state_debug",
        "auto_decompose",
    }
    limits = {"limit", "per_query_limit", "expansion_limit", "relation_limit"}
    ranges = {"min_score", "expand_min_strength", "expand_min_importance"}
    options = {
        "format": {"text", "items", "detailed", "json"},
        "sort": {"score", "time_desc", "time_asc", "updated_desc", "updated_asc"},
        "tag_mode": {"any", "all"},
        "tag_match": {"exact", "prefix"},
        "state_mode": {"current", "history"},
        "recency_bias": {"auto", "on", "off"},
    }
    if not isinstance(args, dict) or set(args) - (
        strings | arrays | flags | limits | ranges | set(options)
    ):
        return False
    if shape(args) not in {
        "text",
        "multi_query",
        "tags_only",
        "time_only",
        "priority_only",
    }:
        return False
    for key, v in args.items():
        if key in strings and (not isinstance(v, str) or not v.strip()):
            return False
        if key in arrays and (
            not isinstance(v, list)
            or not v
            or not all(isinstance(s, str) and s.strip() for s in v)
        ):
            return False
        if key in flags and type(v) is not bool:
            return False
        if key in limits and (type(v) is not int or v < 1 or v > 500):
            return False
        if key in ranges and (type(v) not in (int, float) or not 0 <= v <= 1):
            return False
        if key in options and (not isinstance(v, str) or v not in options[key]):
            return False
    return True


def validate_request(path, args):
    """Check that the real MCP client preserved repeated fields, omissions and boolean false."""
    parsed = urlsplit(path)
    if parsed.scheme or parsed.netloc or parsed.path != "/recall" or parsed.fragment:
        raise ValueError("unexpected route")
    params = parse_qs(parsed.query, strict_parsing=True, keep_blank_values=True)

    def scalar(v):
        if type(v) is bool:
            return str(v).lower()
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v)

    expected = {k: v if isinstance(v, list) else [scalar(v)] for k, v in args.items()}
    if expected != params:
        raise ValueError("request changed during client serialization")


def reembed(g, v, encoder):
    source = inspect(g, v)
    if (
        source["dangling"]
        or source["graph_only"]
        or source["vector_only"]
        or source["unequal"]["content"]
    ):
        raise ValueError("inconsistent source")
    transformed = []
    for p in v["points"]:
        transformed.append(
            {**p, "vector": encoder.document(p["payload"]["content"], require_hit=True)}
        )
    if encoder.stats["doc_hits"] != len(transformed) or encoder.stats["doc_encodes"]:
        raise ValueError("incomplete document cache")
    return {**v, "stats": {**v["stats"], "vector_size": DIM}, "points": transformed}


class SearchCounter:
    """The product handles vector errors by falling back. Surface any such failures."""

    def __init__(self, client):
        self.client = client
        self.attempted = 0
        self.completed = 0

    def search(self, *args, **kwargs):
        self.attempted += 1
        result = self.client.search(*args, **kwargs)
        self.completed += 1
        return result

    def __getattr__(self, key):
        return getattr(self.client, key)


def invoke(replay, args, call, counter, encoder, tokenizer, *, frozen=None):
    before = counter.completed
    prior = encoder.stats["query_calls"]
    matched = False

    def server(path):
        nonlocal matched
        validate_request(path, args)
        result = call(path)
        if result.get("status") != "success" or not result["vector_search"]["enabled"]:
            raise ValueError("failed or disabled vector search")
        matched = result["vector_search"]["matched"]
        return result

    start = time.monotonic()
    packet = replay(args, server)
    elapsed = 1000 * (time.monotonic() - start)
    completed = counter.completed - before
    # The pinned product may split comma-separated multi-query values after MCP serialization.
    if (
        counter.attempted != counter.completed
        or completed != encoder.stats["query_calls"] - prior
        or (bool(args.get("query") or args.get("queries")) != bool(completed))
    ):
        raise RuntimeError("unverified query embedding or vector search")
    if frozen is not None:
        frozen.append({"index": len(frozen), "packet": packet})
    row = metrics(packet, tokenizer)
    row["ids"] = [r["memory_id"] for r in packet["structuredContent"]["results"]]
    row.update(ms=elapsed, matched=matched, searches=completed)
    return row


def archival(rows, labels, available):
    """ID overlap is descriptive only. Historical outputs are never labels for current quality."""
    out = Counter()
    for i, archived in labels.items():
        ids = rows[i]["ids"]
        out["comparable"] += 1
        out["identical_order"] += int(archived == ids)
        out["both_empty"] += int(not archived and not ids)
        out["any_overlap"] += int(bool(set(ids) & set(archived)))
        out["logged_slots"] += len(archived)
        out["absent_from_snapshot"] += sum(k not in available for k in archived)
        out["overlapping_slots"] += sum(k in ids for k in archived)
    return out


def summarize(passes, labels, available):
    base = passes[0]
    differences = {
        k: sum(row[k] != base[i][k] for trial in passes[1:] for i, row in trial.items())
        for k in (
            "ranks",
            "evidence",
            "visible",
            "tokens",
            "bytes",
            "matched",
            "searches",
        )
    }
    pairs = {}
    for name, i, j in [
        ("forward_reverse", 0, 1),
        ("reverse_forward", 3, 2),
        ("same_order_forward", 0, 2),
        ("same_order_reverse", 1, 3),
    ]:
        pairs[name] = {
            k: sum(row[k] != passes[i][n][k] for n, row in passes[j].items())
            for k in differences
        }
    warm = sorted(row["ms"] for trial in passes[2:] for row in trial.values())
    return {
        "cases": len(base),
        "invocations": sum(map(len, passes)),
        "reference_comparisons": sum(map(len, passes[1:])),
        "differences": differences,
        "pair_differences": pairs,
        "empty": sum(not r["rows"] for r in base.values()),
        "first_pass": {
            k: sum(r[k] for r in base.values())
            for k in (
                "rows",
                "tokens",
                "bytes",
                "clipped",
                "previews",
                "outside_tag_scope",
                "duplicate_ids",
                "repeated_previews",
                "matched",
                "searches",
            )
        },
        "archived": archival(base, labels, available),
        "warm_n": len(warm),
        "warm_p50_ms": warm[math.ceil(0.5 * len(warm)) - 1],
        "warm_p95_ms": warm[math.ceil(0.95 * len(warm)) - 1],
    }


def dry(replay):
    for args in [
        {
            "queries": ["permit number", "permit date"],
            "tags": ["orchard"],
            "expand_entities": False,
        },
        {"query": "orchard status", "limit": 5},
        {"time_query": "last week"},
    ]:

        def callback(path, expected=args):
            validate_request(path, expected)
            return {"results": [], "count": 0}

        if (
            not valid_args(args)
            or replay(args, callback)["structuredContent"]["results"]
        ):
            raise ValueError("MCP dry control failed")


def run(opts):
    paths = locator(opts.inputs)
    out = new_private_dir(opts.output)
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    if os.getenv("DOCKER_HOST"):
        raise ValueError("local context only")
    for key in list(os.environ):
        if key not in {"HOME", "PATH", "TMPDIR"}:
            del os.environ[key]
    os.environ.update(
        HF_HUB_OFFLINE="1",
        PYTHON_DOTENV_DISABLED="1",
        JIT_ENRICHMENT_ENABLED="false",
        MEMORY_AUTO_SUMMARIZE="false",
        TZ="UTC",
        TOKENIZERS_PARALLELISM="false",
        VECTOR_SIZE=str(DIM),
    )
    time.tzset()
    start = time.monotonic()
    app = product(opts.repo, out)
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(paths["tokenizer"]))
    with ExitStack() as stack:
        replay = stack.enter_context(bridge(paths["mcp"]))
        dry(replay)
        services = [stack.enter_context(fresh()) for _ in range(2)]
        if services[0][2] != services[1][2]:
            raise RuntimeError("store images differ")
        offline({("127.0.0.1", port) for s in services for port in s[:2]})
        stores = [connect(s, reuse=True) for s in services]
        for _, client in stores:
            stack.callback(client.close)
        encoder = Encoder(paths["models"], cache=paths["bge_cache"])
        stack.callback(encoder.close)
        cases = development(paths["sample"])
        args = [c["cases"][0]["tool_args"] for c in cases]
        if not all(map(valid_args, args)):
            raise ValueError("unsupported development request")
        if (
            checksum(paths["archive"])
            != json.loads(paths["manifest"].read_text())["snapshot"]
        ):
            raise ValueError("snapshot changed")
        g, v = read_archive(paths["archive"])
        when = datetime.strptime(g["timestamp"], "%Y%m%d_%H%M%S").replace(tzinfo=UTC)
        report = {
            "shapes": Counter(map(shape, args)),
            "calls_after_snapshot": sum(utc(c["clock"]) > when for c in cases),
            "source": inspect(g, v),
        }
        proxy = reembed(g, v, encoder)
        available = {p["id"] for p in proxy["points"]}
        del v
        print("Source and fixed BGE document vectors verified", flush=True)
        before = []
        calls = []
        counters = []
        for graph, client in stores:
            clock = time.monotonic()
            restore(graph, client, g, proxy)
            report.setdefault("restore_s", []).append(time.monotonic() - clock)
            sig, drift = fingerprint(graph, client, g, proxy)
            report.setdefault("restore_diff", []).append(drift)
            before.append(sig)
            counters.append(SearchCounter(client))
            calls.append(bind_recall(app, graph, counters[-1], encoder))
            print("Isolated restore verified", flush=True)
        if before[0] != before[1]:
            raise RuntimeError("restores differ")
        passes = []
        packets = []
        for arm, reverse in [(0, False), (1, True), (1, False), (0, True)]:
            indices = range(len(args))
            rows = {}
            for n in reversed(indices) if reverse else indices:
                rows[n] = invoke(
                    replay,
                    args[n],
                    calls[arm],
                    counters[arm],
                    encoder,
                    tokenizer,
                    frozen=None if passes else packets,
                )
            passes.append(rows)
            print("Development pass complete", len(rows), flush=True)
        after = [fingerprint(graph, client, g, proxy)[0] for graph, client in stores]
        if before != after:
            raise RuntimeError("mutation detected")
    save(out / "packets.json", packets)
    # Open the recorded outputs only after both arms are closed and all rankings frozen.
    backup = paths["db"].resolve(strict=True)
    inspect_backup(backup)
    with closing(
        sqlite3.connect(backup.as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        coverage, labels = archive_index(db, cases)
    report["response_coverage"] = coverage["development_outputs"]
    report["comparison"] = summarize(passes, labels, available)
    report["encoder"] = encoder.stats
    report["wall_s"] = time.monotonic() - start
    save(
        out / "manifest.json",
        {
            "product": PRODUCT,
            "mcp": MCP,
            "images": services[0][2],
            "before": before,
            "after": after,
            "observed_at": datetime.now(UTC).isoformat(),
            "clock": "static host UTC",
            "model": encoder.config,
            "snapshot": checksum(paths["archive"]),
            "tokenizer": checksum(paths["tokenizer"]),
            "development": checksum(paths["sample"] / "development.json"),
            "summary": report,
        },
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo", "inputs", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    try:
        run(parser.parse_args())
    except FidelityError as error:
        raise SystemExit(json.dumps(error.args[0])) from None
    except Exception as error:  # noqa: BLE001 - prevent payload disclosure
        frames = [
            f.lineno
            for f in traceback.extract_tb(error.__traceback__)
            if f.filename == __file__
        ]
        raise SystemExit(
            f"Comparison failed ({type(error).__name__}, lines {frames})"
        ) from None
