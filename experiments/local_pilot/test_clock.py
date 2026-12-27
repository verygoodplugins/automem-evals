"""Offline regression controls for the historical clock."""

import json
import unittest

if __package__:
    from .clock import Clock, Event, Settings, run_trial, verify_parity
    from .clock.model import DAY, instant
    from .clock.trial import at, scenario
else:
    from clock import Clock, Event, Settings, run_trial, verify_parity
    from clock.model import DAY, instant
    from clock.trial import at, scenario


def create(mid, second=0, seq=0, **extra):
    return Event(at(second), seq, "create", {"id": mid, "content": "Orchard parcel", **extra})


class TestClock(unittest.TestCase):
    def test_stepped_and_restart(self):
        parity = verify_parity()
        self.assertEqual(parity["stepped_polls"], 43201)
        self.assertLess(parity["jump_polls"], 100)
        self.assertEqual(parity["receipts"], 505)
        self.assertGreater(parity["affected"]["summaries"], 0)

    def test_fresh_bootstrap_empty_interval_and_order(self):
        clock = Clock(at(0), [])
        clock.advance(at(59))
        self.assertIsNone(clock.last_run["decay"])
        clock.advance(at(60))
        self.assertEqual(clock.last_run["decay"], instant(at(60)))
        self.assertEqual(clock.jobs.total(), 0)
        clock.advance(at(DAY + 59))
        self.assertEqual(clock.jobs.total(), 0)
        clock.advance(at(30 * DAY))
        self.assertEqual(
            clock.jobs, {"decay": 29, "creative": 4, "cluster": 0, "forget": 0, "identity": 0}
        )
        self.assertEqual(
            clock.history[6:8], [[at(7 * DAY + 60), "decay"], [at(7 * DAY + 60), "creative"]]
        )

    def test_intervals_round_up_and_disabled_job_can_resume(self):
        events = [
            Event(at(193), 1, "settings", {"creative": 30, "decay": 0}),
            Event(at(241), 2, "settings", {"creative": 0, "decay": 61}),
        ]
        clock = Clock(at(0), events, settings=Settings(decay=61, creative=0))
        clock.advance(at(320))
        self.assertEqual(
            clock.history, [[at(180), "decay"], [at(240), "creative"], [at(300), "decay"]]
        )
        other = Clock(at(0), [], last_run={"decay": at(-DAY)})
        other.advance(at(60))
        self.assertEqual(other.history, [[at(60), "decay"]])

    def test_tied_events_are_ordered_before_job(self):
        created = create("m", 120, 0)
        edit = Event(at(120), 1, "edit", {"id": "m", "content": "Orchard updated"})
        called = []
        clock = Clock(
            at(0),
            (e for e in [edit, created]),
            settings=Settings(decay=60),
            after_job=lambda c, name: called.append((name, c.graph["m"].content)),
        )
        clock.advance(at(120))
        self.assertEqual(called, [("decay", "Orchard updated")])
        self.assertEqual(clock.affected["scored"], 1)
        self.assertEqual(clock.vectors["m"]["relevance_score"], clock.graph["m"].relevance_score)
        with self.assertRaises(ValueError):
            Clock(at(0), [created, created])
        with self.assertRaises(ValueError):
            clock.advance(at(100))

    def test_late_arrival_midnight_history_and_no_probe_access(self):
        clock = Clock(at(0), scenario(30, 500))
        clock.advance(at(44))
        self.assertTrue("DRAFT-0" in clock.evidence[0]["hits"][0]["content"])
        self.assertTrue("O-00000" in clock.evidence[1]["hits"][0]["content"])
        self.assertNotIn("note-1", clock.graph)
        self.assertFalse(clock.edges)
        clock.advance(at(46))
        self.assertIn(("note-1", "note-0", "RELATES_TO"), clock.edges)
        old = clock.graph["note-1"]
        self.assertTrue(old.timestamp.endswith("-05:00"))
        self.assertEqual(old.available_at, at(45))
        before = clock.checkpoint()
        self.assertEqual(len(clock.recall("Orchard0000", time_query="yesterday")), 2)
        self.assertEqual(clock.checkpoint(), before)
        clock.advance(at(DAY + 30))
        self.assertNotIn("note-1", [h["id"] for h in clock.recall("Orchard0000 parcel 1")])
        self.assertIn(
            "note-1", [h["id"] for h in clock.recall("Orchard0000 parcel 1", state_mode="history")]
        )
        self.assertEqual(old.last_accessed, old.timestamp)
        self.assertEqual(clock.graph["note-0"].last_accessed, at(90))

    def test_invalidation_cannot_rewrite_prior_evidence(self):
        events = [
            create("x"),
            Event(at(11), 0, "probe", {"query": "Orchard"}),
            Event(at(25), 0, "invalidate", {"id": "x"}, timestamp=at(10)),
        ]
        clock = Clock(at(0), events)
        clock.advance(at(20))
        self.assertEqual(clock.graph["x"].t_invalid, None)
        clock.advance(at(25))
        self.assertEqual(clock.evidence[0]["hits"][0]["id"], "x")
        self.assertEqual(clock.recall("Orchard"), [])
        self.assertEqual(clock.recall("Orchard", state_mode="history")[0]["id"], "x")

    def test_expired_records_still_decay_archive_and_threshold_do_not(self):
        clock = Clock(
            at(0),
            [
                create("expired", seq=1, t_invalid=at(1), importance=0.3),
                create("archived", seq=2, archived=True),
                create("low", seq=3, importance=0.2999),
            ],
        )
        clock.advance(at(DAY + 60))
        self.assertEqual(clock.affected["scored"], 1)
        self.assertEqual(clock.affected["scored_expired"], 1)
        self.assertIsNotNone(clock.graph["expired"].relevance_score)
        self.assertIsNone(clock.graph["archived"].relevance_score)
        self.assertIsNone(clock.graph["low"].relevance_score)

    def test_rate_has_explicit_rank_control(self):
        def result(rate, weight):
            # One equal-content candidate has a recent access and higher
            # importance. Its relevance advantage depends on rate.
            events = [
                create("old", importance=0.62),
                create("new", 20 * DAY),
                Event(at(21 * DAY), 1, "access", {"id": "old"}),
            ]
            clock = Clock(
                at(0), events, settings=Settings(rate=rate, weight=weight, creative=0, cluster=0)
            )
            clock.advance(at(21 * DAY + 60))
            return clock.recall("Orchard")

        slow, fast = result(0.005, 0), result(0.02, 0)
        self.assertNotEqual(slow[0]["relevance_score"], fast[0]["relevance_score"])
        self.assertEqual([x["score"] for x in slow], [x["score"] for x in fast])
        self.assertEqual(result(0.005, 0.2)[0]["id"], "old")
        self.assertEqual(result(0.02, 0.2)[0]["id"], "new")

    def test_deleted_memory_removed_from_both_stores_and_edges(self):
        events = [
            create("left"),
            create("right", seq=1),
            Event(at(1), 2, "link", {"source": "left", "target": "right", "relation": "TEST"}),
            Event(at(2), 3, "delete", {"id": "left"}),
        ]
        clock = Clock(at(0), events)
        clock.advance(at(2))
        self.assertEqual(list(clock.graph), ["right"])
        self.assertEqual(list(clock.vectors), ["right"])
        self.assertFalse(clock.edges)

    def test_worker_refusal_then_restart_blocks_dependent_event(self):
        events = [
            create("m"),
            Event(at(10), 1, "access", {"id": "m"}),
            Event(at(11), 2, "settings", {"enrichment": False}),
            create("n", 12),
        ]
        clock = Clock(at(0), events, worker=lambda request: {"status": "deferred"})
        with self.assertRaises(ValueError):
            clock.advance(at(60))
        self.assertEqual(clock.cursor, 0)
        self.assertEqual(clock.graph, {})
        saved = json.loads(json.dumps(clock.checkpoint()))
        restored = Clock.resume(
            saved,
            worker=lambda r: {
                "job_id": "a",
                "status": "complete",
                "request_digest": "b",
                "result_ref": "c",
            },
        )
        restored.advance(at(60))
        self.assertEqual(restored.graph["m"].last_accessed, at(10))
        self.assertEqual(len(restored.receipts), 1)
        self.assertIn("n", restored.vectors)
        saved["state"]["now"] = at(600)
        with self.assertRaises(ValueError):
            Clock.resume(saved)

    def test_observer_cannot_modify_recall(self):
        def observe(now, query, hits):
            query.clear()
            hits.clear()

        run = run_trial(on_probe=observe)
        self.assertEqual(run["evidence_digest"], run_trial()["evidence_digest"])
        self.assertEqual(run["evidence_checks"]["forbidden_id_found"], 0)
        self.assertEqual(run["pending_events"], 0)

    def test_reject_unsupported_settings_and_ambiguous_clocks(self):
        with self.assertRaises(ValueError):
            Settings(identity=1)
        with self.assertRaises(ValueError):
            Clock("2025-01-01", [])
        with self.assertRaises(ValueError):
            Event(at(0), 0, "access", {"id": "x"}, timestamp=at(1))
        with self.assertRaises(ValueError):
            Clock(at(0), []).recall("Orchard", time_query="sometime")


if __name__ == "__main__":
    unittest.main()
