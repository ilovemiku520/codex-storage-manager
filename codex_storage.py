"""Read-only, local inventory of task folders. Python 3.10+."""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path


MIB = 1024**2
PARTIAL_SUFFIXES = (".part", ".resume", ".download", ".crdownload", ".incomplete")
# Windows attributes: offline, recall on open, recall on data access.
CLOUD = 0x1000 | 0x40000 | 0x400000
REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
FIELDS = (
    "files", "logical_bytes", "unique_files", "unique_bytes", "hardlinks",
    "unknown_ids", "work_bytes", "outputs_bytes", "other_bytes",
    "partial_files", "partial_bytes",
)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse's default messages can repeat private paths or argument values.
        self.exit(2, "Invalid arguments. Use --help for options.\n")


def nonnegative(text):
    value = int(text)
    if value < 0:
        raise ValueError
    return value


def options(argv):
    parser = Parser(
        prog="codex_storage.py", description=__doc__, allow_abbrev=False,
        epilog="Names and paths stay hidden by default. Size is file content "
               "length, not allocated space. Never delete based on a match alone.",
    )
    parser.add_argument("root", nargs="?", help="Local root (default ~/Documents/Codex)")
    parser.add_argument("--layout", choices=("dated", "folders", "single"), default="dated",
                        help="Tasks under YYYY-MM-DD (default), each immediate folder, "
                             "or the root as a single task")
    parser.add_argument("--json", action="store_true", help="Print a JSON report")
    parser.add_argument("--duplicates", action="store_true",
                        help="Hash same-size files with SHA-256 (can take time)")
    parser.add_argument("--min-mib", type=nonnegative, default=8,
                        help="Minimum file size for hashing in MiB (default 8)")
    parser.add_argument("--top", type=nonnegative, default=10,
                        help="Maximum tasks and duplicate groups to show (default 10, 0 for all)")
    parser.add_argument("--show-paths", action="store_true",
                        help="Include relative paths. Keep this report private.")
    return parser.parse_args(argv)


def exclude(info):
    attributes = getattr(info, "st_file_attributes", 0)
    if stat.S_ISLNK(info.st_mode) or attributes & REPARSE:
        return "links"
    if attributes & CLOUD:
        return "offline"
    if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        return "special"
    return None


def check_directory(path):
    # Do not resolve() first. That would hide links in the supplied path.
    for folder in (*reversed(path.parents), path):
        info = folder.lstat()
        if exclude(info) or not stat.S_ISDIR(info.st_mode):
            raise ValueError


def local_root(text):
    if text == "":
        raise ValueError
    path = Path(text).expanduser() if text else Path.home() / "Documents" / "Codex"
    if os.name == "nt" and (len(path.drive) > 2 or (path.drive and not path.root)):
        raise ValueError
    path = path.absolute()
    if os.name == "nt" and (len(path.drive) != 2 or ":" in str(path)[2:]):
        raise ValueError
    if os.name == "nt":
        # Use extended-length paths internally even on hosts with MAX_PATH
        # still enabled. The prefix is never included in display names.
        # Verify ancestors before collapsing a parent reference.
        if ".." in path.parts:
            check_directory(path)
        path = Path("\\\\?\\" + os.path.abspath(path))
    check_directory(path)
    return path


def walk(root, skipped):
    """Yield regular files in deterministic order, including hidden files."""
    stack = [root]
    while stack:
        path = stack.pop()
        try:
            # On Windows a cached DirEntry.stat may not provide a file ID.
            info = path.lstat()
            reason = exclude(info)
            if reason:
                skipped[reason] += 1
            elif stat.S_ISDIR(info.st_mode):
                with os.scandir(path) as entries:
                    stack.extend(sorted((path / e.name for e in entries), reverse=True))
            else:
                yield path, info
        except OSError:
            skipped["errors"] += 1


def task_and_bucket(relative, layout):
    parts = relative.parts
    depth = {"dated": 2, "folders": 1, "single": 0}[layout]
    if len(parts) <= depth:
        return ".", "other"
    if layout == "dated":
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", parts[0]):
            return ".", "other"
        try:
            date.fromisoformat(parts[0])
        except ValueError:
            return ".", "other"
    kind = parts[depth].lower() if len(parts) > depth + 1 else ""
    return "/".join(parts[:depth]) or ".", kind if kind in ("work", "outputs") else "other"


def fingerprint(info):
    # Windows lstat and fstat can disagree on the meaning of ctime.
    marker = getattr(info, "st_birthtime_ns", None) if os.name == "nt" else info.st_ctime_ns
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, marker


def unchanged(info, expected):
    if exclude(info) or not stat.S_ISREG(info.st_mode) or fingerprint(info) != expected:
        raise ValueError


def digest(path, expected):
    check_directory(path.parent)
    unchanged(path.lstat(), expected)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_NONBLOCK", 0)
    h = hashlib.sha256()
    with os.fdopen(os.open(path, flags), "rb") as stream:
        unchanged(os.fstat(stream.fileno()), expected)
        remaining = expected[2]
        while remaining:
            chunk = stream.read(min(MIB, remaining))
            if not chunk:
                raise ValueError
            remaining -= len(chunk)
            h.update(chunk)
        unchanged(os.fstat(stream.fileno()), expected)
    unchanged(path.lstat(), expected)
    return h.digest()


