import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


CLI = Path(__file__).resolve().parents[1] / "sameproject.py"


class HandoffTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "source"
        self.store = self.root / "store"
        self.skill = ".agents/skills/review"
        self.write("资料/brief.csv", "name,value\ntrial,10\n")
        self.write("notes/handoff.md", "Decision: evaluate the draft.\n")
        self.write(f"{self.skill}/SKILL.md", "---\nname: review\ndescription: Review a draft.\n---\nRead references/rules.md.\n")
        self.write(f"{self.skill}/references/rules.md", "Keep a single open question.\n")

    def write(self, relative, contents):
        file = self.source / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(contents, encoding="utf-8")

    def invoke(self, command, *args, check=True):
        return subprocess.run(
            [sys.executable, str(CLI), command, "--project", "pilot", "--store", str(self.store), *args],
            text=True, capture_output=True, check=check, timeout=8
        )

    def save(self, *args):
        return self.invoke(
            "save", "--workspace", str(self.source), "--note", "notes/handoff.md",
            "--file", "资料/brief.csv", "--skill", self.skill, *args
        )

    def test_workspace_gets_files_note_and_discoverable_skill(self):
        version = json.loads(self.save().stdout)
        target = self.root / "receiver"
        opened = json.loads(self.invoke("open", "--into", str(target)).stdout)
        self.assertEqual(version["version"], opened["version"])
        self.assertEqual(len(opened["files"]), 4)
        for entry in opened["files"]:
            path = entry["path"]
            self.assertEqual((self.source / path).read_bytes(), (target / path).read_bytes())

    def test_previous_snapshot_can_be_opened_after_new_save(self):
        first = json.loads(self.save().stdout)
        self.write("notes/handoff.md", "Decision: pause the draft.\n")
        second = json.loads(self.save().stdout)
        target = self.root / "previous"
        self.invoke("open", "--into", str(target), "--version", first["version"])
        self.assertIn("evaluate", (target / first["note"]).read_text())
        latest = json.loads(self.invoke("open", "--into", str(self.root / "latest")).stdout)
        self.assertEqual(latest["version"], second["version"])

    def test_piped_json_handles_unicode_paths_with_a_legacy_code_page(self):
        result = subprocess.run(
            [sys.executable, str(CLI), "save", "--project", "pilot", "--store", str(self.store),
             "--workspace", str(self.source), "--note", "notes/handoff.md", "--file", "资料/brief.csv"],
            capture_output=True, encoding="cp1252", timeout=8,
            env={**os.environ, "PYTHONIOENCODING": "cp1252"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("资料/brief.csv", [file["path"] for file in json.loads(result.stdout)["files"]])

    def test_existing_workspace_is_preserved(self):
        self.save()
        result = self.invoke("open", "--into", str(self.source), check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Workspace already exists", result.stderr)
        self.assertEqual((self.source / "notes/handoff.md").read_text(), "Decision: evaluate the draft.\n")

    def test_modified_snapshot_stays_unpublished(self):
        saved = json.loads(self.save().stdout)
        note = self.store / "pilot" / saved["version"] / "workspace" / saved["note"]
        note.write_text("changed", encoding="utf-8")
        target = self.root / "receiver"
        result = self.invoke("open", "--into", str(target), check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("File verification failed", result.stderr)
        self.assertFalse(target.exists())

    def test_nonportable_references_do_not_get_published(self):
        self.write(f"{self.skill}/references/review.py", "pass\n")
        with self.assertRaises(subprocess.CalledProcessError):
            self.save()
        self.assertFalse((self.store / "pilot").exists())


if __name__ == "__main__":
    unittest.main()
