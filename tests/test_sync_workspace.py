from contextlib import nullcontext
from pathlib import Path, PurePosixPath
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from sync_merge import merge_trees
from sync_workspace import journal_path, prepare, recover
from workspace_fs import replace_preserving
from workspace_merge import MergeConflict, merge


class ThreeWayTest(unittest.TestCase):
    def test_base_unchanged_and_both_changed(self):
        path = PurePosixPath("note.md")
        base = {path: b"A\nB\nC\n"}
        local = {path: b"AA\nB\nC\n"}
        remote = {path: b"A\nB\nCC\n"}
        self.assertEqual(merge_trees(base, base, remote), (remote, {}))
        self.assertEqual(merge_trees(base, local, base), (local, {}))
        self.assertEqual(merge_trees(base, local, local), (local, {}))
        self.assertEqual(merge_trees(base, local, remote), ({path: b"AA\nB\nCC\n"}, {}))
        self.assertEqual(merge_trees(base, local, {path: b"A+\nB\nC\n"})[1][path], "overlapping-text-edits")

    def test_binary_independent_additions_and_missing_file_conflict(self):
        path = PurePosixPath("file.bin")
        base, local, remote = ({path: item} for item in (b"\0base", b"\0local", b"\0remote"))
        self.assertEqual(merge_trees(base, local, remote)[1][path], "binary-or-large-file")
        self.assertEqual(merge_trees({}, local, remote)[1][path], "independent-additions")
        self.assertEqual(merge_trees(base, {}, remote)[1][path], "delete-modify-conflict")
        self.assertEqual(merge_trees(base, {}, base), ({}, {}))
        self.assertEqual(merge_trees(base, base, {}), ({}, {}))


class UpdateJournalTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.workspace = self.root / "project"
        self.workspace.mkdir()
        self.note = PurePosixPath("note.md")
        self.second = PurePosixPath("second.md")
        self.journal = journal_path(self.workspace)
        self.binding = uuid4().hex
        self.project = "demo"
        self.before = {self.note: b"previous", self.second: b"previous second file"}
        self.after = {self.note: b"updated", self.second: b"updated second file"}
        for path, content in self.before.items():
            (self.workspace / path).write_bytes(content)
        prepare(self.workspace, self.binding, self.project, self.before, self.after, {}, "test-head")

    def test_recover_updates_and_refuse_old_add_only_entrypoint(self):
        with self.assertRaisesRegex(OSError, "Retry with the sync command"):
            merge(lambda: nullcontext(), self.workspace, self.project)
        committed = []
        self.assertTrue(recover(self.workspace, self.binding, self.project,
                                lambda baseline, head: committed.append((baseline, head))))
        self.assertEqual(committed, [({}, "test-head")])
        self.assertEqual((self.workspace / self.note).read_bytes(), b"updated")
        self.assertFalse(self.journal.exists())

    def test_editor_write_before_atomic_replace_is_preserved_and_reported(self):
        def race(source, backup, root, relative, identity):
            (root / relative).write_bytes(b"Concurrent uncommitted editor changes")
            replace_preserving(source, backup, root, relative, identity)

        with patch("sync_workspace.replace_preserving", side_effect=race):
            with self.assertRaises(MergeConflict) as blocked:
                recover(self.workspace, self.binding, self.project, lambda *_: self.fail("committed"))
        self.assertTrue(self.journal.exists())
        report = blocked.exception.report
        item = report["conflicts"][0]
        self.assertEqual(item["reason"], "concurrent-local-write")
        folder = Path(report["conflict_directory"])
        self.assertEqual((folder / item["local"]).read_bytes(), b"Concurrent uncommitted editor changes")
        self.assertEqual((folder / item["remote"]).read_bytes(), b"updated")

    def test_killed_after_one_atomic_replace_can_resume(self):
        checkpoint = self.root / "checkpoint"
        worker = subprocess.Popen([sys.executable, "-c", """
import sys
from pathlib import Path
import sync_workspace

replace = sync_workspace.replace_preserving

def pause_after_publish(*args):
    replace(*args)
    Path(sys.argv[2]).touch()
    sys.stdin.read(1)

sync_workspace.replace_preserving = pause_after_publish
sync_workspace.recover(Path(sys.argv[1]), sys.argv[3], "demo", lambda *_: None)
""", str(self.workspace), str(checkpoint), self.binding],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            deadline = time.monotonic() + 10
            while not checkpoint.exists() and worker.poll() is None and time.monotonic() < deadline:
                time.sleep(0.025)
            self.assertTrue(checkpoint.exists(), "Child did not replace the first file")
        finally:
            if worker.poll() is None:
                worker.kill()
            worker.communicate(timeout=10)
        self.assertEqual((self.workspace / self.note).read_bytes(), b"updated")
        self.assertEqual((self.workspace / self.second).read_bytes(), b"previous second file")
        self.assertTrue(self.journal.exists())
        self.assertTrue(recover(self.workspace, self.binding, self.project, lambda *_: None))
        self.assertEqual((self.workspace / self.second).read_bytes(), b"updated second file")
        self.assertFalse(self.journal.exists())
        completed, = self.root.glob(".project.sameproject-merge.applied-*")
        self.assertEqual((completed / "0.backup").read_bytes(), b"previous")
