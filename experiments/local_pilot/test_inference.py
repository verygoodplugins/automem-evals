"""No network or model required. Run from repository root with unittest discovery."""

import io
import json
import sqlite3
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from experiments.local_pilot.inference import (
    Deferred,
    Generated,
    InvalidOutput,
    PilotWorker,
    Request,
    resident,
)


class QueueTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.calls = []
        self.now = 10.0
        self.request = Request(
            "extract",
            "test",
            "source:v1",
            neighbors=("a", "b"),
            settings={"seed": 1, "max_tokens": 8},
        )
        self.worker = self.new_worker()

    def generate(self, request):
        self.calls.append(request)
        return Generated("ok", 10, 2, 0.1)

    def new_worker(self, **kwargs):
        config = {
            "dataset": "synthetic",
            "scope": "demo",
            "model_revision": "fixture",
            "generate": self.generate,
            "now": lambda: self.now,
            "lease_s": 2,
        }
        return PilotWorker(self.root, **{**config, **kwargs})

    def test_scoped_persistent_cache_and_complete_identity(self):
        first = self.worker.run("start", self.request, validate=bool)
        self.assertFalse(first.cache_hit)
        self.assertEqual(first.ttft_s, 0.1)
        restarted = self.new_worker(generate=lambda _: self.fail("unexpected generation"))
        equivalent = replace(self.request, settings={"max_tokens": 8, "seed": 1})
        repeat = restarted.run("repeat", equivalent, validate=bool)
        self.assertTrue(repeat.cache_hit)
        self.assertEqual(repeat.result_ref, first.result_ref)
        self.assertIsNone(repeat.ttft_s)
        self.assertEqual(
            (repeat.text, repeat.prompt_tokens, repeat.completion_tokens), ("ok", 10, 2)
        )
        for field in ({"dataset": "another"}, {"scope": "another"}, {"model_revision": "new"}):
            self.assertFalse(
                self.new_worker(**field).run("repeat", equivalent, validate=bool).cache_hit
            )
        changes = [
            {"operation": "reader"},
            {"prompt": "new"},
            {"source_revision": "edited"},
            {"neighbors": ("b", "a")},
            {"neighbors": ("a", "edited")},
            {"time_inputs": {"today": 1}},
            {"settings": {"seed": 2, "max_tokens": 8}},
            {"sample": 1},
            {"schema_version": "v2"},
            {"context_version": "v2"},
            {"tool_schemas": ({"type": "inert"},)},
        ]
        for i, change in enumerate(changes):
            receipt = self.worker.run(str(i), replace(self.request, **change), validate=bool)
            self.assertFalse(receipt.cache_hit)
        self.assertEqual(len(self.calls), 4 + len(changes))

    def test_lease_expiry_stale_token_and_lost_ack(self):
        self.worker.submit("j", self.request)
        old = self.worker.claim()
        self.assertIsNone(self.new_worker().claim())
        self.now = old.expires_at
        current = self.new_worker().claim()
        with self.assertRaises(Deferred):
            self.worker.execute(old, validate=bool)
        result = self.worker.execute(current, validate=bool)
        # Simulate disconnect before the coordinator receives the completion.
        reopened = self.new_worker()
        self.assertEqual(result, reopened.run("j", self.request, validate=bool))
        self.assertFalse(reopened.acknowledge(replace(result, result_ref="wrong")))
        self.assertTrue(reopened.acknowledge(result))
        self.assertFalse(self.worker.acknowledge(result))
        self.assertIsNone(reopened.pull(validate=bool))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(reopened.stats()["attempts"], 2)
        with self.assertRaises(ValueError):
            reopened.submit("j", replace(self.request, prompt="mutated"))

    def test_expiry_during_generation_cannot_write(self):
        def slow(request):
            self.now += 3
            return self.generate(request)

        with self.assertRaises(Deferred):
            self.new_worker(generate=slow).run("late", self.request, validate=bool)
        self.assertIsNone(self.worker.receipt("late"))
        self.assertFalse(self.worker.pull(validate=bool).cache_hit)
        self.assertEqual(self.worker.stats()["completed"], 1)

    def test_single_background_slot_even_across_partitions(self):
        def overlap(request):
            with self.assertRaises(Deferred):
                self.new_worker(scope="elsewhere").run("nested", request, validate=bool)
            return self.generate(request)

        self.new_worker(generate=overlap).run("j", self.request, validate=bool)
        self.assertEqual(len(self.calls), 1)

    def test_interactive_gate_maintenance_priority_and_offline_hits(self):
        paused = self.new_worker(admit=lambda: False)
        paused.submit("experiment", self.request)
        paused.submit("maint", self.request, maintenance=True)
        with self.assertRaises(Deferred):
            paused.pull(validate=bool)
        self.assertEqual(self.calls, [])
        with self.assertRaises(Deferred):
            self.worker.run("experiment", self.request, validate=bool)
        self.assertEqual(self.worker.pull(validate=bool).job_id, "maint")
        self.assertTrue(paused.pull(validate=bool).cache_hit)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.worker.stats()["pending"], 0)

    def test_background_loop_survives_pause_and_invalid_result(self):
        stop = threading.Event()
        paused = [True]
        self.worker.submit("bad", replace(self.request, prompt="no"))
        self.worker.submit("good", self.request)

        def generate(request):
            if request.prompt == "no":
                return Generated("", 1, 0)
            stop.set()
            return self.generate(request)

        service = self.new_worker(generate=generate, admit=lambda: not (paused and paused.pop()))
        watchdog = threading.Timer(3, stop.set)
        watchdog.start()
        try:
            service.serve(stop, validate=bool, poll_s=0.005)
        finally:
            watchdog.cancel()
        self.assertEqual(self.worker.receipt("good").text, "ok")
        self.assertEqual(self.worker.stats()["failed"], 1)
        self.assertEqual(self.worker.stats()["attempts"], 3)

    def test_handshake_fixture(self):
        from experiments.local_pilot.inference.fixture import fixture

        summary = fixture(self.root)
        self.assertTrue(summary["warm_hit"])
        self.assertEqual(summary["generated"], 1)
        self.assertNotIn("text", summary["receipt"])
        self.assertNotIn("prompt", summary["job"])

    def test_validation_disconnect_and_resubmission(self):
        bad = self.new_worker(generate=lambda _: Generated("", 1, 0))
        with self.assertRaises(InvalidOutput):
            bad.run("invalid", self.request, validate=bool)
        with self.assertRaises(InvalidOutput):
            self.worker.receipt("invalid")
        with self.assertRaises(InvalidOutput):
            self.worker.run("schema", self.request, validate=json.loads)
        self.assertEqual(self.worker.stats()["failed"], 2)

        def disconnected(_):
            raise Deferred("synthetic disconnect")

        with self.assertRaises(Deferred):
            self.new_worker(generate=disconnected).run("retry", self.request, validate=bool)
        self.assertFalse(self.worker.pull(validate=bool).cache_hit)
        self.assertEqual(self.worker.stats()["generated"], 1)
        with self.assertRaises(InvalidOutput):
            self.worker.run("unacceptable", self.request, validate=lambda text: text != "ok")

    def test_envelope_and_input_identity(self):
        valid = self.worker.envelope("j", self.request)
        for extra in (
            {"input_ref": "https://example.invalid"},
            {"command": "ignored"},
            {"scope": "different"},
            {"version": 2},
            {"model_revision": "different"},
        ):
            with self.assertRaises(ValueError):
                self.worker.submit("j", self.request, envelope={**valid, **extra})
        self.worker.submit("j", self.request, envelope=valid)
        with sqlite3.connect(self.worker.path) as db:
            db.execute("UPDATE inputs SET payload=json_set(payload,'$.prompt','changed')")
        with self.assertRaises(InvalidOutput):
            self.worker.pull(validate=bool)
        self.assertEqual(self.calls, [])
        with self.assertRaises(ValueError):
            replace(self.request, operation="shell")
        with self.assertRaises(TypeError):
            self.worker.submit("bad", replace(self.request, settings={1: "not a string"}))
        with self.assertRaises(ValueError):
            self.worker.submit("nan", replace(self.request, settings={"temperature": float("nan")}))

    def test_private_directory(self):
        (self.root / ".git").mkdir()
        with self.assertRaises(ValueError):
            self.new_worker()


