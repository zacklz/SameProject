import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from wsgiref.simple_server import WSGIRequestHandler, make_server

from sync_client import COMPANION_INDEX_FILE, SyncClient, build_companion_index, join, list_registered, register
from sync_daemon import (
    LAUNCHD_LABEL, _parse_launchctl_print, build_mac_plist, clean_daemon_env, daemon_command, daemon_log_path,
    windows_pythonw,
)
from sync_watcher import make_log_reporter, watch_all

from test_sync_index import SERVER_AVAILABLE


class QuietRequestHandler(WSGIRequestHandler):
    def log_message(self, *_):
        pass


class DaemonHelperTest(unittest.TestCase):
    def test_watcher_backs_off_one_failing_project_and_resets_on_success(self):
        with TemporaryDirectory() as tmp:
            for name in ("good", "bad"):
                folder = Path(tmp) / "projects" / name
                folder.mkdir(parents=True)
                (folder / "binding.json").touch()
            ticks = [0]
            calls = {"good": [], "bad": []}

            class Client:
                def __init__(self, args):
                    self.project = args.project

                def stat_signature(self):
                    return {}

                def sync(self):
                    calls[self.project].append(ticks[0])
                    if self.project == "bad" and ticks[0] < 7:
                        raise ValueError("bad input")
                    return {"status": "synced"}

            def advance(seconds):
                ticks[0] += seconds

            with patch("sync_client.SyncClient", Client), patch("sync_watcher.sleep", advance), \
                    patch("sync_watcher.monotonic", side_effect=lambda: ticks[0]):
                watch_all(tmp, poll=1, interval=1, debounce=1, stop=lambda: ticks[0] >= 9,
                          report=lambda event: None)
            self.assertEqual(calls["bad"], [0, 1, 3, 7, 8, 9])
            self.assertEqual(calls["good"], list(range(10)))

    def test_mac_plist_and_command(self):
        with TemporaryDirectory() as tmp:
            state = Path(tmp) / "state"
            plist = build_mac_plist(state, poll=1.5, debounce=2.0, interval=30.0)
            self.assertEqual(plist["Label"], LAUNCHD_LABEL)
            self.assertTrue(plist["RunAtLoad"])
            self.assertTrue(plist["KeepAlive"])
            self.assertEqual(plist["ProcessType"], "Background")
            cmd = plist["ProgramArguments"]
            self.assertIn("watch", cmd)
            self.assertIn("--all-projects", cmd)
            self.assertIn("--log-file", cmd)
            self.assertEqual(plist["StandardOutPath"], str(daemon_log_path(state)))

    def test_log_reporter_appends_and_rotates(self):
        with TemporaryDirectory() as tmp:
            log = Path(tmp) / "watch.log"
            emit = make_log_reporter(log)
            emit({"status": "synced", "project": "demo"})
            lines = log.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            payload = json.loads(lines[0])
            self.assertEqual(payload["project"], "demo")
            self.assertIn("ts", payload)
            # Trigger rotation by writing > 2 MB directly then emitting again
            log.write_bytes(b"x" * (2 * 1024 * 1024 + 10))
            emit({"status": "synced", "project": "after-rotate"})
            self.assertTrue(log.with_suffix(".log.1").is_file())
            self.assertIn("after-rotate", log.read_text(encoding="utf-8"))

    def test_windows_pythonw_and_daemon_command(self):
        with TemporaryDirectory() as tmp:
            cmd = daemon_command(Path(tmp))
            self.assertEqual(cmd[1], "-E")
            self.assertIn("--all-projects", cmd)
            self.assertTrue(windows_pythonw())
            cleaned = clean_daemon_env({
                "PATH": "/usr/bin",
                "PYTHONPATH": r"C:\Program Files\WorkBuddyAI\shim",
                "CODEBUDDY_SAFE_DELETE_ENABLED": "1",
                "CODEBUDDY_SAFE_DELETE_SANDBOX": "1",
                "HOME": "/tmp",
            })
            self.assertNotIn("PYTHONPATH", cleaned)
            self.assertNotIn("CODEBUDDY_SAFE_DELETE_ENABLED", cleaned)
            self.assertNotIn("CODEBUDDY_SAFE_DELETE_SANDBOX", cleaned)
            self.assertEqual(cleaned["PATH"], "/usr/bin")
            self.assertEqual(cleaned["HOME"], "/tmp")

    def test_parse_launchctl_print_running_and_stopped(self):
        running_out = """
gui/501/com.sameproject.watch = {
    active count = 1
    state = running
    pid = 19556
}
"""
        parsed = _parse_launchctl_print(running_out)
        self.assertTrue(parsed["loaded"])
        self.assertTrue(parsed["running"])
        self.assertEqual(parsed["pid"], 19556)
        self.assertEqual(parsed["launchd_state"], "running")

        stopped_out = """
gui/501/com.sameproject.watch = {
    active count = 0
    state = not running
}
"""
        parsed2 = _parse_launchctl_print(stopped_out)
        self.assertTrue(parsed2["loaded"])
        self.assertFalse(parsed2["running"])
        self.assertIsNone(parsed2["pid"])

    def test_companion_index_fails_loudly_on_permission_error_and_normalizes_nfc(self):
        import unicodedata

        with TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            src.mkdir()
            nfd_name = unicodedata.normalize("NFD", "cafe\u0301.md")
            (src / nfd_name).write_text("hi", encoding="utf-8")
            md = build_companion_index(src, "demo")
            self.assertIn(unicodedata.normalize("NFC", nfd_name), md)

            with patch("sync_client.os.listdir", side_effect=PermissionError("Operation not permitted")):
                with self.assertRaises(PermissionError):
                    build_companion_index(src, "demo")

            def fake_walk(path, followlinks=False, onerror=None):
                if onerror:
                    onerror(PermissionError("blocked subdir"))
                return iter([])

            with patch("sync_client.os.walk", side_effect=fake_walk):
                with self.assertRaises(PermissionError):
                    build_companion_index(src, "demo")


