from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest

from handoff import file_digest, restore
from workspace_fs import lock_path, rename_new, workspace_lock


class WorkspaceLockTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.destination = self.root / "receiver"
        self.source = self.root / "notes.md"
        self.source.write_text("A complete handoff.", encoding="utf-8")
        self.files = [(Path("notes.md"), self.source, file_digest(self.source))]

    def start_child(self, script):
        ready = self.root / "ready"
        child = subprocess.Popen(
            [sys.executable, "-c", script, str(self.destination), str(ready), str(self.source)],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        self.addCleanup(self.stop_child, child)
        deadline = time.monotonic() + 10
        while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue(ready.exists(), "Child never reached the lock checkpoint")
        return child

    @staticmethod
    def stop_child(child):
        if child.poll() is None:
            child.kill()
        child.communicate(timeout=10)

    def test_active_lock_reports_path_and_preserves_destination(self):
        child = self.start_child("""
from pathlib import Path
import sys
from workspace_fs import workspace_lock

with workspace_lock(Path(sys.argv[1])):
    Path(sys.argv[2]).touch()
    sys.stdin.read(1)
""")
        with self.assertRaises(BlockingIOError) as caught:
            restore({}, self.files, self.destination)
        self.assertIn(str(lock_path(self.destination)), str(caught.exception))
        self.assertIn("retry", str(caught.exception))
        self.assertFalse(self.destination.exists())
        child.communicate(input=b"x", timeout=10)
        self.assertEqual(child.returncode, 0)

    def test_existing_unheld_lock_file_is_reusable(self):
        lock_path(self.destination).touch()
        restore({}, self.files, self.destination)
        self.assertEqual((self.destination / "notes.md").read_bytes(), self.source.read_bytes())
        self.assertTrue(lock_path(self.destination).is_file())

    def test_killed_restore_can_retry_without_a_partial_destination(self):
        child = self.start_child("""
from pathlib import Path
import sys
import handoff

def pause_before_publication(source, destination):
    Path(sys.argv[2]).touch()
    sys.stdin.read(1)

source = Path(sys.argv[3])
handoff.rename_new = pause_before_publication
handoff.restore({}, [(Path("notes.md"), source, handoff.file_digest(source))], Path(sys.argv[1]))
""")
        self.assertFalse(self.destination.exists())
        self.stop_child(child)
        self.assertFalse(self.destination.exists())
        self.assertTrue(lock_path(self.destination).exists())
        restore({}, self.files, self.destination)
        self.assertEqual((self.destination / "notes.md").read_bytes(), self.source.read_bytes())

    def test_legacy_marker_has_explicit_recovery_instructions(self):
        legacy = self.root / ".receiver.sameproject-lock"
        legacy.mkdir()
        with self.assertRaisesRegex(ValueError, "Stop older SameProject processes"):
            restore({}, self.files, self.destination)
        self.assertTrue(legacy.is_dir())
        self.assertFalse(self.destination.exists())

    def test_directory_publication_cannot_replace_even_an_empty_target(self):
        staged = self.root / "staged"
        staged.mkdir()
        self.destination.mkdir()
        with self.assertRaises(FileExistsError):
            rename_new(staged, self.destination)
        self.assertTrue(staged.is_dir())
        self.assertEqual(list(self.destination.iterdir()), [])
