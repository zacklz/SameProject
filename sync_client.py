"""Device bindings, durable outbox and continuous-sync cycles."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from fnmatch import fnmatch
from getpass import getpass
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import stat
import sys
from tempfile import TemporaryDirectory
import time
import unicodedata
from uuid import uuid4

from handoff import (
    canonical_manifest, check_version, check_workspace_paths, file_digest, id_string, is_allowed_tool_memory_dir,
    is_allowed_tool_memory_path, is_env_filename, relative_path, slug, update_manifest, validate_manifest,
)
from sync_harness import refresh_harness_state_if_installed
from sync_merge import checksum, merge_trees, record_sync_conflicts
from sync_transport import (
    LEGACY_BLOB_BYTES, MAX_BLOB_BYTES, MAX_BYTES, MAX_FILES, HeadAdvanced, RemoteUnavailable, SyncRemote, list_remote_projects,
    login_with_credentials, pack_bundle, server_origin,
)
from sync_workspace import (
    MAX_WORKSPACE_BYTES, TRASH_RETENTION_DAYS, journal_path, prepare, read_file, read_workspace, recover,
    stream_copy_file, stream_file_digest, sync_write,
)
from workspace_fs import entry_stat, rename_new, sync_directory, workspace_lock, workspace_path
from workspace_merge import MergeConflict, destination_entry, workspace_identity


IGNORED_DIRS = {"node_modules", "__pycache__", "venv", ".venv"}
IGNORED_FILES = {"thumbs.db", "desktop.ini"}
IGNORE_FILENAME = ".sameprojectignore"
COMPANION_INDEX_FILE = "WORKSPACE_INDEX.md"
COMPANION_MAX_INDEX_ROWS = 2000
COMPANION_PINGPONG_WINDOW = 300.0
COMPANION_PINGPONG_LIMIT = 3
COMPANION_PINGPONG_COOLDOWN = 900.0
INLINE_READ_LIMIT = 4 * 1024 * 1024
INDEX_COUNT_RE = re.compile(r"\*\*文件总数\*\*：(\d+)")


def _human_size(num_bytes):
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    if num_bytes < 1024 * 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.2f} MB"
    return f"{num_bytes / (1024 * 1024 * 1024):.2f} GB"


def _parse_index_file_count(text):
    if not text:
        return None
    match = INDEX_COUNT_RE.search(text)
    return int(match.group(1)) if match else None


def _scan_companion_source(source_root, project):
    """Read-only scan of an external sync folder; fails loudly on permission errors."""
    root_path = Path(source_root)
    try:
        os.listdir(root_path)
    except OSError as error:
        raise PermissionError(
            f"Cannot list companion source directory '{root_path}' ({error}). "
            f"On macOS, grant Full Disk Access to '{sys.executable}' in System Settings -> Privacy & Security "
            f"and run 'sameproject.py daemon restart'."
        ) from error

    walk_errors = []

    def on_walk_error(err):
        walk_errors.append(err)

    rows = []
    total_bytes = 0
    for current_root, dirnames, filenames in os.walk(root_path, followlinks=False, onerror=on_walk_error):
        current_path = Path(current_root)
        kept = []
        for name in sorted(dirnames):
            if name.startswith(".") or name.casefold() in IGNORED_DIRS:
                continue
            try:
                info = entry_stat(current_path / name)
            except ValueError:
                continue
            if info is not None and stat.S_ISDIR(info.st_mode):
                kept.append(name)
        dirnames[:] = kept
        for filename in sorted(filenames):
            if filename.startswith(".") or filename.startswith("~$") or filename.casefold() in IGNORED_FILES:
                continue
            candidate = current_path / filename
            try:
                info = entry_stat(candidate)
            except ValueError:
                continue
            if info is None or not stat.S_ISREG(info.st_mode):
                continue
            rel = unicodedata.normalize("NFC", candidate.relative_to(root_path).as_posix())
            size = info.st_size
            total_bytes += size
            rows.append((rel, size))

    if walk_errors:
        first = walk_errors[0]
        raise PermissionError(
            f"Failed to scan companion source '{root_path}' ({len(walk_errors)} error(s), e.g. {first}). "
            f"Refusing to publish a partial or empty {COMPANION_INDEX_FILE}."
        ) from first

    rows.sort(key=lambda item: item[0])
    lines = [
        f"# 工作区文件索引（OneDrive 伴生模式 · {project}）",
        "",
        "> 本文件由 SameProject **只读扫描**外部同步目录自动生成，用于让各端 AI 工具直接了解目录结构，避免重复同步大文件，且绝不向原目录写入任何文件。",
        "",
        f"- **文件总数**：{len(rows)}",
        f"- **总大小**：{_human_size(total_bytes)}（{total_bytes} B）",
        "",
        "| 相对路径 | 大小 |",
        "| --- | ---: |",
    ]
    for rel, size in rows[:COMPANION_MAX_INDEX_ROWS]:
        safe_rel = rel.replace("|", "\\|")
        lines.append(f"| `{safe_rel}` | {_human_size(size)} |")
    if len(rows) > COMPANION_MAX_INDEX_ROWS:
        lines.append(f"\n> 仅展示前 {COMPANION_MAX_INDEX_ROWS} 个文件（共 {len(rows)} 个）。")
    lines.append("")
    return "\n".join(lines), len(rows)


def build_companion_index(source_root, project):
    """Build a deterministic read-only Markdown index of a OneDrive/external folder."""
    markdown, _ = _scan_companion_source(source_root, project)
    return markdown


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


def normalize_dir_spec(value, *, allow_env=False):
    cleaned = value.strip()
    if cleaned in {".", "./"}:
        return "."
    cleaned = cleaned.rstrip("/")
    rel = relative_path(cleaned, portable=True, allow_env=allow_env)
    if not is_allowed_tool_memory_dir(rel.parts):
        check_workspace_paths([rel], portable=True, allow_env=allow_env)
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
    project = slug(args.project)
    companion = bool(getattr(args, "companion", False))
    companion_source = None
    source_id = None
    include_env = bool(getattr(args, "include_env", False))
    if companion:
        companion_source = workspace_path(args.workspace.expanduser())
        source_id = workspace_identity(companion_source)
        if state_root.is_relative_to(companion_source) or companion_source.is_relative_to(state_root):
            raise ValueError("Keep the sync state directory and companion source directory separate.")
        private_directory(state_root)
        companions_root = state_root / "companions"
        private_directory(companions_root)
        workstation = companions_root / project
        private_directory(workstation)
        workstation = workspace_path(workstation)
        workstation_id = workspace_identity(workstation)
        paths = []
        dirs = ["."]
        ignore = parse_ignore_lines(getattr(args, "ignore", None) or [])
    else:
        workstation = workspace_path(args.workspace.expanduser())
        workstation_id = workspace_identity(workstation)
        raw_files = getattr(args, "file", None) or []
        raw_dirs = getattr(args, "dir", None) or []
        track_all = bool(getattr(args, "all", False))
        ignore = parse_ignore_lines(getattr(args, "ignore", None) or [])

        paths = [relative_path(path, portable=True, allow_env=include_env) for path in raw_files]
        if paths:
            check_workspace_paths(paths, portable=True, allow_env=include_env)
        if (len(paths) > MAX_FILES or any(
            part.casefold() in {".agents", ".obsidian"} for path in paths for part in path.parts
        )):
            raise ValueError("Choose a supported set of project files for continuous sync.")

        dirs = ["."] if track_all else sorted({normalize_dir_spec(item, allow_env=include_env) for item in raw_dirs})
        if "." in dirs:
            dirs = ["."]
        if not paths and not dirs:
            raise ValueError("Specify --all, --dir, or at least one --file.")

        if state_root.is_relative_to(workstation) or workstation.is_relative_to(state_root):
            raise ValueError("Keep the sync state directory and workspace separate.")

    origin = server_origin(args.server or os.environ.get("SAMEPROJECT_SERVER", ""), args.allow_http)
    private_directory(state_root)
    projects = state_root / "projects"
    private_directory(projects)
    mode = "dirs" if dirs else "files"
    binding = {
        "binding": uuid4().hex, "project": project, "workspace": str(workstation), "server": origin,
        "allow_http": args.allow_http, "mode": mode, "dirs": dirs, "ignore": ignore,
        "paths": [path.as_posix() for path in paths],
        "companion": companion,
        "companion_source": str(companion_source) if companion_source is not None else None,
        "include_env": include_env,
    }
    with workspace_lock(projects):
        directory = projects / project
        if entry_stat(directory) is not None:
            raise ValueError("The project is already registered in this state directory.")
        for existing in projects.iterdir():
            if existing.name.startswith("."):
                continue
            existing_binding = read_json(existing / "binding.json")
            existing_paths = [Path(existing_binding["workspace"])]
            if existing_binding.get("companion_source"):
                existing_paths.append(Path(existing_binding["companion_source"]))
            targets = [(workstation, workstation_id)]
            if companion_source is not None:
                targets.append((companion_source, source_id))
            for existing_path in existing_paths:
                for target_path, target_id in targets:
                    same_workspace = str(existing_path) == str(target_path)
                    if not same_workspace:
                        try:
                            same_workspace = workspace_identity(existing_path) == target_id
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
            for name in ("content", "outbox", "conflicts", "trash"):
                private_directory(stage / name)
            sync_directory(stage)
            rename_new(stage, directory)
            sync_directory(projects)
    if companion and companion_source is not None and not getattr(args, "_joining", False):
        index_content = build_companion_index(companion_source, project).encode("utf-8")
        sync_write(workstation / COMPANION_INDEX_FILE, index_content)
        handoff_file = workstation / "HANDOFF.md"
        if entry_stat(handoff_file) is None:
            starter = (
                f"# {project} 交接笔记（OneDrive 伴生模式）\n\n"
                f"- **原资料目录**：由 OneDrive 等外部网盘负责同步大文件（SameProject 只读扫描目录索引，不向原目录写入文件）。\n"
                f"- **本伴生工作区**：只同步轻量交接笔记、决策结论、待办事项与自动生成的 `{COMPANION_INDEX_FILE}`。\n\n"
                f"## 当前进展\n- 已启用伴生模式。\n\n## 下一步待办\n- [ ] 在此处记录每次跨设备/跨 AI 工具交接的结论与待办。\n"
            )
            sync_write(handoff_file, starter.encode("utf-8"))
        sync_directory(workstation)
    refresh_harness_state_if_installed(state_root)
    return {
        "status": "registered", "project": project, "workspace": str(workstation), "mode": mode,
        "companion": companion, "companion_source": str(companion_source) if companion_source is not None else None,
    }


def join(args):
    workstation = args.workspace.expanduser()
    workstation.mkdir(parents=True, exist_ok=True)
    if not getattr(args, "companion", False) and not (getattr(args, "file", None) or getattr(args, "dir", None)):
        args.all = True
    args._joining = True
    register(args)
    result = SyncClient(args).sync()
    refresh_harness_state_if_installed(args.state)
    return result


def configure_binding(args):
    state_root = workspace_path(args.state.expanduser())
    project = slug(args.project)
    directory = state_root / "projects" / project
    binding_file = directory / "binding.json"
    if entry_stat(binding_file) is None:
        raise ValueError(f"No registered sync workspace for {project}.")
    binding = read_json(binding_file)
    if getattr(args, "include_env", None) is not None:
        binding["include_env"] = bool(args.include_env)
    write_json(binding_file, binding)
    return {"status": "configured", "project": project, "include_env": bool(binding.get("include_env", False))}


def sync_health(state):
    oversized = state.get("oversized", {})
    partial = bool(oversized or state.get("deferred_pull"))
    status = "paused" if state.get("error") else ("partial" if partial else "ready")
    return {"status": status, "oversized": oversized, "file_limit_bytes": state.get("file_limit_bytes", MAX_BLOB_BYTES),
            "last_partial": state.get("last_partial"), "deferred_pull": state.get("deferred_pull", [])}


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
            **sync_health(state),
            "project": binding["project"],
            "workspace": binding["workspace"],
            "companion": bool(binding.get("companion", False)),
            "companion_source": binding.get("companion_source"),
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
    state_root = workspace_path(args.state.expanduser()) if getattr(args, "state", None) else None
    return {"server": origin, "projects": list_remote_projects(origin, args.allow_http, state_root=state_root)}


def ensure_device_id(state_root):
    private_directory(state_root)
    device_file = state_root / "device.json"
    if entry_stat(device_file) is None:
        write_json(device_file, {"device_id": uuid4().hex})
    return id_string(read_json(device_file)["device_id"])


def login_cli(args):
    origin = server_origin(args.server or os.environ.get("SAMEPROJECT_SERVER", ""), args.allow_http)
    state_root = workspace_path(args.state.expanduser())
    device_id = ensure_device_id(state_root)
    username = (getattr(args, "user", None) or "").strip() or input("Username: ").strip()
    password = getattr(args, "password", None)
    if password is None:
        password = getpass("Password: ")
    label = (getattr(args, "label", None) or "").strip() or socket.gethostname()
    issued = login_with_credentials(
        origin, username, password, label=label, device_id=device_id, allow_http=args.allow_http,
    )
    cred_file = state_root / "credentials.json"
    creds = read_json(cred_file) if entry_stat(cred_file) is not None else {}
    creds[origin] = {
        "token": issued["token"], "token_id": issued["token_id"],
        "label": issued["label"], "created_at": issued["created_at"],
    }
    write_json(cred_file, creds)
    if os.name != "nt":
        os.chmod(cred_file, 0o600)
    return {
        "status": "logged_in", "server": origin, "token_id": issued["token_id"],
        "label": issued["label"], "credentials_file": str(cred_file),
    }


def logout_cli(args):
    origin = server_origin(args.server or os.environ.get("SAMEPROJECT_SERVER", ""), args.allow_http)
    state_root = workspace_path(args.state.expanduser())
    cred_file = state_root / "credentials.json"
    if entry_stat(cred_file) is None:
        return {"status": "logged_out", "server": origin, "removed": False}
    creds = read_json(cred_file)
    removed = creds.pop(origin, None) is not None
    write_json(cred_file, creds)
    return {"status": "logged_out", "server": origin, "removed": removed}


class SyncClient:
    def __init__(self, args):
        self.project = slug(args.project)
        root = workspace_path(args.state.expanduser())
        self.state_root = root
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
        self.companion = bool(binding.get("companion", False))
        self.include_env = bool(binding.get("include_env", False))
        raw_source = binding.get("companion_source")
        self.companion_source = Path(raw_source).expanduser() if raw_source else None
        self._last_index_refresh = 0.0
        self.static_paths = {relative_path(path, portable=True, allow_env=self.include_env) for path in binding.get("paths", [])}
        if self.static_paths:
            check_workspace_paths(self.static_paths, portable=True, allow_env=self.include_env)
        self.dirs = [normalize_dir_spec(item, allow_env=self.include_env) for item in binding.get("dirs", [])]
        self.mode = binding.get("mode", "dirs" if self.dirs else "files")
        self.ignore = parse_ignore_lines(binding.get("ignore", []))
        self.paths = set(self.static_paths)
        self.server = binding["server"]
        self.allow_http = binding["allow_http"]
        self.remote = SyncRemote(self)
        self.content = self.directory / "content"
        self.outbox = self.directory / "outbox"
        self.conflicts = self.directory / "conflicts"
        self.trash = self.directory / "trash"
        self.journals = self.directory / "journals"
        self.trash_days = int(binding.get("trash_days", TRASH_RETENTION_DAYS))
        entry_stat(self.content)
        entry_stat(self.outbox)
        private_directory(self.conflicts)
        private_directory(self.trash)
        private_directory(self.journals)
        self.state = {}
        self._oversized = {}
        self._remote_limit = None

    def ignore_patterns(self):
        patterns = list(self.ignore)
        ignore_file = self.workspace / IGNORE_FILENAME
        info = entry_stat(ignore_file)
        if info is not None and stat.S_ISREG(info.st_mode):
            data = read_file(ignore_file, 64 * 1024).decode("utf-8", errors="replace")
            patterns.extend(parse_ignore_lines(data.splitlines()))
        return patterns

    def _rel(self, value):
        return relative_path(value, portable=True, allow_env=self.include_env)

    def path_in_scope(self, relative, patterns=None):
        if relative in self.static_paths:
            return True
        if self.mode != "dirs":
            return False
        parts = relative.parts
        allowed_memory = is_allowed_tool_memory_path(parts)
        if allowed_memory:
            if any(part.casefold() in IGNORED_DIRS for part in parts[:-1]):
                return False
        elif any(part.startswith(".") or part.casefold() in IGNORED_DIRS for part in parts[:-1]):
            return False
        leaf = parts[-1]
        if leaf.startswith(".") and not (self.include_env and is_env_filename(leaf)):
            return False
        if leaf.casefold() in IGNORED_FILES:
            return False
        try:
            checked = self._rel(relative.as_posix())
            check_workspace_paths([checked], portable=True, allow_env=self.include_env)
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
                    if name.casefold() in IGNORED_DIRS:
                        continue
                    candidate = current_path / name
                    try:
                        sub_info = entry_stat(candidate)
                    except ValueError:
                        continue
                    if sub_info is None or not stat.S_ISDIR(sub_info.st_mode):
                        continue
                    rel_posix = candidate.relative_to(self.workspace).as_posix()
                    cand_parts = PurePosixPath(rel_posix).parts
                    if name.startswith(".") and not is_allowed_tool_memory_dir(cand_parts):
                        continue
                    if cand_parts and cand_parts[0].casefold() == ".workbuddy" and not is_allowed_tool_memory_dir(cand_parts):
                        continue
                    try:
                        rel_dir = self._rel(rel_posix)
                    except ValueError:
                        continue
                    if matches_ignore(rel_posix, rel_dir.parts, patterns, is_dir=True):
                        continue
                    kept_dirs.append(name)
                dirnames[:] = kept_dirs
                for filename in sorted(filenames):
                    if (filename.startswith(".") and not (self.include_env and is_env_filename(filename))) or filename.casefold() in IGNORED_FILES:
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
                        rel = self._rel(rel_posix)
                    except ValueError:
                        continue
                    if self.path_in_scope(rel, patterns):
                        discovered.add(rel)
        if discovered:
            check_workspace_paths(discovered, portable=True, allow_env=self.include_env)
        if len(discovered | self.static_paths) > MAX_FILES:
            raise ValueError(f"Workspace exceeds the {MAX_FILES} tracked file limit. Narrow --dir or add {IGNORE_FILENAME}.")
        return discovered

    def tracked_paths(self, *, extra_remote=None):
        if self.mode != "dirs":
            return set(self.static_paths)
        patterns = self.ignore_patterns()
        result = set(self.static_paths) | self.discover_local_paths(patterns)
        for name in self.state.get("observed", {}):
            result.add(self._rel(name))
        if extra_remote:
            for relative in extra_remote:
                if self.path_in_scope(relative, patterns):
                    result.add(relative)
        if result:
            check_workspace_paths(result, portable=True, allow_env=self.include_env)
        if len(result) > MAX_FILES:
            raise ValueError(f"Workspace exceeds the {MAX_FILES} tracked file limit.")
        return result

    def refresh_companion_index(self, *, force=False):
        if not self.companion or self.companion_source is None:
            return False
        now_mono = time.monotonic()
        if not force and (now_mono - self._last_index_refresh) < 10.0:
            return False
        self._last_index_refresh = now_mono

        now_wall = time.time()
        guard = self.state.get("companion_index_guard") if isinstance(self.state, dict) else None
        if isinstance(guard, dict) and now_wall < float(guard.get("paused_until", 0)):
            return False

        info = entry_stat(self.companion_source)
        if info is None or not stat.S_ISDIR(info.st_mode):
            raise PermissionError(
                f"Companion source directory is unavailable: '{self.companion_source}'. "
                f"Refusing to overwrite {COMPANION_INDEX_FILE}."
            )
        markdown, new_count = _scan_companion_source(self.companion_source, self.project)
        content = markdown.encode("utf-8")
        target = self.workspace / COMPANION_INDEX_FILE
        existing = read_file(target, MAX_BYTES) if entry_stat(target) is not None else None
        if existing == content:
            return False

        if existing is not None and new_count == 0:
            prev_count = _parse_index_file_count(existing.decode("utf-8", errors="replace"))
            if prev_count is not None and prev_count > 0:
                raise PermissionError(
                    f"Companion source '{self.companion_source}' scanned 0 files while existing {COMPANION_INDEX_FILE} "
                    f"has {prev_count} files. Refusing to overwrite with an empty index (check OneDrive mount or "
                    f"macOS Full Disk Access for '{sys.executable}')."
                )

        if existing is not None and isinstance(self.state, dict) and "observed" in self.state:
            guard = self.state.setdefault("companion_index_guard", {"writes": [], "paused_until": 0})
            recent = [ts for ts in guard.get("writes", []) if now_wall - ts < COMPANION_PINGPONG_WINDOW]
            if len(recent) >= COMPANION_PINGPONG_LIMIT:
                guard["writes"] = recent
                guard["paused_until"] = now_wall + COMPANION_PINGPONG_COOLDOWN
                self.state["companion_warning"] = (
                    f"{COMPANION_INDEX_FILE} changed more than {COMPANION_PINGPONG_LIMIT} times in "
                    f"{int(COMPANION_PINGPONG_WINDOW)}s; paused automatic index refresh for "
                    f"{int(COMPANION_PINGPONG_COOLDOWN // 60)}m to prevent cross-device ping-pong."
                )
                self.save_state()
                return False
            recent.append(now_wall)
            guard["writes"] = recent
            self.state.pop("companion_warning", None)

        with TemporaryDirectory(prefix=".idx-", dir=self.workspace) as temporary:
            staged = Path(temporary) / COMPANION_INDEX_FILE
            sync_write(staged, content)
            os.replace(staged, target)
            sync_directory(self.workspace)
        return True

    def stat_signature(self):
        state = read_json(self.directory / "state.json")
        guard = state.get("companion_index_guard")
        if not (isinstance(guard, dict) and time.time() < float(guard.get("paused_until", 0))):
            self.refresh_companion_index(force=False)
        if self.mode == "dirs":
            patterns = self.ignore_patterns()
            paths = set(self.static_paths) | self.discover_local_paths(patterns)
            for name in state.get("observed", {}):
                paths.add(self._rel(name))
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
            digest = file_digest(target) if fresh and info.st_size <= INLINE_READ_LIMIT else None
            signature[relative] = (info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino, digest)
        return signature

    def status(self):
        state = read_json(self.directory / "state.json")
        return {
            **sync_health(state),
            "project": self.project, "workspace": str(self.workspace), "mode": self.mode,
            "companion": self.companion,
            "companion_source": str(self.companion_source) if self.companion_source is not None else None,
            "head": state.get("head"), "queued": len(state["queue"]), "last_success": state.get("last_success"),
            "error": state.get("error"), "warning": state.get("companion_warning"),
            "conflict_directory": state.get("conflict_directory"),
            "pending_journal": (
                str(journal_path(self.workspace, journal_dir=self.journals))
                if journal_path(self.workspace, journal_dir=self.journals).is_dir()
                else (str(journal_path(self.workspace)) if journal_path(self.workspace).is_dir() else None)
            ),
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
            relative = self._rel(name)
            data = read_file(self.blob(digest), min(MAX_BYTES, remaining))
            remaining -= len(data)
            if checksum(data) != digest:
                raise ValueError(f"Stored file failed SHA-256 verification: {relative}")
            result[relative] = data
        return result

    def remember_file(self, relative, source_path, expected_digest=None):
        """Stream-store a workspace file into content-addressed blob cache without loading into RAM."""
        digest = expected_digest or stream_file_digest(source_path, MAX_BLOB_BYTES)
        target = self.blob(digest)
        if entry_stat(target) is None:
            with TemporaryDirectory(prefix=".blob-", dir=self.content) as temporary:
                staged = Path(temporary) / "content"
                copied_digest = stream_copy_file(source_path, staged, limit=MAX_BLOB_BYTES)
                if copied_digest != digest:
                    raise ValueError(f"File changed while storing blob: {relative}")
                try:
                    os.link(staged, target)
                    sync_directory(self.content)
                except FileExistsError:
                    pass
        if file_digest(target) != digest:
            raise ValueError(f"Stored file failed SHA-256 verification: {relative}")
        return digest

    def workspace_hashes(self, paths):
        self._oversized = {}
        cache = self.state.setdefault("stat_cache", {})
        now_ns = time.time_ns()
        hashes = {}
        loaded = {}
        for relative in sorted(paths):
            target, info = destination_entry(self.workspace, relative)
            if info is None:
                continue
            if target != self.workspace / relative or not stat.S_ISREG(info.st_mode):
                raise ValueError(f"Workspace path is not a regular file: {relative}")
            key = relative.as_posix()
            if LEGACY_BLOB_BYTES < info.st_size <= MAX_BLOB_BYTES and self._remote_limit is None:
                self._remote_limit = self.remote.file_limit()
                self.state["file_limit_bytes"] = self._remote_limit
            if info.st_size > (self._remote_limit or MAX_BLOB_BYTES):
                # Freeze the previous baseline: omission alone would publish a deletion.
                self._oversized[key] = info.st_size
                if key in self.state["observed"]:
                    hashes[key] = self.state["observed"][key]
                continue
            sig = [info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino]
            cached = cache.get(key)
            if (
                isinstance(cached, list) and len(cached) == 5 and cached[:4] == sig
                and abs(now_ns - info.st_mtime_ns) >= 50_000_000
                and isinstance(cached[4], str) and len(cached[4]) == 64
                and entry_stat(self.blob(cached[4])) is not None
            ):
                hashes[key] = cached[4]
                continue
            if info.st_size <= INLINE_READ_LIMIT:
                data = read_file(target, MAX_BYTES)
                digest = checksum(data)
                loaded[relative] = data
            else:
                digest = stream_file_digest(target, MAX_BLOB_BYTES)
            hashes[key] = digest
            cache[key] = [*sig, digest]
        for stale in list(cache):
            if stale not in hashes:
                cache.pop(stale, None)
        return hashes, loaded

    def ensure_local_blobs(self, hashes, loaded):
        for key, digest in hashes.items():
            target = self.blob(digest)
            if entry_stat(target) is not None:
                continue
            relative = self._rel(key)
            data = loaded.get(relative)
            if data is not None:
                self.remember({relative: data})
            else:
                self.remember_file(relative, self.workspace / relative, expected_digest=digest)

    def capture(self):
        paths = self.tracked_paths()
        after, loaded = self.workspace_hashes(paths)
        before = self.state["observed"]
        if before != after:
            self.ensure_local_blobs(after, loaded)
            self.state["queue"].append({"before": before, "after": after, "attempt": None})
            self.state["observed"] = after
            self.save_state()
        return after, loaded

    def _remote_tree_zip(self, head):
        with self.remote.snapshot(head) as files:
            remaining = MAX_WORKSPACE_BYTES
            result = {}
            for relative, path in files:
                data = read_file(path, min(MAX_BYTES, remaining))
                remaining -= len(data)
                result[relative] = data
            return result

    def ensure_remote_blobs(self, digests, head):
        missing = sorted({digest for digest in digests if entry_stat(self.blob(digest)) is None})
        if not missing:
            return True
        total = len(missing)
        show_progress = total >= 5

        def fetch_one(digest):
            target = self.blob(digest)
            if entry_stat(target) is not None:
                return True
            with TemporaryDirectory(prefix=".dl-", dir=self.content) as temporary:
                staged = Path(temporary) / "blob"
                if not self.remote.download_blob(digest, staged):
                    return False
                try:
                    os.link(staged, target)
                except FileExistsError:
                    pass
            return True

        if total == 1:
            ok = fetch_one(missing[0])
            if not ok:
                return False
            sync_directory(self.content)
            return True

        workers = min(4, total)
        completed = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for ok in pool.map(fetch_one, missing):
                if not ok:
                    return False
                completed += 1
                if show_progress and (completed == total or completed % 8 == 0):
                    print(f"[sameproject] downloading {completed}/{total} files...", file=sys.stderr, flush=True)
        sync_directory(self.content)
        return True

    def remote_snapshot(self, head):
        """Return ({posix_path: sha256}, used_manifest) without reading unchanged blobs."""
        if head is None:
            return {}, True
        fetched = self.remote.manifest(head)
        if fetched is None:
            tree = self._remote_tree_zip(head)
            return self.remember(tree), False
        _, files = fetched
        return {relative.as_posix(): digest for relative, digest in files}, True

    def remote_tree(self, head):
        if head is None:
            return {}
        snapshot, used_manifest = self.remote_snapshot(head)
        if used_manifest and not self.ensure_remote_blobs(snapshot.values(), head):
            return self._remote_tree_zip(head)
        return self.tree(snapshot)

    def project_snapshot(self, snapshot):
        if self.mode != "dirs":
            allowed = {path.as_posix() for path in self.static_paths}
            return {name: digest for name, digest in snapshot.items() if name in allowed}
        patterns = self.ignore_patterns()
        observed = set(self.state.get("observed", {}))
        return {
            name: digest for name, digest in snapshot.items()
            if name in observed or self.path_in_scope(self._rel(name), patterns)
        }

    def project_files(self, tree):
        if self.mode != "dirs":
            return {path: tree[path] for path in self.static_paths if path in tree}
        patterns = self.ignore_patterns()
        observed = {self._rel(name) for name in self.state.get("observed", {})}
        return {
            path: data for path, data in tree.items()
            if path in observed or self.path_in_scope(path, patterns)
        }

    def merge_snapshots(self, base_map, local_map, remote_map, head, *, local_loaded=None, read_local_disk=False):
        """Compare by SHA-256 first; only fetch/read bytes for files that actually differ."""
        merged = {}
        need_merge = []
        for name in sorted(base_map.keys() | local_map.keys() | remote_map.keys()):
            b, l, r = base_map.get(name), local_map.get(name), remote_map.get(name)
            if l == r:
                if l is not None:
                    merged[name] = l
            elif b == r:
                if l is not None:
                    merged[name] = l
            elif b == l:
                if r is not None:
                    merged[name] = r
            else:
                need_merge.append(name)
        if not need_merge:
            return merged, {}, {}, {}, {}

        # Ensure only the remote blobs needed for three-way merge/conflict are local.
        remote_needed = [remote_map[name] for name in need_merge if name in remote_map]
        if remote_needed and not self.ensure_remote_blobs(remote_needed, head):
            self.remember(self._remote_tree_zip(head))

        base_bytes, local_bytes, remote_bytes = {}, {}, {}
        large_conflicts = {}
        local_loaded = local_loaded or {}
        for name in need_merge:
            rel = self._rel(name)
            b_path = self.blob(base_map[name]) if name in base_map else None
            l_path = (self.workspace / rel) if (name in local_map and read_local_disk) else (
                self.blob(local_map[name]) if name in local_map else None
            )
            r_path = self.blob(remote_map[name]) if name in remote_map else None
            too_big = any(
                p is not None and entry_stat(p) is not None and entry_stat(p).st_size > MAX_BYTES
                for p in (b_path, l_path, r_path)
            )
            if too_big:
                large_conflicts[rel] = "binary-conflict"
                if b_path is not None and entry_stat(b_path) is not None:
                    base_bytes[rel] = f"[Large file {entry_stat(b_path).st_size}B sha256={base_map[name]}]\n".encode()
                if l_path is not None and entry_stat(l_path) is not None:
                    local_bytes[rel] = f"[Large file {entry_stat(l_path).st_size}B sha256={local_map[name]}]\n".encode()
                if r_path is not None and entry_stat(r_path) is not None:
                    remote_bytes[rel] = f"[Large file {entry_stat(r_path).st_size}B sha256={remote_map[name]}]\n".encode()
                continue
            if name in base_map:
                base_bytes[rel] = read_file(b_path, MAX_BYTES)
            if name in local_map:
                if rel in local_loaded:
                    local_bytes[rel] = local_loaded[rel]
                else:
                    local_bytes[rel] = read_file(l_path, MAX_BYTES)
            if name in remote_map:
                remote_bytes[rel] = read_file(r_path, MAX_BYTES)

        if large_conflicts:
            return None, large_conflicts, base_bytes, local_bytes, remote_bytes
        resolved, conflicts = merge_trees(base_bytes, local_bytes, remote_bytes)
        if conflicts:
            return None, conflicts, base_bytes, local_bytes, remote_bytes
        if resolved:
            merged.update(self.remember(resolved))
        return merged, {}, base_bytes, local_bytes, remote_bytes

    def upload_missing_blobs(self, digests):
        missing = self.remote.missing_blobs(digests)
        if missing is None:
            return False
        total = len(missing)
        if total == 0:
            return True
        if total == 1:
            self.remote.upload_blob(missing[0], self.blob(missing[0]))
            return True
        show_progress = total >= 5
        completed = 0
        with ThreadPoolExecutor(max_workers=min(4, total)) as pool:
            for _ in pool.map(lambda digest: self.remote.upload_blob(digest, self.blob(digest)), missing):
                completed += 1
                if show_progress and (completed == total or completed % 8 == 0):
                    print(f"[sameproject] uploading {completed}/{total} files...", file=sys.stderr, flush=True)
        return True

    def prepare_attempt(self, item, manifest, snapshot):
        identity = manifest["request_id"]
        directory = self.outbox / identity
        use_blobs = self.upload_missing_blobs(snapshot.values())
        with TemporaryDirectory(prefix=".pack-", dir=self.outbox) as temporary:
            stage = Path(temporary)
            if use_blobs:
                payload = stage / "commit.json"
                sync_write(payload, canonical_manifest(manifest))
                metadata = {"mode": "blobs", "manifest": manifest, "bundle_sha256": file_digest(payload)}
            else:
                entries = [(self._rel(name), self.blob(digest), digest) for name, digest in snapshot.items()]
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
        validate_manifest(manifest, self.project, manifest.get("version"), format=2, allow_env=self.include_env)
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
                    remote_all, used_manifest = self.remote_snapshot(head)
                    remote_selection = self.project_snapshot(remote_all)
                    merged, conflicts, base_b, local_b, remote_b = self.merge_snapshots(
                        item["before"], item["after"], remote_selection, head
                    )
                    if conflicts:
                        record_sync_conflicts(
                            self.workspace, self.project, conflicts, base_b, local_b, remote_b,
                            head=head["version"] if head else None, conflict_root=self.conflicts,
                        )
                    desired = {**{k: v for k, v in remote_all.items() if k not in remote_selection}, **merged}
                    if desired == remote_all:
                        break
                    # Only download untouched remote blobs if we will have to fall back to a legacy ZIP.
                    entries = [(self._rel(name), None, digest) for name, digest in desired.items()]
                    manifest = update_manifest(self.project, self.device, head["version"] if head else None,
                                               uuid4().hex, entries)
                    validate_manifest(manifest, self.project, manifest["version"], format=2, allow_env=self.include_env)
                    if not used_manifest:
                        self.ensure_remote_blobs(desired.values(), head)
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
        chosen = {self._rel(path) for path in paths}
        check_version(against)
        with workspace_lock(self.workspace, lock_dir=self.directory):
            self.state = read_json(self.directory / "state.json")
            if (entry_stat(journal_path(self.workspace, journal_dir=self.journals)) is not None
                    or entry_stat(journal_path(self.workspace)) is not None):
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
            frozen = {self._rel(name) for name in self.state.get("oversized", {})}
            if frozen & chosen:
                raise ValueError("Reduce oversized files and run sync before resolving them.")
            actual = read_workspace(self.workspace, all_paths - frozen)
            queued = self.tree(queue[-1]["after"])
            actual.update({path: queued[path] for path in frozen if path in queued})
            _, blocking_conflicts = merge_trees(base, first_after, remote)
            _, net_conflicts = merge_trees(base, queued, remote)
            conflicts = set(blocking_conflicts) | set(net_conflicts)
            if chosen != conflicts or not chosen:
                raise ValueError("Provide --file for each conflicting path, with resolved contents in the workspace.")
            for path in chosen:
                reason = blocking_conflicts.get(path) or net_conflicts.get(path)
                if path not in actual and reason != "delete-modify-conflict":
                    raise ValueError("Provide --file for each conflicting path, with resolved contents in the workspace.")
            if any(actual.get(path) != queued.get(path) for path in all_paths - chosen):
                raise ValueError("Other workspace files changed. Run sync to record those edits before resolving.")
            resolved_local = dict(queued)
            for path in chosen:
                if path in actual:
                    resolved_local[path] = actual[path]
                else:
                    resolved_local.pop(path, None)
            merged, unresolved = merge_trees(base, resolved_local, remote)
            if not set(unresolved).issubset(chosen):
                raise ValueError("Additional conflicts must be reviewed before resolving.")
            for path in chosen:
                if path in actual:
                    merged[path] = actual[path]
                else:
                    merged.pop(path, None)
            # Retain all earlier queue entries and immutable content for manual recovery.
            write_json(self.outbox / f"resolution-{uuid4().hex}.json", {"against": against, "queue": queue})
            self.state["queue"] = [{"before": self.remember(remote), "after": self.remember(merged), "attempt": None}]
            self.state["observed"] = self.remember(actual)
            self.save_state()
        return self.sync()

    def history(self, limit=30):
        return {"project": self.project, "history": self.remote.history(limit=limit)}

    def restore_snapshot(self, version, file_path=None):
        receipt = self.remote.restore(version, file_path)
        synced = self.sync()
        return {**synced, "restored_from": version, "restored_file": file_path, "receipt": receipt}

    def list_trash(self):
        items = []
        if entry_stat(self.trash) is not None:
            for day_dir in sorted(self.trash.iterdir(), reverse=True):
                if not day_dir.is_dir():
                    continue
                for batch_dir in sorted(day_dir.iterdir(), reverse=True):
                    if not batch_dir.is_dir():
                        continue
                    for entry in sorted(batch_dir.rglob("*")):
                        if entry.is_file() and not entry.is_symlink():
                            items.append({
                                "date": day_dir.name,
                                "path": entry.relative_to(batch_dir).as_posix(),
                                "size": entry.stat().st_size,
                                "trash_file": str(entry),
                            })
        return {"project": self.project, "retention_days": self.trash_days, "trash": items}

    def sync(self):
        with workspace_lock(self.workspace, lock_dir=self.directory):
            self.state = read_json(self.directory / "state.json")
            self._oversized = {}
            self._remote_limit = None
            self.state.pop("file_limit_bytes", None)
            try:
                recovered = recover(
                    self.workspace, self.binding, self.project, self.apply,
                    trash_dir=self.trash, trash_days=self.trash_days,
                    journal_dir=self.journals, allow_env=self.include_env,
                )
                is_empty_join = (
                    self.companion
                    and self.state.get("head") is None
                    and not self.state.get("observed")
                    and not any(not p.name.startswith(".") for p in self.workspace.iterdir())
                )
                if not is_empty_join:
                    self.refresh_companion_index(force=True)
                local_hashes, local_loaded = self.capture()
                self.drain()
                head = self.remote.head()
                version = head["version"] if head else None
                # A deferred remote edit must be reconsidered even at the same head
                # once the local file is small enough again (including after restart).
                deferred = set(self.state.get("deferred_pull", []))
                if (version == self.state.get("head") and local_hashes == self.state["observed"]
                        and deferred.issubset(self._oversized)):
                    self.apply(self.state["observed"], version)
                else:
                    remote_all, used_manifest = self.remote_snapshot(head)
                    remote = self.project_snapshot(remote_all)
                    remote_paths = [self._rel(name) for name in remote]
                    active = self.tracked_paths(extra_remote=remote_paths)
                    local_hashes, local_loaded = self.workspace_hashes(active)
                    # The outbox uses the real server tree. Only mask inbound changes,
                    # preserving the common ancestor for a later three-way merge.
                    deferred = []
                    for name in self._oversized:
                        if remote.get(name) != local_hashes.get(name):
                            deferred.append(name)
                            if name in local_hashes:
                                remote[name] = local_hashes[name]
                            else:
                                remote.pop(name, None)
                    self.state["deferred_pull"] = deferred
                    desired, conflicts, base_b, local_b, remote_b = self.merge_snapshots(
                        self.state["observed"], local_hashes, remote, head,
                        local_loaded=local_loaded, read_local_disk=True,
                    )
                    if conflicts:
                        if local_hashes != self.state["observed"]:
                            self.ensure_local_blobs(local_hashes, local_loaded)
                            self.state["queue"].append({
                                "before": self.state["observed"], "after": local_hashes, "attempt": None,
                            })
                            self.state["observed"] = local_hashes
                            self.save_state()
                        record_sync_conflicts(
                            self.workspace, self.project, conflicts, base_b, local_b, remote_b,
                            head=version, conflict_root=self.conflicts,
                        )
                    changed_names = [
                        name for name in sorted(set(local_hashes) | set(desired))
                        if local_hashes.get(name) != desired.get(name)
                    ]
                    if changed_names:
                        needed_digests = [desired[name] for name in changed_names if name in desired]
                        if needed_digests and used_manifest and not self.ensure_remote_blobs(needed_digests, head):
                            self.remember(self._remote_tree_zip(head))
                        previous_subset = {}
                        desired_subset = {}
                        for name in changed_names:
                            rel = self._rel(name)
                            if name in local_hashes:
                                previous_subset[rel] = local_loaded.get(rel) if rel in local_loaded else (self.workspace / rel)
                            if name in desired:
                                desired_subset[rel] = self.blob(desired[name])
                        prepare(self.workspace, self.binding, self.project,
                                previous_subset, desired_subset, remote, version,
                                journal_dir=self.journals)
                        recover(
                            self.workspace, self.binding, self.project, self.apply,
                            trash_dir=self.trash, trash_days=self.trash_days,
                            journal_dir=self.journals, allow_env=self.include_env,
                        )
                        cache = self.state.get("stat_cache", {})
                        for name in changed_names:
                            cache.pop(name, None)
                    else:
                        self.apply(remote, version)
                self.capture()
                if self.state["queue"]:
                    raise RemoteUnavailable("New local edits were saved while syncing. Another pass is pending.")
            except (MergeConflict, RemoteUnavailable, OSError, ValueError) as error:
                self.state["oversized"] = self._oversized
                self.state["error"] = str(error)
                if isinstance(error, MergeConflict):
                    self.state["conflict_directory"] = error.report.get("conflict_directory")
                self.save_state()
                raise
            self.state.pop("error", None)
            self.state.pop("conflict_directory", None)
            self.state["oversized"] = self._oversized
            partial = bool(self._oversized or self.state.get("deferred_pull"))
            self.state["last_partial" if partial else "last_success"] = now()
            self.save_state()
            return {**self.status(), "status": "partial" if partial else "synced", "recovered": recovered}
