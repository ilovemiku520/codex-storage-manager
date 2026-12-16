"""Boundary checks for the local synthetic probe, without changing OS policy."""

import contextlib
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "examples" / "windows_long_paths.py"
PROBE = runpy.run_path(str(SCRIPT))


def invoke(base, *args):
    return subprocess.run(
        [sys.executable, "-I", "-B", SCRIPT, *args],
        env=dict(os.environ, TEMP=str(base)), capture_output=True, encoding="utf-8", timeout=45,
    )


class LongPathTests(unittest.TestCase):
    def test_utf16_counts_code_units(self):
        self.assertEqual(PROBE["units"]("a\U0001F4C1b"), 4)

    @unittest.skipIf(os.name == "nt", "Non-Windows guidance")
    def test_non_windows(self):
        result = invoke("private-marker")
        self.assertEqual(result.returncode, 2)
        self.assertIn("requires Windows", result.stderr)
        self.assertNotIn("private-marker", result.stderr + result.stdout)

    @unittest.skipUnless(os.name == "nt", "Windows path handling")
    def test_malformed_scanner_result_and_interrupt_are_private(self):
        bad_json = subprocess.CompletedProcess([], 0, stdout="null")
        with tempfile.TemporaryDirectory(prefix="private-marker-") as folder:
            base = Path(folder).resolve()
            for outcome, code in ((bad_json, 1), (KeyboardInterrupt(str(base)), 130)):
                errors = io.StringIO()
                with mock.patch.dict(os.environ, TEMP=str(base)), \
                     mock.patch.object(subprocess, "run", side_effect=[outcome]), \
                     contextlib.redirect_stderr(errors):
                    self.assertEqual(PROBE["main"]([]), code)
                self.assertFalse(any(base.iterdir()))
                self.assertNotIn("private-marker", errors.getvalue())
                self.assertNotIn("Traceback", errors.getvalue())

    @unittest.skipUnless(os.name == "nt", "Windows path handling")
    def test_boundaries_and_no_traces(self):
        with tempfile.TemporaryDirectory(prefix="private-marker-") as folder:
            base = Path(folder).resolve()
            for args in (["--json"], []):
                result = invoke(base, *args)
                self.assertFalse(any(base.iterdir()))
                self.assertNotIn("private-marker", result.stdout + result.stderr)
                self.assertEqual(result.returncode, 0, result.stderr)
                if not args:
                    self.assertIn("Scanner matches: True", result.stdout)
                    continue
                data = json.loads(result.stdout)
                self.assertTrue(data["scanner_matches"])
                self.assertEqual(data["scanner_exit_code"], 0)
                self.assertEqual(data["scanner"], {"files": 4, "logical_bytes": 10, "errors": 0})
                self.assertEqual([r["utf16_units"] for r in data["cases"]], [259, 260, 261, 300])
                for case in data["cases"]:
                    for name in ("stat", "read"):
                        self.assertEqual(case["extended"][name], {"ok": True, "winerror": None})
                        ordinary = case["ordinary"][name]
                        if ordinary["ok"]:
                            self.assertIsNone(ordinary["winerror"])
                        else:
                            self.assertIsInstance(ordinary["winerror"], int)

    @unittest.skipUnless(os.name == "nt", "Windows path handling")
    def test_overlong_temp_is_refused_before_creating_files(self):
        base = Path(tempfile.gettempdir()).resolve() / ("private-marker-" + "x" * 240)
        result = invoke(base, "--json")
        self.assertEqual(result.returncode, 2)
        self.assertIn("TEMP is too long", result.stderr)
        self.assertNotIn("private-marker", result.stderr + result.stdout)

    @unittest.skipUnless(os.name == "nt", "Windows path handling")
    def test_nonzero_scanner_even_when_counts_match(self):
        fake = {"totals": {"files": 4, "logical_bytes": 10}, "skipped": {"errors": 0}}
        failure = subprocess.CompletedProcess([], 1, stdout=json.dumps(fake))
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            with mock.patch.dict(os.environ, TEMP=str(base)), \
                 mock.patch.object(subprocess, "run", return_value=failure), \
                 contextlib.redirect_stdout(output):
                self.assertEqual(PROBE["main"](["--json"]), 1)
            data = json.loads(output.getvalue())
            self.assertFalse(data["scanner_matches"])
            self.assertEqual(data["scanner"], data["expected"])
            self.assertEqual(data["scanner_exit_code"], 1)
            self.assertFalse(any(base.iterdir()))

    @unittest.skipUnless(os.name == "nt", "Windows path handling")
    def test_cleanup_when_scanner_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            with mock.patch.dict(os.environ, TEMP=str(base)):
                with mock.patch.object(subprocess, "run", side_effect=OSError("simulated")):
                    with self.assertRaises(OSError):
                        PROBE["experiment"]()
            self.assertFalse(any(base.iterdir()))


if __name__ == "__main__":
    unittest.main()
