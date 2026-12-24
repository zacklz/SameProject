"""Plan and recover add-only application of a handoff to an existing workspace."""

from difflib import unified_diff
import json
import os
from pathlib import Path
import shutil
import stat
from tempfile import TemporaryDirectory
from unicodedata import normalize

from handoff import check_version, file_digest, regular_file, relative_path, validate_manifest
from workspace_fs import (
    entry_stat, link_into_workspace, open_regular_file, rename_new, sync_directory, workspace_lock, workspace_path,
)


PRIVATE_NAMES = {
    ".netrc", ".npmrc", ".pypirc", ".git-credentials", ".gitconfig", ".gnupg",
    "config.toml", "settings.local.json", "mcp_config.json", "mcp.json", ".mcp.json",
    "credentials.json", "token.json", "tokens.json", "id_rsa", "id_ed25519",
}
PRIVATE_DIRS = {".codex", ".claude", ".cursor", ".gemini", ".grok", ".workbuddy", ".zcode", ".cc-connect"}
DATABASE_SIDECARS = tuple(f"{suffix}-{extension}" for suffix in (".db", ".sqlite", ".sqlite3")
                           for extension in ("wal", "shm", "journal"))
MAX_TEXT_DIFF_BYTES = 256 * 1024


class MergeConflict(Exception):
    def __init__(self, report):
        super().__init__("Workspace merge has conflicts.")
        self.report = report


def merge_paths(files):
    names = set()
    spellings = {}
    for relative, _, _ in files:
        parts = relative_path(relative.as_posix()).parts
        lower = tuple(normalize("NFC", part).casefold() for part in parts)
        if (
            any(part in PRIVATE_NAMES or part in PRIVATE_DIRS for part in lower)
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


def workspace_identity(destination):
    info = entry_stat(destination)
    if info is None or not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"Merge requires an existing workspace directory: {destination}")
    return (info.st_dev, info.st_ino)


def destination_entry(root, relative):
    current = root
    for index, part in enumerate(relative.parts):
        current = current / part
        info = entry_stat(current)
        if info is None or not stat.S_ISDIR(info.st_mode) or index == len(relative.parts) - 1:
            return current, info
    raise ValueError("A workspace file path is required.")


def plan(manifest, files, destination):
    report = {
        "status": "planned", "project": manifest["project"], "version": manifest["version"],
        "workspace": str(destination), "note": manifest["note"], "added": [], "skipped": [],
        "conflicts": [],
    }
    for relative, _, expected in files:
        target, info = destination_entry(destination, relative)
        name = relative.as_posix()
        if info is None:
            report["added"].append(name)
        elif target == destination / relative and stat.S_ISREG(info.st_mode) and file_digest(target) == expected:
            report["skipped"].append(name)
        else:
            report["conflicts"].append({
                "path": name,
                "local_path": target.relative_to(destination).as_posix(),
                "reason": "different-content" if target == destination / relative and stat.S_ISREG(info.st_mode)
                else "path-type",
            })
    return report


def verify_files(files):
    merge_paths(files)
    for relative, source, expected in files:
        if file_digest(source) != expected:
            raise ValueError(f"File verification failed: {relative}")


def checked_copy(source, target, expected):
    with open_regular_file(source) as original, target.open("xb") as copy:
        shutil.copyfileobj(original, copy)
        copy.flush()
        os.fsync(copy.fileno())
    if file_digest(target) != expected:
        raise ValueError(f"File verification failed: {target.name}")


def limited_text(path):
    with path.open("rb") as file:
        data = file.read(MAX_TEXT_DIFF_BYTES + 1)
    if b"\0" in data or len(data) > MAX_TEXT_DIFF_BYTES:
        return None
    try:
        return data.decode("utf-8").splitlines(keepends=True)
    except UnicodeDecodeError:
        return None


