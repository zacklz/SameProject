"""Transactional publication index for continuous-sync bundles, deduplicated blobs, auth, and audit history."""

from contextlib import closing
from datetime import datetime, timedelta, timezone
try:
    import fcntl
except ImportError:
    fcntl = None
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import sqlite3
import stat
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZipFile

from handoff import (
    check_workspace_paths, file_digest, manifest_hash, project_directory, relative_path, slug, update_manifest,
    validate_manifest,
)
from workspace_fs import entry_stat, sync_directory


HEX_SHA256 = re.compile(r"[0-9a-f]{64}")
MAX_PROJECT_BYTES = int(os.environ.get("SAMEPROJECT_MAX_PROJECT_BYTES", str(20 * 1024 * 1024 * 1024)))
WEB_DEVICE_ID = "00000000000000000000000000000001"
MCP_DEVICE_ID = "00000000000000000000000000000002"
MCP_VALID_DEFAULTS = {"read", "write"}
MCP_VALID_PROJECT_RULES = {"read", "write", "deny"}
FICLONE = 0x40049409  # Linux Btrfs/XFS copy-on-write reflink ioctl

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
CREATE TABLE IF NOT EXISTS device_tokens (
    token_id TEXT PRIMARY KEY,
    token_sha256 TEXT UNIQUE NOT NULL,
    label TEXT NOT NULL,
    device_id TEXT,
    created_at TEXT NOT NULL,
    last_used_at TEXT
);
CREATE TABLE IF NOT EXISTS web_sessions (
    session_id TEXT PRIMARY KEY,
    session_sha256 TEXT UNIQUE NOT NULL,
    username TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS device_labels (
    device_id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sync_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT NOT NULL,
    version TEXT NOT NULL,
    device_id TEXT NOT NULL,
    action TEXT NOT NULL,
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sync_events_project ON sync_events(project, id DESC);
CREATE TABLE IF NOT EXISTS web_accounts (
    username TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS project_meta (
    project TEXT PRIMARY KEY,
    group_name TEXT NOT NULL DEFAULT '',
    display_name TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def mcp_device_id_for_token(token_id):
    return hashlib.sha256(f"mcp-token:{token_id}".encode("utf-8")).hexdigest()[:32]


def hash_password(password):
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), 200_000).hex()
    return f"pbkdf2_sha256$200000${salt}${dk}"


def verify_password_hash(password, stored):
    try:
        scheme, iterations, salt, expected = stored.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), int(iterations)).hex()
        return secrets.compare_digest(dk, expected)
    except (ValueError, TypeError):
        return False


def now_utc():
    return datetime.now(timezone.utc)


