## Disk use for large local tasks

- Respect the user's project, repository and output paths. Before a large download or build, estimate peak space including compressed files, extracted copies and build products. Check free space on each affected volume.
- Place bulky temporary work in a separate task folder on the user's preferred volume. Use task-local settings. If space is tight or the selected location is unavailable, flag the constraint before starting a large write.
- Reuse verified, compatible dependencies when safe. Keep mutable environments isolated. Track files created by the task so later cleanup can distinguish them from existing user data.
- At completion, report significant disk use and any redundant files. Clean up only within the user's authorization. Verify replacements and check references first. Preserve active files, unique inputs, checkpoints, resumable downloads, required logs and deliverables. A filename, age or matching hash alone never establishes that removal is safe.
- Before a requested move, check for active use, copy and verify the inventory and hashes, preserve permissions and test required paths before removing originals. Defer affected files on any uncertainty. Never follow a symlink or Windows junction during recursive cleanup. Count hard links once where file identity is reliable.
- Keep file inventories, private paths and logs local. Use aggregate figures when sharing a summary.
