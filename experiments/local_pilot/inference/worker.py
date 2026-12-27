"""Durable pull queue, scoped complete-output cache and receipt ledger, protocol v1."""

from __future__ import annotations

import fcntl
import hashlib
import json
import math
import os
import secrets
import sqlite3
import time
import weakref
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path

VERSION = 1
OPERATIONS = frozenset({"reader", "extract", "judge", "summary", "tags"})


class Deferred(RuntimeError):
    """Retry the same job later. Do not advance dependent simulated events."""


class InvalidOutput(ValueError):
    """Terminal validation failure. A new job can request another sample."""


def canonical(value):
    # JSON object keys must be strings. Numeric keys can alias literal string keys.
    def check(obj):
        if isinstance(obj, dict):
            for key, item in obj.items():
                if not isinstance(key, str):
                    raise TypeError("JSON object keys must be strings")
                check(item)
        elif isinstance(obj, (tuple, list)):
            for item in obj:
                check(item)

    check(value)
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def _required(*values):
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ValueError("expected non-empty string")


@dataclass(frozen=True)
class Request:
    operation: str
    prompt: str
    source_revision: str
    context_version: str = "v1"
    neighbors: tuple[str, ...] = ()
    time_inputs: dict = field(default_factory=dict)
    settings: dict = field(default_factory=dict)
    sample: int = 0
    schema_version: str = "v1"
    tool_schemas: tuple[dict, ...] = ()  # Inert identity data. Never executed.

    def __post_init__(self):
        if self.operation not in OPERATIONS:
            raise ValueError("unsupported operation")
        _required(self.prompt, self.source_revision, self.context_version, self.schema_version)
        if type(self.sample) is not int or self.sample < 0:
            raise ValueError("invalid sample index")
        if not isinstance(self.settings, dict) or not isinstance(self.time_inputs, dict):
            raise TypeError("expected settings and time inputs as objects")
        if not isinstance(self.neighbors, (tuple, list)) or not isinstance(
            self.tool_schemas, (tuple, list)
        ):
            raise TypeError("expected ordered neighborhood and tool schemas")
        object.__setattr__(self, "neighbors", tuple(self.neighbors))
        object.__setattr__(self, "tool_schemas", tuple(self.tool_schemas))


@dataclass(frozen=True)
class Generated:
    text: str
    prompt_tokens: int
    completion_tokens: int
    ttft_s: float | None = None


@dataclass(frozen=True)
class Lease:
    job_id: str
    request_digest: str
    token: str
    expires_at: float


@dataclass(frozen=True)
class Receipt:
    job_id: str
    request_digest: str
    result_ref: str
    text: str
    cache_hit: bool
    prompt_tokens: int
    completion_tokens: int
    elapsed_s: float
    ttft_s: float | None

    def envelope(self):
        data = asdict(self)
        del data["text"]
        return {"version": VERSION, "status": "complete", **data}


def _verify(output, validate):
    if (
        not isinstance(output, Generated)
        or not isinstance(output.text, str)
        or not output.text.strip()
        or any(
            type(n) is not int or n < 0 for n in (output.prompt_tokens, output.completion_tokens)
        )
        or (output.ttft_s is not None and (not math.isfinite(output.ttft_s) or output.ttft_s < 0))
    ):
        raise InvalidOutput("invalid generated response")
    try:
        valid = validate(output.text)
    except Exception:  # noqa: BLE001 - prevent validator errors exposing model text
        raise InvalidOutput("output failed validation") from None
    if not valid:
        raise InvalidOutput("output failed validation")


def _storage(directory):
    root = Path(directory).expanduser().resolve()
    if any((p / ".git").exists() for p in (root, *root.parents)):
        raise ValueError("place queue outside Git")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = root.stat()
    if info.st_mode & 0o077 or info.st_uid != os.getuid():
        raise ValueError("queue directory must be private and owner-only")
    return root


