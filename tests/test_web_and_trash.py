import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from wsgiref.simple_server import WSGIRequestHandler, make_server

from sync_client import SyncClient, join, login_cli, logout_cli, register
from sync_workspace import prune_trash
from workspace_merge import MergeConflict

from test_sync_index import SERVER_AVAILABLE


class QuietRequestHandler(WSGIRequestHandler):
    def log_message(self, *_):
        pass


@unittest.skipUnless(SERVER_AVAILABLE, "server dependencies")
class WebConsoleAndTrashTest(unittest.TestCase):
    def setUp(self):
        from sync_server import create_app

        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.master_token = "m" * 32
        self.web_user = "zack"
        self.web_pass = "super-secret-pass-2026"
        self.app = create_app(
            self.root / "service", self.master_token,
            web_user=self.web_user, web_password=self.web_pass,
        )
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
            "dir": [], "all": True, "ignore": [], "server": self.url, "allow_http": False,
        }
        defaults.update(extra)
        return SimpleNamespace(**defaults)

    def test_web_password_auth_token_rotation_and_cli_login_without_env_token(self):
        tc = self.app.test_client()
        # Web UI root serves HTML without auth
        root_res = tc.get("/")
        self.assertEqual(root_res.status_code, 200)
        self.assertIn("SameProject", root_res.get_data(as_text=True))

        # Unauthenticated API rejected
        self.assertEqual(tc.get("/api/projects").status_code, 401)
        self.assertEqual(tc.get("/api/auth/status").json["mode"], "password")

        # Wrong password rejected
        bad = tc.post("/api/auth/login", json={"username": self.web_user, "password": "wrong"})
        self.assertEqual(bad.status_code, 401)

        # Valid password sets HttpOnly session cookie
        ok = tc.post("/api/auth/login", json={"username": self.web_user, "password": self.web_pass})
        self.assertEqual(ok.status_code, 200)
        self.assertTrue(tc.get("/api/auth/status").json["authenticated"])

        # Mutating API requires CSRF header when using cookie auth
        self.assertEqual(tc.post("/api/tokens", json={"label": "NoCSRF"}).status_code, 403)
        csrf = {"X-Requested-With": "sameproject-web"}
        created = tc.post("/api/tokens", json={"label": "公司 PC"}, headers=csrf)
        self.assertEqual(created.status_code, 201)
        tok1 = created.json["token"]
        tid1 = created.json["token_id"]

        # Issued device token works on /v2/projects
        self.assertEqual(tc.get("/v2/projects", headers={"Authorization": f"Bearer {tok1}"}).status_code, 200)

        # Rotate token -> old token immediately 401, new token works!
        rotated = tc.post(f"/api/tokens/{tid1}/rotate", headers=csrf)
        self.assertEqual(rotated.status_code, 200)
        tok2 = rotated.json["token"]
        tid2 = rotated.json["token_id"]
        self.assertEqual(tc.get("/v2/projects", headers={"Authorization": f"Bearer {tok1}"}).status_code, 401)
        self.assertEqual(tc.get("/v2/projects", headers={"Authorization": f"Bearer {tok2}"}).status_code, 200)

        # Revoke token -> 401
        self.assertEqual(tc.delete(f"/api/tokens/{tid2}", headers=csrf).status_code, 200)
        self.assertEqual(tc.get("/v2/projects", headers={"Authorization": f"Bearer {tok2}"}).status_code, 401)

        # Verify password change persists in SQLite and invalidates old password + other sessions
        root_html = tc.get("/").get_data(as_text=True)
        self.assertIn("theme-toggle", root_html)
        self.assertIn("prefers-color-scheme: dark", root_html)
        self.assertEqual(
            tc.post("/api/auth/password", json={"current_password": "wrong", "new_password": "new-pass-2026"},
                    headers=csrf).status_code,
            401,
        )
        self.assertEqual(
            tc.post("/api/auth/password", json={"current_password": self.web_pass, "new_password": "short"},
                    headers=csrf).status_code,
            400,
        )
        new_pass = "changed-strong-pass-2026"
        changed = tc.post("/api/auth/password", json={"current_password": self.web_pass, "new_password": new_pass},
                          headers=csrf)
        self.assertEqual(changed.status_code, 200)
        # Current session remains valid, old password rejected, new password works for fresh login!
        self.assertTrue(tc.get("/api/auth/status").json["authenticated"])
        fresh = self.app.test_client()
        self.assertEqual(
            fresh.post("/api/auth/login", json={"username": self.web_user, "password": self.web_pass}).status_code, 401
        )
        self.assertEqual(
            fresh.post("/api/auth/login", json={"username": self.web_user, "password": new_pass}).status_code, 200
        )

        # CLI password login stores credentials.json and syncs with NO SAMEPROJECT_TOKEN in env!
        st = self.root / "cli-state"
        ws = self.root / "cli-ws"
        ws.mkdir()
        (ws / "hello.md").write_text("# Logged in via password\n", encoding="utf-8")
        with patch.dict(os.environ, {"SAMEPROJECT_TOKEN": ""}):
            res = login_cli(SimpleNamespace(
                server=self.url, state=st, allow_http=False,
                user=self.web_user, password=new_pass, label="MacMini",
            ))
            self.assertEqual(res["status"], "logged_in")
            c_args = self.args("auth-proj", st, ws)
            register(c_args)
            synced = SyncClient(c_args).sync()
            self.assertEqual(synced["status"], "synced")
            logout_res = logout_cli(SimpleNamespace(server=self.url, state=st, allow_http=False))
            self.assertTrue(logout_res["removed"])

    def test_web_file_management_history_logs_and_snapshot_restore(self):
        tc = self.app.test_client()
        csrf = {"X-Requested-With": "sameproject-web"}
        self.assertEqual(
            tc.post("/api/auth/login", json={"username": self.web_user, "password": self.web_pass}).status_code, 200
        )

        # Create a doc via Web UI
        r1 = tc.put("/api/projects/web-demo/file", json={"path": "notes/doc.md", "content": "# V1\nHello\n"}, headers=csrf)
        self.assertEqual(r1.status_code, 201)
        v1 = r1.json["version"]

        # Upload a PNG image via Web UI
        up = tc.post(
            "/api/projects/web-demo/upload",
            data={"file": (io.BytesIO(b"\x89PNG\r\n\x1a\nIMG"), "images/pic.png")},
            content_type="multipart/form-data",
            headers=csrf,
        )
        self.assertEqual(up.status_code, 201)

        # Read files & raw content via Web UI
        files = tc.get("/api/projects/web-demo/files").json["files"]
        self.assertEqual({f["path"] for f in files}, {"notes/doc.md", "images/pic.png"})
        with tc.get("/api/projects/web-demo/raw?path=notes/doc.md") as raw:
            self.assertEqual(raw.get_data(as_text=True), "# V1\nHello\n")

        # Rename via Web UI
        ren = tc.post("/api/projects/web-demo/rename",
                      json={"source": "notes/doc.md", "target": "notes/renamed.md"}, headers=csrf)
        self.assertEqual(ren.status_code, 201)

        # Delete via Web UI
        deleted = tc.delete("/api/projects/web-demo/file?path=images/pic.png", headers=csrf)
        self.assertEqual(deleted.status_code, 201)

        # Verify history & events capture rename and delete summaries
        hist = tc.get("/api/projects/web-demo/history").json["history"]
        self.assertEqual(len(hist), 4)
        self.assertEqual(hist[0]["summary"]["deleted"], ["images/pic.png"])
        self.assertEqual(hist[1]["summary"]["renamed"], [{"from": "notes/doc.md", "to": "notes/renamed.md"}])
        events = tc.get("/api/events").json["events"]
        self.assertGreaterEqual(len(events), 4)

        # Restore whole project back to V1 via Web UI
        restored = tc.post("/api/projects/web-demo/restore", json={"version": v1}, headers=csrf)
        self.assertEqual(restored.status_code, 201)
        after_files = tc.get("/api/projects/web-demo/files").json["files"]
        self.assertEqual([f["path"] for f in after_files], ["notes/doc.md"])

    def test_safe_delete_30day_trash_rename_conflict_and_cli_restore(self):
        with patch.dict(os.environ, {"SAMEPROJECT_TOKEN": self.master_token}):
            ws_a = self.root / "dev-a"
            ws_b = self.root / "dev-b"
            ws_a.mkdir()
            (ws_a / "keep.md").write_text("Keep me\n", encoding="utf-8")
            (ws_a / "remove.md").write_text("Important backup content\n", encoding="utf-8")
            (ws_a / "oldname.md").write_text("Moved content\n", encoding="utf-8")

            st_a, st_b = self.root / "st-a", self.root / "st-b"
            a_args = self.args("trash-proj", st_a, ws_a)
            register(a_args)
            client_a = SyncClient(a_args)
            v1 = client_a.sync()["head"]

            b_args = self.args("trash-proj", st_b, ws_b)
            join(b_args)
            client_b = SyncClient(b_args)

            # Device A deletes remove.md and renames oldname.md -> newname.md
            (ws_a / "remove.md").unlink()
            (ws_a / "oldname.md").rename(ws_a / "newname.md")
            client_a.sync()

            # Device B syncs -> remove.md & oldname.md safely moved to 30-day local trash, newname.md created!
            client_b.sync()
            self.assertFalse((ws_b / "remove.md").exists())
            self.assertFalse((ws_b / "oldname.md").exists())
            self.assertEqual((ws_b / "newname.md").read_text(encoding="utf-8"), "Moved content\n")

            trash_info = client_b.list_trash()
            self.assertEqual(trash_info["retention_days"], 30)
            trashed_paths = {item["path"]: Path(item["trash_file"]).read_text(encoding="utf-8")
                             for item in trash_info["trash"]}
            self.assertEqual(trashed_paths["remove.md"], "Important backup content\n")
            self.assertEqual(trashed_paths["oldname.md"], "Moved content\n")

            # Verify >30-day expired trash folders are auto-pruned while recent ones stay
            expired = client_b.trash / "2020-01-01" / "deadbeef"
            expired.mkdir(parents=True)
            (expired / "ancient.md").write_text("old", encoding="utf-8")
            prune_trash(client_b.trash, retention_days=30)
            self.assertFalse((client_b.trash / "2020-01-01").exists())
            self.assertGreaterEqual(len(client_b.list_trash()["trash"]), 2)

            # Verify history records rename cleanly & CLI restore brings back remove.md from v1!
            hist = client_b.history()["history"]
            self.assertEqual(hist[0]["summary"]["renamed"], [{"from": "oldname.md", "to": "newname.md"}])
            self.assertEqual(hist[0]["summary"]["deleted"], ["remove.md"])
            client_b.restore_snapshot(v1, "remove.md")
            self.assertEqual((ws_b / "remove.md").read_text(encoding="utf-8"), "Important backup content\n")
            client_a.sync()
            self.assertEqual((ws_a / "remove.md").read_text(encoding="utf-8"), "Important backup content\n")

            # Delete-modify conflict: Device A deletes keep.md while Device B edits keep.md -> B's edit preserved!
            (ws_a / "keep.md").unlink()
            (ws_b / "keep.md").write_text("Edited offline on B\n", encoding="utf-8")
            client_a.sync()
            with self.assertRaises(MergeConflict) as blocked:
                client_b.sync()
            self.assertEqual(blocked.exception.report["conflicts"][0]["reason"], "delete-modify-conflict")
            self.assertEqual((ws_b / "keep.md").read_text(encoding="utf-8"), "Edited offline on B\n")
