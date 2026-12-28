"""SameProject handoff format and local storage."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import tempfile
import uuid
from unicodedata import normalize

from workspace_fs import entry_stat, open_regular_file, rename_new, workspace_lock, workspace_path


SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
VERSION = re.compile(r"[0-9]{8}T[0-9]{12}Z-[0-9a-f]{12}")
VERSION_CLOCK_SKEW = timedelta(minutes=5)
RESTRICTED = {".git", ".ssh", ".aws", "node_modules", "secrets", "credentials", "auth.json"}
RESTRICTED_SUFFIXES = {".key", ".pem", ".p12", ".pfx", ".sqlite", ".sqlite3", ".db"}


PRIVATE_NAMES = {
    ".netrc", ".npmrc", ".pypirc", ".git-credentials", ".gitconfig", ".gnupg",
    "config.toml", "settings.local.json", "mcp_config.json", "mcp.json", ".mcp.json",
    "credentials.json", "token.json", "tokens.json", "id_rsa", "id_ed25519",
}
PRIVATE_DIRS = {".codex", ".claude", ".cursor", ".gemini", ".grok", ".workbuddy", ".zcode", ".cc-connect"}
ALLOWED_TOOL_MEMORY_PREFIXES = ((".workbuddy", "memory"),)
DATABASE_SIDECARS = tuple(f"{suffix}-{extension}" for suffix in (".db", ".sqlite", ".sqlite3")
                           for extension in ("wal", "shm", "journal"))


def is_allowed_tool_memory_path(parts):
    """Allow syncing whitelisted tool memory subtrees (e.g. .workbuddy/memory/**) without exposing tmp/data/config."""
    lower = tuple(normalize("NFC", part).casefold() for part in parts)
    for prefix in ALLOWED_TOOL_MEMORY_PREFIXES:
        if len(lower) > len(prefix) and lower[:len(prefix)] == prefix:
            return not any(part.startswith(".") for part in lower[len(prefix):])
    return False


def is_allowed_tool_memory_dir(parts):
    """True for traversal containers ('.workbuddy') and whitelisted memory directories ('.workbuddy/memory/**')."""
    lower = tuple(normalize("NFC", part).casefold() for part in parts)
    for prefix in ALLOWED_TOOL_MEMORY_PREFIXES:
        if lower and lower == prefix[:len(lower)]:
            return True
        if len(lower) >= len(prefix) and lower[:len(prefix)] == prefix:
            return not any(part.startswith(".") for part in lower[len(prefix):])
    return False


def slug(value):
    if not isinstance(value, str) or not SLUG.fullmatch(value) or len(value) > 64:
        raise ValueError("Use a lowercase project ID with letters, digits, and hyphens.")
    return value


def is_env_filename(name):
    lower = name.casefold()
    return lower == ".env" or lower.startswith(".env.") or lower.endswith(".env")


def env_sync_enabled(allow_env=None):
    if allow_env is not None:
        return bool(allow_env)
    return os.environ.get("SAMEPROJECT_ALLOW_ENV", "").strip().lower() in {"1", "true", "yes", "on"}


def relative_path(value, *, portable=False, allow_env=None):
    path = PurePosixPath(value)
    if not value or "\\" in value or any(ord(char) < 32 for char in value):
        raise ValueError(f"Invalid project path: {value!r}")
    if any(part in {"", ".", ".."} for part in value.split("/")):
        raise ValueError(f"Use a relative project path: {value!r}")
    allow = env_sync_enabled(allow_env)
    for idx, part in enumerate(path.parts):
        if (portable or os.name == "nt") and (
            any(char in part for char in '<>:"|?*')
            or part.endswith((" ", "."))
            or PureWindowsPath(part).is_reserved()
        ):
            raise ValueError(f"Invalid Windows project path: {value!r}")
        lower = part.casefold()
        if allow and lower == "secrets" and idx < len(path.parts) - 1:
            continue
        if allow and lower == "secrets" and len(path.parts) == 1:
            continue
        if allow and idx == len(path.parts) - 1 and is_env_filename(part):
            continue
        if lower in RESTRICTED or lower.startswith((".env", "credentials.")):
            raise ValueError(f"Excluded from handoff: {value}")
    if path.suffix.casefold() in RESTRICTED_SUFFIXES:
        raise ValueError(f"Excluded from handoff: {value}")
    return path


def check_workspace_paths(paths, *, portable=False, allow_env=None):
    names = set()
    spellings = {}
    for relative in paths:
        parts = relative_path(relative.as_posix(), portable=portable, allow_env=allow_env).parts
        lower = tuple(normalize("NFC", part).casefold() for part in parts)
        in_private_dir = any(part in PRIVATE_DIRS for part in lower) and not is_allowed_tool_memory_path(parts)
        if (
            any(part in PRIVATE_NAMES for part in lower)
            or in_private_dir
            or lower[-1].endswith(DATABASE_SIDECARS)
            or any(part.startswith(".sameproject") for part in lower)
        ):
            raise ValueError(f"Excluded from workspace merge: {relative}")
        for length in range(1, len(parts) + 1):
            spelling = parts[:length]
            if spellings.setdefault(lower[:length], spelling) != spelling:
                raise ValueError(f"Conflicting workspace paths: {relative}")
        if lower in names:
            raise ValueError(f"Conflicting workspace paths: {relative}")
        names.add(lower)
    if any(name[:offset] in names for name in names for offset in range(1, len(name))):
        raise ValueError("The handoff uses the same path as both a file and a directory.")


def checked_path(root, relative):
    path = root
    for part in relative.parts:
        path = path / part
        entry_stat(path)
    return path


def regular_file(root, relative):
    path = checked_path(root, relative)
    if not path.is_file():
        raise ValueError(f"File is missing or is not a regular file: {relative}")
    return path


def file_digest(path):
    digest = hashlib.sha256()
    with open_regular_file(path) as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def skill_files(root, value):
    skill_path = relative_path(value)
    if len(skill_path.parts) != 3 or skill_path.parts[:2] != (".agents", "skills"):
        raise ValueError("Skills must be selected from .agents/skills/<name>.")
    skill_name = slug(skill_path.name)
    entry = regular_file(root, skill_path / "SKILL.md")
    frontmatter = re.match(r"^---\n(.*?)\n---(?:\n|$)", entry.read_text(encoding="utf-8"), re.S)
    if not frontmatter or not re.search(
        rf'^name:\s*["\']?{re.escape(skill_name)}["\']?\s*$', frontmatter[1], re.M
    ):
        raise ValueError(f"SKILL.md must declare name: {skill_name}")

    yield skill_path / "SKILL.md"
    references = checked_path(root, skill_path / "references")
    if references.exists():
        for member in sorted(references.rglob("*")):
            relative = relative_path(member.relative_to(root).as_posix())
            source = checked_path(root, relative)
            if source.is_dir():
                continue
            if source.suffix.lower() != ".md":
                raise ValueError(f"Only Markdown skill references are supported: {relative}")
            regular_file(root, relative)
            yield relative


def project_directory(store, project):
    return checked_path(store.resolve(), PurePosixPath(slug(project)))


def save(args):
    source = args.workspace.resolve(strict=True)
    note = relative_path(args.note)
    if note.suffix.lower() != ".md":
        raise ValueError("The handoff note must be a Markdown file.")
    files = {note: "note"}
    for value in args.file:
        relative = relative_path(value)
        if relative.parts[0].casefold() == ".agents":
            raise ValueError("Use --skill for skill files.")
        files.setdefault(relative, "file")
    for value in args.skill:
        for relative in skill_files(source, value):
            files[relative] = "skill"
    if files.get(note) != "note" or note.parts[0].casefold() == ".agents":
        raise ValueError("Choose a note outside the skills directory.")
    if len({path.as_posix().casefold() for path in files}) != len(files):
        raise ValueError("Selected files have conflicting names.")
    for relative in files:
        regular_file(source, relative)

    project = project_directory(args.store, args.project)
    project.mkdir(mode=0o700, parents=True, exist_ok=True)
    now, version = new_version()
    with tempfile.TemporaryDirectory(prefix=".save-", dir=project) as stage:
        workspace = Path(stage) / "workspace"
        entries = []
        for relative, kind in sorted(files.items()):
            target = workspace / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(regular_file(source, relative), target)
            entries.append({"path": relative.as_posix(), "kind": kind, "sha256": file_digest(target)})
        manifest = {
            "format": 1,
            "project": args.project,
            "version": version,
            "saved_at": now.isoformat(),
            "note": note.as_posix(),
            "files": entries,
        }
        (Path(stage) / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        Path(stage).rename(project / version)
    return manifest


def new_version():
    now = datetime.now(timezone.utc)
    return now, now.strftime("%Y%m%dT%H%M%S%fZ-") + uuid.uuid4().hex[:12]


def id_string(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{32}", value):
        raise ValueError("Expected a 32-character lowercase device or request ID.")
    return value


def canonical_manifest(manifest):
    return json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def manifest_hash(manifest):
    return hashlib.sha256(canonical_manifest(manifest)).hexdigest()


def update_manifest(project, device, base, request_id, entries):
    now, version = new_version()
    return {
        "format": 2, "project_id": project, "device_id": device, "base_version": base,
        "request_id": request_id, "version": version, "saved_at": now.isoformat(),
        "files": [{"path": path.as_posix(), "sha256": digest} for path, _, digest in sorted(entries)],
    }


def version_time(version, *, now=None):
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError("Invalid handoff version.")
    try:
        timestamp = datetime.strptime(version.split("-")[0], "%Y%m%dT%H%M%S%fZ").replace(tzinfo=timezone.utc)
    except ValueError as error:
        raise ValueError("Invalid UTC timestamp in handoff version.") from error
    if timestamp - (now if now is not None else datetime.now(timezone.utc)) > VERSION_CLOCK_SKEW:
        raise ValueError("Handoff version is more than five minutes in the future. Check the device clocks.")
    return timestamp


def check_version(version):
    version_time(version)
    return version


def latest_version(versions):
    now = datetime.now(timezone.utc)
    candidates = []
    for version in versions:
        try:
            candidates.append((version_time(version, now=now), version))
        except ValueError:
            continue
    return max(candidates)[1] if candidates else None


def validate_manifest(manifest, project, version, *, format=1, allow_env=None):
    timestamp = version_time(version)
    if format == 2:
        return validate_update(manifest, project, version, timestamp, allow_env=allow_env)
    if not isinstance(manifest, dict) or (
        manifest.get("format"), manifest.get("project"), manifest.get("version")
    ) != (1, project, version):
        raise ValueError("The handoff metadata does not match the requested version.")
    entries = manifest.get("files")
    if not isinstance(entries, list) or not entries:
        raise ValueError("The handoff has no file list.")

    paths = set()
    notes = []
    validated = []
    for entry in entries:
        if not isinstance(entry, dict) or not all(
            isinstance(entry.get(key), str) for key in ("path", "kind", "sha256")
        ):
            raise ValueError("The handoff contains an invalid file entry.")
        relative = relative_path(entry["path"])
        name = relative.as_posix().casefold()
        kind = entry["kind"]
        if name in paths or kind not in {"note", "file", "skill"}:
            raise ValueError("The handoff contains a duplicate or unknown file entry.")
        paths.add(name)
        if kind == "note":
            notes.append(entry["path"])
        if relative.parts[0].casefold() == ".agents":
            if kind != "skill" or len(relative.parts) < 4 or relative.parts[:2] != (".agents", "skills"):
                raise ValueError("The handoff contains an invalid skill path.")
            skill = slug(relative.parts[2])
            if relative.parts[3:] != ("SKILL.md",) and (
                len(relative.parts) < 5 or relative.parts[3] != "references" or relative.suffix.lower() != ".md"
            ):
                raise ValueError(f"Unsupported skill content in {skill}.")
        elif kind == "skill":
            raise ValueError("Skill content must be inside .agents/skills.")
        validated.append((relative, entry["sha256"]))
    if notes != [manifest.get("note")] or PurePosixPath(notes[0]).suffix.lower() != ".md":
        raise ValueError("The handoff note is missing or invalid.")
    return validated


def validate_update(manifest, project, version, timestamp, *, allow_env=None):
    keys = {"format", "project_id", "device_id", "base_version", "request_id", "version", "saved_at", "files"}
    if (not isinstance(manifest, dict) or set(manifest) != keys
            or (manifest["format"], manifest["project_id"], manifest["version"]) != (2, project, version)
            or manifest["saved_at"] != timestamp.isoformat()):
        raise ValueError("The sync manifest does not match the requested project and version.")
    id_string(manifest["device_id"])
    id_string(manifest["request_id"])
    base = manifest["base_version"]
    if base is not None and (check_version(base) == version):
        raise ValueError("An update cannot name itself as its base.")
    entries = manifest["files"]
    if not isinstance(entries, list) or (not entries and base is None):
        raise ValueError("The sync update has no file list.")
    files = []
    for entry in entries:
        if (not isinstance(entry, dict) or set(entry) != {"path", "sha256"}
                or not isinstance(entry["path"], str) or not isinstance(entry["sha256"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])):
            raise ValueError("The sync update contains an invalid file entry.")
        relative = relative_path(entry["path"], portable=True, allow_env=allow_env)
        if any(part.casefold() in {".agents", ".obsidian"} for part in relative.parts):
            raise ValueError(f"Excluded from continuous sync: {relative}")
        files.append((relative, entry["sha256"]))
    check_workspace_paths((relative for relative, _ in files), portable=True, allow_env=allow_env)
    return files


def load_snapshot(store, project, version=None):
    directory = project_directory(store, project)
    if version is None:
        version = latest_version(
            p.name for p in directory.iterdir()
            if not p.is_symlink() and p.is_dir() and (p / "manifest.json").is_file()
        )
        if version is None:
            raise ValueError(f"No handoffs saved for {project}.")
    snapshot = checked_path(directory, PurePosixPath(check_version(version)))
    manifest_file = regular_file(snapshot, PurePosixPath("manifest.json"))
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    files = [
        (relative, regular_file(snapshot, PurePosixPath("workspace") / relative), digest)
        for relative, digest in validate_manifest(manifest, project, version)
    ]
    return manifest, files


def restore(manifest, files, destination):
    destination = workspace_path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".open-", dir=destination.parent) as stage:
        workspace = Path(stage) / "workspace"
        workspace.mkdir(mode=0o700)
        for relative, stored, expected in files:
            target = workspace / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(stored, target)
            if file_digest(target) != expected:
                raise ValueError(f"File verification failed: {relative}")

        with workspace_lock(destination):
            try:
                rename_new(workspace, destination)
            except FileExistsError as error:
                raise FileExistsError(f"Workspace already exists: {destination}") from error
    return {**manifest, "workspace": str(destination)}