@unittest.skipUnless(SERVER_AVAILABLE, "server dependencies")
class Phase2IntegrationTest(unittest.TestCase):
    def setUp(self):
        from sync_server import create_app

        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.master_token = "p" * 32
        self.web_user = "小刘忙"
        self.web_pass = "phase2-secret-pass"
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
            "dir": [], "all": True, "companion": False, "ignore": [], "server": self.url, "allow_http": False,
        }
        defaults.update(extra)
        return SimpleNamespace(**defaults)

    def test_project_grouping_meta_favicon_and_beginner_prompts(self):
        tc = self.app.test_client()
        # Public SVG favicon works without login
        fav = tc.get("/favicon.svg")
        self.assertEqual(fav.status_code, 200)
        self.assertIn("image/svg+xml", fav.content_type)
        self.assertIn("<svg", fav.get_data(as_text=True))
        self.assertEqual(tc.get("/favicon.ico").status_code, 200)

        # HTML contains beginner copyable AI prompts, grouped collapsible UI, subpage hash routing, large-file guard & custom icon
        html = tc.get("/").get_data(as_text=True)
        for marker in (
            "/favicon.svg", "copy-prompt-btn", "prompt-setup", "prompt-resume", "prompt-handoff",
            "toggle-proj-panel", "toggle-all-groups-btn", "proj-modal", "cur-proj-bar", "id-pill",
            "parseRoute", "syncRoute", "hashchange", "WEB_TEXT_MAX", "renderLocalBrowseCard",
        ):
            self.assertIn(marker, html)

        # Sign in and create two projects
        self.assertEqual(
            tc.post("/api/auth/login", json={"username": self.web_user, "password": self.web_pass}).status_code, 200
        )
        hdr = {"X-Requested-With": "sameproject-web"}
        tc.put("/api/projects/pilot-alpha/file", json={"path": "HANDOFF.md", "content": "# A"}, headers=hdr)
        tc.put("/api/projects/wolf-prd/file", json={"path": "HANDOFF.md", "content": "# W"}, headers=hdr)

        # Assign group, Chinese display name, and description
        meta_res = tc.put(
            "/api/projects/wolf-prd/meta",
            json={"group_name": "狼人杀产品工作", "display_name": "活动设计文档", "description": "核心 PRD 与素材"},
            headers=hdr,
        )
        self.assertEqual(meta_res.status_code, 200)
        self.assertEqual(meta_res.json["group_name"], "狼人杀产品工作")
        self.assertEqual(meta_res.json["display_name"], "活动设计文档")

        got = tc.get("/api/projects/wolf-prd/meta")
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.json["description"], "核心 PRD 与素材")

        # Grouped projects sort before ungrouped projects
        projs = tc.get("/api/projects").json["projects"]
        self.assertEqual([p["project_id"] for p in projs], ["wolf-prd", "pilot-alpha"])
        self.assertEqual(projs[0]["group_name"], "狼人杀产品工作")
        self.assertEqual(projs[0]["display_name"], "活动设计文档")
        self.assertEqual(projs[1]["group_name"], "")

    def test_onedrive_companion_mode_is_readonly_and_syncs_handoff_and_index(self):
        onedrive_a = self.root / "onedrive-a"
        onedrive_b = self.root / "onedrive-b"
        state_a = self.root / "state-a"
        state_b = self.root / "state-b"
        (onedrive_a / "reports").mkdir(parents=True)
        (onedrive_a / "reports" / "q1.xlsx").write_bytes(b"excel-binary-data-12345")
        (onedrive_a / "notes.md").write_text("# Raw Data Notes\n", encoding="utf-8")
        (onedrive_a / ".DS_Store").write_bytes(b"mac-junk")
        (onedrive_a / "~$q1.xlsx").write_bytes(b"office-lock")
        onedrive_b.mkdir(parents=True)
        (onedrive_b / "reports").mkdir(parents=True)
        (onedrive_b / "reports" / "q1.xlsx").write_bytes(b"excel-binary-data-12345")
        (onedrive_b / "notes.md").write_text("# Raw Data Notes\n", encoding="utf-8")

        before_a = sorted(p.relative_to(onedrive_a).as_posix() for p in onedrive_a.rglob("*"))
        before_b = sorted(p.relative_to(onedrive_b).as_posix() for p in onedrive_b.rglob("*"))

        with patch.dict(os.environ, {"SAMEPROJECT_TOKEN": self.master_token}):
            reg = register(self.args("data-hub", state_a, onedrive_a, companion=True, all=False))
            self.assertTrue(reg["companion"])
            self.assertEqual(Path(reg["companion_source"]), onedrive_a)
            comp_ws_a = Path(reg["workspace"])
            self.assertNotEqual(comp_ws_a, onedrive_a)
            self.assertTrue((comp_ws_a / "HANDOFF.md").is_file())
            self.assertTrue((comp_ws_a / COMPANION_INDEX_FILE).is_file())

            # OneDrive directory must remain 100% untouched (zero writes)
            self.assertEqual(sorted(p.relative_to(onedrive_a).as_posix() for p in onedrive_a.rglob("*")), before_a)

            # Check index excludes .DS_Store and ~$ lock files
            idx_text = (comp_ws_a / COMPANION_INDEX_FILE).read_text(encoding="utf-8")
            self.assertIn("reports/q1.xlsx", idx_text)
            self.assertIn("notes.md", idx_text)
            self.assertNotIn(".DS_Store", idx_text)
            self.assertNotIn("~$q1.xlsx", idx_text)

            # Sync Device A -> server
            c_a = SyncClient(self.args("data-hub", state_a, onedrive_a))
            first = c_a.sync()
            self.assertEqual(first["status"], "synced")
            self.assertTrue(first["companion"])

            # Second sync with no OneDrive changes must NOT advance head (deterministic zero-churn)
            second = c_a.sync()
            self.assertEqual(second["head"], first["head"])

            # Device B joins in companion mode pointing to its own OneDrive mirror
            joined = join(self.args("data-hub", state_b, onedrive_b, companion=True, all=False))
            self.assertEqual(joined["status"], "synced")
            self.assertEqual(joined["head"], first["head"])
            comp_ws_b = Path(joined["workspace"])
            self.assertTrue((comp_ws_b / "HANDOFF.md").is_file())
            self.assertIn("reports/q1.xlsx", (comp_ws_b / COMPANION_INDEX_FILE).read_text(encoding="utf-8"))
            # Device B's OneDrive folder must also remain 100% untouched
            self.assertEqual(sorted(p.relative_to(onedrive_b).as_posix() for p in onedrive_b.rglob("*")), before_b)

            # Add a new file in Device A's OneDrive -> sync updates WORKSPACE_INDEX.md -> Device B receives it
            (onedrive_a / "reports" / "q2.csv").write_text("a,b\n1,2\n", encoding="utf-8")
            updated_a = c_a.sync()
            self.assertNotEqual(updated_a["head"], first["head"])

            c_b = SyncClient(self.args("data-hub", state_b, onedrive_b))
            # Mirror the file in OneDrive B too (as OneDrive would), then sync
            (onedrive_b / "reports" / "q2.csv").write_text("a,b\n1,2\n", encoding="utf-8")
            updated_b = c_b.sync()
            self.assertIn("reports/q2.csv", (comp_ws_b / COMPANION_INDEX_FILE).read_text(encoding="utf-8"))
            self.assertEqual(updated_b["status"], "synced")

            # list_registered exposes companion metadata
            listed = list_registered(SimpleNamespace(state=state_a))["projects"]
            self.assertEqual(len(listed), 1)
            self.assertTrue(listed[0]["companion"])
            self.assertEqual(Path(listed[0]["companion_source"]), onedrive_a)

            # Drop-to-zero safety guard: if local OneDrive suddenly looks empty (e.g. TCC or unmounted),
            # refuse to overwrite populated WORKSPACE_INDEX.md and raise explicit PermissionError!
            empty_dir = self.root / "empty-onedrive"
            empty_dir.mkdir()
            prev_idx = (comp_ws_a / COMPANION_INDEX_FILE).read_text(encoding="utf-8")
            c_a.companion_source = empty_dir
            with self.assertRaises(PermissionError):
                c_a.sync()
            self.assertEqual((comp_ws_a / COMPANION_INDEX_FILE).read_text(encoding="utf-8"), prev_idx)
            self.assertIn("Refusing to overwrite", c_a.status()["error"])
            c_a.companion_source = onedrive_a

            # Ping-pong circuit breaker: >3 consecutive index overwrites in 5m pauses auto-refresh
            # while still keeping HANDOFF.md sync healthy!
            for idx in range(4):
                (onedrive_a / "reports" / f"churn-{idx}.txt").write_text(f"v{idx}", encoding="utf-8")
                c_a.sync()
            st = c_a.status()
            self.assertIsNone(st["error"])
            self.assertIsNotNone(st["warning"])
            self.assertIn("ping-pong", st["warning"])
            # Next OneDrive file change is paused from churning index, while HANDOFF.md still syncs!
            (onedrive_a / "reports" / "churn-after-trip.txt").write_text("paused", encoding="utf-8")
            (comp_ws_a / "HANDOFF.md").write_text("# Updated handoff during cooldown\n", encoding="utf-8")
            c_a.sync()
            self.assertNotIn("churn-after-trip.txt", (comp_ws_a / COMPANION_INDEX_FILE).read_text(encoding="utf-8"))
            c_b.sync()
            self.assertIn("Updated handoff during cooldown", (comp_ws_b / "HANDOFF.md").read_text(encoding="utf-8"))

    def test_watch_all_multi_project_dynamic_discovery_and_isolation(self):
        state = self.root / "multi-state"
        ws1 = self.root / "ws-one"
        ws2 = self.root / "ws-two"
        ws3 = self.root / "ws-three"
        for ws, text in ((ws1, "# One\n"), (ws2, "# Two\n"), (ws3, "# Three\n")):
            ws.mkdir()
            (ws / "note.md").write_text(text, encoding="utf-8")

        events = []
        stop = Event()

        with patch.dict(os.environ, {"SAMEPROJECT_TOKEN": self.master_token}):
            register(self.args("proj-one", state, ws1))
            register(self.args("proj-two", state, ws2))

            worker = Thread(
                target=watch_all,
                kwargs={"state_root": state, "poll": 0.05, "debounce": 0.05, "interval": 0.3,
                        "report": events.append, "stop": stop.is_set},
                daemon=True,
            )
            worker.start()

            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                synced = {e.get("project") for e in events if e.get("status") == "synced"}
                if {"proj-one", "proj-two"}.issubset(synced):
                    break
                time.sleep(0.05)

            # Register a 3rd project while watch_all is already running -> picked up automatically!
            register(self.args("proj-three", state, ws3))
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                synced = {e.get("project") for e in events if e.get("status") == "synced"}
                if "proj-three" in synced:
                    break
                time.sleep(0.05)

            stop.set()
            worker.join(timeout=5)

            synced_all = {e.get("project") for e in events if e.get("status") == "synced"}
            self.assertTrue({"proj-one", "proj-two", "proj-three"}.issubset(synced_all))

    def test_streaming_large_file_sync_and_streamed_download(self):
        state_a = self.root / "large-state-a"
        state_b = self.root / "large-state-b"
        ws_a = self.root / "large-ws-a"
        ws_b = self.root / "large-ws-b"
        ws_a.mkdir()
        # 5 MiB binary file (> INLINE_READ_LIMIT = 4 MiB) exercises streaming hash, blob store, upload & journal apply
        payload = (b"0123456789abcdef" * 64) * 5120  # 5 MiB
        (ws_a / "dataset.csv").write_bytes(payload)
        (ws_a / "notes.md").write_text("# Large Dataset Project\n", encoding="utf-8")

        with patch.dict(os.environ, {"SAMEPROJECT_TOKEN": self.master_token}):
            register(self.args("large-proj", state_a, ws_a))
            res_a = SyncClient(self.args("large-proj", state_a, ws_a)).sync()
            self.assertEqual(res_a["status"], "synced")

            res_b = join(self.args("large-proj", state_b, ws_b))
            self.assertEqual(res_b["status"], "synced")
            self.assertEqual((ws_b / "dataset.csv").read_bytes(), payload)

        # Verify Web API streams blob directly from disk
        tc = self.app.test_client()
        tc.post("/api/auth/login", json={"username": self.web_user, "password": self.web_pass})
        dl = tc.get("/api/projects/large-proj/raw?path=dataset.csv&download=1")
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(len(dl.get_data()), len(payload))
        dl.close()

    def test_split_ssd_index_hdd_storage_and_readable_mirror(self):
        from sync_server import create_app

        ssd_data = self.root / "ssd-data"
        hdd_root = self.root / "hdd-projects"
        hdd_store = hdd_root / ".sameproject-store"
        app = create_app(
            ssd_data, self.master_token,
            web_user=self.web_user, web_password=self.web_pass,
            storage=hdd_store, mirror=hdd_root,
        )
        tc = app.test_client()
        self.assertEqual(
            tc.post("/api/auth/login", json={"username": self.web_user, "password": self.web_pass}).status_code, 200
        )
        hdr = {"X-Requested-With": "sameproject-web"}
        # Create two files
        tc.put("/api/projects/demo-nas/file", json={"path": "docs/prd.md", "content": "# PRD v1\n"}, headers=hdr)
        tc.put("/api/projects/demo-nas/file", json={"path": "data/sample.txt", "content": "hello\n"}, headers=hdr)

        # SQLite index lives on SSD; blobs live in HDD hidden store; readable files materialized on HDD mirror
        self.assertTrue((ssd_data / "sync" / "index.sqlite").is_file())
        self.assertFalse((ssd_data / "sync" / "blobs").exists())
        self.assertTrue((hdd_store / "blobs").is_dir())
        self.assertEqual((hdd_root / "demo-nas" / "docs" / "prd.md").read_text(encoding="utf-8"), "# PRD v1\n")
        self.assertEqual((hdd_root / "demo-nas" / "data" / "sample.txt").read_text(encoding="utf-8"), "hello\n")

        # Update, rename, and delete propagate cleanly to readable mirror (and remove empty dirs)
        tc.post("/api/projects/demo-nas/rename", json={"source": "docs/prd.md", "target": "specs/prd.md"}, headers=hdr)
        self.assertFalse((hdd_root / "demo-nas" / "docs" / "prd.md").exists())
        self.assertFalse((hdd_root / "demo-nas" / "docs").exists())
        self.assertEqual((hdd_root / "demo-nas" / "specs" / "prd.md").read_text(encoding="utf-8"), "# PRD v1\n")

        tc.delete("/api/projects/demo-nas/file?path=data/sample.txt", headers=hdr)
        self.assertFalse((hdd_root / "demo-nas" / "data" / "sample.txt").exists())
        self.assertFalse((hdd_root / "demo-nas" / "data").exists())
        # Hidden blob warehouse untouched
        self.assertTrue((hdd_store / "blobs").is_dir())

    def test_web_ui_includes_overview_tree_and_h5_preview_toggle(self):
        tc = self.app.test_client()
        resp = tc.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        for marker in (
            "renderProjectOverview",
            "toggle-tree-dirs-btn",
            "view-mode-toggle",
            "mode-preview-btn",
            "mode-source-btn",
            "h5-preview-frame",
            "WEB_HTML_MAX",
            'sandbox="allow-scripts allow-forms allow-popups"',
            "harness sync",
        ):
            self.assertIn(marker, html)

    def test_harness_sync_distributes_skill_and_local_state_to_detected_harnesses(self):
        from sync_harness import (
            LOCAL_STATE_FILENAME, harness_status, refresh_harness_state_if_installed,
            sync_harnesses, uninstall_harnesses,
        )

        fake_home = self.root / "fake-home"
        fake_state = fake_home / ".sameproject"
        ws = self.root / "demo-ws"
        ws.mkdir()
        (ws / "HANDOFF.md").write_text("# Demo Handoff\n", encoding="utf-8")

        # Simulate 3 installed harnesses (claude, workbuddy with stale copy, cursor); windsurf NOT installed
        (fake_home / ".claude").mkdir(parents=True)
        (fake_home / ".cursor").mkdir(parents=True)
        stale_wb = fake_home / ".workbuddy" / "skills" / "sameproject"
        stale_wb.mkdir(parents=True)
        (stale_wb / "SKILL.md").write_text("stale old skill", encoding="utf-8")

        with patch.dict(os.environ, {"SAMEPROJECT_TOKEN": self.master_token}):
            register(self.args("demo-proj", fake_state, ws))
            SyncClient(self.args("demo-proj", fake_state, ws)).sync()

        # Copy mode (Windows-compatible)
        res_copy = sync_harnesses(fake_state, home=fake_home, prefer_symlink=False)
        self.assertEqual(res_copy["projects_indexed"], 1)
        synced_names = {item["harness"] for item in res_copy["synced"]}
        self.assertEqual(synced_names, {"agents", "claude", "cursor", "workbuddy"})
        self.assertIn("windsurf", res_copy["skipped_not_installed"])
        self.assertFalse((fake_home / ".windsurf").exists())

        for h_dir in (
            fake_home / ".agents" / "skills" / "sameproject",
            fake_home / ".claude" / "skills" / "sameproject",
            fake_home / ".cursor" / "skills" / "sameproject",
            fake_home / ".workbuddy" / "skills" / "sameproject",
        ):
            self.assertTrue((h_dir / "SKILL.md").is_file())
            self.assertIn("harness sync", (h_dir / "SKILL.md").read_text(encoding="utf-8"))
            state_md = (h_dir / LOCAL_STATE_FILENAME).read_text(encoding="utf-8")
            self.assertIn("demo-proj", state_md)
            self.assertIn("HANDOFF.md", state_md)
            self.assertNotIn(self.master_token, state_md)

        # Refresh updates copy-mode mirrors when a second project is bound
        ws2 = self.root / "demo-ws-2"
        ws2.mkdir()
        (ws2 / "notes.md").write_text("hi\n", encoding="utf-8")
        with patch.dict(os.environ, {"SAMEPROJECT_TOKEN": self.master_token}):
            register(self.args("second-proj", fake_state, ws2))
        self.assertTrue(refresh_harness_state_if_installed(fake_state, home=fake_home))
        self.assertIn("second-proj", (stale_wb / LOCAL_STATE_FILENAME).read_text(encoding="utf-8"))

        # On POSIX, symlink mode upgrades stale copies into symlinks pointing at canonical hub
        if os.name != "nt":
            res_link = sync_harnesses(fake_state, home=fake_home, prefer_symlink=True)
            self.assertEqual(res_link["projects_indexed"], 2)
            self.assertTrue(stale_wb.is_symlink())
            self.assertEqual(stale_wb.resolve(), (fake_home / ".agents" / "skills" / "sameproject").resolve())

        st = harness_status(fake_state, home=fake_home)
        self.assertEqual(st["projects_bound"], 2)
        self.assertTrue(all(h["state"] == "synced" for h in st["harnesses"]))

        # Uninstall cleans skills without touching project files
        un = uninstall_harnesses(home=fake_home)
        self.assertEqual(un["removed_count"], 4)
        self.assertTrue((ws / "HANDOFF.md").is_file())

    def test_opt_in_env_and_secrets_sync_while_default_stays_blocked(self):
        from sync_client import configure_binding
        from sync_server import create_app
        from werkzeug.serving import make_server

        # Default server (allow_env=False) still blocks .env and secrets/
        tc_default = self.app.test_client()
        tc_default.post("/api/auth/login", json={"username": self.web_user, "password": self.web_pass})
        hdr = {"X-Requested-With": "sameproject-web"}
        self.assertEqual(
            tc_default.put("/api/projects/def-sec/file", json={"path": ".env", "content": "A=1\n"}, headers=hdr).status_code,
            400,
        )
        self.assertIn("reveal-env-btn", tc_default.get("/").get_data(as_text=True))

        # Opt-in server (allow_env=True) accepts .env and secrets/*.env while still rejecting .ssh/id_rsa
        env_data = self.root / "env-server-data"
        env_mirror = self.root / "env-mirror"
        env_app = create_app(
            env_data, self.master_token,
            web_user=self.web_user, web_password=self.web_pass,
            mirror=env_mirror, allow_env=True,
        )
        srv = make_server("127.0.0.1", 0, env_app)
        t = Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            env_url = f"http://127.0.0.1:{srv.server_port}"
            ws_a = self.root / "env-ws-a"
            ws_b = self.root / "env-ws-b"
            (ws_a / "secrets").mkdir(parents=True)
            (ws_a / ".env").write_text("API_KEY=demo\n", encoding="utf-8")
            (ws_a / ".env.local").write_text("LOCAL=1\n", encoding="utf-8")
            (ws_a / "secrets" / "nas.env").write_text("NAS_HOST=192.168.31.223\n", encoding="utf-8")
            (ws_a / "notes.md").write_text("# Notes\n", encoding="utf-8")
            (ws_a / ".DS_Store").write_bytes(b"junk")

            st_a = self.root / "env-st-a"
            st_b = self.root / "env-st-b"
            with patch.dict(os.environ, {"SAMEPROJECT_TOKEN": self.master_token}):
                reg_args = SimpleNamespace(
                    project="env-proj", state=st_a, workspace=ws_a, server=env_url,
                    allow_http=True, all=True, dir=[], file=[], ignore=[], companion=False, include_env=False,
                )
                register(reg_args)
                SyncClient(reg_args).sync()
                # Before enabling include_env, .env is NOT synced
                self.assertFalse((env_mirror / "env-proj" / ".env").exists())
                # Enable via configure_binding and re-sync -> .env & secrets/nas.env synced, .DS_Store still ignored
                cfg = configure_binding(SimpleNamespace(project="env-proj", state=st_a, include_env=True))
                self.assertTrue(cfg["include_env"])
                SyncClient(reg_args).sync()
                self.assertEqual((env_mirror / "env-proj" / ".env").read_text(encoding="utf-8"), "API_KEY=demo\n")
                self.assertEqual((env_mirror / "env-proj" / ".env.local").read_text(encoding="utf-8"), "LOCAL=1\n")
                self.assertEqual((env_mirror / "env-proj" / "secrets" / "nas.env").read_text(encoding="utf-8"), "NAS_HOST=192.168.31.223\n")
                self.assertFalse((env_mirror / "env-proj" / ".DS_Store").exists())

                # Second device joins with include_env=True and receives .env files cleanly
                join_args = SimpleNamespace(
                    project="env-proj", state=st_b, workspace=ws_b, server=env_url,
                    allow_http=True, all=True, dir=[], file=[], ignore=[], companion=False, include_env=True,
                )
                join(join_args)
                self.assertEqual((ws_b / ".env").read_text(encoding="utf-8"), "API_KEY=demo\n")
                self.assertEqual((ws_b / "secrets" / "nas.env").read_text(encoding="utf-8"), "NAS_HOST=192.168.31.223\n")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_mcp_streamable_http_permissions_and_env_firewall(self):
        import io
        from sync_server import create_app

        mcp_data = self.root / "mcp-server-data"
        mcp_mirror = self.root / "mcp-mirror"
        # Enable allow_env=True to prove MCP STILL hard-blocks .env and secrets/!
        mcp_app = create_app(
            mcp_data, self.master_token,
            web_user=self.web_user, web_password=self.web_pass,
            mirror=mcp_mirror, allow_env=True,
        )
        tc = mcp_app.test_client()
        hdr = {"X-Requested-With": "sameproject-web"}

        # Login Web UI, seed two projects (one containing .env, secrets/nas.env, binary, and docs)
        self.assertEqual(tc.post("/api/auth/login", json={"username": self.web_user, "password": self.web_pass}).status_code, 200)
        html = tc.get("/").get_data(as_text=True)
        self.assertIn("mcp-card", html)
        self.assertIn("save-mcp-btn", html)
        self.assertIn("mcp-write", html)
        self.assertIn("mcp-token-select", html)
        self.assertIn("mcp-create-token-btn", html)
        self.assertIn("mcp-harness-prompt", html)
        self.assertIn("copy-mcp-prompt-btn", html)
        self.assertNotIn("Gemini 任务模式", html)

        self.assertEqual(tc.put("/api/projects/work-proj/file", json={"path": "HANDOFF.md", "content": "# Work\n- Initial\n"}, headers=hdr).status_code, 201)
        self.assertEqual(tc.put("/api/projects/work-proj/file", json={"path": "docs/plan.md", "content": "line1\nline2 keyword\nline3\nline4\n"}, headers=hdr).status_code, 201)
        self.assertEqual(tc.put("/api/projects/work-proj/file", json={"path": ".env", "content": "TOP_SECRET=alpha999\n"}, headers=hdr).status_code, 201)
        self.assertEqual(tc.put("/api/projects/work-proj/file", json={"path": "secrets/nas.env", "content": "NAS_PASS=beta888\n"}, headers=hdr).status_code, 201)
        self.assertEqual(tc.post("/api/projects/work-proj/upload", data={"file": (io.BytesIO(b"\x89PNG\r\n\x1a\n\x00\x01"), "assets/pic.png")}, headers=hdr).status_code, 201)
        self.assertEqual(tc.put("/api/projects/private-ops/file", json={"path": "README.md", "content": "# Private Ops\n"}, headers=hdr).status_code, 201)

        # Mint a dedicated device token for Gemini Task Mode
        tok_resp = tc.post("/api/tokens", json={"label": "Gemini-MCP"}, headers=hdr)
        self.assertEqual(tok_resp.status_code, 201)
        mcp_hdr = {"Authorization": f"Bearer {tok_resp.get_json()['token']}"}

        # Transport / auth checks
        self.assertEqual(tc.options("/mcp").status_code, 204)
        self.assertEqual(tc.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code, 401)
        self.assertEqual(tc.get("/mcp", headers=mcp_hdr).status_code, 405)
        self.assertEqual(tc.delete("/mcp", headers=mcp_hdr).status_code, 204)

        def rpc(method, params=None, req_id=1):
            body = {"jsonrpc": "2.0", "method": method}
            if req_id is not None:
                body["id"] = req_id
            if params is not None:
                body["params"] = params
            return tc.post("/mcp", json=body, headers=mcp_hdr)

        def call_tool(name, arguments=None):
            r = rpc("tools/call", {"name": name, "arguments": arguments or {}}, req_id=10)
            self.assertEqual(r.status_code, 200)
            res = r.get_json()["result"]
            text = res["content"][0]["text"]
            return res["isError"], text

        # Initialize + notification + ping
        init_r = rpc("initialize", {"protocolVersion": "2025-03-26", "clientInfo": {"name": "gemini-task", "version": "1.0"}})
        self.assertEqual(init_r.status_code, 200)
        self.assertTrue(init_r.headers.get("Mcp-Session-Id"))
        self.assertEqual(init_r.get_json()["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(rpc("notifications/initialized", {}, req_id=None).status_code, 202)
        self.assertEqual(rpc("ping", {}, req_id=2).get_json()["result"], {})

        # Default config is enabled + write -> all 8 tools visible
        tools = [t["name"] for t in rpc("tools/list").get_json()["result"]["tools"]]
        self.assertIn("write_file", tools)
        self.assertIn("append_handoff", tools)
        self.assertEqual(len(tools), 8)

        # Hard .env & secrets/ firewall verification
        err, txt = call_tool("list_files", {"project": "work-proj"})
        self.assertFalse(err)
        listed = [f["path"] for f in json.loads(txt)["files"]]
        self.assertIn("HANDOFF.md", listed)
        self.assertIn("docs/plan.md", listed)
        self.assertNotIn(".env", listed)
        self.assertNotIn("secrets/nas.env", listed)

        err, txt = call_tool("search_files", {"project": "work-proj", "query": "alpha999"})
        self.assertFalse(err)
        self.assertEqual(json.loads(txt)["match_count"], 0)
        err, txt = call_tool("search_files", {"project": "work-proj", "query": "beta888"})
        self.assertFalse(err)
        self.assertEqual(json.loads(txt)["match_count"], 0)
        err, txt = call_tool("search_files", {"project": "work-proj", "query": "keyword"})
        self.assertFalse(err)
        self.assertEqual(json.loads(txt)["match_count"], 1)

        self.assertTrue(call_tool("read_file", {"project": "work-proj", "path": ".env"})[0])
        self.assertTrue(call_tool("read_file", {"project": "work-proj", "path": "secrets/nas.env"})[0])
        self.assertTrue(call_tool("read_file", {"project": "work-proj", "path": "assets/pic.png"})[0])
        self.assertTrue(call_tool("write_file", {"project": "work-proj", "path": ".env", "content": "X=1\n"})[0])
        self.assertTrue(call_tool("write_file", {"project": "work-proj", "path": "secrets/a.env", "content": "X=1\n"})[0])

        # Paginated read
        err, txt = call_tool("read_file", {"project": "work-proj", "path": "docs/plan.md", "offset_lines": 2, "max_lines": 2})
        self.assertFalse(err)
        rd = json.loads(txt)
        self.assertEqual(rd["content"], "line2 keyword\nline3")
        self.assertTrue(rd["has_more"])

        # Write & append_handoff commit snapshots with MCP actor attribution + mirror sync
        err, txt = call_tool("write_file", {"project": "work-proj", "path": "docs/gemini.md", "content": "# From Gemini\n"})
        self.assertFalse(err)
        self.assertEqual(json.loads(txt)["actor"], "MCP · Gemini-MCP")
        self.assertEqual((mcp_mirror / "work-proj" / "docs" / "gemini.md").read_text(encoding="utf-8"), "# From Gemini\n")

        err, txt = call_tool("append_handoff", {"project": "work-proj", "entry": "- Completed draft analysis."})
        self.assertFalse(err)
        err, txt = call_tool("read_handoff", {"project": "work-proj"})
        self.assertFalse(err)
        hd = json.loads(txt)
        self.assertIn("Completed draft analysis.", hd["handoff_content"])
        self.assertEqual(hd["recent_commits"][0]["action"], "mcp-write")
        self.assertEqual(hd["recent_commits"][0]["device_label"], "MCP · Gemini-MCP")
        # History summaries also scrub .env & secrets/
        err, htxt = call_tool("project_history", {"project": "work-proj", "limit": 20})
        self.assertFalse(err)
        self.assertNotIn("secrets/nas.env", htxt)
        self.assertNotIn('".env"', htxt)

        # Dynamic permission switch: read-only default + deny private-ops
        upd = tc.put("/api/mcp/config", json={
            "enabled": True,
            "default_access": "read",
            "project_rules": {"private-ops": "deny"},
        }, headers=hdr)
        self.assertEqual(upd.status_code, 200)
        ro_tools = [t["name"] for t in rpc("tools/list").get_json()["result"]["tools"]]
        self.assertNotIn("write_file", ro_tools)
        self.assertNotIn("append_handoff", ro_tools)
        err, plist = call_tool("list_projects")
        self.assertFalse(err)
        projs = {p["project_id"]: p["permission"] for p in json.loads(plist)["projects"]}
        self.assertEqual(projs, {"work-proj": "read"})
        self.assertTrue(call_tool("read_file", {"project": "private-ops", "path": "README.md"})[0])
        self.assertTrue(call_tool("write_file", {"project": "work-proj", "path": "docs/blocked.md", "content": "no"})[0])

        # Per-project override: allow write on work-proj while global default stays read
        upd2 = tc.put("/api/mcp/config", json={
            "enabled": True,
            "default_access": "read",
            "project_rules": {"work-proj": "write", "private-ops": "read"},
        }, headers=hdr)
        self.assertEqual(upd2.status_code, 200)
        self.assertIn("write_file", [t["name"] for t in rpc("tools/list").get_json()["result"]["tools"]])
        self.assertFalse(call_tool("write_file", {"project": "work-proj", "path": "docs/allowed.md", "content": "ok"})[0])
        self.assertTrue(call_tool("write_file", {"project": "private-ops", "path": "x.md", "content": "no"})[0])

        # Master kill switch: enabled=False -> HTTP 403
        upd3 = tc.put("/api/mcp/config", json={"enabled": False}, headers=hdr)
        self.assertEqual(upd3.status_code, 200)
        self.assertEqual(rpc("tools/list").status_code, 403)

    def test_workbuddy_memory_whitelist_syncs_and_is_accessible_via_mcp(self):
        ws_a = self.root / "wb-ws-a"
        ws_b = self.root / "wb-ws-b"
        (ws_a / ".workbuddy" / "memory" / "archive").mkdir(parents=True)
        (ws_a / ".workbuddy" / "tmp").mkdir(parents=True)
        (ws_a / ".workbuddy" / "data").mkdir(parents=True)
        (ws_a / ".claude").mkdir(parents=True)
        (ws_a / "AGENTS.md").write_text("# Rules\n", encoding="utf-8")
        (ws_a / ".workbuddy" / "memory" / "MEMORY.md").write_text("# Memory\n- Key fact\n", encoding="utf-8")
        (ws_a / ".workbuddy" / "memory" / "USER_MEMORY.md").write_text("# User\n", encoding="utf-8")
        (ws_a / ".workbuddy" / "memory" / "archive" / "2026-09-14.md").write_text("# Old\n", encoding="utf-8")
        (ws_a / ".workbuddy" / "memory" / ".DS_Store").write_bytes(b"junk")
        (ws_a / ".workbuddy" / "tmp" / "scratch.txt").write_text("temp", encoding="utf-8")
        (ws_a / ".workbuddy" / "data" / "cache.json").write_text("{}", encoding="utf-8")
        (ws_a / ".workbuddy" / "compare.py").write_text("print(1)\n", encoding="utf-8")
        (ws_a / ".claude" / "settings.json").write_text("{}", encoding="utf-8")

        st_a = self.root / "wb-st-a"
        st_b = self.root / "wb-st-b"
        with patch.dict(os.environ, {"SAMEPROJECT_TOKEN": self.master_token}):
            reg_args = self.args("wb-proj", st_a, ws_a)
            register(reg_args)
            SyncClient(reg_args).sync()
            join(self.args("wb-proj", st_b, ws_b))

        # Whitelisted .workbuddy/memory/** synced cleanly; tmp, data, root scripts, .DS_Store, .claude excluded
        self.assertEqual((ws_b / ".workbuddy" / "memory" / "MEMORY.md").read_text(encoding="utf-8"), "# Memory\n- Key fact\n")
        self.assertTrue((ws_b / ".workbuddy" / "memory" / "USER_MEMORY.md").is_file())
        self.assertTrue((ws_b / ".workbuddy" / "memory" / "archive" / "2026-09-14.md").is_file())
        self.assertFalse((ws_b / ".workbuddy" / "memory" / ".DS_Store").exists())
        self.assertFalse((ws_b / ".workbuddy" / "tmp").exists())
        self.assertFalse((ws_b / ".workbuddy" / "data").exists())
        self.assertFalse((ws_b / ".workbuddy" / "compare.py").exists())
        self.assertFalse((ws_b / ".claude").exists())

        # MCP can list, read, and write .workbuddy/memory/** while still blocking .workbuddy/tmp/**
        tc = self.app.test_client()
        mcp_hdr = {"Authorization": f"Bearer {self.master_token}"}
        r_list = tc.post("/mcp", json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "list_files", "arguments": {"project": "wb-proj", "prefix": ".workbuddy"}},
        }, headers=mcp_hdr)
        listed = [f["path"] for f in json.loads(r_list.get_json()["result"]["content"][0]["text"])["files"]]
        self.assertEqual(listed, [
            ".workbuddy/memory/MEMORY.md",
            ".workbuddy/memory/USER_MEMORY.md",
            ".workbuddy/memory/archive/2026-09-14.md",
        ])
        r_read = tc.post("/mcp", json={
            "jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": "read_file", "arguments": {"project": "wb-proj", "path": ".workbuddy/memory/MEMORY.md"}},
        }, headers=mcp_hdr)
        self.assertFalse(r_read.get_json()["result"]["isError"])
        self.assertIn("Key fact", r_read.get_json()["result"]["content"][0]["text"])
        r_bad = tc.post("/mcp", json={
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "write_file", "arguments": {"project": "wb-proj", "path": ".workbuddy/tmp/x.md", "content": "no"}},
        }, headers=mcp_hdr)
        self.assertTrue(r_bad.get_json()["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
