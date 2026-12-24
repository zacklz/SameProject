"""Transactional publication index for continuous-sync bundles."""

from contextlib import closing
import json
import os
import sqlite3

from handoff import file_digest, manifest_hash, project_directory
from workspace_fs import entry_stat, sync_directory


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
"""


class SyncIndex:
    def __init__(self, root):
        self.root = root
        self.root.mkdir(mode=0o700, exist_ok=True)
        entry_stat(self.root)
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

    @staticmethod
    def head_row(db, project):
        return db.execute(
            "SELECT updates.* FROM heads JOIN updates USING (project, version) WHERE project = ?", (project,)
        ).fetchone()

    def archive(self, project, version):
        with closing(self.connect()) as db:
            row = db.execute("SELECT 1 FROM updates WHERE project = ? AND version = ?",
                             (project, version)).fetchone()
        return self.bundles(project) / f"{version}.zip" if row is not None else None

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
