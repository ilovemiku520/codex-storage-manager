"""Compare two local JSON inventories. Only aggregate numbers are printed."""
import json
import sys
from pathlib import Path

FIELDS = ("unique_bytes", "work_bytes", "outputs_bytes", "other_bytes", "partial_bytes")
LIMIT = 32 * 1024 * 1024


def count(value):
    if type(value) is not int or not 0 <= value < 2**100:
        raise ValueError
    return value


def read_report(path):
    file = Path(path)
    if not file.is_file():
        raise ValueError
    with file.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError
    # json.loads(bytes) accepts the UTF-16 and UTF-8 output used by PowerShell.
    data = json.loads(raw)
    if count(data["schema_version"]) != 1 or data["layout"] not in ("dated", "folders", "single"):
        raise ValueError
    totals = data["totals"]
    row = [count(totals[k]) for k in FIELDS]
    if row[0] != sum(row[1:4]) or row[4] > row[0]:
        raise ValueError
    gaps = data["skipped"]
    incomplete = count(gaps["errors"]) + count(gaps["changed"])
    omissions = sum(count(gaps[k]) for k in ("offline", "special", "links"))
    return data["layout"], row, incomplete, omissions, count(totals["unknown_ids"])


def main(argv):
    if argv in (["-h"], ["--help"]) or len(argv) != 2:
        print("Usage: python compare_reports.py BEFORE.json AFTER.json")
        print("Use the same directory and layout for both scans. Root identity is private.")
        return 0 if argv in (["-h"], ["--help"]) else 2
    try:
        a, b = (read_report(x) for x in argv)
        if a[0] != b[0]:
            raise ValueError
    except (OSError, TypeError, KeyError, ValueError, RecursionError, OverflowError):
        print("Expected two valid local v1 reports of the same layout, up to 32 MiB each.",
              file=sys.stderr)
        return 2
    print("Verify the same root was used. Comparing selected file lengths only.")
    print(f"{'Category':<16} {'Before MiB':>13} {'After MiB':>13} {'Delta MiB':>13} {'Delta bytes':>16}")
    for key, old, new in zip(FIELDS, a[1], b[1]):
        label = key.removesuffix("_bytes")
        print(f"{label:<16} {old / 2**20:13.2f} {new / 2**20:13.2f} "
              f"{(new - old) / 2**20:+13.2f} {new - old:+16d}")
    print("Partial is a subset. Task IDs can change and are never matched across scans.")
    print(f"Excluded entries {a[3]} -> {b[3]} | Unknown IDs {a[4]} -> {b[4]}")
    if a[2] or b[2]:
        print("Incomplete comparison. An input scan reported errors or changing files.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
