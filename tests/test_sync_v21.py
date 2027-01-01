import os
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4
from wsgiref.simple_server import WSGIRequestHandler, make_server

from handoff import file_digest, update_manifest
from sync_client import SyncClient, join, list_registered, register, remote_projects
from sync_transport import pack_bundle
from sync_workspace import MAX_APPLIED_BACKUPS, journal_path, prepare, recover
from workspace_merge import MergeConflict

from test_sync_index import SERVER_AVAILABLE


class QuietRequestHandler(WSGIRequestHandler):
    def log_message(self, *_):
        pass


@unittest.skipUnless(SERVER_AVAILABLE, "server dependencies")
class ContinuousSyncV21Test(unittest.TestCase):
    def setUp(self):
        from sync_server import create_app

        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.token = "t" * 32
        auth = patch.dict(os.environ, {"SAMEPROJECT_TOKEN": self.token})
        auth.start()
        self.addCleanup(auth.stop)
        self.app = create_app(self.root / "service", self.token)
        server = make_server("127.0.0.1", 0, self.app, handler_class=QuietRequestHandler)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"

    def args(self, project, state, workspace, **extra):
        defaults = {
            "project": project, "state": state, "workspace": workspace, "file": [],
            "dir": [], "all": False, "ignore": [], "server": self.url, "allow_http": False,
        }
        defaults.update(extra)
        return SimpleNamespace(**defaults)

    def test_interrupted_chunk_upload_resumes_without_partial_head(self):
        import sync_transport as tx
        a = self.args("parts", self.root / "state", self.root / "ws", all=True)
        a.workspace.mkdir()
        path = a.workspace / "sample.bin"
        path.write_bytes(b"12345678ABCDEFGHxyz")
        register(a)
        original = tx.request_project
        offsets = []

        def interrupt(*args, **kwargs):
            if args[2].startswith("uploads/") and kwargs.get("method") == "PUT":
                offsets.append(int(args[2].split("offset=")[1].split("&")[0]))
                if len(offsets) == 2:
                    raise ConnectionResetError("interrupted")
            return original(*args, **kwargs)

        with patch.object(tx, "UPLOAD_CHUNK", 8), patch.object(tx, "request_project", interrupt):
            with self.assertRaises(tx.RemoteUnavailable):
                SyncClient(a).sync()
            self.assertIsNone(SyncClient(a).remote.head())
            self.assertEqual(SyncClient(a).sync()["status"], "synced")
        self.assertEqual(offsets, [0, 8, 8, 16])
        b = self.args("parts", self.root / "other-state", self.root / "other")
        join(b)
        self.assertEqual((b.workspace / path.name).read_bytes(), path.read_bytes())

    def test_resume_partial_download_validates_full_content(self):
        import sync_transport as tx
        a, b = self.oversized_pair()
        client = SyncClient(b)
        digest = file_digest(a.workspace / "note.md")
        partial = client.content / f".download-{digest}.part"
        target = self.root / "result"
        partial.write_bytes(b"x")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            client.remote.download_blob(digest, target)
        self.assertFalse(target.exists())
        self.assertFalse(partial.exists())
        partial.write_bytes(b"v")
        with patch.object(tx, "request_project", wraps=tx.request_project) as get:
            self.assertTrue(client.remote.download_blob(digest, target))
            self.assertEqual(get.call_args.kwargs["range_start"], 1)
        self.assertEqual(target.read_bytes(), b"v1")
        self.assertFalse(partial.exists())

    def test_partial_upload_auth_bounds_checksums_and_project_isolation(self):
        import hashlib
        tc = self.app.test_client()
        headers = {"Authorization": "Bearer " + self.token}
        sha = lambda data: hashlib.sha256(data).hexdigest()
        endpoint = f"/v2/projects/data/uploads/{sha(b'abcdef')}/6"

        def put(data, offset=0, checksum=None):
            return tc.put(endpoint, data=data, headers=headers, content_type="application/octet-stream",
                          query_string={"offset": offset, "checksum": checksum or sha(data)}).status_code

        self.assertEqual(tc.get(endpoint).status_code, 401)
        self.assertEqual(put(b"abc", checksum=sha(b"bad")), 400)
        self.assertEqual(put(b"abcdefg"), 413)
        self.assertEqual(put(b"abc"), 200)
        self.assertEqual(put(b"abc"), 409)
        self.assertEqual(tc.get(endpoint, headers=headers).json["offset"], 3)
        self.assertEqual(tc.get(endpoint.replace("/data/", "/other/"), headers=headers).json["offset"], 0)
        self.assertEqual(put(b"xyz", 3), 400)
        self.assertEqual(tc.get(endpoint, headers=headers).json["offset"], 0)
        self.assertEqual(put(b"abcdef"), 200)
        self.assertEqual(tc.get(endpoint, headers=headers).json["sha256"], sha(b"abcdef"))
        self.assertEqual(tc.get("/v2/projects/data/blobs/" + sha(b"abcdef"), headers=headers).status_code, 404)

    def test_legacy_limits_never_block_small_siblings(self):
        a, _ = self.oversized_pair()
        (a.workspace / "big").write_bytes(b"x" * 17)
        (a.workspace / "note.md").write_bytes(b"v3")
        with patch("sync_client.LEGACY_BLOB_BYTES", 16), patch("sync_transport.SyncRemote.file_limit", return_value=16):
            result = SyncClient(a).sync()
        self.assertEqual(result["oversized"], {"big": 17})
        self.assertEqual(result["file_limit_bytes"], 16)
        self.assertEqual(SyncClient(a).sync()["status"], "synced")

    def oversized_pair(self):
        a = self.args("limit", self.root / "state-a", self.root / "a", all=True)
        b = self.args("limit", self.root / "state-b", self.root / "b")
        a.workspace.mkdir()
        (a.workspace / "note.md").write_bytes(b"v1")
        register(a)
        SyncClient(a).sync()
        join(b)
        return a, b

    @patch("sync_client.MAX_BLOB_BYTES", 16)
    def test_new_oversized_file_is_partial_and_rejoins_at_limit(self):
        a, b = self.oversized_pair()
        client = SyncClient(a)
        prior = client.status()["last_success"]
        big = a.workspace / "data.csv"
        big.write_bytes(b"x" * 17)
        (a.workspace / "note.md").write_bytes(b"v2")
        result = client.sync()
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["oversized"], {"data.csv": 17})
        self.assertEqual(result["last_success"], prior)
        self.assertEqual(list_registered(a)["projects"][0]["status"], "partial")
        SyncClient(b).sync()
        self.assertEqual((b.workspace / "note.md").read_bytes(), b"v2")
        self.assertFalse((b.workspace / "data.csv").exists())
        big.write_bytes(b"x" * 16)
        self.assertEqual(SyncClient(a).sync()["status"], "synced")
        SyncClient(b).sync()
        self.assertEqual((b.workspace / "data.csv").read_bytes(), b"x" * 16)

    @patch("sync_client.MAX_BLOB_BYTES", 16)
    def test_oversized_tracked_file_preserves_both_versions_and_deferred_pull(self):
        a, b = self.oversized_pair()
        note = a.workspace / "note.md"
        note.write_bytes(b"x" * 17)
        (a.workspace / "other.md").write_bytes(b"new")
        SyncClient(a).sync()
        SyncClient(b).sync()
        self.assertEqual((b.workspace / "note.md").read_bytes(), b"v1")
        (b.workspace / "note.md").write_bytes(b"remote")
        (b.workspace / "other.md").write_bytes(b"inbound")
        SyncClient(b).sync()
        result = SyncClient(a).sync()
        self.assertEqual(result["deferred_pull"], ["note.md"])
        self.assertEqual(note.read_bytes(), b"x" * 17)
        self.assertEqual((a.workspace / "other.md").read_bytes(), b"inbound")
        (a.workspace / "other.md").write_bytes(b"outbound")
        SyncClient(a).sync()
        SyncClient(b).sync()
        self.assertEqual((b.workspace / "note.md").read_bytes(), b"remote")
        note.write_bytes(b"v1")
        self.assertEqual(SyncClient(a).sync()["status"], "synced")
        self.assertEqual(note.read_bytes(), b"remote")

    @patch("sync_client.MAX_BLOB_BYTES", 16)
    def test_unblocking_after_remote_edit_keeps_conflict_protection(self):
        a, b = self.oversized_pair()
        note = a.workspace / "note.md"
        note.write_bytes(b"x" * 17)
        (b.workspace / "note.md").write_bytes(b"remote")
        SyncClient(b).sync()
        SyncClient(a).sync()
        note.write_bytes(b"local")
        with self.assertRaises(MergeConflict):
            SyncClient(a).sync()
        self.assertEqual(note.read_bytes(), b"local")
        self.assertEqual((b.workspace / "note.md").read_bytes(), b"remote")

    def test_directory_mode_auto_discovers_new_files_honors_ignore_and_join(self):
        ws_a = self.root / "mac-project"
        ws_a.mkdir()
        (ws_a / "notes").mkdir()
        (ws_a / "images").mkdir()
        (ws_a / "node_modules/pkg").mkdir(parents=True)
        (ws_a / ".workbuddy-ai").mkdir()
        (ws_a / "notes/plan.md").write_text("# Plan\n\nStep 1\n", encoding="utf-8")
        (ws_a / "images/mock.png").write_bytes(b"\x89PNG\r\n\x1a\nFAKEPNG1")
        (ws_a / ".DS_Store").write_bytes(b"mac-junk")
        (ws_a / "Thumbs.db").write_bytes(b"win-junk")
        (ws_a / "cache.tmp").write_text("ignored-by-file", encoding="utf-8")
        (ws_a / "node_modules/pkg/index.js").write_text("ignored-dir", encoding="utf-8")
        (ws_a / ".workbuddy-ai/state.json").write_text("{}", encoding="utf-8")
        (ws_a / "local.sqlite").write_bytes(b"SQLite format 3\x00")
        (ws_a / ".sameprojectignore").write_text("# ignore temps\n*.tmp\nbuild/\n", encoding="utf-8")
        (ws_a / "build").mkdir()
        (ws_a / "build/out.txt").write_text("ignored-build", encoding="utf-8")

        st_a = self.root / "state-a"
        a_args = self.args("media-proj", st_a, ws_a, all=True)
        reg = register(a_args)
        self.assertEqual(reg["mode"], "dirs")
        client_a = SyncClient(a_args)
        synced = client_a.sync()
        self.assertEqual(synced["status"], "synced")

        # Remote project listing reports our project and exact 2 eligible files.
        listed = remote_projects(SimpleNamespace(server=self.url, allow_http=False))
        self.assertEqual([p["project_id"] for p in listed["projects"]], ["media-proj"])
        self.assertEqual(listed["projects"][0]["file_count"], 2)

        # Device B joins in one step without specifying any --file arguments!
        ws_b = self.root / "pc-project"
        st_b = self.root / "state-b"
        b_args = self.args("media-proj", st_b, ws_b)
        joined = join(b_args)
        self.assertEqual(joined["status"], "synced")
        self.assertEqual((ws_b / "notes/plan.md").read_text(encoding="utf-8"), "# Plan\n\nStep 1\n")
        self.assertEqual((ws_b / "images/mock.png").read_bytes(), b"\x89PNG\r\n\x1a\nFAKEPNG1")
        self.assertFalse((ws_b / ".DS_Store").exists())
        self.assertFalse((ws_b / "Thumbs.db").exists())
        self.assertFalse((ws_b / "cache.tmp").exists())
        self.assertFalse((ws_b / "build/out.txt").exists())
        self.assertFalse((ws_b / "local.sqlite").exists())
        self.assertFalse((ws_b / "node_modules").exists())

        # Device A adds a brand-new image and Markdown file -> Device B receives both automatically!
        (ws_a / "images/mock-v2.png").write_bytes(b"\x89PNG\r\n\x1a\nFAKEPNG2")
        (ws_a / "notes/retro.md").write_text("Retrospective\n", encoding="utf-8")
        client_a.sync()

        client_b = SyncClient(b_args)
        client_b.sync()
        self.assertEqual((ws_b / "images/mock-v2.png").read_bytes(), b"\x89PNG\r\n\x1a\nFAKEPNG2")
        self.assertEqual((ws_b / "notes/retro.md").read_text(encoding="utf-8"), "Retrospective\n")

        # Local list reports registered project metadata.
        local_list = list_registered(SimpleNamespace(state=st_b))
        self.assertEqual(len(local_list["projects"]), 1)
        self.assertEqual(local_list["projects"][0]["project"], "media-proj")
        self.assertEqual(local_list["projects"][0]["mode"], "dirs")

    def test_incremental_blob_upload_and_download_transfer_only_changed_file(self):
        ws_a = self.root / "inc-a"
        ws_a.mkdir()
        for idx in range(10):
            (ws_a / f"img_{idx:02d}.png").write_bytes(b"\x89PNG" + bytes([idx]) * 4096)
        (ws_a / "doc.md").write_text("Line A\nLine B\n", encoding="utf-8")

        st_a = self.root / "inc-state-a"
        a_args = self.args("inc-proj", st_a, ws_a, all=True)
        register(a_args)
        client_a = SyncClient(a_args)
        client_a.sync()

        ws_b = self.root / "inc-b"
        st_b = self.root / "inc-state-b"
        b_args = self.args("inc-proj", st_b, ws_b)
        join(b_args)
        client_b = SyncClient(b_args)

        # Edit ONLY doc.md on Device A -> verify ONLY 1 blob uploaded and ONLY 1 blob downloaded!
        uploaded = []
        downloaded = []
        orig_upload = client_a.remote.upload_blob
        orig_download = client_b.remote.download_blob

        def track_upload(digest, path):
            uploaded.append(digest)
            return orig_upload(digest, path)

        def track_download(digest, target):
            downloaded.append(digest)
            return orig_download(digest, target)

        (ws_a / "doc.md").write_text("Line A\nLine B\nLine C\n", encoding="utf-8")
        with patch.object(client_a.remote, "upload_blob", side_effect=track_upload):
            client_a.sync()
        self.assertEqual(len(uploaded), 1)

        with patch.object(client_b.remote, "download_blob", side_effect=track_download):
            client_b.sync()
        self.assertEqual(len(downloaded), 1)
        self.assertEqual((ws_b / "doc.md").read_text(encoding="utf-8"), "Line A\nLine B\nLine C\n")

        # Verify stat_cache + hash-first sync avoids reading unchanged PNG files on a subsequent incremental pull!
        old_time = os.path.getmtime(ws_b / "img_00.png") - 10
        for idx in range(10):
            os.utime(ws_b / f"img_{idx:02d}.png", (old_time, old_time))
        client_b.sync()  # Warm stat_cache with settled mtimes

        (ws_a / "doc.md").write_text("Line A\nLine B\nLine C\nLine D\n", encoding="utf-8")
        client_a.sync()

        import sync_client as sc_mod
        read_paths = []
        orig_read = sc_mod.read_file

        def track_read(path, limit=sc_mod.MAX_BYTES):
            read_paths.append(Path(path).name)
            return orig_read(path, limit)

        with patch.object(sc_mod, "read_file", side_effect=track_read):
            client_b.sync()
        self.assertEqual((ws_b / "doc.md").read_text(encoding="utf-8"), "Line A\nLine B\nLine C\nLine D\n")
        # None of the 10 unchanged PNG files should have been read from workspace!
        for idx in range(10):
            self.assertNotIn(f"img_{idx:02d}.png", read_paths)

    def test_backward_compat_between_legacy_zip_and_v21_blobs(self):
        # 1. Upload an initial commit using the legacy v2.0 /updates/<req> ZIP endpoint directly.
        src = self.root / "legacy.md"
        src.write_bytes(b"Legacy v2.0 zip baseline\n")
        entries = [(PurePosixPath("notes/legacy.md"), src, file_digest(src))]
        manifest = update_manifest("compat-proj", uuid4().hex, None, uuid4().hex, entries)
        zip_path = self.root / "legacy.zip"
        pack_bundle(zip_path, manifest, entries)
        test_client = self.app.test_client()
        put_res = test_client.put(
            f"/v2/projects/compat-proj/updates/{manifest['request_id']}",
            data=zip_path.read_bytes(),
            headers={"Authorization": f"Bearer {self.token}"},
            content_type="application/zip",
        )
        self.assertEqual(put_res.status_code, 201)

        # 2. v2.1 client joins & pulls legacy ZIP commit seamlessly, then publishes a v2.1 blob commit!
        ws = self.root / "compat-ws"
        st = self.root / "compat-st"
        c_args = self.args("compat-proj", st, ws)
        join(c_args)
        self.assertEqual((ws / "notes/legacy.md").read_bytes(), b"Legacy v2.0 zip baseline\n")

        (ws / "notes/legacy.md").write_bytes(b"Upgraded via v2.1 blob commit\n")
        client = SyncClient(c_args)
        result = client.sync()
        new_head = result["head"]

        # 3. Legacy v2.0 /versions/<version> ZIP endpoint can still download the v2.1 blob commit!
        with client.remote.snapshot({"version": new_head, "manifest_sha256": client.remote.head()["manifest_sha256"]}) as files:
            downloaded = {rel: p.read_bytes() for rel, p in files}
        self.assertEqual(downloaded, {PurePosixPath("notes/legacy.md"): b"Upgraded via v2.1 blob commit\n"})

    def test_cross_project_blob_isolation(self):
        ws = self.root / "iso-a"
        ws.mkdir()
        (ws / "secret.md").write_text("Project A only\n", encoding="utf-8")
        digest = file_digest(ws / "secret.md")
        st = self.root / "iso-st"
        a_args = self.args("proj-a", st, ws, all=True)
        register(a_args)
        SyncClient(a_args).sync()

        tc = self.app.test_client()
        headers = {"Authorization": f"Bearer {self.token}"}
        with tc.get(f"/v2/projects/proj-a/blobs/{digest}", headers=headers) as resp:
            self.assertEqual(resp.status_code, 200)
        with tc.get(f"/v2/projects/proj-b/blobs/{digest}", headers=headers) as resp:
            self.assertEqual(resp.status_code, 404)

    def test_client_falls_back_to_legacy_zip_against_v20_server(self):
        ws = self.root / "fallback-ws"
        ws.mkdir()
        (ws / "note.md").write_text("Fallback test\n", encoding="utf-8")
        st = self.root / "fallback-st"
        c_args = self.args("fallback-proj", st, ws, all=True)
        register(c_args)
        client = SyncClient(c_args)
        with patch.object(client.remote, "missing_blobs", return_value=None), \
                patch.object(client.remote, "manifest", return_value=None):
            result = client.sync()
        self.assertEqual(result["status"], "synced")
        self.assertIsNotNone(result["head"])
        # Confirm a legacy ZIP was actually written on the server.
        zip_file = self.root / "service/sync/fallback-proj" / f"{result['head']}.zip"
        self.assertTrue(zip_file.is_file())

    def test_conflicts_live_in_state_dir_and_applied_backups_are_pruned(self):
        ws_a = self.root / "clean-a"
        ws_b = self.root / "clean-b"
        ws_a.mkdir()
        (ws_a / "note.md").write_text("v0\n", encoding="utf-8")
        st_a = self.root / "clean-st-a"
        st_b = self.root / "clean-st-b"
        a_args = self.args("clean-proj", st_a, ws_a, all=True)
        register(a_args)
        client_a = SyncClient(a_args)
        client_a.sync()
        b_args = self.args("clean-proj", st_b, ws_b)
        join(b_args)
        client_b = SyncClient(b_args)

        # Trigger MAX_APPLIED_BACKUPS + 3 in-place updates on Device B -> zero clutter in workspace.parent,
        # and old applied-* backups live inside ~/.sameproject/projects/<project>/journals (pruned to MAX_APPLIED_BACKUPS)!
        for idx in range(1, MAX_APPLIED_BACKUPS + 4):
            (ws_a / "note.md").write_text(f"v{idx}\n", encoding="utf-8")
            client_a.sync()
            client_b.sync()
        self.assertEqual(list(self.root.glob(".clean-b.sameproject*")), [])
        applied_dirs = list((st_b / "projects/clean-proj/journals").glob("applied-*"))
        self.assertEqual(len(applied_dirs), MAX_APPLIED_BACKUPS)

        # Trigger a conflict -> conflict report is stored inside st_b/projects/clean-proj/conflicts, NOT self.root!
        (ws_a / "note.md").write_text("conflict-a\n", encoding="utf-8")
        (ws_b / "note.md").write_text("conflict-b\n", encoding="utf-8")
        client_a.sync()
        with self.assertRaises(MergeConflict) as blocked:
            client_b.sync()
        conflict_dir = Path(blocked.exception.report["conflict_directory"])
        self.assertTrue(conflict_dir.is_relative_to(st_b / "projects/clean-proj/conflicts"))
        self.assertEqual(list(self.root.glob(".clean-b.sameproject-sync-conflicts-*")), [])
