"""Probe Windows path lengths using four temporary files and the local scanner."""

import ctypes
import json
import os
import secrets
import stat
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path


LENGTHS = (259, 260, 261, 300)
EXPECTED = {"files": 4, "logical_bytes": 10, "errors": 0}


class Unavailable(Exception):
    """The host cannot run all four cases."""


def units(text):
    return len(str(text).encode("utf-16-le", "surrogatepass")) // 2


def extended(path):
    return Path("\\\\?\\" + str(path))


def local_temp():
    base = Path(os.getenv("TEMP") or os.getenv("TMP") or "")
    if (not base.is_absolute() or len(base.drive) != 2 or ".." in base.parts
            or ":" in str(base)[2:]
            or ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(base.anchor)) != 3):
        raise Unavailable("Use TEMP on a local fixed drive.")
    root = base / ("p" + secrets.token_hex(4))
    if units(root) + 2 > min(LENGTHS):
        raise Unavailable("TEMP is too long for the 259-unit case. Choose a shorter local TEMP.")
    for parent in (*reversed(base.parents), base):
        info = parent.lstat()
        if (not stat.S_ISDIR(info.st_mode)
                or info.st_file_attributes & (0x400 | 0x1000 | 0x40000 | 0x400000)):
            raise Unavailable("Use a local TEMP without links or offline folders.")
    return root


def native_read(path):
    # Some Python file wrappers expose only errno. Keep the native WinError.
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    create.restype = w.HANDLE
    read = kernel.ReadFile
    read.argtypes = [w.HANDLE, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD), w.LPVOID]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    buffer = ctypes.create_string_buffer(5)
    count = w.DWORD()
    handle = create(str(path), 0x80000000, 1, None, 3, 0, None)  # Read existing file.
    if handle == w.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not read(handle, buffer, len(buffer), ctypes.byref(count), None):
            raise ctypes.WinError(ctypes.get_last_error())
        return buffer.raw[:count.value]
    finally:
        kernel.CloseHandle(handle)


def probe(path, payload):
    result = {}
    for name, operation, expected in (
        ("stat", lambda: path.stat().st_size, len(payload)),
        ("read", lambda: native_read(path), payload),
    ):
        try:
            result[name] = {"ok": operation() == expected, "winerror": None}
        except OSError as exc:
            result[name] = {"ok": False, "winerror": getattr(exc, "winerror", None)}
    return result


def scanner_counts(root):
    script = Path(__file__).resolve().parents[1] / "codex_storage.py"
    child = subprocess.run(
        [sys.executable, "-I", "-B", script, root, "--layout", "single", "--json"],
        capture_output=True, encoding="utf-8", timeout=30,
    )
    data = json.loads(child.stdout)
    counts = {"files": data["totals"]["files"], "logical_bytes": data["totals"]["logical_bytes"],
              "errors": data["skipped"]["errors"]}
    return counts, child.returncode


def experiment():
    root = local_temp()
    cases = []
    # Register only paths created here, in reverse cleanup order. Never walk TEMP.
    with ExitStack() as cleanup:
        extended(root).mkdir()
        cleanup.callback(extended(root).rmdir)
        folder = root
        if units(root) < 48:  # Keep each component below the NTFS limit.
            folder = root / ("d" * 48)
            extended(folder).mkdir()
            cleanup.callback(extended(folder).rmdir)
        for index, target in enumerate(LENGTHS, 1):
            payload = b"x" * index
            path = folder / ("x" * (target - units(folder) - 1))
            long_path = extended(path)
            with long_path.open("xb") as stream:
                cleanup.callback(long_path.unlink)
                stream.write(payload)
            cases.append({"utf16_units": units(path), "ordinary": probe(path, payload),
                          "extended": probe(long_path, payload)})
        counts, exit_code = scanner_counts(root)
    return {"cases": cases, "expected": EXPECTED, "scanner": counts,
            "scanner_exit_code": exit_code, "scanner_matches": exit_code == 0 and counts == EXPECTED}


def display(report):
    print("Absolute UTF-16 units, excluding the extended prefix and trailing NUL")
    print("Units | Ordinary stat / read | Extended stat / read")

    def status(field):
        if field["ok"]:
            return "OK"
        return f"WinError {field['winerror']}" if field["winerror"] is not None else "Mismatch"

    for case in report["cases"]:
        pairs = [" / ".join(map(status, case[kind].values())) for kind in ("ordinary", "extended")]
        print(f"{case['utf16_units']:5} | {pairs[0]} | {pairs[1]}")
    for label in ("expected", "scanner"):
        counts = report[label]
        print(f"{label}  {counts['files']} files, {counts['logical_bytes']} bytes, "
              f"{counts['errors']} errors")
    print("Scanner exit code:", report["scanner_exit_code"])
    print("Scanner matches:", report["scanner_matches"])


def main(args):
    if args not in ([], ["--json"]):
        print("Usage: python -I -B examples/windows_long_paths.py [--json]", file=sys.stderr)
        return 2
    try:
        if os.name != "nt":
            raise Unavailable("This experiment requires Windows and a local temporary folder.")
        report = experiment()
    except Unavailable as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Probe interrupted.", file=sys.stderr)
        return 130
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print("Probe failed. Check TEMP permissions, cleanup and the local scanner.", file=sys.stderr)
        return 1
    if args:
        print(json.dumps(report, indent=2))
    else:
        display(report)
    # Both outcomes are valid for ordinary paths, depending on process and host.
    ok = all(field["ok"] for case in report["cases"] for field in case["extended"].values())
    return 0 if ok and report["scanner_matches"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
