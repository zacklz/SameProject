"""Conservative three-way merges for explicit file sets."""

from difflib import SequenceMatcher, unified_diff
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from workspace_fs import rename_new
from workspace_merge import MAX_TEXT_DIFF_BYTES, MergeConflict


MAX_MERGE_LINES = 1500


def checksum(data):
    return sha256(data).hexdigest() if data is not None else None


def text_lines(data):
    if data is None or b"\0" in data or len(data) > MAX_TEXT_DIFF_BYTES:
        return None
    try:
        lines = data.decode("utf-8").splitlines(keepends=True)
    except UnicodeDecodeError:
        return None
    return lines if len(lines) <= MAX_MERGE_LINES else None


def edits(base, other):
    matcher = SequenceMatcher(None, base, other, autojunk=False)
    return [(start, end, other[left:right]) for action, start, end, left, right
            in matcher.get_opcodes() if action != "equal"]


def overlaps(first, second):
    start, end, _ = first
    later, stop, _ = second
    if start == later:
        return True
    return start < stop and later < end


def merge_text(base, local, remote):
    base, local, remote = (text_lines(data) for data in (base, local, remote))
    if base is None or local is None or remote is None:
        return None, "binary-or-large-file"
    left, right = edits(base, local), edits(base, remote)
    result = []
    i = j = cursor = 0
    while i < len(left) or j < len(right):
        if i == len(left):
            change = right[j]
            j += 1
        elif j == len(right):
            change = left[i]
            i += 1
        elif left[i] == right[j]:
            change = left[i]
            i, j = i + 1, j + 1
        elif overlaps(left[i], right[j]):
            return None, "overlapping-text-edits"
        elif left[i][0] < right[j][0]:
            change = left[i]
            i += 1
        else:
            change = right[j]
            j += 1
        start, end, replacement = change
        result.extend(base[cursor:start])
        result.extend(replacement)
        cursor = end
    result.extend(base[cursor:])
    return "".join(result).encode("utf-8"), None


def merge_trees(base, local, remote):
    result, conflicts = {}, {}
    for path in sorted(base.keys() | local.keys() | remote.keys()):
        before, here, there = base.get(path), local.get(path), remote.get(path)
        if here == there:
            if here is not None:
                result[path] = here
        elif before == there:
            if here is not None:
                result[path] = here
        elif before == here:
            if there is not None:
                result[path] = there
        elif before is None:
            conflicts[path] = "independent-additions"
        elif here is None or there is None:
            conflicts[path] = "delete-modify-conflict"
        else:
            updated, reason = merge_text(before, here, there)
            if reason is not None:
                conflicts[path] = reason
            else:
                result[path] = updated
    return result, conflicts


def record_sync_conflicts(
    workspace, project, conflicts, base, local, remote, *, journal=None, head=None, conflict_root=None
):
    report = {"project": project, "workspace": str(workspace), "status": "conflict", "conflicts": []}
    if head is not None:
        report["remote_head"] = head
    if journal is not None:
        report["journal"] = str(journal)
    parent = conflict_root if conflict_root is not None else workspace.parent
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".sync-conflicts-", dir=parent) as temporary:
        stage = Path(temporary)
        for index, (path, reason) in enumerate(sorted(conflicts.items()), 1):
            item = {"path": path.as_posix(), "reason": reason}
            report["conflicts"].append(item)
            for label, tree in (("base", base), ("local", local), ("remote", remote)):
                data = tree.get(path)
                if data is not None:
                    target = stage / label / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(data)
                    item[label] = f"{label}/{path.as_posix()}"
            delta = f"diffs/{index:04d}.diff"
            item["diff"] = delta
            target = stage / delta
            target.parent.mkdir(exist_ok=True)
            a, b = (text_lines(tree.get(path)) for tree in (local, remote))
            if a is not None and b is not None:
                changes = unified_diff(a, b, f"local/{path}", f"remote/{path}")
                text = "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
                               for line in changes)
            else:
                text = "\n".join(f"{label}: SHA-256 {checksum(tree.get(path)) or 'absent'}"
                                 for label, tree in (("base", base), ("local", local), ("remote", remote))) + "\n"
            with target.open("w", encoding="utf-8", newline="") as output:
                output.write(text)
        if conflict_root is not None:
            output = parent / f"conflict-{stage.name.lstrip('.')}"
        else:
            output = workspace.with_name(f".{workspace.name}.sameproject-{stage.name.lstrip('.')}")
        report["conflict_directory"] = str(output)
        (stage / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        rename_new(stage, output)
    raise MergeConflict(report)