def sha256_text(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def check_sha256(value):
    if not isinstance(value, str) or not HEX_SHA256.fullmatch(value):
        raise ValueError("Expected a 64-character lowercase SHA-256 hex digest.")
    return value


def summarize_changes(old_files, new_files):
    old_map = {item["path"]: item["sha256"] for item in old_files}
    new_map = {item["path"]: item["sha256"] for item in new_files}
    raw_added = {p: h for p, h in new_map.items() if p not in old_map}
    raw_deleted = {p: h for p, h in old_map.items() if p not in new_map}
    modified = sorted(p for p in old_map.keys() & new_map.keys() if old_map[p] != new_map[p])

    # Pair deleted + added paths sharing identical SHA-256 as renames.
    deleted_by_hash = {}
    for p, h in sorted(raw_deleted.items()):
        deleted_by_hash.setdefault(h, []).append(p)
    renamed = []
    added = []
    for p, h in sorted(raw_added.items()):
        bucket = deleted_by_hash.get(h)
        if bucket:
            renamed.append({"from": bucket.pop(0), "to": p})
        else:
            added.append(p)
    deleted = sorted(p for paths in deleted_by_hash.values() for p in paths)
    return {"added": added, "modified": modified, "deleted": deleted, "renamed": renamed}


def _copy_to_mirror(src_path, dst_path):
    """Copy a blob to the readable mirror using CoW reflink when supported, else 1 MiB chunked copy."""
    with src_path.open("rb") as src, dst_path.open("wb") as dst:
        cloned = False
        if hasattr(fcntl, "ioctl") and os.name == "posix":
            try:
                fcntl.ioctl(dst.fileno(), FICLONE, src.fileno())
                cloned = True
            except OSError:
                cloned = False
        if not cloned:
            shutil.copyfileobj(src, dst, length=1024 * 1024)
        dst.flush()
    try:
        os.chmod(dst_path, 0o644)
    except OSError:
        pass


class SyncIndex:
    def __init__(self, root, *, storage_root=None, mirror_root=None, allow_env=None):
        self.allow_env = allow_env
        self.root = Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        entry_stat(self.root)
        self.storage = Path(storage_root) if storage_root is not None else self.root
        self.storage.mkdir(mode=0o700, parents=True, exist_ok=True)
        entry_stat(self.storage)
        self.blobs = self.storage / "blobs"
        self.blobs.mkdir(mode=0o700, parents=True, exist_ok=True)
        entry_stat(self.blobs)
        self.mirror = Path(mirror_root) if mirror_root is not None else None
        if self.mirror is not None:
            self.mirror.mkdir(mode=0o755, parents=True, exist_ok=True)
            entry_stat(self.mirror)
        self.db = self.root / "index.sqlite"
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
        return project_directory(self.storage, project)

    def sync_mirror(self, project, manifest, old_manifest=None):
        """Incrementally update a human-readable plain-file mirror of the latest project head."""
        if self.mirror is None:
            return
        safe_project = slug(project)
        project_dir = self.mirror / safe_project
        project_dir.mkdir(mode=0o755, parents=True, exist_ok=True)
        try:
            os.chmod(project_dir, 0o755)
        except OSError:
            pass

        old_map = {item["path"]: item["sha256"] for item in (old_manifest["files"] if old_manifest else [])}
        new_map = {item["path"]: item["sha256"] for item in manifest["files"]}

        # Remove files deleted in this revision
        for rel_str in sorted(set(old_map) - set(new_map)):
            rel = relative_path(rel_str, portable=True, allow_env=self.allow_env)
            target = project_dir / rel
            if target.exists() and not target.is_symlink():
                target.unlink()
                parent = target.parent
                while parent != project_dir:
                    try:
                        parent.rmdir()
                    except OSError:
                        break
                    parent = parent.parent

        # Materialize added/modified files (or any file missing on mirror)
        for rel_str, digest in sorted(new_map.items()):
            rel = relative_path(rel_str, portable=True, allow_env=self.allow_env)
            target = project_dir / rel
            if old_map.get(rel_str) == digest and target.is_file() and not target.is_symlink():
                continue
            target.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
            blob = self.blob_path(digest)
            if entry_stat(blob) is not None:
                with TemporaryDirectory(prefix=".sp-mirror-", dir=target.parent) as stage:
                    staged = Path(stage) / "file"
                    _copy_to_mirror(blob, staged)
                    os.replace(staged, target)
            else:
                data_bytes, _ = self.read_version_file(safe_project, manifest["version"], rel_str)
                if data_bytes is not None:
                    with TemporaryDirectory(prefix=".sp-mirror-", dir=target.parent) as stage:
                        staged = Path(stage) / "file"
                        staged.write_bytes(data_bytes)
                        try:
                            os.chmod(staged, 0o644)
                        except OSError:
                            pass
                        os.replace(staged, target)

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
                "SELECT updates.*, "
                "COALESCE(project_meta.group_name, '') AS group_name, "
                "COALESCE(project_meta.display_name, '') AS display_name, "
                "COALESCE(project_meta.description, '') AS description "
                "FROM heads JOIN updates USING (project, version) "
                "LEFT JOIN project_meta USING (project) "
                "ORDER BY CASE WHEN COALESCE(project_meta.group_name, '') = '' THEN 1 ELSE 0 END, "
                "project_meta.group_name, updates.project"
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
                "group_name": row["group_name"],
                "display_name": row["display_name"],
                "description": row["description"],
            })
        return items

    def get_project_meta(self, project):
        with closing(self.connect()) as db:
            row = db.execute(
                "SELECT project, group_name, display_name, description, updated_at FROM project_meta WHERE project = ?",
                (project,),
            ).fetchone()
        if row is None:
            return {"project": project, "group_name": "", "display_name": "", "description": "", "updated_at": None}
        return dict(row)

    def set_project_meta(self, project, *, group_name="", display_name="", description=""):
        g = str(group_name or "").strip()[:40]
        n = str(display_name or "").strip()[:60]
        d = str(description or "").strip()[:200]
        updated = now_utc().isoformat()
        with closing(self.connect()) as db, db:
            db.execute(
                "INSERT INTO project_meta (project, group_name, display_name, description, updated_at) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(project) DO UPDATE SET "
                "group_name=excluded.group_name, display_name=excluded.display_name, "
                "description=excluded.description, updated_at=excluded.updated_at",
                (project, g, n, d, updated),
            )
        return {"project": project, "group_name": g, "display_name": n, "description": d, "updated_at": updated}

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

    def store_blob_bytes(self, data):
        digest = hashlib.sha256(data).hexdigest()
        target = self.blob_path(digest)
        if entry_stat(target) is not None:
            return digest
        with TemporaryDirectory(prefix=".blob-", dir=self.blobs) as stage:
            staged = Path(stage) / "blob"
            with staged.open("xb") as out:
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
            self.store_blob(digest, staged)
        return digest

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

    def open_version_file(self, project, version, rel_path):
        """Return (blob_path, legacy_bytes, digest) so large files can be streamed directly from disk."""
        manifest = self.manifest(project, version)
        if manifest is None:
            return None, None, None
        entry = next((item for item in manifest["files"] if item["path"] == rel_path), None)
        if entry is None:
            return None, None, None
        digest = entry["sha256"]
        blob = self.blob_path(digest)
        info = entry_stat(blob)
        if info is not None and stat.S_ISREG(info.st_mode):
            return blob, None, digest
        archive = self.bundles(project) / f"{version}.zip"
        if archive.is_file() and not archive.is_symlink():
            with ZipFile(archive) as zf:
                return None, zf.read(f"workspace/{rel_path}"), digest
        return None, None, None

    def read_version_file(self, project, version, rel_path):
        blob, legacy, digest = self.open_version_file(project, version, rel_path)
        if blob is not None:
            return blob.read_bytes(), digest
        if legacy is not None:
            return legacy, digest
        return None, None

    def ensure_version_blobs(self, project, version):
        """Materialize blobs from a legacy v2.0 ZIP into the blob store if needed."""
        manifest = self.manifest(project, version)
        if manifest is None:
            return False
        missing = [item for item in manifest["files"] if entry_stat(self.blob_path(item["sha256"])) is None]
        if not missing:
            return True
        archive = self.bundles(project) / f"{version}.zip"
        if not archive.is_file() or archive.is_symlink():
            return False
        with ZipFile(archive) as zf:
            for item in missing:
                data = zf.read(f"workspace/{item['path']}")
                digest = self.store_blob_bytes(data)
                if digest != item["sha256"]:
                    raise ValueError(f"Legacy archive integrity mismatch: {item['path']}")
        return True

    def file_size(self, project, version, rel_path, digest):
        blob = self.blob_path(digest)
        info = entry_stat(blob)
        if info is not None and stat.S_ISREG(info.st_mode):
            return info.st_size
        archive = self.bundles(project) / f"{version}.zip"
        if archive.is_file() and not archive.is_symlink():
            try:
                with ZipFile(archive) as zf:
                    return zf.getinfo(f"workspace/{rel_path}").file_size
            except KeyError:
                return 0
        return 0

    def _record_event(self, db, project, manifest, old_manifest, action="sync"):
        old_files = old_manifest["files"] if old_manifest is not None else []
        summary = summarize_changes(old_files, manifest["files"])
        db.execute(
            "INSERT INTO sync_events (project, version, device_id, action, summary, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (project, manifest["version"], manifest["device_id"], action,
             json.dumps(summary, ensure_ascii=False), manifest["saved_at"]),
        )

    def publish_blobs(self, manifest, *, action="sync"):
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
            if digests:
                db.executemany("INSERT OR IGNORE INTO project_blobs VALUES (?, ?)",
                               [(project, digest) for digest in set(digests)])
            old_manifest = json.loads(head["manifest"]) if head is not None else None
            self._record_event(db, project, manifest, old_manifest, action=action)
        self.sync_mirror(project, manifest, old_manifest)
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
            old_manifest = json.loads(head["manifest"]) if head is not None else None
            self._record_event(db, project, manifest, old_manifest, action="sync")
        self.sync_mirror(project, manifest, old_manifest)
        return {
            "project_id": project, "version": version, "request_id": request_id,
            "base_version": manifest["base_version"], "manifest_sha256": manifest_checksum,
        }, 201

    def commit_web_change(self, project, *, put_files=None, delete_paths=None, rename_pair=None,
                          restore_version=None, restore_file=None, action="web-edit",
                          device_id=WEB_DEVICE_ID):
        """Apply a file edit, upload, rename, delete, or snapshot restore as a new v2 commit."""
        head = self.head(project)
        base_version = head["version"] if head else None
        if base_version is not None:
            self.ensure_version_blobs(project, base_version)
            current_manifest = self.manifest(project, base_version)
            file_map = {item["path"]: item["sha256"] for item in current_manifest["files"]}
        else:
            file_map = {}

        if restore_version is not None:
            if not self.ensure_version_blobs(project, restore_version):
                return {"error": "version_not_found"}, 404
            target_manifest = self.manifest(project, restore_version)
            if target_manifest is None:
                return {"error": "version_not_found"}, 404
            if restore_file is not None:
                norm = relative_path(restore_file, portable=True, allow_env=self.allow_env).as_posix()
                match = next((item for item in target_manifest["files"] if item["path"] == norm), None)
                if match is None:
                    return {"error": "file_not_found_in_version"}, 404
                file_map[norm] = match["sha256"]
            else:
                file_map = {item["path"]: item["sha256"] for item in target_manifest["files"]}
        else:
            if rename_pair is not None:
                src_raw, dst_raw = rename_pair
                src = relative_path(src_raw, portable=True, allow_env=self.allow_env).as_posix()
                dst = relative_path(dst_raw, portable=True, allow_env=self.allow_env).as_posix()
                if src not in file_map:
                    return {"error": "source_not_found"}, 404
                if dst in file_map and dst != src:
                    return {"error": "target_exists"}, 409
                file_map[dst] = file_map.pop(src)
            for raw_path in (delete_paths or []):
                norm = relative_path(raw_path, portable=True, allow_env=self.allow_env).as_posix()
                if norm not in file_map:
                    return {"error": "file_not_found"}, 404
                del file_map[norm]
            for raw_path, data in (put_files or {}).items():
                rel = relative_path(raw_path, portable=True, allow_env=self.allow_env)
                if any(part.casefold() in {".agents", ".obsidian"} for part in rel.parts):
                    raise ValueError(f"Excluded from continuous sync: {rel}")
                file_map[rel.as_posix()] = self.store_blob_bytes(data)

        if file_map:
            check_workspace_paths([PurePosixPath(p) for p in file_map], portable=True, allow_env=self.allow_env)
        entries = [(PurePosixPath(p), None, h) for p, h in sorted(file_map.items())]
        manifest = update_manifest(project, device_id, base_version, uuid4().hex, entries)
        validate_manifest(manifest, project, manifest["version"], format=2, allow_env=self.allow_env)
        return self.publish_blobs(manifest, action=action)

    def device_label_map(self):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT device_id, label FROM device_labels").fetchall()
            token_rows = db.execute("SELECT device_id, label FROM device_tokens WHERE device_id IS NOT NULL").fetchall()
        labels = {WEB_DEVICE_ID: "Web 控制台", MCP_DEVICE_ID: "MCP 远程代理"}
        for row in token_rows:
            labels[row["device_id"]] = row["label"]
        for row in rows:
            labels[row["device_id"]] = row["label"]
        return labels

    def set_device_label(self, device_id, label):
        cleaned = label.strip()[:64]
        if not cleaned:
            raise ValueError("Device label cannot be empty.")
        with closing(self.connect()) as db, db:
            db.execute(
                "INSERT INTO device_labels (device_id, label, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(device_id) DO UPDATE SET label=excluded.label, updated_at=excluded.updated_at",
                (device_id, cleaned, now_utc().isoformat()),
            )
        return {"device_id": device_id, "label": cleaned}

    def history(self, project, limit=50):
        labels = self.device_label_map()
        with closing(self.connect()) as db:
            rows = db.execute(
                "SELECT version, manifest, manifest_sha256 FROM updates WHERE project = ? ORDER BY version DESC LIMIT ?",
                (project, limit),
            ).fetchall()
            ev_rows = db.execute(
                "SELECT version, action, summary FROM sync_events WHERE project = ?", (project,)
            ).fetchall()
        events_by_ver = {row["version"]: (row["action"], json.loads(row["summary"])) for row in ev_rows}
        manifests = [json.loads(row["manifest"]) for row in rows]
        by_version = {m["version"]: m for m in manifests}
        items = []
        for row, m in zip(rows, manifests):
            ver = m["version"]
            if ver in events_by_ver:
                action, summary = events_by_ver[ver]
            else:
                parent = by_version.get(m["base_version"]) if m.get("base_version") else None
                if parent is None and m.get("base_version"):
                    parent = self.manifest(project, m["base_version"])
                action = "sync"
                summary = summarize_changes(parent["files"] if parent else [], m["files"])
            dev_id = m["device_id"]
            items.append({
                "version": ver,
                "base_version": m["base_version"],
                "saved_at": m["saved_at"],
                "device_id": dev_id,
                "device_label": labels.get(dev_id, dev_id[:8]),
                "file_count": len(m["files"]),
                "manifest_sha256": row["manifest_sha256"],
                "action": action,
                "summary": summary,
            })
        return items

    def list_events(self, project=None, limit=100):
        labels = self.device_label_map()
        with closing(self.connect()) as db:
            if project:
                rows = db.execute(
                    "SELECT * FROM sync_events WHERE project = ? ORDER BY id DESC LIMIT ?", (project, limit)
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM sync_events ORDER BY id DESC LIMIT ?", (limit,)
                ).fetchall()
        if not rows:
            # Backfill from updates table if upgrading from v2.0/v2.1
            result = []
            for proj in ([project] if project else [p["project_id"] for p in self.list_projects()]):
                for item in self.history(proj, limit=min(limit, 30)):
                    result.append({
                        "project": proj,
                        "version": item["version"],
                        "device_id": item["device_id"],
                        "device_label": item["device_label"],
                        "action": item["action"],
                        "summary": item["summary"],
                        "created_at": item["saved_at"],
                    })
            result.sort(key=lambda x: x["created_at"], reverse=True)
            return result[:limit]
        return [{
            "id": row["id"],
            "project": row["project"],
            "version": row["version"],
            "device_id": row["device_id"],
            "device_label": labels.get(row["device_id"], row["device_id"][:8]),
            "action": row["action"],
            "summary": json.loads(row["summary"]),
            "created_at": row["created_at"],
        } for row in rows]

    # --- Web sessions & revocable per-device tokens ---
    def create_session(self, username, *, days=30):
        raw = secrets.token_urlsafe(32)
        sid = uuid4().hex[:16]
        created = now_utc()
        expires = created + timedelta(days=days)
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM web_sessions WHERE expires_at < ?", (created.isoformat(),))
            db.execute(
                "INSERT INTO web_sessions (session_id, session_sha256, username, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
                (sid, sha256_text(raw), username, created.isoformat(), expires.isoformat()),
            )
        return raw

    def verify_session(self, raw):
        if not raw or len(raw) < 20:
            return None
        digest = sha256_text(raw)
        now_iso = now_utc().isoformat()
        with closing(self.connect()) as db:
            row = db.execute(
                "SELECT username, expires_at FROM web_sessions WHERE session_sha256 = ?", (digest,)
            ).fetchone()
        if row is None or row["expires_at"] < now_iso:
            return None
        return row["username"]

    def delete_session(self, raw):
        if not raw:
            return
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM web_sessions WHERE session_sha256 = ?", (sha256_text(raw),))

    def has_web_account(self, username):
        with closing(self.connect()) as db:
            row = db.execute("SELECT 1 FROM web_accounts WHERE username = ?", (username,)).fetchone()
        return row is not None

    def verify_web_account(self, username, password):
        with closing(self.connect()) as db:
            row = db.execute("SELECT password_hash FROM web_accounts WHERE username = ?", (username,)).fetchone()
        if row is None:
            return None
        return verify_password_hash(password, row["password_hash"])

    def set_web_password(self, username, new_password, *, keep_session=None):
        if not isinstance(new_password, str) or not (8 <= len(new_password) <= 128):
            raise ValueError("新密码长度需在 8 到 128 位之间。")
        encoded = hash_password(new_password)
        updated = now_utc().isoformat()
        with closing(self.connect()) as db, db:
            db.execute(
                "INSERT INTO web_accounts (username, password_hash, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(username) DO UPDATE SET password_hash=excluded.password_hash, updated_at=excluded.updated_at",
                (username, encoded, updated),
            )
            if keep_session:
                db.execute("DELETE FROM web_sessions WHERE username = ? AND session_sha256 != ?",
                           (username, sha256_text(keep_session)))
            else:
                db.execute("DELETE FROM web_sessions WHERE username = ?", (username,))
        return {"username": username, "updated_at": updated}

    def create_device_token(self, label, *, device_id=None):
        cleaned = (label or "").strip()[:64] or "未命名设备"
        raw = secrets.token_urlsafe(32)
        token_id = uuid4().hex[:12]
        created = now_utc().isoformat()
        with closing(self.connect()) as db, db:
            db.execute(
                "INSERT INTO device_tokens (token_id, token_sha256, label, device_id, created_at, last_used_at) "
                "VALUES (?, ?, ?, ?, ?, NULL)",
                (token_id, sha256_text(raw), cleaned, device_id, created),
            )
        return {"token_id": token_id, "token": raw, "label": cleaned, "device_id": device_id, "created_at": created}

    def verify_device_token(self, raw):
        if not raw or len(raw) < 32:
            return None
        digest = sha256_text(raw)
        with closing(self.connect()) as db, db:
            row = db.execute(
                "SELECT token_id, label, device_id FROM device_tokens WHERE token_sha256 = ?", (digest,)
            ).fetchone()
            if row is None:
                return None
            db.execute("UPDATE device_tokens SET last_used_at = ? WHERE token_id = ?",
                       (now_utc().isoformat(), row["token_id"]))
            return dict(row)

    def list_device_tokens(self):
        with closing(self.connect()) as db:
            rows = db.execute(
                "SELECT token_id, label, device_id, created_at, last_used_at FROM device_tokens ORDER BY created_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def revoke_device_token(self, token_id):
        with closing(self.connect()) as db, db:
            cur = db.execute("DELETE FROM device_tokens WHERE token_id = ?", (token_id,))
            return cur.rowcount > 0

    def rotate_device_token(self, token_id):
        with closing(self.connect()) as db, db:
            row = db.execute(
                "SELECT label, device_id FROM device_tokens WHERE token_id = ?", (token_id,)
            ).fetchone()
            if row is None:
                return None
            raw = secrets.token_urlsafe(32)
            new_id = uuid4().hex[:12]
            created = now_utc().isoformat()
            db.execute("DELETE FROM device_tokens WHERE token_id = ?", (token_id,))
            db.execute(
                "INSERT INTO device_tokens (token_id, token_sha256, label, device_id, created_at, last_used_at) "
                "VALUES (?, ?, ?, ?, ?, NULL)",
                (new_id, sha256_text(raw), row["label"], row["device_id"], created),
            )
        return {
            "token_id": new_id, "replaced_token_id": token_id, "token": raw,
            "label": row["label"], "device_id": row["device_id"], "created_at": created,
        }

    # --- App Settings & Dynamic MCP Permission Config ---
    def get_setting(self, key):
        with closing(self.connect()) as db:
            row = db.execute("SELECT value, updated_at FROM app_settings WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None, None
        return json.loads(row["value"]), row["updated_at"]

    def set_setting(self, key, value):
        updated = now_utc().isoformat()
        with closing(self.connect()) as db, db:
            db.execute(
                "INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (key, json.dumps(value, ensure_ascii=False), updated),
            )
        return updated

    def get_mcp_config(self, *, default_enabled=True, default_access="write"):
        stored, updated_at = self.get_setting("mcp_config")
        fallback_access = default_access if default_access in MCP_VALID_DEFAULTS else "write"
        if not isinstance(stored, dict):
            return {
                "enabled": bool(default_enabled),
                "default_access": fallback_access,
                "project_rules": {},
                "updated_at": None,
            }
        enabled = bool(stored.get("enabled", default_enabled))
        access = stored.get("default_access", fallback_access)
        if access not in MCP_VALID_DEFAULTS:
            access = fallback_access
        raw_rules = stored.get("project_rules")
        rules = {}
        if isinstance(raw_rules, dict):
            for proj, rule in raw_rules.items():
                if rule in MCP_VALID_PROJECT_RULES:
                    try:
                        rules[slug(proj)] = rule
                    except ValueError:
                        continue
        return {
            "enabled": enabled,
            "default_access": access,
            "project_rules": rules,
            "updated_at": updated_at,
        }

    def set_mcp_config(self, payload):
        if not isinstance(payload, dict):
            raise ValueError("MCP config payload must be a JSON object.")
        current = self.get_mcp_config()
        enabled = bool(payload["enabled"]) if "enabled" in payload else current["enabled"]
        access = payload.get("default_access", current["default_access"])
        if access not in MCP_VALID_DEFAULTS:
            raise ValueError("default_access must be 'read' or 'write'.")
        raw_rules = payload.get("project_rules", current["project_rules"])
        if not isinstance(raw_rules, dict):
            raise ValueError("project_rules must be an object mapping project_id to read/write/deny/inherit.")
        rules = {}
        for proj, rule in raw_rules.items():
            clean_proj = slug(str(proj))
            if rule in ("", None, "inherit"):
                continue
            if rule not in MCP_VALID_PROJECT_RULES:
                raise ValueError(f"Invalid permission '{rule}' for project '{clean_proj}'. Use read, write, deny, or inherit.")
            rules[clean_proj] = rule
        saved = {"enabled": enabled, "default_access": access, "project_rules": rules}
        updated_at = self.set_setting("mcp_config", saved)
        return {**saved, "updated_at": updated_at}