class PilotWorker:
    """Trusted local coordinator and pull worker. No URL or command in a job is followed."""

    def __init__(
        self,
        private_dir,
        *,
        dataset: str,
        scope: str,
        model_revision: str,
        generate: Callable[[Request], Generated],
        admit: Callable[[], bool] = lambda: True,
        lease_s: float = 60,
        now=time.time,
    ):
        _required(dataset, scope, model_revision)
        if not math.isfinite(lease_s) or lease_s <= 0:
            raise ValueError("invalid lease duration")
        if getattr(generate, "model_revision", model_revision) != model_revision:
            raise ValueError("transport revision mismatch")
        self.partition = {
            "version": VERSION,
            "dataset": dataset,
            "scope": scope,
            "model_revision": model_revision,
        }
        self.root = _storage(private_dir)
        self.path = self.root / (digest(self.partition) + ".sqlite3")
        if self.path.is_symlink():
            raise ValueError("queue file cannot be a symlink")
        self.generate, self.admit, self.lease_s, self.now = generate, admit, lease_s, now
        with self._db(write=False) as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, digest TEXT NOT NULL, priority INTEGER NOT NULL,
                    token TEXT, expires REAL, attempts INTEGER DEFAULT 0, failed INTEGER DEFAULT 0,
                    ref TEXT, hit INTEGER, elapsed REAL, applied INTEGER DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS pending ON jobs(priority) WHERE ref IS NULL AND failed=0;
                CREATE INDEX IF NOT EXISTS inflight ON jobs(expires) WHERE expires IS NOT NULL;
                CREATE TABLE IF NOT EXISTS inputs (digest TEXT PRIMARY KEY, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS outputs (
                    digest TEXT PRIMARY KEY, ref TEXT UNIQUE NOT NULL, payload TEXT NOT NULL
                );
            """)
        # A read-only idle connection avoids a last-close WAL checkpoint after
        # each SQLite operation. It holds no transaction or read lock. Commits
        # remain synchronous=FULL and each operation has its own connection.
        anchor = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, check_same_thread=False)
        anchor.execute("SELECT id FROM jobs LIMIT 1").fetchone()
        self.close = weakref.finalize(self, anchor.close)

    @contextmanager
    def _db(self, write=True):
        db = sqlite3.connect(self.path, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA synchronous=FULL")
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()  # Rolls back an interrupted transaction.

    def request_digest(self, request: Request):
        return digest({**self.partition, "request": asdict(request)})

    def envelope(self, job_id, request: Request):
        _required(job_id)
        key = self.request_digest(request)
        return {
            **self.partition,
            "job_id": job_id,
            "operation": request.operation,
            "request_digest": key,
            "input_ref": "input:" + key,
            "context_version": request.context_version,
            "seed": request.settings.get("seed"),
            "max_tokens": request.settings.get("max_tokens"),
        }

    def submit(self, job_id, request: Request, *, maintenance=False, envelope=None):
        expected = self.envelope(job_id, request)
        if envelope is not None and canonical(envelope) != canonical(expected):
            raise ValueError("unapproved or incompatible job")
        key = expected["request_digest"]
        with self._db() as db:
            db.execute(
                "INSERT OR IGNORE INTO inputs VALUES(?,?)", (key, canonical(asdict(request)))
            )
            db.execute(
                "INSERT OR IGNORE INTO jobs(id,digest,priority) VALUES(?,?,?)",
                (job_id, key, 0 if maintenance else 1),
            )
            if db.execute("SELECT digest FROM jobs WHERE id=?", (job_id,)).fetchone()[0] != key:
                raise ValueError("job ID already bound to another request")
        return expected

    def claim(self, job_id=None):
        """One lease at a time per partition, then a process lock for actual generation."""
        with self._db() as db:
            now = self.now()
            if db.execute("SELECT 1 FROM jobs WHERE expires>? LIMIT 1", (now,)).fetchone():
                return None
            row = db.execute("""
                SELECT id,digest,priority FROM jobs WHERE ref IS NULL AND failed=0
                ORDER BY priority,rowid LIMIT 1
            """).fetchone()
            if not row:
                return None
            if job_id is not None and row["id"] != job_id:
                # A synchronous coordinator may choose its own dependent job, without
                # bypassing queued maintenance.
                row = db.execute(
                    """
                    SELECT id,digest FROM jobs WHERE id=? AND ref IS NULL AND failed=0 AND priority=?
                """,
                    (job_id, row["priority"]),
                ).fetchone()
                if not row:
                    return None
            lease = Lease(row["id"], row["digest"], secrets.token_hex(16), now + self.lease_s)
            db.execute(
                "UPDATE jobs SET token=?,expires=?,attempts=attempts+1 WHERE id=?",
                (lease.token, lease.expires_at, lease.job_id),
            )
            return lease

    def _check(self, db, lease):
        if not db.execute(
            "SELECT 1 FROM jobs WHERE id=? AND digest=? AND token=? AND expires>?",
            (lease.job_id, lease.request_digest, lease.token, self.now()),
        ).fetchone():
            raise Deferred("lease expired or superseded")

    def _release(self, lease, failed=False):
        with self._db() as db:
            db.execute(
                "UPDATE jobs SET token=NULL,expires=NULL,failed=? WHERE id=? AND token=? AND expires>?",
                (int(failed), lease.job_id, lease.token, self.now()),
            )

    def _lookup(self, db, key):
        row = db.execute("SELECT ref,payload FROM outputs WHERE digest=?", (key,)).fetchone()
        if row is None:
            return None
        payload = json.loads(row["payload"])
        if row["ref"] != "result:" + digest([key, payload]):
            raise InvalidOutput("damaged cache entry")
        return Generated(**payload)

    def receipt(self, job_id):
        """Read a durable completion after a disconnect. Never starts generation."""
        with self._db(write=False) as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                raise KeyError("unknown job")
            if row["failed"]:
                raise InvalidOutput("job failed validation")
            if row["ref"] is None:
                return None
            result = self._lookup(db, row["digest"])
            if result is None or row["ref"] != "result:" + digest([row["digest"], asdict(result)]):
                raise InvalidOutput("missing or mismatched completion")
            return Receipt(
                job_id,
                row["digest"],
                row["ref"],
                result.text,
                bool(row["hit"]),
                result.prompt_tokens,
                result.completion_tokens,
                row["elapsed"],
                None if row["hit"] else result.ttft_s,
            )

    def acknowledge(self, receipt: Receipt):
        """Mark consumption once. External consumers must also deduplicate by job ID."""
        with self._db() as db:
            return (
                db.execute(
                    """
                UPDATE jobs SET applied=1 WHERE id=? AND digest=? AND ref=? AND applied=0
            """,
                    (receipt.job_id, receipt.request_digest, receipt.result_ref),
                ).rowcount
                == 1
            )

    def execute(self, lease: Lease, *, validate: Callable[[str], bool]) -> Receipt:
        start = time.monotonic()
        key = lease.request_digest
        try:
            with self._db(write=False) as db:
                self._check(db, lease)
                data = db.execute("SELECT payload FROM inputs WHERE digest=?", (key,)).fetchone()
                request = Request(**json.loads(data["payload"]))
                if self.request_digest(request) != key:
                    raise InvalidOutput("request digest mismatch")
                result = self._lookup(db, key)
            hit = result is not None
            if not hit:
                with (self.root / "generation.lock").open("a") as lock:
                    try:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        raise Deferred("another generation is in flight") from None
                    if not self.admit():
                        raise Deferred("admission paused")
                    result = self.generate(request)
            _verify(result, validate)
            ref = "result:" + digest([key, asdict(result)])
            with self._db() as db:
                self._check(db, lease)
                if not hit:
                    db.execute(
                        "INSERT INTO outputs VALUES(?,?,?)", (key, ref, canonical(asdict(result)))
                    )
                db.execute(
                    """
                    UPDATE jobs SET ref=?,hit=?,elapsed=?,token=NULL,expires=NULL WHERE id=?
                """,
                    (ref, int(hit), time.monotonic() - start, lease.job_id),
                )
        except Exception as exc:
            self._release(lease, failed=isinstance(exc, InvalidOutput))
            raise
        return self.receipt(lease.job_id)

    def pull(self, *, validate: Callable[[str], bool]) -> Receipt | None:
        lease = self.claim()
        return None if lease is None else self.execute(lease, validate=validate)

    def serve(self, stop, *, validate: Callable[[str], bool], poll_s=1.0):
        """Pull in a background process until a threading or multiprocessing Event is set.

        Completion stays in the ledger. The coordinator can poll receipt(job_id)
        or resume polling after a restart. No idle or busy loop spins at full CPU.
        """
        if not math.isfinite(poll_s) or poll_s <= 0:
            raise ValueError("invalid poll interval")
        retries = 0
        while not stop.is_set():
            try:
                complete = self.pull(validate=validate)
            except Deferred:
                stop.wait(min(30, poll_s * 2**retries))
                retries = min(retries + 1, 8)
                continue
            except InvalidOutput:
                # execute() has already made this terminal in the ledger.
                complete = None
            retries = 0
            if complete is None:
                stop.wait(poll_s)

    def run(self, job_id, request: Request, *, validate: Callable[[str], bool]) -> Receipt:
        # A new dependent job with a complete result needs one transaction and
        # no model lease. Only the coordinator constructs these local requests.
        started = time.monotonic()
        _required(job_id)
        key = self.request_digest(request)
        with self._db(write=False) as db:
            cached = self._lookup(db, key)
        if cached is not None:
            _verify(cached, validate)
            ref = "result:" + digest([key, asdict(cached)])
            with self._db() as db:
                elapsed = time.monotonic() - started
                inserted = db.execute(
                    """
                    INSERT OR IGNORE INTO jobs(id,digest,priority,attempts,ref,hit,elapsed)
                    VALUES(?,?,1,1,?,1,?)
                """,
                    (job_id, key, ref, elapsed),
                ).rowcount
                if inserted:
                    return Receipt(
                        job_id,
                        key,
                        ref,
                        cached.text,
                        True,
                        cached.prompt_tokens,
                        cached.completion_tokens,
                        elapsed,
                        None,
                    )
        self.submit(job_id, request)
        previous = self.receipt(job_id)
        if previous is not None:
            if not validate(previous.text):
                raise InvalidOutput("existing receipt failed validation")
            return previous
        lease = self.claim(job_id)
        if lease is None:
            raise Deferred("another job has priority or a lease")
        return self.execute(lease, validate=validate)

    def stats(self):
        with self._db(write=False) as db:
            return dict(
                db.execute("""
                SELECT COUNT(*) AS submitted,COUNT(ref) AS completed,
                       COUNT(*) FILTER(WHERE ref IS NULL AND failed=0) AS pending,
                       COUNT(*) FILTER(WHERE failed=1) AS failed,
                       COUNT(*) FILTER(WHERE hit=1) AS hits,COUNT(*) FILTER(WHERE hit=0) AS generated,
                       COUNT(*) FILTER(WHERE applied=1) AS acknowledged,
                       COALESCE(SUM(attempts),0) AS attempts
                FROM jobs
            """).fetchone()
            )
