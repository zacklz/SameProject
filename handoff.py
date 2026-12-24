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

from workspace_fs import entry_stat, open_regular_file, rename_new, workspace_lock, workspace_path


SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
VERSION = re.compile(r"[0-9]{8}T[0-9]{12}Z-[0-9a-f]{12}")
VERSION_CLOCK_SKEW = timedelta(minutes=5)
RESTRICTED = {".git", ".ssh", ".aws", "node_modules", "secrets", "credentials", "auth.json"}
RESTRICTED_SUFFIXES = {".key", ".pem", ".p12", ".pfx", ".sqlite", ".sqlite3", ".db"}


def slug(value):
    if not SLUG.fullmatch(value) or len(value) > 64:
        raise ValueError("Use a lowercase project ID with letters, digits, and hyphens.")
    return value


def relative_path(value):
    path = PurePosixPath(value)
    if not value or "\\" in value or any(ord(char) < 32 for char in value):
        raise ValueError(f"Invalid project path: {value!r}")
    if any(part in {"", ".", ".."} for part in value.split("/")):
        raise ValueError(f"Use a relative project path: {value!r}")
    for part in path.parts:
        if os.name == "nt" and (
            any(char in part for char in '<>:"|?*')
            or part.endswith((" ", "."))
            or PureWindowsPath(part).is_reserved()
        ):
            raise ValueError(f"Invalid Windows project path: {value!r}")
        lower = part.casefold()
        if lower in RESTRICTED or lower.startswith((".env", "credentials.")):
            raise ValueError(f"Excluded from handoff: {value}")
    if path.suffix.casefold() in RESTRICTED_SUFFIXES:
        raise ValueError(f"Excluded from handoff: {value}")
    return path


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
    now = datetime.now(timezone.utc)
    version = now.strftime("%Y%m%dT%H%M%S%fZ-") + uuid.uuid4().hex[:12]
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


def validate_manifest(manifest, project, version):
    check_version(version)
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