def duplicate_groups(root, candidates, skipped, show_paths):
    groups = []
    for size in sorted(candidates, reverse=True):
        if len(candidates[size]) < 2:
            continue
        by_hash = defaultdict(list)
        for path, expected in candidates[size]:
            try:
                by_hash[digest(path, expected)].append((path, expected))
            except (ValueError, FileNotFoundError, NotADirectoryError):
                skipped["changed"] += 1
            except OSError:
                skipped["errors"] += 1
        for matches in by_hash.values():
            if len(matches) < 2:
                continue
            # An earlier file can change while later candidates are being read.
            stable = []
            for path, expected in matches:
                try:
                    check_directory(path.parent)
                    unchanged(path.lstat(), expected)
                    stable.append(path)
                except (ValueError, FileNotFoundError, NotADirectoryError):
                    skipped["changed"] += 1
                except OSError:
                    skipped["errors"] += 1
            if len(stable) >= 2:
                row = {"size_bytes": size, "copies": len(stable)}
                if show_paths:
                    row["paths"] = [p.relative_to(root).as_posix() for p in stable]
                groups.append(row)
    return groups


def scan(root, args):
    skipped = dict.fromkeys(("links", "offline", "special", "errors", "changed"), 0)
    tasks = defaultdict(lambda: dict.fromkeys(FIELDS, 0))
    if args.layout == "single":
        tasks["."] = dict.fromkeys(FIELDS, 0)
    seen = set()
    candidates = defaultdict(list)
    minimum = args.min_mib * MIB
    for path, info in walk(root, skipped):
        name, bucket = task_and_bucket(path.relative_to(root), args.layout)
        row = tasks[name]
        size = info.st_size
        row["files"] += 1
        row["logical_bytes"] += size
        key = info.st_dev, info.st_ino
        # Charge hard links to their first path, including cross-task links.
        if not info.st_ino:
            row["unknown_ids"] += 1
        elif key in seen:
            row["hardlinks"] += 1
            continue
        else:
            seen.add(key)
        row["unique_files"] += 1
        row["unique_bytes"] += size
        row[bucket + "_bytes"] += size
        if path.name.lower().endswith(PARTIAL_SUFFIXES):
            row["partial_files"] += 1
            row["partial_bytes"] += size
        if args.duplicates and info.st_ino and size and size >= minimum:
            candidates[size].append((path, fingerprint(info)))

    totals = {field: sum(row[field] for row in tasks.values()) for field in FIELDS}
    names = {name: f"T{i:03d}" for i, name in enumerate(sorted(set(tasks) - {"."}), 1)}
    names["."] = "T001" if args.layout == "single" else "T000"
    rows = []
    for name, row in sorted(tasks.items(), key=lambda pair: (-pair[1]["unique_bytes"], pair[0])):
        entry = {"id": names[name], **row}
        if args.show_paths:
            entry["path"] = name
        rows.append(entry)
    groups = duplicate_groups(root, candidates, skipped, args.show_paths)
    limit = args.top or None
    return {
        "schema_version": 1, "layout": args.layout, "totals": totals, "skipped": skipped,
        "task_count": len(rows), "tasks": rows[:limit],
        "duplicates": {"enabled": args.duplicates, "min_bytes": minimum,
                       "group_count": len(groups), "groups": groups[:limit]},
    }


def human(report):
    totals = report["totals"]
    print(f"{totals['files']:,} files | {totals['logical_bytes']:,} logical bytes | "
          f"{totals['unique_bytes']:,} bytes after hard-link accounting")
    print(f"Extra hard links: {totals['hardlinks']:,} | Unknown file IDs: {totals['unknown_ids']:,}")
    if totals["unknown_ids"]:
        print("Files without IDs counted separately and excluded from duplicate detection.")
    print("Skipped: " + ", ".join(f"{k}={v}" for k, v in report["skipped"].items()))
    print(f"\nLayout: {report['layout']} | Tasks shown: {len(report['tasks'])} "
          f"of {report['task_count']} (T000 = other files)")
    print("Task      Total MiB     Work MiB  Outputs MiB    Other MiB  Partial MiB")
    for row in report["tasks"]:
        numbers = "".join(f"{row[k + '_bytes'] / MIB:13.2f}"
                          for k in ("unique", "work", "outputs", "other", "partial"))
        suffix = "  " + ascii(row["path"]) if "path" in row else ""
        print(f"{row['id']:<6}{numbers}{suffix}")
    print(f"\nPartial suffix hints: {totals['partial_files']:,} files, "
          f"{totals['partial_bytes']:,} bytes (included above)")
    dup = report["duplicates"]
    if dup["enabled"]:
        print(f"Equal-content groups: {dup['group_count']:,}")
        for group in dup["groups"]:
            print(f"  {group['copies']} files of {group['size_bytes']:,} bytes each")
            for path in group.get("paths", []):
                print("    " + ascii(path))
    print("Content sizes are not allocated disk space. Matches and suffixes do not imply safe removal.")


def main(argv=None):
    args = options(argv)
    try:
        root = local_root(args.root)
    except (ValueError, RuntimeError, OSError):
        print("Choose an accessible local directory without links or offline ancestors.", file=sys.stderr)
        return 2
    report = scan(root, args)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        human(report)
    return 1 if report["skipped"]["errors"] or report["skipped"]["changed"] else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (ValueError, RuntimeError, OSError, OverflowError):
        sys.exit("Scan interrupted. No files were modified.")
