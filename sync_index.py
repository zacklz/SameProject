"""Transactional publication index for continuous-sync bundles and deduplicated blobs."""

from contextlib import closing
import json
import os
import re
import sqlite3
import stat

from handoff import file_digest, manifest_hash, project_directory
from workspace_fs import entry_stat, sync_directory


HEX_SHA256 = re.compile(r"[0-9a-f]{64}")
MAX_PROJECT_BYTES = 512 * 1024 * 1024

SCHEMA = """
CREATE TABLE IF NOT EXISTS updates (
    project TEXT NOT NULL, version TEXT NOT NULL, request_id TEXT NOT NULL,
    manifest TEXT NOT NULL, manifest_sha256 TEXT NOT NULL, bundle_sha256 TEXT NOT NULL,
    PRIMARY KEY (project, version), UNIQUE (project, request_id)
);
CREATE TABLE IF NOT EXISTS heads (
    project TEXT PRIMARY KEY, version TEXT NOT NULL,
    FOREIGN KEY (project, version) REFERENCES updates(project, version)
);
CREATE TABLE IF NOT EXISTS project_blobs (
    project TEXT NOT NULL, sha256 TEXT NOT NULL,
    PRIMARY KEY (project, sha256)
);
"""


def check_sha256(value):
    if not isinstance(value, str) or not HEX_SHA256.fullmatch(value):
        raise ValueError("Expected a 64-character lowercase SHA-256 hex digest.")
    return value


