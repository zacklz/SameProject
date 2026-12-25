---
name: sameproject
description: Save progress for another AI tool or open an existing SameProject handoff with project materials, a Markdown note, and portable skills.
---

# SameProject

Use `python3 ~/.local/share/sameproject/sameproject.py` as the client, or use the user's registered checkout path. The CLI requires Python 3.9 or newer. If unavailable, use the repository link in the setup guide to locate the full client checkout.

For a shared server, use its URL from `SAMEPROJECT_SERVER` as `--server "$SAMEPROJECT_SERVER"`, or use the service URL the user provided. The client authenticates via `SAMEPROJECT_TOKEN` in the process environment or stored per-device credentials created by `login --server URL`. Ask the user to sign in or configure a missing token in that environment. Never display or ask for credentials in chat.

## Continuous sync

Use the existing project ID and workspace binding. Register a whole workspace with `register --project PROJECT --workspace WORKSPACE --all --server URL` (or `--dir SUBDIR` / explicit `--file`), and join from another device in one step with `join --project PROJECT --workspace WORKSPACE --server URL`. Use `list` for local projects, `projects --server URL` for remote projects, `history` / `restore` for immutable snapshots, and `trash` for locally deleted files (30-day retention). For an immediate handoff, save the project's Markdown progress note and run `sync --project PROJECT`. Before resuming, run `sync` for that project and read the current files in its bound workspace. Use `status` to report pending requests, the head, or conflicts. If the user has enabled a watcher, it can handle background incremental transfers. Resolve a conflict with the user's reviewed file contents and the report's exact remote head.

## Save progress

Use the user's project ID, selected project files, and requested destination. Write a short Markdown note with decisions, open work, and relevant relative paths. Default the local handoff store to `~/sameproject-store` unless the user has chosen one.

Run `save --store STORE --project PROJECT --workspace WORKSPACE --note NOTE`. Add `--file RELATIVE_PATH` for each selected project file and `--skill .agents/skills/NAME` for each selected portable skill. Add `--server URL` to upload to the configured service. Report the saved version and whether upload succeeded.

If the upload failed, use `push --store STORE --server URL --project PROJECT --version VERSION` to retry the same version.

## Resume work

Use `open --project PROJECT --into NEW_WORKSPACE` with either `--server URL` or `--store STORE`. Use the configured service for a remote handoff. Add `--version VERSION` to retrieve an earlier handoff. Read the restored note and selected files, then report the next tasks and available skills.

For an existing workspace, preview with `open --merge --dry-run` before applying `open --merge`. On exit code 3, report the conflicting paths and any saved report to the user. Preserve their local files. If an earlier merge was interrupted, rerun the same project with `open --merge` to resume the pending version before pulling new changes.

Keep credentials, live session state, and unrelated materials out of handoffs. Portable skills can carry Markdown references. Enable host-specific plugins and hooks through their supported setup.

[Setup guide](https://github.com/zacklz/sameproject/blob/main/docs/agent-setup.md)
