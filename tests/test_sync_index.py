from concurrent.futures import ThreadPoolExecutor
import importlib.util
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch
from uuid import uuid4

from handoff import file_digest, manifest_hash, update_manifest
from sync_transport import pack_bundle


SERVER_AVAILABLE = bool(importlib.util.find_spec("waitress") and importlib.util.find_spec("flask"))


@unittest.skipUnless(SERVER_AVAILABLE, "server dependencies")
class SyncIndexTest(unittest.TestCase):
    def setUp(self):
        from sync_server import create_app

        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.token = "s" * 32
        self.data = self.root / "data"
        self.app = create_app(self.data, self.token)
        self.client = self.app.test_client()
        self.headers = {"Authorization": f"Bearer {self.token}"}
        self.device = uuid4().hex
        self.endpoint = "/v2/projects/demo/"

    def bundle(self, text, base=None, identity=None, name="memory/note.md"):
        source = self.root / f"{uuid4().hex}.md"
        source.write_bytes(text)
        paths = [(PurePosixPath(name), source, file_digest(source))]
        manifest = update_manifest("demo", self.device, base, identity or uuid4().hex, paths)
        archive = self.root / f"{manifest['version']}.zip"
        pack_bundle(archive, manifest, paths)
        return manifest, archive.read_bytes()

    def submit(self, bundle, client=None):
        manifest, body = bundle
        return (client or self.client).put(
            self.endpoint + "updates/" + manifest["request_id"], data=body, headers=self.headers,
            content_type="application/zip",
        )

    def head(self):
        return self.client.get(self.endpoint + "head", headers=self.headers).json["head"]

    def test_fast_forward_preserves_history_and_rejects_stale_base(self):
        first = self.bundle(b"Baseline.")
        initial, initial_body = first
        self.assertIsNone(self.head())
        self.assertEqual(self.submit(first).status_code, 201)
        next_update = self.bundle(b"Current head.", initial["version"])
        self.assertEqual(self.submit(next_update).status_code, 201)
        current = next_update[0]["version"]
        stale = self.bundle(b"Stale edit.", initial["version"])
        self.assertEqual(self.submit(stale).json, {"error": "head_advanced", "head": current})
        self.assertEqual(self.head()["version"], current)
        with self.client.get(self.endpoint + "versions/" + initial["version"], headers=self.headers) as response:
            self.assertEqual(response.data, initial_body)
        self.assertEqual(self.client.get("/v1/projects/demo/handoffs/latest", headers=self.headers).status_code, 404)

    def test_idempotent_request_replay_before_head_comparison(self):
        first = self.bundle(b"First.")
        receipt = self.submit(first).json
        self.assertEqual(receipt["manifest_sha256"], manifest_hash(first[0]))
        self.assertEqual(self.submit(self.bundle(b"Next.", first[0]["version"])).status_code, 201)
        duplicate = self.submit(first)
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(duplicate.json, receipt)
        changed = self.bundle(b"Other payload.", identity=first[0]["request_id"])
        self.assertEqual(self.submit(changed).json["error"], "request_id_reused")

    def test_two_writers_racing_for_same_head(self):
        updates = [self.bundle(b"Device A."), self.bundle(b"Device B.")]
        barrier = Barrier(2)

        def publish(update):
            with self.app.test_client() as client:
                barrier.wait(timeout=10)
                return self.submit(update, client).status_code

        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertEqual(sorted(workers.map(publish, updates)), [201, 409])
        self.assertIn(self.head()["version"], {item[0]["version"] for item in updates})

    def test_uncommitted_archive_is_invisible_and_retryable(self):
        first = self.bundle(b"Recover after linking.")
        with patch("sync_index.sync_directory", side_effect=OSError("simulated interruption")):
            with self.assertLogs(self.app.logger, level="ERROR"):
                self.assertEqual(self.submit(first).status_code, 500)
        self.assertIsNone(self.head())
        absent = self.client.get(self.endpoint + "versions/" + first[0]["version"], headers=self.headers)
        self.assertEqual(absent.status_code, 404)
        self.assertEqual(self.submit(first).status_code, 201)

    def test_sensitive_paths_auth_and_size_are_enforced(self):
        self.assertEqual(self.client.get(self.endpoint + "head").status_code, 401)
        for path in (".codex/settings.json", "state.db-wal", ".git/config", "../escape.md", "a/CON.txt", "config.toml"):
            with self.subTest(path=path):
                self.assertEqual(self.submit(self.bundle(b"Synthetic fixture.", name=path)).status_code, 400)
        with patch("sync_server.MAX_BYTES", 8):
            self.assertEqual(self.submit(self.bundle(b"Too big.")).status_code, 413)
        self.assertIsNone(self.head())