class SyncIndex:
    def __init__(self, root):
        self.root = root
        self.root.mkdir(mode=0o700, exist_ok=True)
        entry_stat(self.root)
        self.blobs = root / "blobs"
        self.blobs.mkdir(mode=0o700, exist_ok=True)
        entry_stat(self.blobs)
        self.db = root / "index.sqlite"
        entry_stat(self.db)
        with closing(self.connect()) as db:
            db.executescript(SCHEMA)

    def connect(self):
        db = sqlite3.connect(self.db, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA synchronous = FULL")
        return db

    def bundles(self, project):
        return project_directory(self.root, project)

    def blob_path(self, digest):
        digest = check_sha256(digest)
        return self.blobs / digest[:2] / digest

    def receipt(self, row):
        manifest = json.loads(row["manifest"])
        return {
            "project_id": manifest["project_id"], "version": manifest["version"],
            "request_id": manifest["request_id"], "base_version": manifest["base_version"],
            "manifest_sha256": row["manifest_sha256"],
        }

    def head(self, project):
        with closing(self.connect()) as db:
            row = self.head_row(db, project)
            return self.receipt(row) if row is not None else None

    def list_projects(self):
        with closing(self.connect()) as db:
            rows = db.execute(
                "SELECT updates.* FROM heads JOIN updates USING (project, version) ORDER BY project"
            ).fetchall()
        items = []
        for row in rows:
            manifest = json.loads(row["manifest"])
            items.append({
                "project_id": manifest["project_id"],
                "head": manifest["version"],
                "saved_at": manifest["saved_at"],
                "file_count": len(manifest["files"]),
                "manifest_sha256": row["manifest_sha256"],
            })
        return items

    @staticmethod
    def head_row(db, project):
        return db.execute(
            "SELECT updates.* FROM heads JOIN updates USING (project, version) WHERE project = ?", (project,)
        ).fetchone()

    def manifest(self, project, version):
        with closing(self.connect()) as db:
            row = db.execute("SELECT manifest FROM updates WHERE project = ? AND version = ?",
                             (project, version)).fetchone()
        return json.loads(row["manifest"]) if row is not None else None

    def archive(self, project, version):
        with closing(self.connect()) as db:
            row = db.execute("SELECT 1 FROM updates WHERE project = ? AND version = ?",
                             (project, version)).fetchone()
        return self.bundles(project) / f"{version}.zip" if row is not None else None

    def missing_blobs(self, digests):
        seen = set()
        missing = []
        for digest in digests:
            checked = check_sha256(digest)
            if checked in seen:
                continue
            seen.add(checked)
            info = entry_stat(self.blob_path(checked))
            if info is None or not stat.S_ISREG(info.st_mode):
                missing.append(checked)
        return missing

    def store_blob(self, digest, incoming):
        digest = check_sha256(digest)
        if file_digest(incoming) != digest:
            raise ValueError("Blob content does not match its SHA-256 digest.")
        target = self.blob_path(digest)
        target.parent.mkdir(mode=0o700, exist_ok=True)
        entry_stat(target.parent)
        try:
            os.link(incoming, target)
            created = True
        except FileExistsError:
            if file_digest(target) != digest:
                raise ValueError("Stored blob integrity check failed.")
            created = False
        if created:
            sync_directory(target.parent)
            sync_directory(self.blobs)
        return created

    def project_blob(self, project, digest):
        digest = check_sha256(digest)
        with closing(self.connect()) as db:
            row = db.execute("SELECT 1 FROM project_blobs WHERE project = ? AND sha256 = ?",
                             (project, digest)).fetchone()
        if row is None:
            return None
        path = self.blob_path(digest)
        info = entry_stat(path)
        return path if info is not None and stat.S_ISREG(info.st_mode) else None

    def publish_blobs(self, manifest):
        project, version, request_id = (manifest[key] for key in ("project_id", "version", "request_id"))
        manifest_checksum = manifest_hash(manifest)
        marker = f"blobs:{manifest_checksum}"
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT * FROM updates WHERE project = ? AND request_id = ?",
                                  (project, request_id)).fetchone()
            if existing is not None:
                if existing["bundle_sha256"] != marker or existing["manifest_sha256"] != manifest_checksum:
                    return {"error": "request_id_reused"}, 409
                return self.receipt(existing), 200

            head = self.head_row(db, project)
            current = head["version"] if head is not None else None
            if current != manifest["base_version"]:
                return {"error": "head_advanced", "head": current}, 409
            if db.execute("SELECT 1 FROM updates WHERE project = ? AND version = ?",
                          (project, version)).fetchone():
                return {"error": "version_exists"}, 409
            if head is not None:
                old_paths = {item["path"] for item in json.loads(head["manifest"])["files"]}
                new_paths = {item["path"] for item in manifest["files"]}
                if not old_paths.issubset(new_paths):
                    return {"error": "deletions_unsupported"}, 422

            missing = []
            total_bytes = 0
            digests = []
            for item in manifest["files"]:
                digest = check_sha256(item["sha256"])
                digests.append(digest)
                info = entry_stat(self.blob_path(digest))
                if info is None or not stat.S_ISREG(info.st_mode):
                    if digest not in missing:
                        missing.append(digest)
                else:
                    total_bytes += info.st_size
            if missing:
                return {"error": "missing_blobs", "missing": missing}, 422
            if total_bytes > MAX_PROJECT_BYTES:
                return {"error": "project_too_large"}, 413

            db.execute("INSERT INTO updates VALUES (?, ?, ?, ?, ?, ?)", (
                project, version, request_id, json.dumps(manifest), manifest_checksum, marker,
            ))
            db.execute("INSERT INTO heads VALUES (?, ?) ON CONFLICT(project) DO UPDATE SET version=excluded.version",
                       (project, version))
            db.executemany("INSERT OR IGNORE INTO project_blobs VALUES (?, ?)",
                           [(project, digest) for digest in set(digests)])
        return {
            "project_id": project, "version": version, "request_id": request_id,
            "base_version": manifest["base_version"], "manifest_sha256": manifest_checksum,
        }, 201

    def publish(self, manifest, incoming):
        project, version, request_id = (manifest[key] for key in ("project_id", "version", "request_id"))
        checksum = file_digest(incoming)
        manifest_checksum = manifest_hash(manifest)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT * FROM updates WHERE project = ? AND request_id = ?",
                                  (project, request_id)).fetchone()
            if existing is not None:
                if existing["bundle_sha256"] != checksum:
                    return {"error": "request_id_reused"}, 409
                return self.receipt(existing), 200

            head = self.head_row(db, project)
            current = head["version"] if head is not None else None
            if current != manifest["base_version"]:
                return {"error": "head_advanced", "head": current}, 409
            if db.execute("SELECT 1 FROM updates WHERE project = ? AND version = ?",
                          (project, version)).fetchone():
                return {"error": "version_exists"}, 409
            if head is not None:
                old_paths = {item["path"] for item in json.loads(head["manifest"])["files"]}
                new_paths = {item["path"] for item in manifest["files"]}
                if not old_paths.issubset(new_paths):
                    return {"error": "deletions_unsupported"}, 422

            directory = self.bundles(project)
            target = directory / f"{version}.zip"
            try:
                os.link(incoming, target)
            except FileExistsError:
                # A crash between linking and SQLite commit can leave this intact orphan.
                if file_digest(target) != checksum:
                    return {"error": "version_exists"}, 409
            sync_directory(directory)
            sync_directory(self.root)
            db.execute("INSERT INTO updates VALUES (?, ?, ?, ?, ?, ?)", (
                project, version, request_id, json.dumps(manifest), manifest_checksum, checksum,
            ))
            db.execute("INSERT INTO heads VALUES (?, ?) ON CONFLICT(project) DO UPDATE SET version=excluded.version",
                       (project, version))
        return {
            "project_id": project, "version": version, "request_id": request_id,
            "base_version": manifest["base_version"], "manifest_sha256": manifest_checksum,
        }, 201
