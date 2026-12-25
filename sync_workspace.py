"""Crash-recoverable file application for continuous sync."""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import stat
from tempfile import TemporaryDirectory
from uuid import uuid4

from handoff import check_workspace_paths, relative_path
from sync_merge import checksum, record_sync_conflicts
from sync_transport import MAX_BYTES
from workspace_fs import entry_stat, link_into_workspace, open_regular_file, rename_new, replace_preserving, sync_directory
from workspace_merge import checked_copy, destination_entry, finish_transaction, workspace_identity


MAX_APPLIED_BACKUPS = 5
MAX_WORKSPACE_BYTES = 512 * 1024 * 1024
TRASH_RETENTION_DAYS = int(os.environ.get("SAMEPROJECT_TRASH_DAYS", "30"))


class WorkspaceBusy(OSError):
    pass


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


def journal_path(root):
    return root.with_name(f".{root.name}.sameproject-merge")


def sync_write(path, data):
    with path.open("xb") as output:
        output.write(data)
        output.flush()
        os.fsync(output.fileno())


def prepare(root, binding, project, previous, desired, baseline, head):
    journal = journal_path(root)
    with TemporaryDirectory(prefix=".sync-prepare-", dir=root.parent) as temporary:
        stage = Path(temporary)
        changes = []
        for path in sorted(previous.keys() | desired.keys()):
            original = previous.get(path)
            content = desired.get(path)
            if original == content:
                continue
            index = str(len(changes))
            expected, new = checksum(original), checksum(content)
            if original is not None:
                sync_write(stage / f"{index}.old", original)
            if content is not None:
                sync_write(stage / f"{index}.new", content)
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
        sync_write(target, content)
    prune_trash(trash_dir, retention_days=retention_days)


def prune_applied_backups(journal, *, keep=MAX_APPLIED_BACKUPS):
    prefix = f"{journal.name}.applied-"
    backups = []
    for entry in journal.parent.iterdir():
        if not entry.name.startswith(prefix):
            continue
        info = entry_stat(entry)
        if info is not None and stat.S_ISDIR(info.st_mode):
            backups.append((info.st_mtime_ns, entry.name, entry))
    backups.sort(reverse=True)
    for _, _, obsolete in backups[keep:]:
        shutil.rmtree(obsolete, ignore_errors=True)


def retire(journal, keep_preimages):
    if keep_preimages:
        # An editor can still hold an open descriptor to a displaced file.
        # Retain that inode after completion so later writes also remain recoverable,
        # while capping historical preimage directories to prevent unbounded growth.
        saved = journal.with_name(f"{journal.name}.applied-{uuid4().hex}")
        rename_new(journal, saved)
        sync_directory(journal.parent)
        prune_applied_backups(journal)
        return
    with TemporaryDirectory(prefix=".sync-complete-", dir=journal.parent) as temporary:
        rename_new(journal, Path(temporary) / "journal")
        sync_directory(journal.parent)


