"""Exercise the CLI against a running sync container."""

import argparse
import json
from pathlib import Path
import socket
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import urlopen


CLI = Path(__file__).resolve().parents[1] / "sameproject.py"
PROJECT = "handoff-smoke"
NOTE = "memory/progress.md"
FILE = "materials/样本.csv"
SKILL = ".agents/skills/project-review"
FIXTURE = {
    NOTE: "Confirmed: reopen the weekly review next.\n",
    FILE: "group,count\ntrial,12\n",
    f"{SKILL}/SKILL.md": "---\nname: project-review\ndescription: Review project materials.\n---\nRead the reference.\n",
    f"{SKILL}/references/rules.md": "Start with the last confirmed decision.\n",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["upload", "offline", "restore"])
    parser.add_argument("server")
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    sender = args.directory / "sender"
    store = args.directory / "store"

    def run(command, *options, server=args.server):
        return subprocess.run(
            [sys.executable, str(CLI), command, "--project", PROJECT,
             "--server", server, *map(str, options)],
            timeout=30,
            capture_output=True, encoding="utf-8",
        )
    def sync(command, *options):
        result = run(command, *options)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    def continuous(command, device, *options, expected=0):
        config = args.directory / f"{device}-state"
        result = subprocess.run(
            [sys.executable, str(CLI), command, "--project", "continuous-smoke", "--state", str(config),
             *map(str, options)], timeout=30, capture_output=True, encoding="utf-8",
        )
        assert result.returncode == expected, result.stderr
        return json.loads(result.stdout) if result.stdout else None

    live_path = "memory/live.md"
    if args.phase == "upload":
        for relative, content in FIXTURE.items():
            file = sender / relative
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding="utf-8")
        options = ("--store", store, "--workspace", sender, "--note", NOTE, "--file", FILE, "--skill", SKILL)
        with socket.socket() as offline:
            offline.bind(("127.0.0.1", 0))
            failed = run("save", *options, server=f"http://127.0.0.1:{offline.getsockname()[1]}")
        assert failed.returncode == 1 and "Saved locally" in failed.stderr, failed.stderr
        snapshot, = (store / PROJECT).iterdir()
        version = snapshot.name
        saved = sync("push", "--store", store, "--version", version)
        assert saved["uploaded"] and len(saved["files"]) == len(FIXTURE)
        assert sync("push", "--store", store, "--version", version)["version"] == version
        (args.directory / "version.txt").write_text(version, encoding="ascii")

        try:
            with urlopen(f"{args.server}/v1/projects/{PROJECT}/handoffs/latest", timeout=5):
                raise AssertionError("The service accepted an unauthenticated request.")
        except HTTPError as error:
            assert error.code == 401
        print("Saved a handoff, retried its upload, and verified authentication.")
        (sender / live_path).write_text("Goal\nStatus\nNext\n", encoding="utf-8")
        continuous("register", "sender", "--workspace", sender, "--file", live_path, "--server", args.server)
        assert continuous("sync", "sender")["head"]
    elif args.phase == "offline":
        for draft in ("Offline goal", "Final offline goal"):
            (sender / live_path).write_text(f"{draft}\nStatus\nNext\n", encoding="utf-8")
            continuous("sync", "sender", expected=4)
        assert continuous("status", "sender")["queued"] == 2
        print("Persisted two updates while the container was stopped.")
    else:
        receiver = args.directory / "receiver"
        opened = sync("open", "--into", receiver)
        version = (args.directory / "version.txt").read_text(encoding="ascii")
        assert opened["version"] == version
        for relative, content in FIXTURE.items():
            assert (receiver / relative).read_text(encoding="utf-8") == content
        historical = sync("open", "--into", args.directory / "historical", "--version", version)
        assert historical["version"] == version
        already_exists = args.directory / "existing"
        already_exists.mkdir()
        local = already_exists / "local.md"
        local.write_text("Keep local edits.", encoding="utf-8")
        preview = sync("open", "--into", already_exists, "--merge", "--dry-run")
        assert preview["status"] == "planned" and set(preview["added"]) == set(FIXTURE)
        assert list(already_exists.iterdir()) == [local]
        merged = sync("open", "--into", already_exists, "--merge")
        assert merged["status"] == "merged" and merged["version"] == version
        for relative, content in FIXTURE.items():
            assert (already_exists / relative).read_text(encoding="utf-8") == content
        (already_exists / NOTE).write_text("Local progress\n", encoding="utf-8")
        conflict = run("open", "--into", already_exists, "--merge")
        assert conflict.returncode == 3, conflict.stderr
        assert json.loads(conflict.stdout)["conflicts"][0]["path"] == NOTE
        assert (already_exists / NOTE).read_text(encoding="utf-8") == "Local progress\n"
        assert local.read_text(encoding="utf-8") == "Keep local edits."
        print("Verified fresh restore, dry-run, existing workspace merge, and remote conflict handling.")

        continuous("register", "receiver", "--workspace", already_exists, "--file", live_path, "--server", args.server)
        assert continuous("sync", "receiver")["head"]
        assert (already_exists / live_path).read_text(encoding="utf-8") == "Goal\nStatus\nNext\n"
        (already_exists / live_path).write_text("Goal\nStatus\nRemote next\n", encoding="utf-8")
        continuous("sync", "receiver")
        assert continuous("sync", "sender")["queued"] == 0
        continuous("sync", "receiver")
        assert (already_exists / live_path).read_text(encoding="utf-8") == "Final offline goal\nStatus\nRemote next\n"

        # Verify v2.1 one-command join and remote project listing
        joined_dir = args.directory / "joined-all"
        joined = continuous("join", "joiner", "--workspace", joined_dir, "--server", args.server)
        assert joined["status"] == "synced"
        assert (joined_dir / live_path).read_text(encoding="utf-8") == "Final offline goal\nStatus\nRemote next\n"
        listed_res = subprocess.run(
            [sys.executable, str(CLI), "projects", "--server", args.server],
            timeout=30, capture_output=True, encoding="utf-8",
        )
        assert listed_res.returncode == 0, listed_res.stderr
        assert any(p["project_id"] == "continuous-smoke" for p in json.loads(listed_res.stdout)["projects"])
        print("Verified continuous-sync history, blob dedup, join, ordered offline replay, and three-way merge.")


if __name__ == "__main__":
    main()
