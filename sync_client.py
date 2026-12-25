"""Device bindings, durable outbox and continuous-sync cycles."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from uuid import uuid4

from handoff import (
    check_version, check_workspace_paths, file_digest, id_string, relative_path, slug, update_manifest, validate_manifest,
)
from sync_merge import checksum, merge_trees, record_sync_conflicts
from sync_transport import MAX_BYTES, MAX_FILES, HeadAdvanced, RemoteUnavailable, SyncRemote, pack_bundle, server_origin
from sync_workspace import journal_path, prepare, read_file, read_workspace, recover, sync_write
from workspace_fs import entry_stat, rename_new, sync_directory, workspace_lock, workspace_path
from workspace_merge import MergeConflict, workspace_identity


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


def register(args):
    state_root = workspace_path(args.state.expanduser())
    workstation = workspace_path(args.workspace.expanduser())
    workstation_id = workspace_identity(workstation)
    project = slug(args.project)
    paths = [relative_path(path, portable=True) for path in args.file]
    check_workspace_paths(paths, portable=True)
    if (len(paths) > MAX_FILES or any(
        part.casefold() in {".agents", ".obsidian"} for path in paths for part in path.parts
    )):
        raise ValueError("Choose a supported set of project files for continuous sync.")
    origin = server_origin(args.server or os.environ.get("SAMEPROJECT_SERVER", ""), args.allow_http)
    if state_root.is_relative_to(workstation) or workstation.is_relative_to(state_root):
        raise ValueError("Keep the sync state directory and workspace separate.")
    private_directory(state_root)
    projects = state_root / "projects"
    private_directory(projects)
    binding = {
        "binding": uuid4().hex, "project": project, "workspace": str(workstation), "server": origin,
        "allow_http": args.allow_http, "paths": [path.as_posix() for path in paths],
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
            for name in ("content", "outbox"):
                private_directory(stage / name)
            sync_directory(stage)
            rename_new(stage, directory)
            sync_directory(projects)
    return {"status": "registered", "project": project, "workspace": str(workstation)}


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
        self.paths = {relative_path(path, portable=True) for path in binding["paths"]}
        check_workspace_paths(self.paths, portable=True)
        self.server = binding["server"]
        self.allow_http = binding["allow_http"]
        self.remote = SyncRemote(self)
        self.content = self.directory / "content"
        self.outbox = self.directory / "outbox"
        entry_stat(self.content)
        entry_stat(self.outbox)
        self.state = {}

    def status(self):
        state = read_json(self.directory / "state.json")
        return {
            "status": "paused" if state.get("error") else "ready",
            "project": self.project, "workspace": str(self.workspace), "head": state.get("head"),
            "queued": len(state["queue"]), "last_success": state.get("last_success"),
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
                    os.link(staged, target)
                    sync_directory(self.content)
            if file_digest(target) != digest:
                raise ValueError(f"Stored file failed SHA-256 verification: {relative}")
            result[relative.as_posix()] = digest
        return result

    def tree(self, snapshot):
        remaining = MAX_BYTES
        result = {}
        for name, digest in snapshot.items():
            relative = relative_path(name, portable=True)
            data = read_file(self.blob(digest), remaining)
            remaining -= len(data)
            if checksum(data) != digest:
                raise ValueError(f"Stored file failed SHA-256 verification: {relative}")
            result[relative] = data
        return result

    def capture(self):
        workspace = read_workspace(self.workspace, self.paths)
        before = self.state["observed"]
        after = {relative.as_posix(): checksum(data) for relative, data in workspace.items()}
        if before != after:
            self.remember(workspace)
            self.state["queue"].append({"before": before, "after": after, "attempt": None})
            self.state["observed"] = after
            self.save_state()
        return workspace

    def remote_tree(self, head):
        if head is None:
            return {}
        with self.remote.snapshot(head) as files:
            remaining = MAX_BYTES
            result = {}
            for relative, path in files:
                data = read_file(path, remaining)
                remaining -= len(data)
                result[relative] = data
            return result

    def project_files(self, tree):
        return {path: tree[path] for path in self.paths if path in tree}

    def prepare_attempt(self, item, manifest, tree):
        identity = manifest["request_id"]
        directory = self.outbox / identity
        snapshot = self.remember(tree)
        entries = [(relative_path(name), self.blob(digest), digest) for name, digest in snapshot.items()]
        with TemporaryDirectory(prefix=".pack-", dir=self.outbox) as temporary:
            stage = Path(temporary)
            archive = stage / "update.zip"
            pack_bundle(archive, manifest, entries)
            with archive.open("rb+") as file:
                os.fsync(file.fileno())
            metadata = {"manifest": manifest, "bundle_sha256": file_digest(archive)}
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
                        record_sync_conflicts(self.workspace, self.project, conflicts, base, changed, remote_selection,
                                              head=head["version"] if head else None)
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
            actual = read_workspace(self.workspace, self.paths)
            queued = self.tree(queue[-1]["after"])
            remote = self.project_files(self.remote_tree(head))
            _, blocking_conflicts = merge_trees(base, first_after, remote)
            _, net_conflicts = merge_trees(base, queued, remote)
            conflicts = set(blocking_conflicts) | set(net_conflicts)
            if chosen != conflicts or not chosen or not chosen.issubset(actual):
                raise ValueError("Provide --file for each conflicting path, with resolved contents in the workspace.")
            if any(actual.get(path) != queued.get(path) for path in self.paths - chosen):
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
                local = read_workspace(self.workspace, self.paths)
                desired, conflicts = merge_trees(base, local, remote)
                if conflicts:
                    if local != base:
                        after = self.remember(local)
                        self.state["queue"].append({"before": self.state["observed"], "after": after, "attempt": None})
                        self.state["observed"] = after
                        self.save_state()
                    record_sync_conflicts(self.workspace, self.project, conflicts, base, local, remote, head=version)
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
