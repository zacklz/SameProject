# SameProject

[简体中文](README.md) · **English**

Ever run out of Codex credits, switch to Antigravity or WorkBuddy, and have to explain the whole project again while your new assistant goes through the same files?

SameProject carries the files you select, your latest progress, open tasks, and portable skills into the next workspace. Open the project and pick up where you left off.

## Key features

- **Save progress.** Capture a handoff note, selected project materials, and Markdown skills in a version you can reopen.
- **Open a project.** Verify the files and restore them in a new workspace. The receiving tool can discover the restored skills under `.agents/skills/`.
- **Reopen an earlier version.** Use the version ID to recover the files and decisions from that handoff.

A local pilot verified that Antigravity (AGY) could save a handoff and Codex could restore and use the project files, notes, and Markdown skill in a separate workspace.

## Docker Compose example

The image is available from GitHub Container Registry for AMD64 and ARM64.

~~~sh
docker pull ghcr.io/zacklz/sameproject:latest
~~~

Save [compose.example.yaml](compose.example.yaml) and run the following commands from the same directory. Compose pulls the image for your server's architecture.

~~~sh
export SAMEPROJECT_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
docker compose -f compose.example.yaml up -d --wait
~~~

The default bind address is `127.0.0.1:8741`. See the [Docker guide](docs/docker.md) for remote access and building from source.

## Quick start

See [Agent setup](docs/agent-setup.md) (Chinese) for skill installation and connecting to a sync server.

You'll need Python 3.9 or later. Run these commands from the SameProject checkout. The example assumes `~/my-project` contains `notes/progress.md`, `materials/notes.md`, and `.agents/skills/project-review/SKILL.md`. Adjust the paths to match your project.

~~~sh
python3 sameproject.py save --store ~/sameproject-store --project my-project \
  --workspace ~/my-project --note notes/progress.md \
  --file materials/notes.md --skill .agents/skills/project-review
python3 sameproject.py open --store ~/sameproject-store --project my-project \
  --into ~/project-resumed
~~~

Start the receiving AI tool in `~/project-resumed`. Ask it to read `notes/progress.md` and load the project skill. Pass `--version VERSION` to `open` to restore an earlier handoff.

To resume in an existing workspace, use `open --merge --dry-run` to preview, then remove `--dry-run` to apply the changes. Matching files are skipped. Conflicts return exit code `3` and keep both copies with a report beside the workspace. Rerun the same project after an interruption to resume the pending merge.


For continuous sync, register the same project ID on both devices with their own workspace paths and explicit file lists. Run `sync` for an immediate handoff or `watch` for automatic uploads, pulls and offline retry. See the [continuous sync guide](docs/sync.md) (Chinese).

## Local and cross-device use

- **Local handoffs (available).** Save to a local directory and restore into a new workspace.
- **Cross-device sync.** Run the Docker service on a NAS or server with a persistent volume. Use `save --server` to upload a local handoff and `open --server` to restore it. See the [Docker guide](docs/docker.md) and [storage layout](docs/storage.md) (Chinese).

Portable skills include a `SKILL.md` and optional Markdown under `references/`. Configure native plugins, scripts, hooks, and account connections in the receiving tool.

[Workflow skill](.agents/skills/sameproject/SKILL.md) · [Design](docs/design.md)

Run the local tests with `python3 -m unittest discover -s tests -v`.
