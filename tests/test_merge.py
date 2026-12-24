from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from handoff import load_snapshot
from workspace_merge import MergeConflict, merge
from workspace_fs import link_into_workspace


CLI = Path(__file__).resolve().parents[1] / "sameproject.py"


class MergeTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.store = self.root / "store"
        self.source = self.root / "source"
        self.target = self.root / "target"
        self.source.mkdir()
        self.target.mkdir()
        self.journal = self.root / ".target.sameproject-merge"
        self.write(self.source, "note.md", b"Incoming progress\n")

    @staticmethod
    def write(root, name, content):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(CLI), *map(str, args)], capture_output=True,
            encoding="utf-8", timeout=15, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )

    def save(self, *files):
        options = [arg for path in files for arg in ("--file", path)]
        result = self.cli("save", "--project", "demo", "--store", self.store, "--workspace",
                          self.source, "--note", "note.md", *options)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)["version"]

    def merge(self, *args, store=None):
        return self.cli("open", "--project", "demo", "--store", store or self.store,
                        "--into", self.target, "--merge", *args)

    def test_dry_run_then_merge_and_repeat(self):
        self.write(self.source, "materials/资料.txt", b"New material")
        self.write(self.target, "note.md", b"Incoming progress\n")
        self.write(self.target, "untracked.txt", b"Keep me")
        self.save("materials/资料.txt")
        before = sorted(self.root.rglob("*"))
        preview = self.merge("--dry-run")
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertEqual(sorted(self.root.rglob("*")), before)
        report = json.loads(preview.stdout)
        self.assertEqual(report["status"], "planned")
        self.assertEqual(report["added"], ["materials/资料.txt"])
        self.assertEqual(report["skipped"], ["note.md"])

        result = self.merge()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "merged")
        self.assertEqual((self.target / "materials/资料.txt").read_bytes(), b"New material")
        self.assertEqual((self.target / "untracked.txt").read_bytes(), b"Keep me")
        self.assertFalse(self.journal.exists())
        repeated = self.merge()
        self.assertEqual(repeated.returncode, 0, repeated.stderr)
        self.assertEqual(json.loads(repeated.stdout)["added"], [])

    def test_content_conflicts_preserve_both_and_write_report(self):
        self.write(self.source, "binary.bin", b"\x00incoming")
        self.write(self.source, "new.md", b"Not published in a conflicting merge")
        note = self.write(self.target, "note.md", b"Local edits")
        binary = self.write(self.target, "binary.bin", b"\x00local")
        self.save("binary.bin", "new.md")
        before = sorted(self.root.rglob("*"))
        preview = self.merge("--dry-run")
        self.assertEqual(preview.returncode, 3, preview.stderr)
        self.assertEqual(sorted(self.root.rglob("*")), before)
        self.assertNotIn("conflict_directory", json.loads(preview.stdout))

        result = self.merge()
        self.assertEqual(result.returncode, 3, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "conflict")
        self.assertEqual(note.read_bytes(), b"Local edits")
        self.assertEqual(binary.read_bytes(), b"\x00local")
        self.assertFalse((self.target / "new.md").exists())
        self.assertFalse(self.journal.exists())
        folder = Path(report["conflict_directory"])
        self.assertEqual(folder.parent, self.target.parent)
        self.assertEqual(json.loads((folder / "report.json").read_text(encoding="utf-8")), report)
        text_diff, binary_diff = {}, {}
        for conflict in report["conflicts"]:
            destination = self.target / conflict["path"]
            self.assertEqual((folder / conflict["local_copy"]).read_bytes(), destination.read_bytes())
            self.assertEqual((folder / conflict["incoming"]).read_bytes(),
                             (self.source / conflict["path"]).read_bytes())
            (text_diff if conflict["path"] == "note.md" else binary_diff).update(conflict)
        diff = (folder / text_diff["diff"]).read_text(encoding="utf-8")
        self.assertIn("-Local edits\n", diff)
        self.assertIn("+Incoming progress\n", diff)
        self.assertIn("SHA-256", (folder / binary_diff["diff"]).read_text(encoding="utf-8"))

    def test_directory_file_collision_leaves_workspace_alone(self):
        self.write(self.source, "materials/new.md", b"Incoming")
        self.write(self.target, "materials", b"Local file in the way")
        self.save("materials/new.md")
        result = self.merge()
        self.assertEqual(result.returncode, 3, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["conflicts"][0]["reason"], "path-type")
        self.assertEqual((self.target / "materials").read_bytes(), b"Local file in the way")
        self.assertFalse((self.target / "note.md").exists())

    def test_sensitive_config_and_tampered_snapshot_are_rejected(self):
        self.write(self.source, ".codex/config.toml", b"Synthetic local configuration")
        self.save(".codex/config.toml")
        result = self.merge()
        self.assertEqual(result.returncode, 1)
        self.assertIn("Excluded from workspace merge", result.stderr)
        version = self.save()
        (self.store / "demo" / version / "workspace" / "note.md").write_bytes(b"Modified copy")
        result = self.merge("--version", version)
        self.assertEqual(result.returncode, 1)
        self.assertIn("File verification failed", result.stderr)
        self.assertEqual(list(self.target.iterdir()), [])

    def test_symlink_in_destination_is_rejected(self):
        self.write(self.source, "materials/new.md", b"Incoming")
        external = self.root / "outside"
        external.mkdir()
        try:
            (self.target / "materials").symlink_to(external, target_is_directory=True)
        except (NotImplementedError, OSError) as error:
            self.skipTest(f"Directory symlinks are unavailable: {error}")
        self.save("materials/new.md")
        result = self.merge()
        self.assertEqual(result.returncode, 1)
        self.assertIn("Symbolic links", result.stderr)
        self.assertEqual(list(external.iterdir()), [])
        self.assertFalse((self.target / "note.md").exists())

    def test_concurrent_creation_cannot_be_overwritten(self):
        self.save()
        manifest, files = load_snapshot(self.store, "demo")

        def publish_after_local_creation(source, root, path, identity):
            (root / path).write_bytes(b"New unsaved local edits")
            link_into_workspace(source, root, path, identity)

        with patch("workspace_merge.link_into_workspace", side_effect=publish_after_local_creation):
            with self.assertRaises(MergeConflict) as conflict:
                merge(lambda: nullcontext((manifest, files)), self.target, "demo")
        self.assertEqual((self.target / "note.md").read_bytes(), b"New unsaved local edits")
        self.assertTrue(self.journal.is_dir())
        self.assertEqual(conflict.exception.report["conflicts"][0]["path"], "note.md")

    def test_terminated_batch_resumes_using_only_its_journal(self):
        self.write(self.source, "z.md", b"Second file")
        self.save("z.md")
        ready = self.root / "first-file-complete"
        child = subprocess.Popen(
            [sys.executable, "-c", """
from pathlib import Path
import runpy
import sys
import workspace_merge

checkpoint, script = sys.argv[1:3]
publish = workspace_merge.link_into_workspace

def pause_after_first_file(*args):
    publish(*args)
    Path(checkpoint).touch()
    sys.stdin.read(1)

workspace_merge.link_into_workspace = pause_after_first_file
sys.argv = sys.argv[2:]
runpy.run_path(script, run_name="__main__")
""", str(ready), str(CLI), "open", "--project", "demo", "--store", str(self.store),
             "--into", str(self.target), "--merge"],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        try:
            deadline = time.monotonic() + 10
            while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(ready.exists(), "Merge never published its first complete file")
        finally:
            if child.poll() is None:
                child.kill()
            child.communicate(timeout=10)
        first = self.target / "note.md"
        self.assertEqual(first.read_bytes(), b"Incoming progress\n")
        self.assertFalse((self.target / "z.md").exists())
        self.assertTrue(self.journal.is_dir())
        preview = self.merge("--dry-run")
        self.assertEqual(preview.returncode, 1)
        self.assertIn("Pending merge", preview.stderr)

        first.write_bytes(b"Local edits after the crash")
        blocked = self.merge(store=self.root / "unavailable-store")
        self.assertEqual(blocked.returncode, 3, blocked.stderr)
        self.assertEqual(first.read_bytes(), b"Local edits after the crash")
        self.assertEqual((self.journal / "workspace" / "note.md").read_bytes(), b"Incoming progress\n")
        self.assertFalse((self.target / "z.md").exists())

        first.write_bytes(b"Incoming progress\n")
        resumed = self.merge(store=self.root / "unavailable-store")
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        self.assertTrue(json.loads(resumed.stdout)["recovered"])
        self.assertEqual((self.target / "z.md").read_bytes(), b"Second file")
        self.assertFalse(self.journal.exists())
