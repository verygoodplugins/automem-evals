"""The offline CI suite enforces the result archive policy even on forced adds."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git(folder, *args):
    return subprocess.check_output(
        ["git", "-c", "core.excludesFile=/dev/null", *args], cwd=folder
    ).decode()


def ignored_results(folder):
    # Use only versioned repository rules, never a developer's personal excludes.
    return git(
        folder,
        "ls-files",
        "-ci",
        "--exclude-per-directory=.gitignore",
        "--",
        "data/results/",
    ).splitlines()


class ResultRetention(unittest.TestCase):
    def test_tracked_results_follow_repository_policy(self):
        if not (ROOT / ".git").exists():
            self.skipTest("No Git index in a source distribution")
        self.assertEqual(ignored_results(ROOT), [], "See data/results/README.md")

    def test_raw_rows_stay_local_while_report_and_audit_tables_survive(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git(repo, "init", "-q")
            shutil.copyfile(ROOT / ".gitignore", repo / ".gitignore")
            git(repo, "config", "core.ignorecase", "false")
            raw = [
                "data/results/future/run/turns.CSV.gz",
                "data/results/future/run/cases.TSV",
                "data/results/future/run/labels.PARQUET",
                "data/results/questions.csv",
                "data/results/future/run/turns.csv",
                "data/results/future/jobs.csv",
                "data/results/future/run/results.jsonl",
                "data/results/luna-confidence-20270102/questions.csv",
            ]
            keep = [
                "data/results/SUMMARY-example.md",
                "data/results/luna-confidence-20270102/jobs.csv",
                "data/results/confidence-weight-20270102/by-scope.csv",
            ]
            for name in raw + keep:
                path = repo / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            git(repo, "add", "data/results")
            self.assertEqual(git(repo, "ls-files").splitlines(), sorted(keep))
            git(repo, "add", "-f", *raw)
            self.assertEqual(ignored_results(repo), sorted(raw))
