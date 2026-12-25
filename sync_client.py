"""Device bindings, durable outbox and continuous-sync cycles."""

from datetime import datetime, timezone
from fnmatch import fnmatch
import json
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from handoff import (
    canonical_manifest, check_version, check_workspace_paths, file_digest, id_string, relative_path, slug,
    update_manifest, validate_manifest,
)
from sync_merge import checksum, merge_trees, record_sync_conflicts
from sync_transport import (
    MAX_BYTES, MAX_FILES, HeadAdvanced, RemoteUnavailable, SyncRemote, list_remote_projects, pack_bundle, server_origin,
)
from sync_workspace import (
    MAX_WORKSPACE_BYTES, journal_path, prepare, read_file, read_workspace, recover, sync_write,
)
from workspace_fs import entry_stat, rename_new, sync_directory, workspace_lock, workspace_path
from workspace_merge import MergeConflict, destination_entry, workspace_identity


IGNORED_DIRS = {"node_modules", "__pycache__", "venv", ".venv"}
IGNORED_FILES = {"thumbs.db", "desktop.ini"}
IGNORE_FILENAME = ".sameprojectignore"


def now():
    return datetime.now(timezone.utc).isoformat()


def private_directory(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = entry_stat(path)
    if info is None or not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"Invalid sync state directory: {path}")


def write_json(path, record):
    with TemporaryDirectory(prefix=".state-", dir=path.parent) as temporary:
        staged = Path(temporary) / "record"
        sync_write(staged, json.dumps(record, ensure_ascii=False).encode("utf-8"))
        entry_stat(path)
        os.replace(staged, path)
        sync_directory(path.parent)


def read_json(path):
    record = json.loads(read_file(path))
    if not isinstance(record, dict):
        raise ValueError(f"Invalid sync state: {path}")
    return record


def normalize_dir_spec(value):
    cleaned = value.strip()
    if cleaned in {".", "./"}:
        return "."
    cleaned = cleaned.rstrip("/")
    rel = relative_path(cleaned, portable=True)
    check_workspace_paths([rel], portable=True)
    if any(part.casefold() in {".agents", ".obsidian"} or part.startswith(".") for part in rel.parts):
        raise ValueError(f"Excluded from continuous sync directory tracking: {value}")
    return rel.as_posix()


def parse_ignore_lines(lines):
    patterns = []
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        patterns.append(line.replace("\\", "/"))
    return patterns


def matches_ignore(rel_posix, parts, patterns, *, is_dir=False):
    for pattern in patterns:
        dir_only = pattern.endswith("/")
        trimmed = pattern.rstrip("/")
        if not trimmed:
            continue
        if dir_only:
            if is_dir and (rel_posix == trimmed or fnmatch(rel_posix, trimmed) or fnmatch(parts[-1], trimmed)):
                return True
            if rel_posix.startswith(trimmed + "/") or any(fnmatch(part, trimmed) for part in parts[:-1]):
                return True
            continue
        if "/" in trimmed:
            normalized = trimmed.lstrip("/")
            if fnmatch(rel_posix, normalized) or rel_posix == normalized or rel_posix.startswith(normalized + "/"):
                return True
        else:
            if fnmatch(parts[-1], trimmed) or any(fnmatch(part, trimmed) for part in parts):
                return True
    return False


