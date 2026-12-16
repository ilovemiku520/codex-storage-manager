"""Small synthetic case and portable snapshot comparison."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


BASE = Path(__file__).resolve().parents[1]
MIB = 1024 ** 2


def run(tool, *args):
    return subprocess.run(
        [sys.executable, "-I", "-B", BASE / tool, *args],
        capture_output=True, encoding="utf-8", timeout=40,
    )


class Acceptance(unittest.TestCase):
    def test_41_mib_and_snapshot_delta(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp).resolve()
            root = folder / "fixture"
            task = root / "2001-01-01" / "demo"
            (task / "work").mkdir(parents=True)
            (task / "outputs").mkdir()
            (task / "outputs" / "result").write_bytes(b"x" * MIB)
            first = run("codex_storage.py", root, "--json", "--show-paths")
            self.assertEqual(first.returncode, 0, first.stderr)
            first_path = folder / "before.json"
            first_path.write_text(first.stdout, encoding="utf-16")
            for name in ["archive", "copy"]:
                (task / "work" / name).write_bytes(b"y" * (16 * MIB))
            alias = task / "work" / "alias"
            try:
                os.link(task / "work" / "archive", alias)
            except OSError:
                pass
            (task / "work" / "resume.part").write_bytes(b"z" * (8 * MIB))
            second = run("codex_storage.py", root, "--duplicates", "--json")
            self.assertEqual(second.returncode, 0, second.stderr)
            report = json.loads(second.stdout)
            self.assertEqual(report["totals"]["logical_bytes"], (57 if alias.exists() else 41) * MIB)
            self.assertEqual(report["totals"]["unique_bytes"], 41 * MIB)
            self.assertEqual(report["totals"]["partial_files"], 1)
            self.assertEqual(report["duplicates"]["groups"], [{"size_bytes": 16 * MIB, "copies": 2}])
            second_path = folder / "after.json"
            second_path.write_text(second.stdout, encoding="utf-8")
            delta = run("compare_reports.py", first_path, second_path)
            self.assertEqual(delta.returncode, 0, delta.stderr)
            self.assertIn("+41943040", delta.stdout)
            self.assertNotIn("2001-01-01", delta.stdout)
            report["skipped"]["changed"] = 1
            second_path.write_text(json.dumps(report), encoding="utf-8")
            self.assertEqual(run("compare_reports.py", first_path, second_path).returncode, 1)
            report["layout"] = "single"
            second_path.write_text(json.dumps(report), encoding="utf-8")
            self.assertEqual(run("compare_reports.py", first_path, second_path).returncode, 2)

    def test_malformed_report_is_private(self):
        with tempfile.TemporaryDirectory() as temp:
            bogus = Path(temp) / "private-marker.json"
            bogus.write_text('{"secret":"private-marker"}', encoding="utf-8")
            result = run("compare_reports.py", bogus, bogus)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("private-marker", result.stdout + result.stderr)
            self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
