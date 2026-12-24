---
name: sameproject
description: Save progress for another AI tool or open an existing SameProject handoff with project materials, a Markdown note, and portable skills.
---

# SameProject

When the user asks to save progress, use the agreed project ID and handoff store. Write a short Markdown note with decisions, open work, and paths to relevant materials. Ask only if the project or shared destination is ambiguous.

Run `python3 sameproject.py save --store STORE --project PROJECT --workspace WORKSPACE --note NOTE`. Add `--file RELATIVE_PATH` for each selected project file and `--skill .agents/skills/NAME` for each selected Markdown skill. Report the version from the result.

To resume work, use `python3 sameproject.py open --store STORE --project PROJECT --into NEW_WORKSPACE`. Add `--version VERSION` to open a specific handoff. Read its note, open the relevant materials, and use the restored project's skills. Report what you can verify and which dependencies are missing. Skills can carry Markdown references. Enable host-specific plugins and hooks through their own supported setup.

Use the files selected for this handoff. Keep account credentials, live session state, and unrelated files in their original locations.

For a configured sync server, add `--server URL` to `save` and keep `--store` for recovery. If upload fails, retry the same version with `push --store STORE --server URL --project PROJECT --version VERSION`. For `open`, use `--server URL` in place of `--store`. Use the existing `SAMEPROJECT_TOKEN` environment variable without displaying it.