def register(args):
    state_root = workspace_path(args.state.expanduser())
    workstation = workspace_path(args.workspace.expanduser())
    workstation_id = workspace_identity(workstation)
    project = slug(args.project)
    raw_files = getattr(args, "file", None) or []
    raw_dirs = getattr(args, "dir", None) or []
    track_all = bool(getattr(args, "all", False))
    ignore = parse_ignore_lines(getattr(args, "ignore", None) or [])

    paths = [relative_path(path, portable=True) for path in raw_files]
    if paths:
        check_workspace_paths(paths, portable=True)
    if (len(paths) > MAX_FILES or any(
        part.casefold() in {".agents", ".obsidian"} for path in paths for part in path.parts
    )):
        raise ValueError("Choose a supported set of project files for continuous sync.")

    dirs = ["."] if track_all else sorted({normalize_dir_spec(item) for item in raw_dirs})
    if "." in dirs:
        dirs = ["."]
    if not paths and not dirs:
        raise ValueError("Specify --all, --dir, or at least one --file.")

    origin = server_origin(args.server or os.environ.get("SAMEPROJECT_SERVER", ""), args.allow_http)
    if state_root.is_relative_to(workstation) or workstation.is_relative_to(state_root):
        raise ValueError("Keep the sync state directory and workspace separate.")
    private_directory(state_root)
    projects = state_root / "projects"
    private_directory(projects)
    mode = "dirs" if dirs else "files"
    binding = {
        "binding": uuid4().hex, "project": project, "workspace": str(workstation), "server": origin,
        "allow_http": args.allow_http, "mode": mode, "dirs": dirs, "ignore": ignore,
        "paths": [path.as_posix() for path in paths],
    }
    with workspace_lock(projects):
        directory = projects / project
        if entry_stat(directory) is not None:
            raise ValueError("The project is already registered in this state directory.")
        for existing in projects.iterdir():
            if existing.name.startswith("."):
                continue
            existing_workspace = Path(read_json(existing / "binding.json")["workspace"])
            same_workspace = str(existing_workspace) == str(workstation)
            if not same_workspace:
                try:
                    same_workspace = workspace_identity(existing_workspace) == workstation_id
                except (OSError, ValueError):
                    same_workspace = False
            if same_workspace:
                raise ValueError("The workspace is already registered to another project.")
        device = state_root / "device.json"
        if entry_stat(device) is None:
            write_json(device, {"device_id": uuid4().hex})
        with TemporaryDirectory(prefix=".register-", dir=projects) as temporary:
            stage = Path(temporary)
            write_json(stage / "binding.json", binding)
            write_json(stage / "state.json", {"observed": {}, "queue": [], "head": None})
            for name in ("content", "outbox", "conflicts"):
                private_directory(stage / name)
            sync_directory(stage)
            rename_new(stage, directory)
            sync_directory(projects)
    return {"status": "registered", "project": project, "workspace": str(workstation), "mode": mode}


def join(args):
    workstation = args.workspace.expanduser()
    workstation.mkdir(parents=True, exist_ok=True)
    if not (getattr(args, "file", None) or getattr(args, "dir", None)):
        args.all = True
    register(args)
    return SyncClient(args).sync()


def list_registered(args):
    state_root = workspace_path(args.state.expanduser())
    projects_dir = state_root / "projects"
    if entry_stat(projects_dir) is None:
        return {"projects": []}
    items = []
    for entry in sorted(projects_dir.iterdir()):
        if entry.name.startswith(".") or not entry.is_dir():
            continue
        binding = read_json(entry / "binding.json")
        state = read_json(entry / "state.json")
        items.append({
            "project": binding["project"],
            "workspace": binding["workspace"],
            "server": binding["server"],
            "mode": binding.get("mode", "files"),
            "head": state.get("head"),
            "queued": len(state.get("queue", [])),
            "last_success": state.get("last_success"),
            "error": state.get("error"),
        })
    return {"projects": items}


def remote_projects(args):
    origin = server_origin(args.server or os.environ.get("SAMEPROJECT_SERVER", ""), args.allow_http)
    return {"server": origin, "projects": list_remote_projects(origin, args.allow_http)}


