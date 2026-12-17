import contextlib
import io
from pathlib import Path
import subprocess
import tempfile
import unittest

from lab import checkout, main, require, run_tool, verify_checkout


class LabTests(unittest.TestCase):
    def test_existing_output_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            marker = Path(temp, "keep")
            marker.write_text("existing data")
            with contextlib.redirect_stderr(io.StringIO()) as error:
                self.assertEqual(main(["--output", temp, "--offline"]), 2)
            self.assertIn("output already exists", error.getvalue())
            self.assertEqual(marker.read_text(), "existing data")
