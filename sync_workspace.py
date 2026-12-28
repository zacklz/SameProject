"""Crash-recoverable file application for continuous sync."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
from tempfile import TemporaryDirectory
from uuid import uuid4

from handoff import check_workspace_paths, file_digest, relative_path
from sync_merge import checksum, record_sync_conflicts
from sync_transport import CHUNK_BYTES, MAX_BLOB_BYTES, MAX_BYTES
from workspace_fs import entry_stat, link_into_workspace, open_regular_file, rename_new, replace_preserving, sync_directory
from workspace_merge import checked_copy, destination_entry, finish_transaction, workspace_identity


MAX_APPLIED_BACKUPS = 5
MAX_WORKSPACE_BYTES = int(os.environ.get("SAMEPROJECT_MAX_PROJECT_BYTES", str(20 * 1024 * 1024 * 1024)))
TRASH_RETENTION_DAYS = int(os.environ.get("SAMEPROJECT_TRASH_DAYS", "30"))


class WorkspaceBusy(OSError):
    pass


def stream_file_digest(path, limit=MAX_BLOB_BYTES):
    """Compute SHA-256 of a regular file in chunks without loading it into RAM."""
    digest = hashlib.sha256()
    total = 0
    try:
        with open_regular_file(path) as file:
            before = os.fstat(file.fileno())
            if before.st_size > limit:
                raise ValueError(f"Selected files exceed the sync size limit: {path.name}")
            while True:
                chunk = file.read(CHUNK_BYTES)
                if not chunk:
                    break
                total += len(chunk)
                if total > limit:
                    raise ValueError(f"Selected files exceed the sync size limit: {path.name}")
                digest.update(chunk)
            after = os.fstat(file.fileno())
            current = entry_stat(path)
            if (current is None or not os.path.samestat(after, current)
                    or before.st_size != after.st_size
                    or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns):
                raise WorkspaceBusy(f"File changed during sync: {path.name}. Retry after it settles.")
    except OSError as error:
        if getattr(error, "winerror", None) in {32, 33}:
            raise WorkspaceBusy(f"File is locked by another process: {path.name}. Retry after it settles.") from error
        raise
    return digest.hexdigest()


def stream_copy_file(source_path, dest_path, *, limit=MAX_BLOB_BYTES):
    """Stream-copy a regular file to a new destination with fsync and SHA-256 verification."""
    digest = hashlib.sha256()
    total = 0
    try:
        with open_regular_file(source_path) as src, dest_path.open("xb") as dst:
            before = os.fstat(src.fileno())
            if before.st_size > limit:
                raise ValueError(f"Selected files exceed the sync size limit: {source_path.name}")
            while True:
                chunk = src.read(CHUNK_BYTES)
                if not chunk:
                    break
                total += len(chunk)
                if total > limit:
                    raise ValueError(f"Selected files exceed the sync size limit: {source_path.name}")
                dst.write(chunk)
                digest.update(chunk)
            dst.flush()
            os.fsync(dst.fileno())
            after = os.fstat(src.fileno())
            current = entry_stat(source_path)
            if (current is None or not os.path.samestat(after, current)
                    or before.st_size != after.st_size
                    or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns):
                raise WorkspaceBusy(f"File changed during sync: {source_path.name}. Retry after it settles.")
    except OSError as error:
        if getattr(error, "winerror", None) in {32, 33}:
            raise WorkspaceBusy(f"File is locked by another process: {source_path.name}. Retry after it settles.") from error
        raise
    return digest.hexdigest()


def read_file(path, limit=MAX_BYTES):
    try:
        with open_regular_file(path) as file:
            before = os.fstat(file.fileno())
            result = file.read(limit + 1)
            after = os.fstat(file.fileno())
            current = entry_stat(path)
            if (current is None or not os.path.samestat(after, current)
                    or before.st_size != after.st_size
                    or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns):
                raise WorkspaceBusy(f"File changed during sync: {path.name}. Retry after it settles.")
    except OSError as error:
        if getattr(error, "winerror", None) in {32, 33}:
            raise WorkspaceBusy(f"File is locked by another process: {path.name}. Retry after it settles.") from error
        raise
    if len(result) > limit:
        raise ValueError(f"Selected files exceed the sync size limit: {path.name}")
    return result


def read_workspace(root, paths, *, total_limit=MAX_WORKSPACE_BYTES):
    result = {}
    remaining = total_limit
    for path in sorted(paths):
        target, info = destination_entry(root, path)
        if info is None:
            continue
        if target != root / path or not stat.S_ISREG(info.st_mode):
            raise ValueError(f"Workspace path is not a regular file: {path}")
        content = read_file(target, min(MAX_BYTES, remaining))
        remaining -= len(content)
        result[path] = content
    return result


def _same_filesystem(path_a, path_b):
    try:
        return os.stat(path_a).st_dev == os.stat(path_b).st_dev
    except OSError:
        return False


def journal_path(root, journal_dir=None):
    if journal_dir is not None:
        jdir = Path(journal_dir)
        if jdir.is_dir() and _same_filesystem(root, jdir):
            return jdir / "pending"
    return root.with_name(f".{root.name}.sameproject-merge")


def sync_write(path, data):
    with path.open("xb") as output:
        output.write(data)
        output.flush()
        os.fsync(output.fileno())


def _entry_digest(value):
    if value is None:
        return None
    if isinstance(value, Path):
        return stream_file_digest(value, MAX_BLOB_BYTES)
    return checksum(value)


def _stage_value(value, target):
    if isinstance(value, Path):
        return stream_copy_file(value, target, limit=MAX_BLOB_BYTES)
    sync_write(target, value)
    return checksum(value)


def prepare(root, binding, project, previous, desired, baseline, head, *, journal_dir=None):
    journal = journal_path(root, journal_dir=journal_dir)
    with TemporaryDirectory(prefix=".sync-prepare-", dir=journal.parent) as temporary:
        stage = Path(temporary)
        changes = []
        for path in sorted(previous.keys() | desired.keys()):
            original = previous.get(path)
            content = desired.get(path)
            if isinstance(original, (bytes, bytearray)) and isinstance(content, (bytes, bytearray)):
                if original == content:
                    continue
            elif original is None and content is None:
                continue
            index = str(len(changes))
            old_target = stage / f"{index}.old"
            new_target = stage / f"{index}.new"
            expected = _stage_value(original, old_target) if original is not None else None
            new = _stage_value(content, new_target) if content is not None else None
            if expected == new:
                if old_target.exists():
                    old_target.unlink()
                if new_target.exists():
                    new_target.unlink()
                continue
            changes.append({"path": path.as_posix(), "old": expected, "new": new})
        record = {
            "mode": "sync", "binding": binding, "project": project, "identity": workspace_identity(root),
            "changes": changes, "baseline": baseline, "head": head,
        }
        sync_write(stage / "journal.json", json.dumps(record).encode("utf-8"))
        sync_directory(stage)
        rename_new(stage, journal)
        sync_directory(journal.parent)


def prune_trash(trash_dir, *, retention_days=TRASH_RETENTION_DAYS):
    if entry_stat(trash_dir) is None:
        return
    cutoff = (datetime.now(timezone.utc) - timedelta(days=max(1, retention_days))).strftime("%Y-%m-%d")
    for entry in trash_dir.iterdir():
        info = entry_stat(entry)
        if info is None or not stat.S_ISDIR(info.st_mode):
            continue
        if len(entry.name) == 10 and entry.name < cutoff:
            shutil.rmtree(entry, ignore_errors=True)


def archive_deleted_to_trash(trash_dir, deleted_items, *, retention_days=TRASH_RETENTION_DAYS):
    if not deleted_items or trash_dir is None:
        return
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    batch = trash_dir / day / uuid4().hex[:8]
    batch.mkdir(mode=0o700, parents=True, exist_ok=True)
    for rel, content in deleted_items:
        target = batch / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, Path):
            stream_copy_file(content, target, limit=MAX_BLOB_BYTES)
        else:
            sync_write(target, content)
    prune_trash(trash_dir, retention_days=retention_days)


def prune_applied_backups(backup_parent, prefix, *, keep=MAX_APPLIED_BACKUPS):
    if entry_stat(backup_parent) is None:
        return
    backups = []
    for entry in backup_parent.iterdir():
        if not entry.name.startswith(prefix):
            continue
        info = entry_stat(entry)
        if info is not None and stat.S_ISDIR(info.st_mode):
            backups.append((info.st_mtime_ns, entry.name, entry))
    backups.sort(reverse=True)
    for _, _, obsolete in backups[keep:]:
        shutil.rmtree(obsolete, ignore_errors=True)


def retire(journal, keep_preimages, *, archive_dir=None):
    if keep_preimages:
        # Retain displaced preimage inodes while keeping workspace parent spotless (archive inside ~/.sameproject).
        if archive_dir is not None:
            dest_parent = Path(archive_dir)
            dest_parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            prefix = "applied-"
            saved = dest_parent / f"{prefix}{uuid4().hex}"
            if _same_filesystem(journal, dest_parent):
                rename_new(journal, saved)
            else:
                shutil.move(str(journal), str(saved))
            sync_directory(dest_parent)
            sync_directory(journal.parent)
            prune_applied_backups(dest_parent, prefix)
            return
        prefix = f"{journal.name}.applied-"
        saved = journal.with_name(f"{prefix}{uuid4().hex}")
        rename_new(journal, saved)
        sync_directory(journal.parent)
        prune_applied_backups(journal.parent, prefix)
        return
    with TemporaryDirectory(prefix=".sync-complete-", dir=journal.parent) as temporary:
        rename_new(journal, Path(temporary) / "journal")
        sync_directory(journal.parent)


def _safe_conflict_bytes(path_or_none):
    if path_or_none is None or entry_stat(path_or_none) is None:
        return None
    info = entry_stat(path_or_none)
    if info.st_size > MAX_BYTES:
        return f"[Large binary file: {info.st_size} bytes, SHA-256: {file_digest(path_or_none)}]\n".encode("utf-8")
    return read_file(path_or_none, MAX_BYTES)


def _workspace_digest(root, path):
    target, info = destination_entry(root, path)
    if info is None:
        return None
    if target != root / path or not stat.S_ISREG(info.st_mode):
        raise ValueError(f"Workspace path is not a regular file: {path}")
    return stream_file_digest(target, MAX_BLOB_BYTES)


def recover(root, binding, project, commit, *, trash_dir=None, trash_days=TRASH_RETENTION_DAYS, journal_dir=None, allow_env=None):
    journal = journal_path(root, journal_dir=journal_dir)
    if entry_stat(journal) is None:
        legacy = journal_path(root)
        if legacy == journal or entry_stat(legacy) is None:
            return False
        journal = legacy
    record = json.loads(read_file(journal / "journal.json"))
    if record.get("mode") != "sync":
        finish_transaction(journal, root, project)
        return True
    if (record.get("binding"), record.get("project"), record.get("identity")) != (
        binding, project, list(workspace_identity(root))
    ):
        raise ValueError(f"This pending sync belongs to a different workspace binding: {journal}")
    identity = tuple(record["identity"])
    changes = [(relative_path(item["path"], portable=True, allow_env=allow_env), item) for item in record["changes"]]
    check_workspace_paths((path for path, _ in changes), portable=True, allow_env=allow_env)
    indexed = {}
    base_hash, incoming_hash = {}, {}
    for index, (path, item) in enumerate(changes):
        stem = journal / str(index)
        old = stem.with_suffix(".old")
        new = stem.with_suffix(".new")
        actual_old = file_digest(old) if item["old"] is not None and entry_stat(old) is not None else None
        actual_new = file_digest(new) if item["new"] is not None and entry_stat(new) is not None else None
        if actual_old != item["old"] or actual_new != item["new"]:
            raise ValueError(f"Pending sync checksum mismatch: {journal}")
        if item["old"] is not None:
            base_hash[path] = item["old"]
        incoming_hash[path] = item["new"]
        indexed[path] = stem

    def build_conflict_trees(extra_local=None):
        base_b, local_b, remote_b = {}, {}, {}
        for p, stem in indexed.items():
            if p in base_hash:
                data = _safe_conflict_bytes(stem.with_suffix(".old"))
                if data is not None:
                    base_b[p] = data
            if incoming_hash[p] is not None:
                data = _safe_conflict_bytes(stem.with_suffix(".new"))
                if data is not None:
                    remote_b[p] = data
            ws_target = root / p
            if entry_stat(ws_target) is not None:
                data = _safe_conflict_bytes(ws_target)
                if data is not None:
                    local_b[p] = data
        if extra_local:
            local_b.update(extra_local)
        return base_b, local_b, remote_b

    def verify_current(*, allow_before):
        current = {}
        for path in sorted(indexed):
            digest = _workspace_digest(root, path)
            if digest is not None:
                current[path] = digest
        problems = {}
        displaced = {}
        for path, stem in indexed.items():
            after = incoming_hash[path]
            before = base_hash.get(path)
            installed = current.get(path)
            backup, scratch = stem.with_suffix(".backup"), stem.with_suffix(".swap")
            for candidate in (backup, scratch):
                if entry_stat(candidate) is None:
                    continue
                cand_hash = stream_file_digest(candidate, MAX_BLOB_BYTES)
                if cand_hash not in (before, after):
                    data = _safe_conflict_bytes(candidate)
                    if data is not None:
                        displaced[path] = data
                    problems[path] = "concurrent-local-write"
            incomplete_windows_replace = (
                os.name == "nt" and installed is None and before is not None and after is not None
                and entry_stat(backup) is not None and stream_file_digest(backup, MAX_BLOB_BYTES) == before
                and entry_stat(scratch) is not None and stream_file_digest(scratch, MAX_BLOB_BYTES) == after
            )
            allowed = installed in ((before, after) if allow_before else (after,))
            if not allowed and not (allow_before and incomplete_windows_replace):
                problems[path] = "workspace-changed-during-sync"
        if problems:
            base_b, local_b, remote_b = build_conflict_trees(displaced)
            record_sync_conflicts(root, project, problems, base_b, local_b, remote_b, journal=journal)
        return current

    current = verify_current(allow_before=True)
    deleted_items = []
    for path, stem in indexed.items():
        target_hash = incoming_hash[path]
        if current.get(path) == target_hash:
            if target_hash is None and path in base_hash:
                deleted_items.append((path, stem.with_suffix(".old")))
            continue
        scratch, backup = stem.with_suffix(".swap"), stem.with_suffix(".backup")
        actual_hash = _workspace_digest(root, path)
        if actual_hash == target_hash:
            if target_hash is None and path in base_hash:
                deleted_items.append((path, stem.with_suffix(".old")))
            continue
        if target_hash is None:
            if actual_hash != base_hash.get(path):
                base_b, local_b, _ = build_conflict_trees()
                record_sync_conflicts(root, project, {path: "concurrent-local-write"}, base_b, local_b, {}, journal=journal)
            if entry_stat(backup) is None:
                rename_new(root / path, backup)
                sync_directory((root / path).parent)
                sync_directory(journal)
            deleted_items.append((path, stem.with_suffix(".old")))
            continue
        if entry_stat(backup) is not None:
            if os.name == "nt" and actual_hash is None and entry_stat(scratch) is not None:
                verify_current(allow_before=True)
                link_into_workspace(scratch, root, path, identity)
                continue
            raise ValueError(f"An interrupted file replacement needs attention: {path} ({journal})")
        if actual_hash != base_hash.get(path):
            base_b, local_b, remote_b = build_conflict_trees()
            record_sync_conflicts(root, project, {path: "concurrent-local-write"}, base_b, local_b, remote_b, journal=journal)
        if entry_stat(scratch) is None:
            checked_copy(stem.with_suffix(".new"), scratch, target_hash)
            if path in base_hash and os.name != "nt":
                info = entry_stat(root / path)
                if info is not None and stat.S_ISREG(info.st_mode):
                    os.chmod(scratch, stat.S_IMODE(info.st_mode) & 0o777)
            sync_directory(journal)
        if path not in base_hash:
            try:
                link_into_workspace(scratch, root, path, identity)
            except FileExistsError:
                if _workspace_digest(root, path) != target_hash:
                    base_b, local_b, remote_b = build_conflict_trees()
                    record_sync_conflicts(root, project, {path: "concurrent-local-write"}, base_b, local_b, remote_b, journal=journal)
        else:
            replace_preserving(scratch, backup, root, path, identity)
    verify_current(allow_before=False)
    archive_deleted_to_trash(trash_dir, deleted_items, retention_days=trash_days)
    commit(record["baseline"], record["head"])
    retire(journal, bool(base_hash), archive_dir=journal_dir)
    return True
