"""Populate a single, private fixed-model cache for the checkpoint replay."""

import argparse
import json
import os
import time
from contextlib import closing
from pathlib import Path

from ..briefing import require
from .baseline import checksum
from .observed import private
from .replay import Vectors, controlled_environment
from .sample import save
from .semantic_vectors import Encoder, locator, offline


def checked_root(root):
    root = root.resolve(strict=True)
    require(
        not any((p / ".git").exists() for p in (root, *root.parents))
        and root.stat().st_mode & 0o077 == 0,
        "private root required",
    )
    plan = json.loads(private(root / "plan.json").read_text())
    for name in ("cases", "source-times"):
        require(
            checksum(private(root / (name + ".json")))
            == plan["cases_sha" if name == "cases" else "source_sha"],
            "changed input",
        )
    for p in plan["phases"]:
        require(
            checksum(private(root / f"phase-{p['index']}.json")) == p["sha"],
            "changed timeline",
        )
    return plan


def prime(inputs, root, queries):
    start = time.monotonic()
    plan = checked_root(root)
    paths = locator(inputs)
    dest = root / "vectors.sqlite"
    require(not dest.is_symlink() and (not dest.exists() or private(dest)), "unsafe cache")
    with (
        controlled_environment(),
        closing(Encoder(paths["models"], cache=paths.get("bge_cache"), threads=2)) as encoder,
        closing(Vectors(dest.resolve(), encoder, checksum(root / "plan.json"), True)) as db,
    ):
        if queries:
            from .field_policy import cases_with_checks

            cases = cases_with_checks(root, plan)
            for case in cases:
                args = case["cases"][0]["tool_args"]
                parts = [part for q in args.get("queries", []) for part in q.split(",")]
                for q in [args.get("query"), *parts]:
                    if q and q.strip() not in ("", "*"):
                        db.query(q.strip())
            save(root / "requests.json", cases)
        else:
            for phase in plan["phases"]:
                events = json.loads((root / f"phase-{phase['index']}.json").read_text())["events"]
                for i, e in enumerate(events):
                    if e["kind"] in {"create", "edit"} and e["payload"].get("content"):
                        db.document(e["payload"]["content"])
                    if i % 500 == 0:
                        db.db.commit()
                print(
                    json.dumps({"phase": phase["index"], "encoder": encoder.stats}),
                    flush=True,
                )
                del events
        report = {
            "cache": dict(db.stats),
            "encoder": dict(encoder.stats),
            "seconds": time.monotonic() - start,
        }
    if queries:
        report["requests_sha"] = checksum(root / "requests.json")
        report["vectors_sha"] = checksum(dest)
    save(root / ("query-cache.json" if queries else "document-cache.json"), report)
    print(json.dumps({k: v for k, v in report.items() if not k.endswith("sha")}))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs", required=True, type=Path)
    p.add_argument("--root", required=True, type=Path)
    p.add_argument("--queries", action="store_true")
    args = p.parse_args()
    os.umask(0o077)
    offline()
    try:
        prime(args.inputs, args.root, args.queries)
    except Exception as exc:  # noqa: BLE001 - prevent private payload disclosure
        import traceback

        frames = [
            (Path(f.filename).name, f.lineno) for f in traceback.extract_tb(exc.__traceback__)
        ]
        raise SystemExit(f"Cache failed ({type(exc).__name__}) {frames[-8:]}") from None
