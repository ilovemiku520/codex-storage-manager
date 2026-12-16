"""Offline CLI tests. Every workspace and file in this suite is synthetic."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / "codex_storage.py"
TASK = "2004-02-29/synthetic-study"
MIB = 1024 * 1024


class StorageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.sandbox = Path(tmp.name).resolve()
        self.root = self.sandbox / "private-scan-root"
        self.root.mkdir()

    def write(self, relative, data):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def cli(self, *flags, root=None, expected=0):
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", CLI, root or self.root, *flags],
            cwd=self.sandbox,
            capture_output=True,
            encoding="utf-8",
            timeout=30,
        )
        combined = result.stdout + result.stderr
        self.assertEqual(result.returncode, expected, combined)
        self.assertNotIn("Traceback", combined)
        self.assertNotIn(self.sandbox.name, combined)
        self.assertNotIn(self.root.name, combined)
        return result

    def report(self, *flags, **kwargs):
        return json.loads(self.cli("--json", *flags, **kwargs).stdout)

    def snapshot(self):
        # Reading can change access times. Record contents, structure and write times.
        return {
            p.relative_to(self.root): (
                p.stat().st_mtime_ns,
                p.stat().st_mode,
                p.read_bytes() if p.is_file() else None,
            )
            for p in self.root.rglob("*")
        }

    def test_empty_workspace(self):
        report = self.report("--duplicates")
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["layout"], "dated")
        self.assertEqual(report["task_count"], 0)
        self.assertEqual(report["tasks"], [])
        self.assertEqual(report["totals"]["unique_bytes"], 0)
        self.assertEqual(report["duplicates"]["group_count"], 0)

    def test_workspace_grouping_and_read_only_scan(self):
        self.write(f"{TASK}/work/nested/payload", b"abc")
        self.write(f"{TASK}/outputs/draft", b"final")
        self.write(f"{TASK}/run-info", b"ok")
        self.write("2004-02-30/invalid-date/work/data", b"data")
        self.write("notes", b"123456")
        before = self.snapshot()
        report = self.report("--show-paths", "--duplicates", "--min-mib", "0")
        self.assertEqual(before, self.snapshot())
        totals = report["totals"]
        self.assertEqual(totals["files"], 5)
        self.assertEqual(totals["unique_files"], 5)
        self.assertEqual(totals["logical_bytes"], 20)
        self.assertEqual(totals["unique_bytes"], 20)
        self.assertEqual(totals["work_bytes"], 3)
        self.assertEqual(totals["outputs_bytes"], 5)
        self.assertEqual(totals["other_bytes"], 12)
        tasks = {t["path"]: t for t in report["tasks"]}
        self.assertEqual(set(tasks), {TASK, "."})
        self.assertEqual(tasks["."]["id"], "T000")
        self.assertEqual(tasks[TASK]["unique_bytes"], 10)

    def test_folders_layout_for_custom_unicode_names_and_spaces(self):
        folder = "项目 A"
        self.write(f"{folder}/work/数据.txt", b"abc")
        self.write(f"{folder}/outputs/result", b"123456")
        self.write("plain project/checkpoint", b"x")
        self.write("readme", b"ok")
        report = self.report("--layout", "folders", "--show-paths")
        self.assertEqual(report["layout"], "folders")
        tasks = {task["path"]: task for task in report["tasks"]}
        self.assertEqual(set(tasks), {folder, "plain project", "."})
        self.assertEqual(tasks[folder]["work_bytes"], 3)
        self.assertEqual(tasks[folder]["outputs_bytes"], 6)
        self.assertEqual(tasks["plain project"]["other_bytes"], 1)
        self.assertEqual(tasks["."]["id"], "T000")
        self.assertEqual(tasks["."]["other_bytes"], 2)
        hidden = self.report("--layout", "folders")
        self.assertNotIn(folder, json.dumps(hidden, ensure_ascii=False))

    def test_single_layout_when_pointed_at_one_task(self):
        folder = self.root / "共享 workspace"
        self.write(f"{folder.name}/work/文档.txt", b"abc")
        self.write(f"{folder.name}/outputs/result.txt", b"four")
        self.write(f"{folder.name}/cache/sidecar", b"!")
        report = self.report("--layout", "single", "--show-paths", root=folder)
        self.assertEqual(report["layout"], "single")
        self.assertEqual(report["task_count"], 1)
        task = report["tasks"][0]
        self.assertEqual((task["id"], task["path"]), ("T001", "."))
        self.assertEqual(task["work_bytes"], 3)
        self.assertEqual(task["outputs_bytes"], 4)
        self.assertEqual(task["other_bytes"], 1)

    def test_top_limit_keeps_global_totals(self):
        for i in range(1, 13):
            self.write(f"2004-03-01/study-{i}/work/file", b"x" * i)
        limited = self.report("--top", "1")
        full = self.report("--top", "0")
        self.assertEqual(limited["totals"], full["totals"])
        self.assertEqual(limited["task_count"], 12)
        self.assertEqual(len(full["tasks"]), 12)
        self.assertEqual(len(limited["tasks"]), 1)
        self.assertEqual(limited["tasks"][0]["unique_bytes"], 12)

    def test_long_nested_paths_are_counted_and_compared(self):
        # Exercise path lengths above the traditional Windows limit without
        # enabling long paths globally. Use explicit cleanup for older hosts.
        root = Path("\\\\?\\" + str(self.root)) if os.name == "nt" else self.root
        nested = root
        for segment in [*TASK.split("/"), "work", *(["nested-directory"] * 18)]:
            nested = nested / segment
            nested.mkdir()
            self.addCleanup(nested.rmdir)
        for name in ("a.bin", "b.bin"):
            path = nested / name
            self.assertGreater(len(str(path)), 270)
            path.write_bytes(b"abc")
            self.addCleanup(path.unlink)
        report = self.report("--duplicates", "--min-mib", "0", "--show-paths")
        self.assertEqual(report["totals"]["work_bytes"], 6)
        self.assertEqual(report["duplicates"]["group_count"], 1)
        self.assertTrue(all(n.startswith(TASK + "/work/")
                            for n in report["duplicates"]["groups"][0]["paths"]))

    def test_partial_extensions_are_case_insensitive_hints(self):
        for extension in ("Resume", "PART", "Download", "crdownload", "incomplete"):
            self.write(f"{TASK}/work/file.{extension}", b"xyz")
        self.write(f"{TASK}/work/file.part.old", b"abc")
        self.write(f"{TASK}/work/resumed", b"def")
        before = self.snapshot()
        report = self.report()
        self.assertFalse(report["duplicates"]["enabled"])
        self.assertEqual(report["totals"]["partial_files"], 5)
        self.assertEqual(report["totals"]["partial_bytes"], 15)
        self.assertEqual(self.snapshot(), before)

    def test_hash_matching_and_default_privacy(self):
        payload = b"synthetic-content"
        paths = [f"{TASK}/work/hidden-marker.bin", f"{TASK}/outputs/copy.bin"]
        for path in paths:
            self.write(path, payload)
        self.write(f"{TASK}/work/same-length.bin", b"_" * len(payload))
        self.write(f"{TASK}/work/empty", b"")
        self.write(f"{TASK}/work/also-empty", b"")
        flags = ("--duplicates", "--min-mib", "0")
        before = self.snapshot()
        for mode in ((), ("--json",)):
            res = self.cli(*mode, *flags)
            for private in ("synthetic-study", "2004-02-29", "hidden-marker",
                            "synthetic-content", hashlib.sha256(payload).hexdigest()):
                self.assertNotIn(private, res.stdout + res.stderr)
        redacted = self.report(*flags)
        self.assertNotIn("path", redacted["tasks"][0])
        self.assertNotIn("paths", redacted["duplicates"]["groups"][0])
        details = self.report(*flags, "--show-paths")["duplicates"]
        self.assertEqual(details["group_count"], 1)
        group = details["groups"][0]
        self.assertEqual(group["size_bytes"], len(payload))
        self.assertEqual(group["copies"], 2)
        self.assertEqual(set(group["paths"]), set(paths))
        self.assertEqual(before, self.snapshot())

    def test_duplicate_threshold_is_inclusive_and_uses_binary_mib(self):
        for n in (MIB - 1, MIB):
            for name in ("a", "b"):
                self.write(f"{TASK}/work/{n}-{name}", b"x" * n)
        dup = self.report("--duplicates", "--min-mib", "1")["duplicates"]
        self.assertEqual(dup["min_bytes"], MIB)
        self.assertEqual(dup["group_count"], 1)
        self.assertEqual(dup["groups"][0]["size_bytes"], MIB)

    def test_hardlinks_count_once_even_across_tasks(self):
        first = self.write(f"{TASK}/work/original", b"abcdef")
        alias = self.root / "2004-03-01/another/work/alias"
        alias.parent.mkdir(parents=True)
        try:
            os.link(first, alias)
        except OSError as exc:
            self.skipTest(f"Hard links unavailable on this filesystem ({exc.errno})")
        report = self.report("--duplicates", "--min-mib", "0")
        totals = report["totals"]
        self.assertEqual(totals["files"], 2)
        self.assertEqual(totals["unique_files"], 1)
        self.assertEqual(totals["hardlinks"], 1)
        self.assertEqual(totals["logical_bytes"], 12)
        self.assertEqual(totals["unique_bytes"], 6)
        self.assertEqual(totals["work_bytes"], 6)
        self.assertEqual(report["duplicates"]["group_count"], 0)
        self.assertTrue(alias.samefile(first))

    def test_directory_link_and_linked_ancestors_are_not_followed(self):
        target = self.sandbox / "outside"
        (target / "child").mkdir(parents=True)
        secret = target / "child/hidden"
        secret.write_bytes(b"unrelated-data")
        self.write(f"{TASK}/work/real", b"x")
        link = self.root / TASK / "work/borrowed"
        if os.name == "nt":
            # A local NTFS junction works without administrator privileges.
            import _winapi
            _winapi.CreateJunction(str(target), str(link))
            self.addCleanup(link.rmdir)
        else:
            link.symlink_to(target, target_is_directory=True)
            self.addCleanup(link.unlink)
        report = self.report("--duplicates", "--min-mib", "0")
        self.assertEqual(report["skipped"]["links"], 1)
        self.assertEqual(report["totals"]["unique_bytes"], 1)
        for path in (link, link / "child"):
            res = self.cli("--json", root=path, expected=2)
            self.assertNotIn("borrowed", res.stdout + res.stderr)
        self.assertEqual(secret.read_bytes(), b"unrelated-data")

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX special files")
    def test_special_file_is_never_opened(self):
        os.mkfifo(self.root / "pipe")
        report = self.report("--duplicates", "--min-mib", "0")
        self.assertEqual(report["skipped"]["special"], 1)
        self.assertEqual(report["totals"]["files"], 0)

    def test_failed_read_marks_report_incomplete_without_exposing_name(self):
        self.write("readable", b"abc")
        with tempfile.NamedTemporaryFile(dir=self.root, prefix="private-marker") as blocked:
            blocked.write(b"abc")
            blocked.flush()
            if os.name != "nt":
                # Windows already requires delete sharing for a NamedTemporaryFile.
                os.chmod(blocked.name, 0)
                if os.access(blocked.name, os.R_OK):
                    self.skipTest("Test user can bypass file mode restrictions")
            res = self.cli("--json", "--duplicates", "--min-mib", "0", expected=1)
            self.assertNotIn("private-marker", res.stdout + res.stderr)
            report = json.loads(res.stdout)
            self.assertEqual(report["skipped"]["errors"], 1)
            self.assertEqual(report["duplicates"]["group_count"], 0)

    def test_errors_do_not_echo_paths_or_arguments(self):
        file_root = self.write("private-marker.txt", b"bytes")
        for path in (file_root, self.root / "private-marker-missing"):
            res = self.cli("--json", root=path, expected=2)
            self.assertNotIn("private-marker", res.stdout + res.stderr)
        for flags in (("--top", "private-marker"), ("--private-marker",),
                      ("--top", "-1"), ("--min-mib", "-2")):
            res = self.cli(*flags, expected=2)
            self.assertNotIn("private-marker", res.stdout + res.stderr)


if __name__ == "__main__":
    unittest.main()
