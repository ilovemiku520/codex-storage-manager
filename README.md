# Codex Storage Manager

[简体中文](README.zh-CN.md) · [Test results](https://github.com/ilovemiku520/codex-storage-manager/actions/workflows/test.yml) · [Windows case study](docs/case-study.md) · [MIT + NO CLAUDE (MITNC-1.0)](LICENSE)

**See which local tasks take space and how their sizes change.** The scanner reads file metadata by default. It can also compare file contents on request. It never deletes, moves, hard-links or uploads your files. No installation, telemetry, administrator rights or third-party Python packages are required.

This is an independent community tool. It works with ordinary local folders and has no connection to your Codex account.

## First scan

Download and extract the source, or clone this repository. Open a terminal in the extracted folder. Use Python 3.10 or later. Start with a small, quiet, trusted local directory. These commands scan the tool's own directory as a harmless first check.

**Windows PowerShell**

```powershell
py -3 -I -B codex_storage.py . --layout single
```

**macOS and Linux**

```sh
python3 -I -B codex_storage.py . --layout single
```

If your interpreter is named `python`, substitute that name. Replace the dot with a quoted path to **your own folder**. Omitting the path uses `~/Documents/Codex`, a convention that may differ from your installation. The tool does not search the whole computer.

| What lies under the selected root? | Option | Example beneath that root |
|---|---|---|
| Dates, then tasks | `--layout dated` (default) | `2026-01-31/example/work/` |
| One top-level folder per task | `--layout folders` | `example/outputs/` |
| One task or arbitrary project | `--layout single` | `work/`, `outputs/`, or any other files |

The scan includes hidden files. `T000` collects paths outside the selected layout. If most data appears there, try another layout. A task's `work` and `outputs` folders have their own columns. Other paths count as **Other**. Anonymous row IDs are local to one report.

## Investigate locally

In the examples below, replace `WORKSPACE_ROOT` and select the same layout used above.

```sh
python -I -B codex_storage.py "WORKSPACE_ROOT" --layout folders --top 5
python -I -B codex_storage.py "WORKSPACE_ROOT" --layout folders --duplicates --min-mib 64 --show-paths
```

- Names and paths stay hidden unless you use `--show-paths`. That option reveals relative task and duplicate paths. Keep that output private.
- `--duplicates` hashes independent, nonempty, same-size files with SHA-256. The threshold defaults to 8 MiB. Hashing can compete with other jobs for I/O. Use `--top 0` to show every task and match group. The limit affects display only.
- **Partial** is a subset of total bytes. It counts filename hints such as `.resume`, `.part`, `.download`, `.incomplete` and `.crdownload`. It cannot establish whether a download finished or can resume.
- **Before acting**, verify ownership, current use, references and recovery options. Identical files may need independent future writes. A workspace may contain unique source code, model checkpoints or active jobs. The scanner offers no cleanup or migration command.

## Measure growth

Save both reports outside the scanned tree. Choose unused filenames since shell redirection can overwrite files. Run the first scan before a task and the second after it finishes.

```sh
python -I -B codex_storage.py "WORKSPACE_ROOT" --layout folders --json > before.json
# Run the task, then scan the same directory again.
python -I -B codex_storage.py "WORKSPACE_ROOT" --layout folders --json > after.json
python -I -B compare_reports.py before.json after.json
```

The comparison uses totals for each category. It checks schema and layout, but the reports intentionally omit the root identity. Confirm that both scans cover the same directory. A delta cannot tell you which process created the files. Comparisons accept local JSON reports up to 32 MiB each.

## Reading the numbers

- **Logical bytes** sum the lengths of all regular file paths. **Unique bytes** count each observed device and file ID once. Shared files are attributed to the first path visited. Unknown IDs are counted separately and excluded from hashing.
- File lengths can differ from occupied disk blocks. Sparse files, compression, copy-on-write clones, additional data streams and links outside the scan affect physical use. Do not interpret a match as a prediction of freed space.
- Symlinks, Windows junctions and other reparse points, supported offline/recall flags and special files are skipped. Linked root paths or linked ancestors are rejected. For a relocated workspace, scan the trusted physical destination separately.
- Use local, available files. The scanner cannot reliably detect every cloud placeholder, mapped network drive, bind mount, volume boundary or concurrent change. Cloud software may fetch content when hashing. Avoid rapidly changing or untrusted trees.
- Exit codes are `0` for a completed scan (review exclusions), `1` for errors or detected changes, and `2` for invalid input. An incomplete report can undercount usage.

## Windows long paths

If a file appears in a listing but opening it reports “path not found”, check whether the full path length matters. The scanner uses extended paths internally for local Windows drives. Pass an ordinary folder path and leave system settings alone.

To test the boundary without scanning your projects, run this optional experiment from the repository root on Windows.

```powershell
py -3 -I -B examples/windows_long_paths.py
```

The experiment creates four temporary files, checks them through two path forms, runs the scanner on that folder and removes its own test data. Expect **4 files, 10 logical bytes, 0 errors** and exit code 0. Ordinary reads may also succeed on your system. See the [results, limitations and troubleshooting steps](docs/windows-long-paths.md). For real scans, check the skipped counts even when totals look plausible.

## Reproduce and contribute

```sh
python -I -B -m unittest discover -s tests -v
```

Tests use temporary synthetic files. [CI](.github/workflows/test.yml) runs on Windows, macOS and Linux. See the [41 MiB example](docs/case-study.md), [optional Codex skill](skills/codex-storage/SKILL.md) and [portable AGENTS.md snippet](templates/AGENTS.storage.md). Review those files before adopting them. Copy only the guidance you want. Nothing is installed automatically.

[Report an environment difference](https://github.com/ilovemiku520/codex-storage-manager/issues/new/choose) using a minimal synthetic example. Share your OS family, Python version, layout and counts. Please omit personal paths, logs, raw reports, credentials and project data. Contributions with small offline regression tests are welcome.
