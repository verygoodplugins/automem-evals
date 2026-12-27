"""Loopback-only, bounded text generation with the already loaded oMLX/Splash model."""

from __future__ import annotations

import fcntl
import hashlib
import http.client
import json
import re
import subprocess
import time
from pathlib import Path

from .worker import Deferred, Generated, InvalidOutput, Request, _storage, digest

MODEL = "Qwen4-35B-A3B-oQ4e-splash"
BUILD = "0.8.9"
SPLASH = Path("/opt/homebrew/bin/splash")
MODEL_DIR = Path.home() / ".omlx/models" / MODEL
QUIET_S = 1.0


def _status(path):
    client = http.client.HTTPConnection("127.0.0.1", 8081, timeout=1)
    try:
        client.request("GET", path)
        response = client.getresponse()
        if response.status != 200:
            raise Deferred("status unavailable")
        data = json.loads(response.read(256 * 1024))
        if not isinstance(data, dict):
            raise Deferred("invalid status response")
        return data
    except (OSError, http.client.HTTPException, ValueError):
        raise Deferred("local model telemetry unavailable") from None
    finally:
        client.close()


def _normal_pressure():
    try:
        result = subprocess.run(
            ["/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level"],
            capture_output=True,
            timeout=1,
            check=True,
        )
        return result.stdout.strip() == b"1"
    except (OSError, subprocess.SubprocessError):
        return False


def _idle(active=0):
    status = _status("/api/status")
    if (
        status.get("status") != "ok"
        or status.get("version") != BUILD
        or status.get("default_model") != MODEL
        or status.get("loaded_models") != [MODEL]
        or status.get("models_loading") != 0
        or status.get("active_requests") != active
        or status.get("waiting_requests") != 0
    ):
        raise Deferred("model absent, incompatible, loading or busy")
    return status


def _resident():
    models = _status("/v1/models/status")
    if not isinstance(models.get("models"), list) or not all(
        isinstance(m, dict) for m in models["models"]
    ):
        raise Deferred("invalid model inventory")
    loaded = [m for m in models["models"] if m.get("loaded")]
    if (
        len(loaded) != 1
        or loaded[0].get("id") != MODEL
        or loaded[0].get("pinned") is not True
        or loaded[0].get("external_engine") != "splash"
        or loaded[0].get("model_path") != str(MODEL_DIR)
    ):
        raise Deferred("the pinned local Splash model is unavailable")
    return loaded[0]


def _signature(paths):
    return [(f.stat().st_size, f.stat().st_mtime_ns, f.resolve().name) for f in paths]


