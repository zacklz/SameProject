from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from handoff import load_snapshot, version_time
from sync_transport import copy_limited, verify_bundle


VERSION = "20240229T010203123456Z-abcdef123456"
CLI = Path(__file__).resolve().parents[1] / "sameproject.py"


class BundleTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.archive = self.root / "bundle.zip"

    def bundle(self, path="note.md", member=None, **options):
        content = b"package contents"
        manifest = {
            "format": 1, "project": "demo", "version": VERSION, "note": path,
            "files": [{"path": path, "kind": "note", "sha256": sha256(content).hexdigest()}],
        }
        with ZipFile(self.archive, "w", **options) as archive:
            archive.writestr("manifest.json", json.dumps(manifest))
            archive.writestr(member or f"workspace/{path}", content)

    def test_paths_cannot_escape_the_output_dir(self):
        self.bundle("../note.md")
        target = self.root / "workspace"
        with self.assertRaisesRegex(ValueError, "relative project path"):
            verify_bundle(self.archive, "demo", workspace=target)
        self.assertFalse(target.exists())

    def test_zip_safety_rules_reject_unsupported_members(self):
        self.bundle(compression=ZIP_DEFLATED)
        with self.assertRaisesRegex(ValueError, "Invalid handoff bundle"):
            verify_bundle(self.archive, "demo")

        symlink = ZipInfo("workspace/note.md")
        symlink.create_system = 3
        symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.bundle(member=symlink)
        with self.assertRaisesRegex(ValueError, "Invalid handoff bundle"):
            verify_bundle(self.archive, "demo")

        self.bundle(member="workspace/unlisted.md")
        with self.assertRaisesRegex(ValueError, "contents do not match"):
            verify_bundle(self.archive, "demo")

    def test_size_limit_for_archive_and_stream(self):
        self.bundle()
        with patch("sync_transport.MAX_BYTES", 8):
            with self.assertRaisesRegex(ValueError, "Invalid handoff bundle"):
                verify_bundle(self.archive, "demo")
            with self.assertRaisesRegex(ValueError, "exceeds the 100 MiB limit"):
                copy_limited(BytesIO(b"123456789"), BytesIO())

    def test_concurrent_saves_are_kept_and_latest_is_valid(self):
        store = self.root / "store"
        (self.root / "note.md").write_text("Concurrent save fixture", encoding="utf-8")
        command = [sys.executable, str(CLI), "save", "--store", str(store), "--project", "demo",
                   "--workspace", str(self.root), "--note", "note.md"]
        versions = []
        with subprocess.Popen(command, stdout=subprocess.PIPE, encoding="utf-8") as first, \
                subprocess.Popen(command, stdout=subprocess.PIPE, encoding="utf-8") as second:
            for child in (first, second):
                output, _ = child.communicate(timeout=10)
                self.assertEqual(child.returncode, 0)
                versions.append(json.loads(output)["version"])

        self.assertEqual(len(set(versions)), 2)
        for version in versions:
            self.assertEqual(load_snapshot(store, "demo", version)[0]["version"], version)
        self.assertEqual(load_snapshot(store, "demo")[0]["version"],
                         max(versions, key=lambda version: (version_time(version), version)))
