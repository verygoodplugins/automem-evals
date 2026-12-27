"""Offline acceptance checks. No sockets, Docker or model required."""
from pathlib import Path
import tempfile
import json
import unittest
from unittest.mock import patch, Mock

import run


class LabTest(unittest.TestCase):
    def test_comparison_requires_exact_coverage(self):
        rows = [dict(mode=mode, n=2500, matched_scores=2500, duration_s=1.5)
                for mode in ("bulk", "stock", "bulk", "bulk")]
        run.validate("compare", rows)
        with self.assertRaises(RuntimeError):
            run.validate("compare", rows[:-1])
        rows[1]["matched_scores"] = 2499
        with self.assertRaises(RuntimeError):
            run.validate("compare", rows)

    def test_two_stock_passes_per_size(self):
        rows = [dict(n=n, pass_number=p, duration_s=10.4)
                for n in (500, 2500, 5000) for p in (1, 2)]
        run.validate("timing", rows)
        with self.assertRaises(RuntimeError):
            run.validate("timing", rows[:-1] + [rows[-2]])
        for duration in (0, float("nan"), float("inf")):
            rows[-1]["duration_s"] = duration
            with self.assertRaises(RuntimeError):
                run.validate("timing", rows)

    def test_capacity(self):
        stats = dict(stacks=3, records_each=5000, loopback_ports=6)
        run.validate("capacity", stats)
        with self.assertRaises(RuntimeError):
            run.validate("capacity", dict(stats, loopback_ports=5))

    def test_failed_attempt_cannot_return_previous_success(self):
        with tempfile.TemporaryDirectory() as root, patch.object(run, "RUNS", Path(root)):
            old = Path(root) / "20261227T000001Z-compare-first"
            old.mkdir()
            (old / "report.json").write_text("{}")
            (Path(root) / "20261227T000002Z-timing-next").mkdir()
            with self.assertRaises(RuntimeError):
                run.main("report")

    def test_nightly_rejects_mismatched_pin_before_dispatch(self):
        with tempfile.TemporaryDirectory() as root, patch.object(run, "RUNS", Path(root)/"runs"), \
                patch.object(run, "output", side_effect=[run.EVALS, "bad"]), \
                patch.object(run, "trial") as trial:
            with self.assertRaises(RuntimeError):
                run.main("nightly")
            trial.assert_not_called()
            receipt = json.loads((Path(root)/"nightly.json").read_text())
            self.assertEqual((receipt["state"], receipt["phase"]), ("failed", "pins"))

    def test_nightly_serial_and_failed_second_pass(self):
        compare = ("comparison", [
            dict(mode=m, duration_s=n)
            for n, m in enumerate(["bulk", "stock", "bulk", "bulk"], 1)
        ])
        timing = ("sizing", [dict(n=5000, duration_s=t) for t in (12, 13)])
        with tempfile.TemporaryDirectory() as root, patch.object(run, "RUNS", Path(root)/"runs"), \
                patch.object(run, "output", side_effect=[run.EVALS, run.PRODUCT]*2), \
                patch.object(run, "trial", side_effect=[compare, timing, compare, RuntimeError]) as trial:
            run.main("nightly")
            receipt = Path(root)/"nightly.json"
            result = json.loads(receipt.read_text())
            self.assertEqual([c.args[0] for c in trial.call_args_list], ["compare", "timing"])
            self.assertEqual((result["state"], result["grouped_median_s"]), ("passed", 3))
            self.assertEqual(result["stock_5000_s"], [12, 13])
            with self.assertRaises(RuntimeError):
                run.main("nightly")
            result = json.loads(receipt.read_text())
            self.assertEqual((result["state"], result["phase"]), ("failed", "timing"))
            self.assertNotIn("stock_5000_s", result)

    def test_unknown_dispatch(self):
        with self.assertRaises(RuntimeError):
            run.main("unreviewed")

    @patch.object(run.time, "sleep")
    @patch.object(run, "footprint", return_value=(10, 20))
    @patch.object(run, "output")
    def test_live_bindings(self, output, _footprint, _sleep):
        for host in ("127.0.0.1", "0.0.0.0", "[::]"):
            process = Mock()
            process.poll.side_effect = [None, 0]
            output.return_value = (f"6334/tcp, {host}:32100->6333/tcp\n"
                                   "127.0.0.1:32101->6379/tcp")
            errors = []
            run.watch(process, run.time.monotonic() - 3, [0, 0], errors)
            self.assertEqual(bool(errors), host != "127.0.0.1")
            self.assertEqual(process.terminate.called, bool(errors))


if __name__ == "__main__":
    unittest.main()
