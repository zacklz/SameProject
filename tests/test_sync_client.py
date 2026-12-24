import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from wsgiref.simple_server import WSGIRequestHandler, make_server

from sync_client import SyncClient, register
from sync_transport import RemoteUnavailable
from sync_watcher import watch
from workspace_merge import MergeConflict

from test_sync_index import SERVER_AVAILABLE


class QuietRequestHandler(WSGIRequestHandler):
    def log_message(self, *_):
        pass


@unittest.skipUnless(SERVER_AVAILABLE, "server dependencies")
class ClientSyncTest(unittest.TestCase):
    def setUp(self):
        from sync_server import create_app

        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        auth = patch.dict(os.environ, {"SAMEPROJECT_TOKEN": "s" * 32})
        auth.start()
        self.addCleanup(auth.stop)
        server = make_server("127.0.0.1", 0, create_app(self.root / "service", "s" * 32),
                             handler_class=QuietRequestHandler)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"
        self.left = self.client("sender")
        self.right = self.client("receiver with a different path")

    def client(self, label, file="memory/笔记.md"):
        workspace = self.root / label
        workspace.mkdir()
        state = self.root / f"{label}-state"
        args = SimpleNamespace(project="demo", state=state, workspace=workspace, file=[file],
                               server=self.url, allow_http=False)
        register(args)
        return SyncClient(args)

    @staticmethod
    def note(client):
        return client.workspace / next(iter(client.paths))

    def put(self, client, contents):
        target = self.note(client)
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(contents)

    def test_cross_platform_mapping_and_disjoint_concurrent_markdown_edits(self):
        self.put(self.left, b"Goal\n\nProgress\n\nNext\n")
        self.left.sync()
        self.right.sync()
        self.assertNotEqual(self.left.workspace, self.right.workspace)
        self.assertNotEqual(self.left.device, self.right.device)
        self.assertEqual(self.note(self.right).read_bytes(), self.note(self.left).read_bytes())
        self.put(self.left, b"Updated goal\n\nProgress\n\nNext\n")
        self.put(self.right, b"Goal\n\nProgress\n\nNew next\n")
        self.left.sync()
        self.right.sync()
        self.left.sync()
        expected = b"Updated goal\n\nProgress\n\nNew next\n"
        self.assertEqual(self.note(self.right).read_bytes(), expected)
        self.assertEqual(self.note(self.left).read_bytes(), expected)

    def test_outbox_orders_offline_edits_and_rebases_over_remote_changes(self):
        self.put(self.left, b"One\nTwo\nThree\n")
        first = self.left.sync()["head"]
        self.right.sync()
        with patch.object(self.left.remote, "head", side_effect=RemoteUnavailable("offline")):
            self.put(self.left, b"Offline One\nTwo\nThree\n")
            with self.assertRaises(RemoteUnavailable):
                self.left.sync()
            self.put(self.left, b"Offline One\nOffline Two\nThree\n")
            with self.assertRaises(RemoteUnavailable):
                self.left.sync()
        restarted = SyncClient(SimpleNamespace(project="demo", state=self.left.directory.parents[1]))
        self.assertEqual(restarted.status()["queued"], 2)
        self.put(self.right, b"One\nTwo\nRemote Three\n")
        second = self.right.sync()["head"]
        result = restarted.sync()
        self.assertEqual(result["queued"], 0)
        self.assertEqual(self.note(self.left).read_bytes(), b"Offline One\nOffline Two\nRemote Three\n")
        from contextlib import closing
        from sync_index import SyncIndex
        index = SyncIndex(self.root / "service/sync")
        with closing(index.connect()) as database:
            lineage = {row["version"]: index.receipt(row)["base_version"] for row in
                       database.execute("SELECT * FROM updates WHERE project = ?", ("demo",))}
        self.assertEqual(len(lineage), 4)
        self.assertIsNone(lineage[first])
        self.assertEqual(lineage[second], first)
        self.assertEqual(lineage[lineage[result["head"]]], second)

    def test_lost_response_replays_exact_archive_across_client_restart(self):
        self.put(self.left, b"Already accepted.")
        send = self.left.remote.publish
        accepted = []

        def drop_reply(archive, manifest):
            accepted.append((archive.read_bytes(), send(archive, manifest)))
            raise RemoteUnavailable("response lost")

        with patch.object(self.left.remote, "publish", side_effect=drop_reply):
            with self.assertRaises(RemoteUnavailable):
                self.left.sync()
        restarted = SyncClient(SimpleNamespace(project="demo", state=self.left.directory.parents[1]))
        send_after_restart = restarted.remote.publish

        def inspect_replay(archive, manifest):
            raw, receipt = accepted[0]
            self.assertEqual(archive.read_bytes(), raw)
            self.assertEqual(manifest["request_id"], receipt["request_id"])
            self.assertEqual(send_after_restart(archive, manifest), receipt)
            return receipt

        with patch.object(restarted.remote, "publish", side_effect=inspect_replay):
            self.assertEqual(restarted.sync()["head"], accepted[0][1]["version"])
        self.assertEqual(restarted.status()["queued"], 0)

    def test_conflict_keeps_local_and_remote_until_explicit_resolution(self):
        self.put(self.left, b"Original")
        self.left.sync()
        self.right.sync()
        self.put(self.left, b"Unsaved local edits")
        self.put(self.right, b"Other device edits")
        head = self.right.sync()["head"]
        with self.assertRaises(MergeConflict) as conflict:
            self.left.sync()
        self.assertEqual(conflict.exception.report["remote_head"], head)
        self.assertEqual(self.left.status()["queued"], 1)
        self.assertEqual(self.note(self.left).read_bytes(), b"Unsaved local edits")
        self.assertEqual(self.note(self.right).read_bytes(), b"Other device edits")
        self.put(self.left, b"Reviewed combined contents")
        self.assertEqual(self.left.resolve(head, [next(iter(self.left.paths)).as_posix()])["queued"], 0)
        self.right.sync()
        self.assertEqual(self.note(self.right).read_bytes(), b"Reviewed combined contents")

    def test_binary_conflict_preserves_untracked_local_file(self):
        left = self.client("binary-sender", "fixture.bin")
        right = self.client("binary-receiver", "fixture.bin")
        self.put(left, b"\x00baseline")
        left.sync()
        right.sync()
        self.put(left, b"\x00local")
        self.put(right, b"\x00remote")
        right.sync()
        with self.assertRaises(MergeConflict) as blocked:
            left.sync()
        self.assertEqual(self.note(left).read_bytes(), b"\x00local")
        report = blocked.exception.report
        item = report["conflicts"][0]
        self.assertEqual(item["reason"], "binary-or-large-file")
        self.assertEqual((Path(report["conflict_directory"]) / item["remote"]).read_bytes(), b"\x00remote")

    def test_watcher_startup_pull_debounces_and_flushes_on_stop(self):
        self.put(self.left, b"Startup progress")
        initial = self.left.sync()["head"]
        ticks = [0.0]
        reports = []

        def advance(seconds):
            ticks[0] = round(ticks[0] + seconds, 2)
            if ticks[0] == 0.1:
                self.assertEqual(self.note(self.right).read_bytes(), b"Startup progress")
                self.put(self.right, b"Partial edit")
            if ticks[0] == 0.2:
                self.put(self.right, b"Settled edit")
            if ticks[0] == 0.3:
                self.assertEqual(self.right.remote.head()["version"], initial)
            if ticks[0] == 0.8:
                self.put(self.right, b"Final shutdown edit")

        with patch("sync_watcher.monotonic", side_effect=lambda: ticks[0]), patch("sync_watcher.sleep", advance):
            result = watch(self.right, poll=0.1, debounce=0.25, interval=10,
                           report=reports.append, stop=lambda: ticks[0] >= 0.8)
        self.assertEqual([report["status"] for report in reports], ["synced", "synced"])
        self.assertNotEqual(reports[1]["head"], initial)
        self.assertNotEqual(result["head"], reports[1]["head"])
        self.left.sync()
        self.assertEqual(self.note(self.left).read_bytes(), b"Final shutdown edit")