class ResidentTest(unittest.TestCase):
    @patch.object(resident, "_status")
    def test_idle_only(self, status):
        idle = {
            "status": "ok",
            "version": resident.BUILD,
            "default_model": resident.MODEL,
            "loaded_models": [resident.MODEL],
            "models_loading": 0,
            "active_requests": 0,
            "waiting_requests": 0,
        }
        status.return_value = idle
        self.assertEqual(resident._idle(), idle)
        for change in (
            {"active_requests": 1},
            {"waiting_requests": 1},
            {"models_loading": 1},
            {"version": "another"},
            {"loaded_models": []},
            {"default_model": "different"},
        ):
            status.return_value = {**idle, **change}
            with self.assertRaises(Deferred):
                resident._idle()

    @patch.object(resident, "_stream")
    @patch.object(resident, "_signature", return_value=[])
    @patch.object(resident, "_normal_pressure", return_value=False)
    def test_pressure_blocks_generation(self, pressure, signature, stream):
        q = object.__new__(resident.ResidentQwen)
        q._signature, q._paths = [], []
        with tempfile.TemporaryDirectory() as td:
            q._lock = Path(td) / "worker.lock"
            with self.assertRaises(Deferred):
                q(Request("reader", "fictional", "v1", settings=q.settings))
            with self.assertRaises(InvalidOutput):
                q(Request("reader", "fictional", "v1", settings={**q.settings, "url": "no"}))
        stream.assert_not_called()

    def test_refuse_truncated_or_interrupted_stream(self):
        completed = {
            "choices": [{"delta": {"content": "ok"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1},
        }
        raw = ("data: " + json.dumps(completed) + "\n").encode()
        with self.assertRaises(Deferred):
            resident._read_stream(io.BytesIO(raw), resident.time.monotonic(), background=False)
        final = raw + b"data: [DONE]\n"
        with self.assertRaises(InvalidOutput):
            resident._read_stream(
                io.BytesIO(final.replace(b"stop", b"length")),
                resident.time.monotonic(),
                background=False,
            )
        for invalid in ({"model": "unexpected"}, {"usage": {"prompt_tokens": 1}}):
            event = ("data: " + json.dumps({**completed, **invalid}) + "\ndata: [DONE]\n").encode()
            with self.assertRaises(InvalidOutput):
                resident._read_stream(
                    io.BytesIO(event), resident.time.monotonic(), background=False
                )
        with (
            patch.object(
                resident, "_status", return_value={"active_requests": 2, "waiting_requests": 0}
            ),
            self.assertRaises(Deferred),
        ):
            resident._read_stream(io.BytesIO(final), resident.time.monotonic(), background=True)
        result = resident._read_stream(
            io.BytesIO(final), resident.time.monotonic(), background=False
        )
        self.assertEqual(result.text, "ok")


if __name__ == "__main__":
    unittest.main()
