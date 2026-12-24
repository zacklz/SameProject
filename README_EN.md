# SameProject

[简体中文](README.md) · **English**

Pick up the same project when you switch AI tools. SameProject carries selected documents, spreadsheets, code, and other project files along with project notes, open tasks, and the skills you need.

## Key features

- **Save progress.** Capture a handoff note, selected project materials, and Markdown skills in a version you can reopen.
- **Open a project.** Verify the files and restore them in a new workspace. The receiving tool can discover the restored skills under `.agents/skills/`.
- **Reopen an earlier version.** Use the version ID to recover the files and decisions from that handoff.

A local pilot verified that Antigravity (AGY) could save a handoff and Codex could restore and use the project files, notes, and Markdown skill in a separate workspace.

## Docker Compose example

Download the image for your server from [GitHub Actions](https://github.com/zacklz/sameproject/actions/workflows/docker.yml) and extract the outer artifact ZIP. Save [compose.example.yaml](compose.example.yaml) next to the resulting image archive and run the commands below, substituting the ARM64 archive when applicable.

~~~sh
docker load -i sameproject-linux-amd64.tar.gz
export SAMEPROJECT_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
docker compose -f compose.example.yaml up -d --wait
~~~

The default bind address is `127.0.0.1:8741`. See the [Docker guide](docs/docker.md) for remote access and building from source.

## Quick start

You'll need Python 3.9 or later. Run these commands from the SameProject checkout. The example assumes `~/my-project` contains `notes/progress.md`, `materials/notes.md`, and `.agents/skills/project-review/SKILL.md`. Adjust the paths to match your project.

~~~sh
python3 sameproject.py save --store ~/sameproject-store --project my-project \
  --workspace ~/my-project --note notes/progress.md \
  --file materials/notes.md --skill .agents/skills/project-review
python3 sameproject.py open --store ~/sameproject-store --project my-project \
  --into ~/project-resumed
~~~

Start the receiving AI tool in `~/project-resumed`. Ask it to read `notes/progress.md` and load the project skill. Pass `--version VERSION` to `open` to restore an earlier handoff.

## Local and cross-device use

- **Local handoffs (available).** Save to a local directory and restore into a new workspace.
- **Cross-device sync.** Run the Docker service on a NAS or server with a persistent volume. Use `save --server` to upload a local handoff and `open --server` to restore it. See the [Docker guide](docs/docker.md) and [storage layout](docs/storage.md) (Chinese).

Portable skills include a `SKILL.md` and optional Markdown under `references/`. Configure native plugins, scripts, hooks, and account connections in the receiving tool.

[Workflow skill](.agents/skills/sameproject/SKILL.md) · [Design](docs/design.md)

Run the local tests with `python3 -m unittest discover -s tests -v`.