def record_conflicts(report, files, destination):
    sources = {relative.as_posix(): (source, digest) for relative, source, digest in files}
    with TemporaryDirectory(prefix=".merge-conflicts-", dir=destination.parent) as temporary:
        stage = Path(temporary)
        for index, conflict in enumerate(report["conflicts"], start=1):
            name = conflict["path"]
            incoming, digest = sources[name]
            artifact = stage / "incoming" / name
            artifact.parent.mkdir(parents=True, exist_ok=True)
            checked_copy(incoming, artifact, digest)

            relative = relative_path(conflict["local_path"])
            local, info = destination_entry(destination, relative)
            local_copy = stage / "local" / relative
            retained = local == destination / relative and info is not None and stat.S_ISREG(info.st_mode)
            if retained:
                local_copy.parent.mkdir(parents=True, exist_ok=True)
                if not local_copy.exists():
                    with open_regular_file(local) as original, local_copy.open("xb") as copy:
                        shutil.copyfileobj(original, copy)
                before, after = limited_text(local_copy), limited_text(artifact)
            else:
                before = after = None

            diff_name = f"diffs/{index:04d}.diff"
            diff = stage / diff_name
            diff.parent.mkdir(parents=True, exist_ok=True)
            if before is not None and after is not None:
                lines = unified_diff(before, after, f"local/{relative}", f"incoming/{name}")
                changes = "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
                                  for line in lines)
            else:
                original = (f"{local_copy.stat().st_size} bytes, SHA-256 {file_digest(local_copy)}"
                            if retained else "path retained in workspace")
                changes = (f"Local {relative}: {original}\n"
                           f"Incoming {name}: {artifact.stat().st_size} bytes, SHA-256 {digest}\n")
            diff.write_text(changes, encoding="utf-8")
            conflict.update({"incoming": f"incoming/{name}", "diff": diff_name})
            if retained:
                conflict["local_copy"] = f"local/{relative}"

        output = destination.with_name(f".{destination.name}.sameproject-{stage.name.lstrip('.')}")
        report["conflict_directory"] = str(output)
        (stage / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        rename_new(stage, output)


def reject_conflicts(report, files, destination, *, dry_run=False):
    if report["conflicts"]:
        report["status"] = "conflict"
        if not dry_run:
            record_conflicts(report, files, destination)
        raise MergeConflict(report)


def prepare_transaction(journal, manifest, files, identity):
    with TemporaryDirectory(prefix=".merge-prepare-", dir=journal.parent) as temporary:
        stage = Path(temporary)
        for relative, original, expected in files:
            staged = stage / "workspace" / relative
            staged.parent.mkdir(parents=True, exist_ok=True)
            checked_copy(original, staged, expected)
        with (stage / "journal.json").open("x", encoding="utf-8") as file:
            json.dump({"manifest": manifest, "identity": identity}, file, ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())
        for directory, _, _ in os.walk(stage, topdown=False):
            sync_directory(directory)
        rename_new(stage, journal)
        sync_directory(journal.parent)


def finish_transaction(journal, destination, project, requested=None):
    info = entry_stat(journal)
    if info is None or not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"Invalid workspace merge journal: {journal}")

    record = json.loads(regular_file(journal, Path("journal.json")).read_text(encoding="utf-8"))
    if not isinstance(record, dict) or not isinstance(record.get("manifest"), dict):
        raise ValueError(f"Invalid workspace merge journal: {journal}")
    manifest = record["manifest"]
    if manifest.get("project") != project:
        raise ValueError(f"Pending merge for another project at {journal}. Retry that project first.")
    if requested is not None and requested != manifest.get("version"):
        raise ValueError(f"Pending merge is for version {manifest.get('version')}. Retry that version first.")
    identity = workspace_identity(destination)
    if record.get("identity") != list(identity):
        raise ValueError(f"Workspace was replaced since the merge was prepared: {journal}")
    files = [
        (relative, regular_file(journal, Path("workspace") / relative), digest)
        for relative, digest in validate_manifest(manifest, project, manifest.get("version"))
    ]
    verify_files(files)
    report = plan(manifest, files, destination)
    report["journal"] = str(journal)
    reject_conflicts(report, files, destination)

    # Link a disposable, verified copy. An editor that changes a published file
    # in place must not also modify the journal copy used for recovery.
    selected = set(report["added"])
    with TemporaryDirectory(prefix=".publish-", dir=journal) as temporary:
        copy = Path(temporary) / "file"
        for relative, source, digest in files:
            if relative.as_posix() not in selected:
                continue
            checked_copy(source, copy, digest)
            try:
                link_into_workspace(copy, destination, relative, identity)
            except (FileExistsError, NotADirectoryError):
                current = plan(manifest, files, destination)
                current["journal"] = str(journal)
                reject_conflicts(current, files, destination)
                if relative.as_posix() not in current["skipped"]:
                    raise
            finally:
                copy.unlink()

    if workspace_identity(destination) != identity:
        raise ValueError("Workspace changed while applying the merge.")
    final = plan(manifest, files, destination)
    final["journal"] = str(journal)
    reject_conflicts(final, files, destination)
    if final["added"]:
        raise ValueError("Workspace changed while applying the merge. Retry to resume it.")

    # Retire the journal only after the complete result was verified.
    with TemporaryDirectory(prefix=".merge-complete-", dir=journal.parent) as temporary:
        rename_new(journal, Path(temporary) / "journal")
        sync_directory(journal.parent)
    report.pop("journal")
    report["status"] = "merged"
    return report


def merge(source, destination, project, *, dry_run=False, version=None):
    if version is not None:
        check_version(version)
    destination = workspace_path(destination)
    workspace_identity(destination)
    journal = destination.with_name(f".{destination.name}.sameproject-merge")
    if dry_run:
        if entry_stat(journal) is not None:
            raise ValueError(f"Pending merge at {journal}. Retry without --dry-run to recover it.")
        with source() as (manifest, files):
            verify_files(files)
            report = plan(manifest, files, destination)
            reject_conflicts(report, files, destination, dry_run=True)
            return report

    with workspace_lock(destination):
        try:
            if entry_stat(journal) is not None:
                report = finish_transaction(journal, destination, project, version)
                report["recovered"] = True
                return report

            with source() as (manifest, files):
                identity = workspace_identity(destination)
                verify_files(files)
                report = plan(manifest, files, destination)
                reject_conflicts(report, files, destination)
                if report["added"]:
                    prepare_transaction(journal, manifest, files, identity)
                    return finish_transaction(journal, destination, project)

                report["status"] = "merged"
                return report
        except (OSError, ValueError) as error:
            if journal.exists():
                raise OSError(f"Pending merge at {journal}. Retry the same project to recover it. {error}") from error
            raise
