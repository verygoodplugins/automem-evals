"""Static A/A on filter controls only. Use a disposable process and local Docker daemon."""

import argparse
import json
import logging
import math
import os
import re
import subprocess
import sys
import time
import traceback
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from .isolated import connect, fresh
from .restore import FidelityError, digest, fingerprint, inspect, read_archive, restore
from .sample import new_private_dir, save, shape

PRODUCT = "db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb"
MCP = "c0ed7b7d5e3024ed5fe380b7967c07adf65d14b5"


def checksum(path):
    with path.open("rb") as f:
        return sha256(f.read()).hexdigest()


def product(repo, out, *, prepare=None, revision=PRODUCT):
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("use a reviewed full commit hash")
    if subprocess.check_output(
        ["git", "-C", str(repo), "cat-file", "-t", revision], stderr=subprocess.DEVNULL
    ).strip() != b"commit":
        raise ValueError("expected a local commit")
    source = out / "source"
    source.mkdir()
    with subprocess.Popen(
        [
            "git",
            "-C",
            str(repo),
            "archive",
            revision,
            "--",
            "automem",
            "app.py",
            "consolidation.py",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as git:
        subprocess.run(["tar", "-xf", "-", "-C", source], stdin=git.stdout, check=True)
        if git.wait():
            raise ValueError("pinned product unavailable")
    if prepare is not None:
        prepare(source)
    sys.path.insert(0, str(source))
    import dotenv

    dotenv.load_dotenv = lambda *a, **k: False
    import app

    return app


def clean_recall(app, graph, vectors):
    from automem.api.recall import create_recall_blueprint
    from flask import Flask

    # Invoke the pinned read blueprint only. No scheduler, worker, JIT, access or repair hooks.
    server = Flask(__name__)
    server.testing = True
    server.register_blueprint(
        create_recall_blueprint(
            lambda: graph,
            lambda: vectors,
            app._normalize_tag_list,
            app._normalize_timestamp,
            app._parse_time_expression,
            app._extract_keywords,
            app._compute_metadata_score,
            app._result_passes_filters,
            app._graph_keyword_search,
            app._vector_search,
            app._vector_filter_only_tag_search,
            app.RECALL_MAX_LIMIT,
            app.logger,
            app.FILTERABLE_RELATIONS,
            app.DEFAULT_EXPAND_RELATIONS,
            app.RECALL_RELATION_LIMIT,
            app._serialize_node,
            app._summarize_relation_node,
            metadata_keyword_search=app._metadata_keyword_search,
            original_text_search=app._original_text_search,
        )
    )
    client = server.test_client()

    def call(path):
        if path.split("?")[0] != "/recall":
            raise ValueError("unexpected path")
        response = client.get(path)
        if response.status_code != 200:
            raise RuntimeError("unsuccessful local recall")
        return response.get_json()

    return call


@contextmanager
def bridge(mcp):
    for name, pin in {
        "automem-client": "31a4a5532d4afc5a9f9fde492b55fe49dcef7614fd78d2d249f0fefd63f360ed",
        "recall-memory": "5a4d54bcb0f6164b8741d572fb3f965878a61504ebd7bc69d900845efae3dc17",
        "endpoint-classifier": "913b33bb55bdd29fa5372028215543c5493392fdc5c1527592ffa5eacb551020",
        "env": "7ffa3cc431d9294f2c666bb151d61a9108b3f7ee1b05a88ae3408a6e834aa117",
    }.items():
        if checksum(mcp / "src" / (name + ".ts")) != pin:
            raise ValueError("unrecognized MCP client")
    with subprocess.Popen(
        ["node", "--import", "tsx", str(Path(__file__).with_name("mcp.mjs").resolve())],
        cwd=mcp,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        env={"PATH": os.environ["PATH"], "TZ": "UTC", "TSX_DISABLE_CACHE": "1"},
    ) as proc:

        def exchange(payload):
            proc.stdin.write(json.dumps(payload) + "\n")
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())

        def replay(args, recall):
            # Neither the intent, clock, references nor review-only fields are part of tool_args.
            encoded = exchange(args)
            response = recall(encoded["path"])
            return exchange(response)["packet"]

        try:
            if not json.loads(proc.stdout.readline()).get("ready"):
                raise RuntimeError("MCP adapter unavailable")
            yield replay
        finally:
            proc.terminate()


def metrics(packet, tokenizer):
    text = "\n".join(part["text"] for part in packet["content"])
    structured = packet["structuredContent"]
    rows = structured["results"]
    ids = [r["memory_id"] for r in rows]
    previews = [r.get("content", "") for r in rows]
    return {
        "ranks": digest(ids),
        "evidence": digest(previews),
        "visible": digest(text),
        "rows": len(ids),
        "bytes": len(text.encode()),
        "tokens": len(tokenizer.encode(text, add_special_tokens=False).ids),
        "clipped": int(bool(structured.get("truncation"))),
        "previews": sum(bool(r.get("content_truncated")) for r in rows),
        "duplicate_ids": len(ids) - len(set(ids)),
        "repeated_previews": len(ids) - len(set(previews)),
        "outside_tag_scope": sum(bool(r.get("outside_tag_scope")) for r in rows),
    }


def compare(replay, calls, controls, tokenizer, rounds):
    result = []
    times, cold = [], []
    for trial in range(rounds + 1):
        for i in (0, 1) if trial % 2 == 0 else (1, 0):
            rows = {}
            order = (
                range(len(controls))
                if (trial + i) % 2 == 0
                else reversed(range(len(controls)))
            )
            for n in order:
                start = time.monotonic()
                packet = replay(controls[n], calls[i])
                ms = (time.monotonic() - start) * 1000
                if trial:
                    times.append(ms)
                elif not rows:
                    cold.append(ms)
                rows[n] = metrics(packet, tokenizer)
            result.append(rows)
    base = result[0]
    differences = {
        key: sum(base[n][key] != run[n][key] for run in result[1:] for n in base)
        for key in ("ranks", "evidence", "visible", "tokens", "bytes")
    }
    return {
        "cases": len(controls),
        "invocations": len(result) * len(controls),
        "errors": 0,
        "differences": differences,
        "comparisons": (len(result) - 1) * len(controls),
        "zero_hits": sum(not row["rows"] for row in base.values()),
        "first_pass": {
            k: sum(row[k] for row in base.values())
            for k in (
                "rows",
                "bytes",
                "tokens",
                "clipped",
                "previews",
                "duplicate_ids",
                "repeated_previews",
                "outside_tag_scope",
            )
        },
        "first_request_ms": cold,
        "warm_n": len(times),
        "warm_p50_ms": sorted(times)[math.ceil(len(times) * 0.5) - 1],
        "warm_p95_ms": sorted(times)[math.ceil(len(times) * 0.95) - 1],
    }


def filter_only(args):
    # Fail closed on unfamiliar client options, including empty semantic fields.
    allowed = {
        "tags",
        "exclude_tags",
        "tag_mode",
        "tag_match",
        "time_query",
        "start",
        "end",
        "limit",
        "sort",
        "format",
        "state_mode",
        "current_only",
        "expand_relations",
        "expand_entities",
        "expand_min_strength",
        "expand_min_importance",
        "expand_respect_tags",
        "expansion_limit",
        "relation_limit",
        "adaptive_floor",
        "min_score",
        "recency_bias",
        "scope_fallback",
        "state_debug",
    }
    if not isinstance(args, dict) or set(args) - allowed:
        return False
    for field in ("tags", "exclude_tags"):
        values = args.get(field, [])
        if not isinstance(values, list) or not all(
            isinstance(s, str) and s.strip() for s in values
        ):
            return False
    for field in ("time_query", "start", "end"):
        if field in args and (
            not isinstance(args[field], str) or not args[field].strip()
        ):
            return False
    return shape(args) in {"tags_only", "time_only"}


def requests(controls):
    cases = json.loads(controls.read_text())
    if (
        not isinstance(cases, list)
        or not 10 <= len(cases) <= 20
        or any(
            c["split"] != "development"
            or c["surface"] != "explicit_mcp"
            or len(c["cases"]) != 1
            for c in cases
        )
    ):
        raise ValueError("requires 10–20 explicit development controls")
    args = [c["cases"][0]["tool_args"] for c in cases]
    if not all(map(filter_only, args)):
        raise ValueError("expected only tag or time controls")
    return args


def run(opts):
    if opts.rounds < 2:
        raise ValueError("repeat in both orders")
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
    )
    time.tzset()
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(opts.tokenizer))
    app = product(opts.repo, out)
    controls = requests(opts.controls)
    with ExitStack() as stack:
        services = [stack.enter_context(fresh()) for _ in range(2)]
        if services[0][2] != services[1][2]:
            raise RuntimeError("image mismatch")
        allowed = {("127.0.0.1", port) for ports in services for port in ports[:2]}

        def restrict(event, args):
            if event == "socket.connect" and args[1] not in allowed:
                raise PermissionError("only disposable stores allowed")

        sys.addaudithook(restrict)
        stores = [connect(p) for p in services]
        for _, client in stores:
            stack.callback(client.close)
        replay = stack.enter_context(bridge(opts.mcp))
        g, v = read_archive(opts.snapshot)
        summary = {"source": inspect(g, v)}
        before, calls = [], []
        for graph, client in stores:
            start = time.monotonic()
            restore(graph, client, g, v)
            summary.setdefault("restore_s", []).append(time.monotonic() - start)
            signature, drift = fingerprint(graph, client, g, v)
            before.append(signature)
            summary["restore_drift"] = drift
            calls.append(clean_recall(app, graph, client))
        if before[0] != before[1]:
            raise ValueError("restores differ")
        summary["aa"] = compare(replay, calls, controls, tokenizer, opts.rounds)
        after = [fingerprint(graph, client, g, v)[0] for graph, client in stores]
        if before != after:
            raise ValueError("stores mutated")
        save(
            out / "manifest.json",
            {
                "product": PRODUCT,
                "mcp": MCP,
                "images": services[0][2],
                "observed_at": datetime.now(UTC).isoformat(),
                "snapshot": checksum(opts.snapshot),
                "snapshot_timestamp": g["timestamp"],
                "tokenizer": checksum(opts.tokenizer),
                "controls": checksum(opts.controls),
                "before": before,
                "after": after,
                "summary": summary,
            },
        )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo", "mcp", "tokenizer", "controls", "snapshot", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--rounds", default=3, type=int)
    try:
        run(parser.parse_args())
    except FidelityError as error:
        raise SystemExit(json.dumps(error.args[0])) from None
    except Exception as error:  # noqa: BLE001 - prevent payload disclosure in errors
        frames = [
            f.lineno
            for f in traceback.extract_tb(error.__traceback__)
            if f.filename == __file__
        ]
        raise SystemExit(
            f"Baseline failed ({type(error).__name__}, lines {frames})"
        ) from None
