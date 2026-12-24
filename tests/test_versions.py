from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from handoff import check_version, latest_version, load_snapshot, version_time


INVALID = ("99999999T999999999999Z-abcdef123456", "20230229T010203000000Z-abcdef123456",
           "20240229T240101000000Z-abcdef123456", "20240229T010260000000Z-abcdef123456")
BEFORE = "20240228T235959000000Z-abcdef123456"
AFTER = "20240229T010203123456Z-abcdef123456"


class VersionTest(unittest.TestCase):
    def test_calendar_and_time_fields_are_checked(self):
        for version in INVALID:
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, "UTC timestamp"):
                check_version(version)
        self.assertEqual(
            version_time(AFTER), datetime(2024, 2, 29, 1, 2, 3, 123456, tzinfo=timezone.utc)
        )

    def test_clock_skew_has_an_exact_boundary(self):
        now = datetime(2024, 2, 29, tzinfo=timezone.utc)
        allowed = "20240229T000500000000Z-abcdef123456"
        beyond = "20240229T000500000001Z-abcdef123456"
        self.assertEqual(version_time(allowed, now=now), now + timedelta(minutes=5))
        with self.assertRaisesRegex(ValueError, "five minutes in the future"):
            version_time(beyond, now=now)

    def test_latest_filters_invalid_and_far_future_values(self):
        future = "99991231T235959999999Z-abcdef123456"
        self.assertEqual(latest_version([*INVALID, future, AFTER, BEFORE]), AFTER)
        self.assertIsNone(latest_version([*INVALID, future]))
        with self.assertRaisesRegex(ValueError, "future"):
            check_version(future)

    def test_local_store_latest_ignores_invalid_candidates_and_non_snapshots(self):
        from hashlib import sha256
        with TemporaryDirectory() as directory:
            store = Path(directory)
            project = store / "demo"
            project.mkdir()
            candidates = [AFTER, BEFORE, *INVALID, "99991231T235959999999Z-abcdef123456"]
            for version in candidates:
                root = project / version
                target = root / "workspace" / "note.md"
                target.parent.mkdir(parents=True)
                content = version.encode("ascii")
                target.write_bytes(content)
                manifest = {
                    "format": 1, "project": "demo", "version": version, "note": "note.md",
                    "files": [{"path": "note.md", "kind": "note", "sha256": sha256(content).hexdigest()}],
                }
                (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            (project / "20240301T000000000000Z-abcdef123456").touch()
            (project / "20240302T000000000000Z-abcdef123456").mkdir()
            self.assertEqual(load_snapshot(store, "demo")[0]["version"], AFTER)

    @unittest.skipUnless(importlib.util.find_spec("waitress") and importlib.util.find_spec("flask"), "server dependencies")
    def test_server_checks_upload_and_selects_latest_with_the_same_rule(self):
        from sync_server import create_app
        with TemporaryDirectory() as directory:
            data = Path(directory).resolve()
            token = "t" * 32
            app = create_app(data, token)
            base = "/v1/projects/demo/handoffs/"
            headers = {"Authorization": "Bearer " + token}
            project = data / "projects" / "demo"
            project.mkdir()
            candidates = [AFTER, BEFORE, *INVALID, "99991231T235959999999Z-abcdef123456"]
            for version in candidates:
                (project / (version + ".zip")).write_text(version, encoding="ascii")

            with app.test_client() as client:
                with client.get(base + "latest", headers=headers) as response:
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.get_data(as_text=True), AFTER)
                for version in [*INVALID, candidates[-1]]:
                    with self.subTest(version=version):
                        self.assertEqual(client.get(base + version, headers=headers).status_code, 400)
                        with patch("sync_server.verify_bundle") as verify:
                            response = client.put(base + version, headers=headers,
                                                  data=b"", content_type="application/zip")
                            self.assertEqual(response.status_code, 400)
                            verify.assert_not_called()
