"""Fixed local BGE proxy for historical replay. No provider fallback or generation."""

import argparse
import hashlib
import json
import math
import os
import sqlite3
import struct
import sys
import time
from collections import Counter
from contextlib import closing
from functools import lru_cache
from pathlib import Path

from .baseline import checksum, clean_recall
from .restore import digest, inspect, read_archive

MODEL = "BAAI/bge-small-en-v1.5"
REVISION = "aa8f8b060edb00e03bfdd08813a2949946c8ba55"
DIM = 384
BIN = struct.Struct(f"<{DIM}f")


def locator(path):
    if path.is_symlink() or path.stat().st_mode & 0o077:
        raise ValueError("use owner-only locator")
    return {k: Path(v) for k, v in json.loads(path.read_text()).items()}


def offline(allowed=()):
    def restrict(event, args):
        if event == "socket.connect" and args[1] not in allowed:
            raise PermissionError("offline research only")

    sys.addaudithook(restrict)


def verified(values):
    if len(values) != DIM or not math.isclose(math.hypot(*values), 1.0, abs_tol=1e-5):
        raise ValueError("invalid vector")
    return list(values)


def source_text(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("missing text")
    return hashlib.sha256(text.encode()).hexdigest()


class Encoder:
    def __init__(self, models, cache=None, threads=2):
        os.environ.update(HF_HUB_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
        from importlib.metadata import version

        from fastembed import TextEmbedding

        root = Path(models) / "models--qdrant--bge-small-en-v1.5-onnx-q"
        snapshot = root / "snapshots" / REVISION
        ref = root / "refs/main"
        if ref.read_text().strip() != REVISION or not snapshot.is_dir():
            raise ValueError("pinned local BGE required")
        self.config = {
            "model": MODEL,
            "revision": REVISION,
            "dim": DIM,
            "mode": "raw-singleton",
            "dependencies": {
                name: version(name)
                for name in ("fastembed", "onnxruntime", "tokenizers")
            },
            "assets": {f.name: checksum(f) for f in snapshot.rglob("*") if f.is_file()},
        }
        self.model = TextEmbedding(
            model_name=MODEL,
            cache_dir=str(models),
            threads=threads,
            providers=["CPUExecutionProvider"],
            local_files_only=True,
        )
        self.stats = Counter()
        self._query = lru_cache(maxsize=2048)(self._encode_query)
        self.db = None
        if cache is not None:
            p = Path(cache).resolve(strict=True)
            if p.stat().st_mode & 0o077:
                raise ValueError("unprotected cache")
            self.db = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True)
            self.db.execute("PRAGMA trusted_schema=OFF")
            if self.db.execute("SELECT pin FROM meta").fetchall() != [
                (digest(self.config),)
            ]:
                self.db.close()
                raise ValueError("cache model mismatch")

    def close(self):
        self._query.cache_clear()
        if self.db is not None:
            self.db.close()

    def document(self, text, *, require_hit=False):
        key = source_text(text)
        if self.db is not None:
            row = self.db.execute(
                "SELECT vector FROM documents WHERE key=?", (key,)
            ).fetchone()
            if row:
                self.stats["doc_hits"] += 1
                return verified(BIN.unpack(row[0]))
        if require_hit:
            raise ValueError("incomplete document cache")
        self.stats["doc_encodes"] += 1
        return verified(next(self.model.embed([text])).tolist())

    def _encode_query(self, text):
        self.stats["query_encodes"] += 1
        return tuple(verified(next(self.model.embed([text])).tolist()))

    def query(self, text):
        source_text(text)
        self.stats["query_calls"] += 1
        return list(self._query(text))


def bind_recall(app, graph, client, encoder):
    """One encoder per process. Inject at the pinned product's query encoder boundary."""
    app.configure_recall_helpers(
        parse_iso_datetime=app._parse_iso_datetime,
        prepare_tag_filters=app._prepare_tag_filters,
        build_graph_tag_predicate=app._build_graph_tag_predicate,
        build_qdrant_tag_filter=app._build_qdrant_tag_filter,
        serialize_node=app._serialize_node,
        fetch_relations=app._fetch_relations,
        extract_keywords=app._extract_keywords,
        coerce_embedding=app._coerce_embedding,
        generate_real_embedding=encoder.query,
        logger=app.logger,
        collection_name=app.COLLECTION_NAME,
    )
    return clean_recall(app, graph, client)


def cache_documents(paths, cache, threads):
    path = cache.resolve()
    if (
        any((p / ".git").exists() for p in path.parents)
        or path.parent.stat().st_mode & 0o077
        or cache.is_symlink()
        or (cache.exists() and cache.stat().st_mode & 0o077)
    ):
        raise ValueError("use private storage outside Git")
    start = time.monotonic()
    encoder = Encoder(paths["models"], threads=threads)
    if encoder.document("permit control") != encoder.query("permit control"):
        raise ValueError("document and query mismatch")
    if (
        checksum(paths["archive"])
        != json.loads(paths["manifest"].read_text())["snapshot"]
    ):
        raise ValueError("archive changed")
    g, v = read_archive(paths["archive"])
    source = inspect(g, v)
    if source["graph_only"] or source["vector_only"] or source["unequal"]["content"]:
        raise ValueError("source mismatch")
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("CREATE TABLE IF NOT EXISTS meta(pin TEXT, snapshot TEXT)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS documents(key TEXT PRIMARY KEY,vector BLOB)"
        )
        expected = (digest(encoder.config), checksum(paths["archive"]))
        if not db.execute("SELECT 1 FROM meta").fetchone():
            db.execute("INSERT INTO meta VALUES (?,?)", expected)
            db.commit()
        if db.execute("SELECT * FROM meta").fetchall() != [expected]:
            raise ValueError("cache provenance mismatch")
        needed = {
            source_text(p["payload"]["content"]): p["payload"]["content"]
            for p in v["points"]
        }
        existing = {row[0] for row in db.execute("SELECT key FROM documents")}
        completed = 0
        for key, text in needed.items():
            if key in existing:
                continue
            vector = encoder.document(text)
            db.execute("INSERT INTO documents VALUES (?,?)", (key, BIN.pack(*vector)))
            completed += 1
            if completed % 100 == 0:
                db.commit()
            if completed % 1000 == 0:
                print(
                    json.dumps(
                        {
                            "encoded": completed,
                            "elapsed": round(time.monotonic() - start, 2),
                        }
                    ),
                    flush=True,
                )
        db.commit()
        print(
            json.dumps(
                {
                    "documents": len(v["points"]),
                    "distinct": len(needed),
                    "encoded": completed,
                    "elapsed": round(time.monotonic() - start, 3),
                }
            )
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--threads", type=int, choices=range(1, 7), default=2)
    args = parser.parse_args()
    os.umask(0o077)
    offline()
    try:
        cache_documents(locator(args.inputs), args.cache, args.threads)
    except Exception as exc:  # noqa: BLE001 - prevent payload disclosure
        raise SystemExit(f"Encoding failed ({type(exc).__name__})") from None