class SyncClient:
    def __init__(self, args):
        self.project = slug(args.project)
        root = workspace_path(args.state.expanduser())
        self.directory = root / "projects" / self.project
        entry_stat(root)
        entry_stat(root / "projects")
        if entry_stat(self.directory) is None:
            raise ValueError(f"No registered sync workspace for {self.project}.")
        binding = read_json(self.directory / "binding.json")
        if binding.get("project") != self.project:
            raise ValueError("The local sync binding belongs to a different project.")
        self.binding = id_string(binding["binding"])
        self.device = id_string(read_json(root / "device.json")["device_id"])
        self.workspace = workspace_path(Path(binding["workspace"]))
        self.static_paths = {relative_path(path, portable=True) for path in binding.get("paths", [])}
        if self.static_paths:
            check_workspace_paths(self.static_paths, portable=True)
        self.dirs = [normalize_dir_spec(item) for item in binding.get("dirs", [])]
        self.mode = binding.get("mode", "dirs" if self.dirs else "files")
        self.ignore = parse_ignore_lines(binding.get("ignore", []))
        self.paths = set(self.static_paths)
        self.server = binding["server"]
        self.allow_http = binding["allow_http"]
        self.remote = SyncRemote(self)
        self.content = self.directory / "content"
        self.outbox = self.directory / "outbox"
        self.conflicts = self.directory / "conflicts"
        entry_stat(self.content)
        entry_stat(self.outbox)
        private_directory(self.conflicts)
        self.state = {}

    def ignore_patterns(self):
        patterns = list(self.ignore)
        ignore_file = self.workspace / IGNORE_FILENAME
        info = entry_stat(ignore_file)
        if info is not None and stat.S_ISREG(info.st_mode):
            data = read_file(ignore_file, 64 * 1024).decode("utf-8", errors="replace")
            patterns.extend(parse_ignore_lines(data.splitlines()))
        return patterns

    def path_in_scope(self, relative, patterns=None):
        if relative in self.static_paths:
            return True
        if self.mode != "dirs":
            return False
        parts = relative.parts
        if any(part.startswith(".") or part.casefold() in IGNORED_DIRS for part in parts):
            return False
        if parts[-1].casefold() in IGNORED_FILES:
            return False
        try:
            checked = relative_path(relative.as_posix(), portable=True)
            check_workspace_paths([checked], portable=True)
        except ValueError:
            return False
        if any(part.casefold() in {".agents", ".obsidian"} for part in parts):
            return False
        if patterns is None:
            patterns = self.ignore_patterns()
        if matches_ignore(relative.as_posix(), parts, patterns):
            return False
        for directory in self.dirs:
            if directory == ".":
                return True
            prefix = tuple(directory.split("/"))
            if parts[:len(prefix)] == prefix and len(parts) > len(prefix):
                return True
        return False

    def discover_local_paths(self, patterns=None):
        if self.mode != "dirs":
            return set()
        if patterns is None:
            patterns = self.ignore_patterns()
        discovered = set()
        for directory in self.dirs:
            base = self.workspace if directory == "." else self.workspace / directory
            info = entry_stat(base)
            if info is None or not stat.S_ISDIR(info.st_mode):
                continue
            for current_root, dirnames, filenames in os.walk(base, followlinks=False):
                current_path = Path(current_root)
                kept_dirs = []
                for name in sorted(dirnames):
                    if name.startswith(".") or name.casefold() in IGNORED_DIRS:
                        continue
                    candidate = current_path / name
                    try:
                        sub_info = entry_stat(candidate)
                    except ValueError:
                        continue
                    if sub_info is None or not stat.S_ISDIR(sub_info.st_mode):
                        continue
                    rel_posix = candidate.relative_to(self.workspace).as_posix()
                    try:
                        rel_dir = relative_path(rel_posix, portable=True)
                    except ValueError:
                        continue
                    if matches_ignore(rel_posix, rel_dir.parts, patterns, is_dir=True):
                        continue
                    kept_dirs.append(name)
                dirnames[:] = kept_dirs
                for filename in sorted(filenames):
                    if filename.startswith(".") or filename.casefold() in IGNORED_FILES:
                        continue
                    candidate = current_path / filename
                    try:
                        file_info = entry_stat(candidate)
                    except ValueError:
                        continue
                    if file_info is None or not stat.S_ISREG(file_info.st_mode):
                        continue
                    rel_posix = candidate.relative_to(self.workspace).as_posix()
                    try:
                        rel = relative_path(rel_posix, portable=True)
                    except ValueError:
                        continue
                    if self.path_in_scope(rel, patterns):
                        discovered.add(rel)
        if discovered:
            check_workspace_paths(discovered, portable=True)
        if len(discovered | self.static_paths) > MAX_FILES:
            raise ValueError(f"Workspace exceeds the {MAX_FILES} tracked file limit. Narrow --dir or add {IGNORE_FILENAME}.")
        return discovered

    def tracked_paths(self, *, extra_remote=None):
        if self.mode != "dirs":
            return set(self.static_paths)
        patterns = self.ignore_patterns()
        result = set(self.static_paths) | self.discover_local_paths(patterns)
        for name in self.state.get("observed", {}):
            result.add(relative_path(name, portable=True))
        if extra_remote:
            for relative in extra_remote:
                if self.path_in_scope(relative, patterns):
                    result.add(relative)
        if result:
            check_workspace_paths(result, portable=True)
        if len(result) > MAX_FILES:
            raise ValueError(f"Workspace exceeds the {MAX_FILES} tracked file limit.")
        return result

    def stat_signature(self):
        state = read_json(self.directory / "state.json")
        if self.mode == "dirs":
            patterns = self.ignore_patterns()
            paths = set(self.static_paths) | self.discover_local_paths(patterns)
            for name in state.get("observed", {}):
                paths.add(relative_path(name, portable=True))
        else:
            paths = set(self.static_paths)
        signature = {}
        now_ns = time.time_ns()
        for relative in sorted(paths):
            target, info = destination_entry(self.workspace, relative)
            if info is None:
                continue
            if target != self.workspace / relative or not stat.S_ISREG(info.st_mode):
                raise ValueError(f"Workspace path is not a regular file: {relative}")
            # Guard against coarse filesystem mtime ticks (e.g. rapid edits within 50ms).
            fresh = abs(now_ns - info.st_mtime_ns) < 50_000_000
            digest = file_digest(target) if fresh else None
            signature[relative] = (info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino, digest)
        return signature

    def status(self):
        state = read_json(self.directory / "state.json")
        return {
            "status": "paused" if state.get("error") else "ready",
            "project": self.project, "workspace": str(self.workspace), "mode": self.mode,
            "head": state.get("head"), "queued": len(state["queue"]), "last_success": state.get("last_success"),
            "error": state.get("error"), "conflict_directory": state.get("conflict_directory"),
            "pending_journal": str(journal_path(self.workspace)) if journal_path(self.workspace).is_dir() else None,
        }

    def save_state(self):
        write_json(self.directory / "state.json", self.state)

    def blob(self, digest):
        if not isinstance(digest, str) or len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            raise ValueError("Invalid local content hash.")
        return self.content / digest

    def remember(self, tree):
        result = {}
        for relative, content in sorted(tree.items()):
            digest = checksum(content)
            target = self.blob(digest)
            if entry_stat(target) is None:
                with TemporaryDirectory(prefix=".blob-", dir=self.content) as temporary:
                    staged = Path(temporary) / "content"
                    sync_write(staged, content)
                    try:
                        os.link(staged, target)
                        sync_directory(self.content)
                    except FileExistsError:
                        pass
            if file_digest(target) != digest:
                raise ValueError(f"Stored file failed SHA-256 verification: {relative}")
            result[relative.as_posix()] = digest
        return result

    def tree(self, snapshot):
        remaining = MAX_WORKSPACE_BYTES
        result = {}
        for name, digest in snapshot.items():
            relative = relative_path(name, portable=True)
            data = read_file(self.blob(digest), min(MAX_BYTES, remaining))
            remaining -= len(data)
            if checksum(data) != digest:
                raise ValueError(f"Stored file failed SHA-256 verification: {relative}")
            result[relative] = data
        return result

    def capture(self):
        paths = self.tracked_paths()
        workspace = read_workspace(self.workspace, paths)
        before = self.state["observed"]
        after = {relative.as_posix(): checksum(data) for relative, data in workspace.items()}
        if before != after:
            self.remember(workspace)
            self.state["queue"].append({"before": before, "after": after, "attempt": None})
            self.state["observed"] = after
            self.save_state()
        return workspace

    def _remote_tree_zip(self, head):
        with self.remote.snapshot(head) as files:
            remaining = MAX_WORKSPACE_BYTES
            result = {}
            for relative, path in files:
                data = read_file(path, min(MAX_BYTES, remaining))
                remaining -= len(data)
                result[relative] = data
            return result

    def remote_tree(self, head):
        if head is None:
            return {}
        fetched = self.remote.manifest(head)
        if fetched is None:
            return self._remote_tree_zip(head)
        _, files = fetched
        remaining = MAX_WORKSPACE_BYTES
        result = {}
        for relative, digest in files:
            target = self.blob(digest)
            if entry_stat(target) is None:
                with TemporaryDirectory(prefix=".dl-", dir=self.content) as temporary:
                    staged = Path(temporary) / "blob"
                    if not self.remote.download_blob(digest, staged):
                        return self._remote_tree_zip(head)
                    try:
                        os.link(staged, target)
                        sync_directory(self.content)
                    except FileExistsError:
                        pass
            data = read_file(target, min(MAX_BYTES, remaining))
            remaining -= len(data)
            if checksum(data) != digest:
                raise ValueError(f"Stored blob failed SHA-256 verification: {relative}")
            result[relative] = data
        return result

    def project_files(self, tree):
        if self.mode != "dirs":
            return {path: tree[path] for path in self.static_paths if path in tree}
        patterns = self.ignore_patterns()
        observed = {relative_path(name, portable=True) for name in self.state.get("observed", {})}
        return {
            path: data for path, data in tree.items()
            if path in observed or self.path_in_scope(path, patterns)
        }

    def upload_missing_blobs(self, digests):
        missing = self.remote.missing_blobs(digests)
        if missing is None:
            return False
        for digest in missing:
            self.remote.upload_blob(digest, self.blob(digest))
        return True

    def prepare_attempt(self, item, manifest, tree):
        identity = manifest["request_id"]
        directory = self.outbox / identity
        snapshot = self.remember(tree)
        use_blobs = self.upload_missing_blobs(snapshot.values())
        with TemporaryDirectory(prefix=".pack-", dir=self.outbox) as temporary:
            stage = Path(temporary)
            if use_blobs:
                payload = stage / "commit.json"
                sync_write(payload, canonical_manifest(manifest))
                metadata = {"mode": "blobs", "manifest": manifest, "bundle_sha256": file_digest(payload)}
            else:
                entries = [(relative_path(name), self.blob(digest), digest) for name, digest in snapshot.items()]
                archive = stage / "update.zip"
                pack_bundle(archive, manifest, entries)
                with archive.open("rb+") as file:
                    os.fsync(file.fileno())
                metadata = {"mode": "zip", "manifest": manifest, "bundle_sha256": file_digest(archive)}
            sync_write(stage / "manifest.json", json.dumps(metadata, ensure_ascii=False).encode("utf-8"))
            sync_directory(stage)
            rename_new(stage, directory)
            sync_directory(self.outbox)
        item["attempt"] = identity
        self.save_state()

    def send_attempt(self, item):
        identity = id_string(item["attempt"])
        directory = self.outbox / identity
        entry_stat(directory)
        metadata = read_json(directory / "manifest.json")
        manifest = metadata["manifest"]
        validate_manifest(manifest, self.project, manifest.get("version"), format=2)
        if manifest["request_id"] != identity or manifest["device_id"] != self.device:
            raise ValueError("Pending request does not match its project binding.")
        if metadata.get("mode") == "blobs":
            payload = directory / "commit.json"
            if file_digest(payload) != metadata["bundle_sha256"]:
                raise ValueError("The pending commit failed SHA-256 verification.")
            self.upload_missing_blobs([entry["sha256"] for entry in manifest["files"]])
            self.remote.publish(payload, manifest)
            return
        archive = directory / "update.zip"
        if file_digest(archive) != metadata["bundle_sha256"]:
            raise ValueError("The pending ZIP failed SHA-256 verification.")
        self.remote.publish(archive, manifest)

    def discard_attempt(self, identity):
        if identity is not None:
            archive = self.outbox / id_string(identity)
            if entry_stat(archive) is not None:
                with TemporaryDirectory(prefix=".sent-", dir=self.outbox) as temporary:
                    rename_new(archive, Path(temporary) / "attempt")
                    sync_directory(self.outbox)

    def drain(self):
        while self.state["queue"]:
            item = self.state["queue"][0]
            # Retry prepared byte-for-byte even if the head has changed since a lost reply.
            for _ in range(5):
                if item["attempt"] is None:
                    head = self.remote.head()
                    remote = self.remote_tree(head)
                    base, changed = self.tree(item["before"]), self.tree(item["after"])
                    remote_selection = self.project_files(remote)
                    merged, conflicts = merge_trees(base, changed, remote_selection)
                    if conflicts:
                        record_sync_conflicts(
                            self.workspace, self.project, conflicts, base, changed, remote_selection,
                            head=head["version"] if head else None, conflict_root=self.conflicts,
                        )
                    desired = {**remote, **merged}
                    if desired == remote:
                        break
                    entries = [(path, None, checksum(data)) for path, data in desired.items()]
                    manifest = update_manifest(self.project, self.device, head["version"] if head else None,
                                               uuid4().hex, entries)
                    validate_manifest(manifest, self.project, manifest["version"], format=2)
                    self.prepare_attempt(item, manifest, desired)
                try:
                    self.send_attempt(item)
                except HeadAdvanced:
                    stale = item["attempt"]
                    item["attempt"] = None
                    self.save_state()
                    self.discard_attempt(stale)
                    continue
                break
            else:
                raise RemoteUnavailable("The project head advanced repeatedly. Pending updates were kept.")
            self.state["queue"].pop(0)
            self.save_state()
            self.discard_attempt(item["attempt"])

    def apply(self, baseline, head):
        self.state["observed"] = baseline
        self.state["head"] = head
        self.save_state()

    def resolve(self, against, paths):
        chosen = {relative_path(path, portable=True) for path in paths}
        check_version(against)
        with workspace_lock(self.workspace):
            self.state = read_json(self.directory / "state.json")
            if entry_stat(journal_path(self.workspace)) is not None:
                raise ValueError("Complete the pending workspace journal before resolving an outbound conflict.")
            queue = self.state["queue"]
            if not queue or queue[0]["attempt"] is not None:
                raise ValueError("Resolve requires a conflicting local queue with no unconfirmed upload.")
            head = self.remote.head()
            if head is None or head["version"] != against:
                raise ValueError("The server head changed. Run sync to inspect the current conflict first.")
            base = self.tree(queue[0]["before"])
            first_after = self.tree(queue[0]["after"])
            remote = self.project_files(self.remote_tree(head))
            all_paths = self.tracked_paths(extra_remote=remote) | chosen
            actual = read_workspace(self.workspace, all_paths)
            queued = self.tree(queue[-1]["after"])
            _, blocking_conflicts = merge_trees(base, first_after, remote)
            _, net_conflicts = merge_trees(base, queued, remote)
            conflicts = set(blocking_conflicts) | set(net_conflicts)
            if chosen != conflicts or not chosen or not chosen.issubset(actual):
                raise ValueError("Provide --file for each conflicting path, with resolved contents in the workspace.")
            if any(actual.get(path) != queued.get(path) for path in all_paths - chosen):
                raise ValueError("Other workspace files changed. Run sync to record those edits before resolving.")
            merged, unresolved = merge_trees(base, {**queued, **{path: actual[path] for path in chosen}}, remote)
            if not set(unresolved).issubset(chosen):
                raise ValueError("Additional conflicts must be reviewed before resolving.")
            merged.update({path: actual[path] for path in chosen})
            # Retain all earlier queue entries and immutable content for manual recovery.
            write_json(self.outbox / f"resolution-{uuid4().hex}.json", {"against": against, "queue": queue})
            self.state["queue"] = [{"before": self.remember(remote), "after": self.remember(merged), "attempt": None}]
            self.state["observed"] = self.remember(actual)
            self.save_state()
        return self.sync()

    def sync(self):
        with workspace_lock(self.workspace):
            self.state = read_json(self.directory / "state.json")
            try:
                recovered = recover(self.workspace, self.binding, self.project, self.apply)
                self.capture()
                self.drain()
                head = self.remote.head()
                version = head["version"] if head else None
                remote = self.project_files(self.remote_tree(head))
                base = self.tree(self.state["observed"])
                active = self.tracked_paths(extra_remote=remote)
                local = read_workspace(self.workspace, active)
                desired, conflicts = merge_trees(base, local, remote)
                if conflicts:
                    if local != base:
                        after = self.remember(local)
                        self.state["queue"].append({"before": self.state["observed"], "after": after, "attempt": None})
                        self.state["observed"] = after
                        self.save_state()
                    record_sync_conflicts(
                        self.workspace, self.project, conflicts, base, local, remote,
                        head=version, conflict_root=self.conflicts,
                    )
                baseline = self.remember(remote)
                if desired != local:
                    prepare(self.workspace, self.binding, self.project, local, desired, baseline, version)
                    recover(self.workspace, self.binding, self.project, self.apply)
                else:
                    self.apply(baseline, version)
                self.capture()
                if self.state["queue"]:
                    raise RemoteUnavailable("New local edits were saved while syncing. Another pass is pending.")
            except (MergeConflict, RemoteUnavailable, OSError, ValueError) as error:
                self.state["error"] = str(error)
                if isinstance(error, MergeConflict):
                    self.state["conflict_directory"] = error.report.get("conflict_directory")
                self.save_state()
                raise
            self.state.pop("error", None)
            self.state.pop("conflict_directory", None)
            self.state["last_success"] = now()
            self.save_state()
            return {**self.status(), "status": "synced", "recovered": recovered}
