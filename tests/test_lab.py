import contextlib
import io
from pathlib import Path
import subprocess
import tempfile
import unittest

from lab import checkout, main, require, run_tool, verify_checkout


class LabTests(unittest.TestCase):
    def test_offline_rejects_missing_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "missing pinned checkout"):
                checkout(Path(temp), "missing-demo", "a" * 40, True)

    def test_existing_checkout_must_match_pin_and_have_clean_tracked_files(self):
        with tempfile.TemporaryDirectory() as temp:
            def git(*args):
                return subprocess.check_output(["git", "-C", temp, *args]).decode().strip()

            git("init", "-q")
            file = Path(temp) / "demo"
            file.write_text("released")
            git("add", "demo")
            git("-c", "user.name=Lab Tests", "-c", "user.email=lab@example.invalid",
                "-c", "commit.gpgsign=false", "commit", "-qm", "test fixture")
            commit = git("rev-parse", "HEAD")
            verify_checkout(Path(temp), commit)
            with self.assertRaisesRegex(ValueError, "clean pinned commit"):
                verify_checkout(Path(temp), "a" * 40)
            file.write_text("modified")
            with self.assertRaisesRegex(ValueError, "clean pinned commit"):
                verify_checkout(Path(temp), commit)

    def test_unexpected_exit_and_invalid_json_do_not_write_a_report(self):
        with tempfile.TemporaryDirectory() as temp:
            script, report = Path(temp) / "demo.py", Path(temp) / "report.json"
            script.write_text("print('not JSON')\n")
            with self.assertRaisesRegex(ValueError, "did not produce"):
                run_tool(script, report)
            self.assertFalse(report.exists())
            script.write_text("import sys\nprint('{\"status\": \"blocked\"}')\nsys.exit(3)\n")
            with self.assertRaisesRegex(ValueError, "exited 3"):
                run_tool(script, report)
            self.assertEqual(run_tool(script, report, expected=3)["status"], "blocked")
            self.assertTrue(report.exists())

    def test_scenario_assertion_reports_a_mismatch(self):
        require(True, "expected outcome")
        with self.assertRaisesRegex(ValueError, "unexpected scenario result"):
            require(False, "unexpected scenario result")

    def test_existing_output_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            marker = Path(temp, "keep")
            marker.write_text("existing data")
            with contextlib.redirect_stderr(io.StringIO()) as error:
                self.assertEqual(main(["--output", temp, "--offline"]), 2)
            self.assertIn("output already exists", error.getvalue())
            self.assertEqual(marker.read_text(), "existing data")