def _identity():
    # Weight files are HF content-addressed blobs. Record the blob IDs, without
    # rereading 35 GB through the page cache of the interactive machine.
    files = sorted(path for path in MODEL_DIR.rglob("*") if path.is_file() and path.suffix != ".md")
    paths = [*files, SPLASH, MODEL_DIR.parent.parent / "model_settings.json"]
    signature = _signature(paths)
    pins = {}
    for path in files:
        name = str(path.relative_to(MODEL_DIR))
        if path.suffix == ".safetensors":
            blob = path.resolve().name
            if not re.fullmatch("[0-9a-f]{64}", blob):
                raise Deferred("unrecognized model blob")
            pins[name] = [blob, path.stat().st_size, path.stat().st_mtime_ns]
        else:
            pins[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    if sum(name.endswith(".safetensors") for name in pins) != 7:
        raise Deferred("incomplete model")
    config = json.loads(paths[-1].read_text())["models"][MODEL]
    revision = digest(
        {
            "adapter": "omlx-stream-v1",
            "model": MODEL,
            "omlx": BUILD,
            "files": pins,
            "splash": hashlib.sha256(SPLASH.read_bytes()).hexdigest(),
            "settings": config,
        }
    )
    if signature != _signature(paths):
        raise Deferred("model files changed")
    return revision, paths, signature


def _read_stream(response, started, *, background, first_token=None):
    text = []
    usage = None
    ttft = None
    finish = None
    next_check = started
    done = False
    for _ in range(256):
        line = response.readline(32768)
        if not line:
            break
        now = time.monotonic()
        if now - started > 10:
            raise Deferred("generation deadline exceeded")
        if background and now >= next_check:
            status = _status("/api/status")
            if status.get("active_requests") not in (0, 1) or status.get("waiting_requests") != 0:
                raise Deferred("yielded to another request")
            next_check = now + 0.1
        if not line.startswith(b"data:"):
            continue
        chunk = line[5:].strip()
        if chunk == b"[DONE]":
            done = True
            break
        data = json.loads(chunk)
        if not isinstance(data, dict) or data.get("model", MODEL) != MODEL:
            raise InvalidOutput("unexpected response identity")
        if data.get("error"):
            raise Deferred("local generation failed")
        if data.get("usage"):
            usage = data["usage"]
        for choice in data.get("choices", []):
            delta = choice.get("delta", {})
            if (
                choice.get("index", 0) != 0
                or delta.get("tool_calls")
                or delta.get("reasoning_content")
            ):
                raise InvalidOutput("unexpected response type")
            if delta.get("content"):
                text.append(delta["content"])
                if ttft is None:
                    ttft = now - started
                    if first_token:
                        first_token()
            if choice.get("finish_reason"):
                finish = choice["finish_reason"]
    if not done or not usage:
        raise Deferred("incomplete response")
    if finish != "stop" or not text:
        raise InvalidOutput("truncation or missing content")
    if not isinstance(usage, dict) or any(
        type(usage.get(key)) is not int or usage[key] < 0
        for key in ("prompt_tokens", "completion_tokens")
    ):
        raise InvalidOutput("invalid token counts")
    return Generated("".join(text), usage["prompt_tokens"], usage["completion_tokens"], ttft)


def _stream(prompt, settings, *, background=True, first_token=None):
    body = json.dumps(
        {
            "model": MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
            "stream_options": {"include_usage": True},
            **settings,
        }
    )
    client = http.client.HTTPConnection("127.0.0.1", 8081, timeout=5)
    try:
        started = time.monotonic()
        client.request("POST", "/v1/chat/completions", body, {"Content-Type": "application/json"})
        response = client.getresponse()
        if response.status != 200:
            raise Deferred(f"local service returned HTTP {response.status}")
        return _read_stream(response, started, background=background, first_token=first_token)
    except (OSError, http.client.HTTPException, json.JSONDecodeError, UnicodeDecodeError):
        raise Deferred("local generation interrupted") from None
    except (AttributeError, TypeError, KeyError):
        raise InvalidOutput("malformed stream event") from None
    finally:
        client.close()


class ResidentQwen:
    """A low-priority callable for PilotWorker. No model selection or fallback."""

    def __init__(self):
        _idle()
        _resident()
        if not _normal_pressure():
            raise Deferred("memory pressure or missing telemetry")
        self.model_revision, self._paths, self._signature = _identity()
        self._lock = _storage(Path.home() / ".cache/automem-evals-qwen") / "worker.lock"

    @property
    def settings(self):
        return {
            "temperature": 0,
            "top_p": 1,
            "top_k": 0,
            "max_tokens": 64,
            "seed": 42,
            "chat_template_kwargs": {"enable_thinking": False},
            "reasoning_effort": "none",
        }

    def _admit(self):
        if self._signature != _signature(self._paths) or not _normal_pressure():
            raise Deferred("file identity or pressure gate closed")
        before = _idle()
        time.sleep(QUIET_S)
        _resident()
        after = _idle()
        if (
            type(before.get("total_requests")) is not int
            or before["total_requests"] != after.get("total_requests")
            or not _normal_pressure()
        ):
            raise Deferred("interactive activity or memory pressure")

    def __call__(self, request: Request):
        return self._background(request)

    def _background(self, request: Request, first_token=None):
        if (
            request.settings != self.settings
            or request.tool_schemas
            or len(request.prompt.encode()) > 8192
        ):
            raise InvalidOutput("request incompatible with resident adapter")
        with self._lock.open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Deferred("local background lane occupied") from None
            self._admit()
            return _stream(request.prompt, self.settings, first_token=first_token)
