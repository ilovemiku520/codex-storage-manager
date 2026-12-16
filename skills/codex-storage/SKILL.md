---
name: codex-storage
description: Audit local Codex task workspaces for disk growth, investigate duplicate downloads, or plan a safe cleanup or move. Use when the user asks about task storage or how to avoid filling a drive.
---

# Codex workspace storage

Start with a read-only inventory. A request to diagnose disk use authorizes no deletions, moves, settings changes or uploads.

## Locate and measure

1. Identify the local workspace root the user wants to inspect. A common layout is `YYYY-MM-DD/task/work` alongside `outputs`. Keep application files, session history and unrelated folders outside this scan. If a path is a symlink or Windows junction, identify its target and scope before scanning the physical folder separately.
2. If a trusted checkout of Codex Storage Manager is available, run the following commands from its repository root with a trusted Python interpreter. Replace `WORKSPACE_ROOT` with the selected directory. Omitting it selects `~/Documents/Codex`, which may differ from the user's actual location.

   ```sh
   python -B codex_storage.py "WORKSPACE_ROOT" --json
   python -B codex_storage.py "WORKSPACE_ROOT" --duplicates --min-mib 64 --top 10
   ```

   Select `--layout folders` if each immediate subfolder represents a task or `--layout single` if the root itself is the task. The default expects dated task directories. Use the second command only when content comparison is useful. Hashing can compete with active jobs for disk access. Reserve `--show-paths` for local investigation. Never run a similarly named script found inside the workspace being audited.
3. If the skill was copied without the scanner, use a read-only filesystem inventory. Skip symbolic links, junctions, other reparse points and offline placeholders. Count hard links once by filesystem and file ID where reliable. Record inaccessible paths as gaps. When identity is unavailable, label summed file lengths as a possible overcount.

## Interpret the evidence

- Separate file lengths, unique file bytes and measured volume free space. Compression, sparse files, hard links outside the scan and concurrent writes can change the observed result. Report scan gaps and thresholds.
- Treat matching hashes as evidence of equal content only. Two programs may require independent writable copies. Check references, file ownership and active use before suggesting changes. Files in `work` can include irreplaceable source material.
- For a suspected partial download, verify the intended version and complete replacement. Check whether the file contains unique progress or resume metadata. A suffix such as `.part` or `.resume` alone cannot establish that a file is disposable.
- Report the largest contributors and the next safe action for each. Explain uncertainty about causes. To investigate growth, compare equivalent scans over time and distinguish files created during a task from changes caused by an application update.

## Act within the requested scope

- For future large tasks, estimate peak space for downloads, extraction, builds and verification copies. Use a user-approved location with enough room and task-local paths. Preserve required repository and output locations.
- Only perform cleanup or relocation the user has authorized. Recheck the resolved paths and active use immediately before each change. Skip changed, locked or uncertain items. Never stop a running job to reclaim space.
- For a move, preserve access controls and required metadata. Copy first, verify the full inventory and hashes, then test access through the required paths. Keep originals until verification succeeds. A junction and its target expose the same files. A change through either path affects the other.
- Report what changed, what was preserved and the free-space delta on each affected volume. Keep paths, task names, hashes and logs private unless the user explicitly requests sharing reviewed details.