def recover(root, binding, project, commit, *, trash_dir=None, trash_days=TRASH_RETENTION_DAYS):
    journal = journal_path(root)
    if entry_stat(journal) is None:
        return False
    record = json.loads(read_file(journal / "journal.json"))
    if record.get("mode") != "sync":
        finish_transaction(journal, root, project)
        return True
    if (record.get("binding"), record.get("project"), record.get("identity")) != (
        binding, project, list(workspace_identity(root))
    ):
        raise ValueError(f"This pending sync belongs to a different workspace binding: {journal}")
    identity = tuple(record["identity"])
    changes = [(relative_path(item["path"], portable=True), item) for item in record["changes"]]
    check_workspace_paths((path for path, _ in changes), portable=True)
    indexed = {}
    base, incoming = {}, {}
    for index, (path, item) in enumerate(changes):
        stem = journal / str(index)
        old = stem.with_suffix(".old")
        new = stem.with_suffix(".new")
        if item["old"] is not None:
            base[path] = read_file(old)
        if item["new"] is not None:
            incoming[path] = read_file(new)
        else:
            incoming[path] = None
        if checksum(base.get(path)) != item["old"] or checksum(incoming[path]) != item["new"]:
            raise ValueError(f"Pending sync checksum mismatch: {journal}")
        indexed[path] = stem

    def verify_current(*, allow_before):
        current = read_workspace(root, indexed)
        problems = {}
        displaced = {}
        for path, stem in indexed.items():
            after = incoming[path]
            before = base.get(path)
            installed = current.get(path)
            backup, scratch = stem.with_suffix(".backup"), stem.with_suffix(".swap")
            for candidate in (backup, scratch):
                if entry_stat(candidate) is None:
                    continue
                content = read_file(candidate)
                if content not in (before, after):
                    displaced[path] = content
                    problems[path] = "concurrent-local-write"
            incomplete_windows_replace = (
                os.name == "nt" and installed is None and before is not None and after is not None
                and entry_stat(backup) is not None and read_file(backup) == before
                and entry_stat(scratch) is not None and read_file(scratch) == after
            )
            allowed = installed in ((before, after) if allow_before else (after,))
            if not allowed and not (allow_before and incomplete_windows_replace):
                problems[path] = "workspace-changed-during-sync"
        if problems:
            # An editor may have won before or after the exchange. Keep the captured
            # preimage in the journal even when a third version now occupies the target.
            remote_clean = {p: v for p, v in incoming.items() if v is not None}
            record_sync_conflicts(root, project, problems, base, {**current, **displaced}, remote_clean,
                                  journal=journal)
        return current

    current = verify_current(allow_before=True)
    deleted_items = []
    for path, stem in indexed.items():
        target_content = incoming[path]
        if current.get(path) == target_content:
            if target_content is None and path in base:
                deleted_items.append((path, base[path]))
            continue
        scratch, backup = stem.with_suffix(".swap"), stem.with_suffix(".backup")
        actual = read_workspace(root, (path,)).get(path)
        if actual == target_content:
            if target_content is None and path in base:
                deleted_items.append((path, base[path]))
            continue
        if target_content is None:
            # Safe deletion: move displaced local file into journal backup, then archive into 30-day trash.
            if actual != base.get(path):
                record_sync_conflicts(root, project, {path: "concurrent-local-write"}, base,
                                      {path: actual} if actual is not None else {}, {}, journal=journal)
            if entry_stat(backup) is None:
                rename_new(root / path, backup)
                sync_directory((root / path).parent)
                sync_directory(journal)
            deleted_items.append((path, base[path]))
            continue
        if entry_stat(backup) is not None:
            if os.name == "nt" and actual is None and entry_stat(scratch) is not None:
                verify_current(allow_before=True)
                link_into_workspace(scratch, root, path, identity)
                continue
            raise ValueError(f"An interrupted file replacement needs attention: {path} ({journal})")
        if actual != base.get(path):
            record_sync_conflicts(root, project, {path: "concurrent-local-write"}, base,
                                  {path: actual} if actual is not None else {},
                                  {p: v for p, v in incoming.items() if v is not None}, journal=journal)
        if entry_stat(scratch) is None:
            checked_copy(stem.with_suffix(".new"), scratch, checksum(target_content))
            if path in base and os.name != "nt":
                info = entry_stat(root / path)
                if info is not None and stat.S_ISREG(info.st_mode):
                    os.chmod(scratch, stat.S_IMODE(info.st_mode) & 0o777)
            sync_directory(journal)
        if path not in base:
            try:
                link_into_workspace(scratch, root, path, identity)
            except FileExistsError:
                changed = read_workspace(root, (path,))
                if changed.get(path) != target_content:
                    record_sync_conflicts(root, project, {path: "concurrent-local-write"}, base,
                                          changed, {p: v for p, v in incoming.items() if v is not None}, journal=journal)
        else:
            replace_preserving(scratch, backup, root, path, identity)
    verify_current(allow_before=False)
    archive_deleted_to_trash(trash_dir, deleted_items, retention_days=trash_days)
    commit(record["baseline"], record["head"])
    retire(journal, bool(base))
    return True
