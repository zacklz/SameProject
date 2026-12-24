"""Exercise the CLI against a running sync container."""

import argparse
import json
from pathlib import Path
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
    parser.add_argument("phase", choices=["upload", "restore"])
    parser.add_argument("server")
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    sender = args.directory / "sender"
    store = args.directory / "store"

    def sync(command, *options):
        result = subprocess.check_output(
            [sys.executable, str(CLI), command, "--project", PROJECT,
             "--server", args.server, *map(str, options)],
            timeout=30,
            text=True,
        )
        return json.loads(result)

    if args.phase == "upload":
        for relative, content in FIXTURE.items():
            file = sender / relative
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding="utf-8")
        saved = sync("save", "--store", store, "--workspace", sender, "--note", NOTE,
                     "--file", FILE, "--skill", SKILL)
        version = saved["version"]
        assert saved["uploaded"] and len(saved["files"]) == len(FIXTURE)
        assert sync("push", "--store", store, "--version", version)["version"] == version
        (args.directory / "version.txt").write_text(version, encoding="ascii")

        try:
            with urlopen(f"{args.server}/v1/projects/{PROJECT}/handoffs/latest", timeout=5):
                raise AssertionError("The service accepted an unauthenticated request.")
        except HTTPError as error:
            assert error.code == 401
        print("Saved a handoff, retried its upload, and verified authentication.")
    else:
        receiver = args.directory / "receiver"
        opened = sync("open", "--into", receiver)
        version = (args.directory / "version.txt").read_text(encoding="ascii")
        assert opened["version"] == version
        for relative, content in FIXTURE.items():
            assert (receiver / relative).read_text(encoding="utf-8") == content
        historical = sync("open", "--into", args.directory / "historical", "--version", version)
        assert historical["version"] == version
        print("Restored the saved files, memory, and skill from the running service.")


if __name__ == "__main__":
    main()
