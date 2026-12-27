"""Private, per-profile service. Only disposable public or synthetic inputs belong in these stores."""

import json
from collections import deque
import os
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlencode

HERE = Path(__file__).resolve().parent
MODEL = "BAAI/bge-small-en-v1.5"
REVISION = "aa8f8b060edb00e03bfdd08813a2949946c8ba55"


@contextmanager
def stack(profile, cache, relevance=0, *, evidence_model=None, verifier_model=None):
    namespace = "lab_" + uuid.uuid4().hex
    token = uuid.uuid4().hex
    env = dict(
        PATH=os.environ["PATH"],
        HOME=str(cache.parent),
        HF_HUB_OFFLINE="1",
        PYTHON_DOTENV_DISABLED="1",
        AUTOMEM_MODELS_DIR=str(cache),
        FALKORDB_HOST="127.0.0.1",
        FALKORDB_PORT="16387",
        FALKORDB_GRAPH=namespace,
        QDRANT_URL="http://127.0.0.1:16338",
        QDRANT_COLLECTION=namespace,
        AUTOMEM_API_TOKEN=token,
        ADMIN_API_TOKEN=token,
        AUTOMEM_EVAL_CLOCK="1",
        PROFILE=profile,
        EMBEDDING_PROVIDER="local",
        VECTOR_SIZE="384",
        MEMORY_CONTENT_SOFT_LIMIT="100000",
        MEMORY_CONTENT_HARD_LIMIT="100000",
        MEMORY_AUTO_SUMMARIZE="false",
        JIT_ENRICHMENT_ENABLED="false",
        SEARCH_WEIGHT_RELEVANCE=str(relevance),
        OPENAI_API_KEY="",
        VOYAGE_API_KEY="",
    )
    if evidence_model is not None:
        env["AUTOMEM_EVIDENCE_MODEL_DIR"] = str(evidence_model.resolve())
    if verifier_model is not None:
        env["AUTOMEM_VERIFIER_MODEL_DIR"] = str(verifier_model.resolve())
    with subprocess.Popen(
        [sys.executable, str(HERE / "server.py")],
        env=env,
        cwd=HERE,
        stdout=subprocess.PIPE,
        text=True,
    ) as proc:
        try:
            port = next(
                (
                    int(line.split()[1])
                    for line in proc.stdout
                    if line.startswith("LAB_PORT ")
                ),
                None,
            )
            if not port:
                raise RuntimeError("API did not start")

            def drain_logs():
                # Keep the child's stdout pipe flowing without persisting payloads.
                deque(proc.stdout, maxlen=0)

            threading.Thread(target=drain_logs, daemon=True).start()

            def call(path, body=None, method=None, **params):
                connection = HTTPConnection(
                    "127.0.0.1", port, timeout=600 if path == "/lab/semantic" else 90
                )
                try:
                    url = path + ("?" + urlencode(params) if params else "")
                    connection.request(
                        method or ("POST" if body is not None else "GET"),
                        url,
                        json.dumps(body) if body is not None else None,
                        {
                            "X-Api-Key": token,
                            "X-Admin-Token": token,
                            "Content-Type": "application/json",
                        },
                    )
                    r = connection.getresponse()
                    raw = r.read()
                    if not 200 <= r.status < 300:
                        raise RuntimeError(f"{path} HTTP {r.status}")
                    return json.loads(raw)
                finally:
                    connection.close()

            health = call("/health")
            if (
                health["graph"] != namespace
                or health["memory_count"] != 0
                or health["vector_count"] != 0
            ):
                raise RuntimeError("API must be backed by empty isolated stores")
            yield call
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
            # Drop only the unique collection created by this invocation.
            conn = HTTPConnection("127.0.0.1", 16338, timeout=10)
            try:
                conn.request("DELETE", "/collections/" + namespace)
                if conn.getresponse().status not in (200, 404):
                    raise RuntimeError("local collection cleanup failed")
            finally:
                conn.close()


def mature(call, profile, cutoff):
    if profile == "cold":
        return {}
    deadline = time.monotonic() + 120
    while True:
        health = call("/health")
        enrichment = health["enrichment"]
        if enrichment["failed"] or enrichment["status"] != "running":
            raise RuntimeError("enrichment failed or disabled")
        if not any(
            health[q][k]
            for q in ["enrichment", "embedding"]
            for k in ["pending", "inflight", "queue_depth"]
        ):
            if enrichment["processed"] and health["sync_status"] == "synced":
                break
        if time.monotonic() > deadline:
            raise TimeoutError("workers did not drain")
        time.sleep(0.2)
    modes = {
        "enriched": [],
        "matured": ["creative", "cluster"],
        "consolidated": ["decay", "creative", "cluster"],
        "matured-full": ["decay", "creative", "cluster", "forget"],
    }[profile]
    steps = {}
    for mode in modes:
        result = call(
            "/consolidate", {"mode": mode, "dry_run": False, "reference_time": cutoff}
        )["consolidation"]
        if not result.get("success") or result.get("reference_time") != cutoff:
            raise RuntimeError("evaluation clock not honored")
        steps[mode] = {
            k: v
            for k, v in result["steps"][mode].items()
            if isinstance(v, (float, int))
        }
    return {"enrichment_processed": enrichment["processed"], "steps": steps}
