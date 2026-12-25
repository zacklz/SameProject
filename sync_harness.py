"""Cross-harness skill and local project registry synchronization.

One command (`sameproject.py harness sync`) installs/updates the SameProject
skill and auto-generated `LOCAL_STATE.md` across every AI harness detected on
the current machine (Antigravity, Claude Code, Codex, Cursor, WorkBuddy,
CodeBuddy, Gemini CLI, Windsurf, OpenClaw, OpenCode, Trae, Qoder, ZCode, etc.),
without modifying any harness's main rule file (AGENTS.md / CLAUDE.md).
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil


SKILL_NAME = "sameproject"
LOCAL_STATE_FILENAME = "LOCAL_STATE.md"

# (id, display_name, relative_root_from_home, skills_subpath, always_create)
HARNESS_SPECS = (
    ("agents", "Shared Agents Hub (Antigravity / Standard)", (".agents",), ("skills",), True),
    ("claude", "Claude Code", (".claude",), ("skills",), False),
    ("codex", "Codex", (".codex",), ("skills",), False),
    ("cursor", "Cursor", (".cursor",), ("skills",), False),
    ("workbuddy", "WorkBuddy", (".workbuddy",), ("skills",), False),
    ("codebuddy", "CodeBuddy", (".codebuddy",), ("skills",), False),
    ("gemini", "Gemini / Antigravity Config", (".gemini", "config"), ("skills",), False),
    ("zcode", "ZCode", (".zcode",), ("skills",), False),
    ("windsurf", "Windsurf", (".windsurf",), ("skills",), False),
    ("windsurf-codeium", "Windsurf (Codeium)", (".codeium", "windsurf"), ("skills",), False),
    ("openclaw", "OpenClaw", (".openclaw",), ("skills",), False),
    ("opencode", "OpenCode", (".config", "opencode"), ("skills",), False),
    ("trae", "Trae", (".trae",), ("skills",), False),
    ("qoder", "Qoder", (".qoder",), ("skills",), False),
)


def _repo_root():
    return Path(__file__).resolve().parent


def _source_skill_file():
    return _repo_root() / ".agents" / "skills" / SKILL_NAME / "SKILL.md"


def _canonical_skill_dir(home):
    return Path(home).expanduser() / ".agents" / "skills" / SKILL_NAME


def _load_local_bindings(state_root):
    projects_dir = Path(state_root).expanduser() / "projects"
    if not projects_dir.is_dir():
        return []
    rows = []
    for entry in sorted(projects_dir.iterdir()):
        if entry.name.startswith(".") or not entry.is_dir():
            continue
        binding_file = entry / "binding.json"
        if not binding_file.is_file():
            continue
        try:
            binding = json.loads(binding_file.read_text(encoding="utf-8"))
            state_file = entry / "state.json"
            state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.is_file() else {}
        except (OSError, ValueError):
            continue
        ws = Path(binding["workspace"])
        handoffs = []
        for candidate in ("HANDOFF.md", "notes/progress.md", "WORKSPACE_INDEX.md"):
            if (ws / candidate).is_file():
                handoffs.append(candidate)
        rows.append({
            "project": binding.get("project", entry.name),
            "workspace": binding.get("workspace", ""),
            "server": binding.get("server", ""),
            "mode": binding.get("mode", "dirs"),
            "companion": bool(binding.get("companion", False)),
            "companion_source": binding.get("companion_source"),
            "head": state.get("head"),
            "last_success": state.get("last_success"),
            "error": state.get("error"),
            "handoffs": handoffs,
        })
    return rows


def render_local_state_markdown(state_root, client_script=None):
    """Build a secret-free machine-level project registry for all local harnesses."""
    state_path = Path(state_root).expanduser()
    script_path = Path(client_script) if client_script else (_repo_root() / "sameproject.py")
    bindings = _load_local_bindings(state_path)
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    lines = [
        "# SameProject Local Machine Registry (Auto-Generated)",
        "",
        "> This file is automatically maintained by `sameproject.py harness sync` and",
        "> shared by every AI harness on this machine. Never put tokens or passwords here.",
        "",
        f"- **Updated (UTC)**: `{now_str}`",
        f"- **Client CLI**: `{script_path}`",
        f"- **State Directory**: `{state_path}`",
        f"- **Bound Projects**: {len(bindings)}",
        "",
        "## Quick Instructions for Any AI Harness on This Machine",
        "",
        "1. All harnesses on this computer share the **same** local workspaces, credentials, and background sync daemon.",
        "2. Before resuming work on a bound project, run `sync --project <PROJECT>` and read its handoff note (`HANDOFF.md` or `notes/progress.md`).",
        "3. Before switching tools or devices, update the project's handoff note and run `sync --project <PROJECT>`.",
        "4. After binding a new project or updating SameProject, run `harness sync` once to refresh every installed harness.",
        "",
        "## Locally Bound Projects",
        "",
    ]
    if not bindings:
        lines.append("_No projects are bound on this machine yet. Run `projects --server <URL>` and `join` to bind one._")
    else:
        lines.append("| Project ID | Local Workspace | Server | Mode | Handoff Notes | Status |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for item in bindings:
            ws_display = item["workspace"]
            if item["companion"] and item["companion_source"]:
                ws_display = f"{item['companion_source']} (companion: {item['workspace']})"
            handoff_str = ", ".join(f"`{h}`" for h in item["handoffs"]) if item["handoffs"] else "-"
            status_str = f"error: {item['error']}" if item["error"] else ("synced" if item["head"] else "pending")
            mode_str = "companion" if item["companion"] else item["mode"]
            lines.append(
                f"| `{item['project']}` | `{ws_display}` | `{item['server']}` | `{mode_str}` | {handoff_str} | {status_str} |"
            )
    lines.append("")
    return "\n".join(lines), len(bindings)


def _write_text_atomic(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.tmp-{os.getpid()}"
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)


def _copy_skill_tree(source_dir, target_dir):
    if target_dir.is_symlink():
        target_dir.unlink()
    target_dir.mkdir(parents=True, exist_ok=True)
    for filename in ("SKILL.md", LOCAL_STATE_FILENAME):
        src = source_dir / filename
        if src.is_file():
            _write_text_atomic(target_dir / filename, src.read_text(encoding="utf-8"))


def _remove_path_safe(target):
    if target.is_symlink() or target.is_file():
        target.unlink()
    elif target.is_dir():
        shutil.rmtree(target)


def _same_resolved(path_a, path_b):
    try:
        return path_a.resolve() == path_b.resolve()
    except OSError:
        return False


def _link_or_copy_skill(canonical_dir, target_dir, *, prefer_symlink=True):
    """Link target_dir -> canonical_dir (relative symlink on POSIX), falling back to copy."""
    target_dir.parent.mkdir(parents=True, exist_ok=True)

    # Already a symlink pointing to canonical_dir
    if target_dir.is_symlink() and _same_resolved(target_dir, canonical_dir):
        return "symlink"

    # Never follow an unrelated symlink or delete user custom files outside our skill name
    if target_dir.is_symlink() or target_dir.exists():
        _remove_path_safe(target_dir)

    if prefer_symlink:
        try:
            rel_target = os.path.relpath(canonical_dir, start=target_dir.parent)
            os.symlink(rel_target, target_dir, target_is_directory=True)
            return "symlink"
        except OSError:
            pass

    _copy_skill_tree(canonical_dir, target_dir)
    return "copy"


def _detect_harnesses(home, extra_dirs=None):
    home_path = Path(home).expanduser()
    detected = []
    skipped = []
    seen_targets = set()

    for spec_id, label, root_parts, skills_parts, always in HARNESS_SPECS:
        root_dir = home_path.joinpath(*root_parts)
        exists = root_dir.is_dir()
        if not always and not exists:
            skipped.append(spec_id)
            continue
        target_dir = root_dir.joinpath(*skills_parts, SKILL_NAME)
        key = str(target_dir)
        if key in seen_targets:
            continue
        seen_targets.add(key)
        detected.append({
            "harness": spec_id,
            "label": label,
            "root": root_dir,
            "target": target_dir,
            "canonical": spec_id == "agents",
        })

    for idx, extra in enumerate(extra_dirs or ()):
        extra_path = Path(extra).expanduser()
        target_dir = extra_path if extra_path.name == SKILL_NAME else (extra_path / SKILL_NAME)
        key = str(target_dir)
        if key in seen_targets:
            continue
        seen_targets.add(key)
        detected.append({
            "harness": f"extra-{idx + 1}",
            "label": f"Custom ({extra_path})",
            "root": extra_path,
            "target": target_dir,
            "canonical": False,
        })

    return detected, skipped


def sync_harnesses(state_root, *, home=None, extra_dirs=None, prefer_symlink=None):
    """Sync SKILL.md and LOCAL_STATE.md to canonical hub and all detected local harnesses."""
    home_path = Path(home).expanduser() if home is not None else Path.home()
    state_path = Path(state_root).expanduser()
    source_skill = _source_skill_file()
    if not source_skill.is_file():
        raise FileNotFoundError(f"Source SKILL.md not found at {source_skill}")

    canonical_dir = _canonical_skill_dir(home_path)
    # Never write through a symlinked canonical skill directory pointing elsewhere
    if canonical_dir.is_symlink():
        canonical_dir.unlink()
    canonical_dir.mkdir(parents=True, exist_ok=True)

    skill_text = source_skill.read_text(encoding="utf-8")
    _write_text_atomic(canonical_dir / "SKILL.md", skill_text)

    local_state_md, project_count = render_local_state_markdown(state_path)
    _write_text_atomic(canonical_dir / LOCAL_STATE_FILENAME, local_state_md)

    if prefer_symlink is None:
        prefer_symlink = (os.name != "nt")

    detected, skipped = _detect_harnesses(home_path, extra_dirs=extra_dirs)
    synced = []
    for entry in detected:
        target = entry["target"]
        if entry["canonical"] or _same_resolved(target, canonical_dir) and not target.is_symlink():
            mode = "canonical"
        else:
            mode = _link_or_copy_skill(canonical_dir, target, prefer_symlink=prefer_symlink)
        synced.append({
            "harness": entry["harness"],
            "label": entry["label"],
            "path": str(target),
            "mode": mode,
        })

    return {
        "status": "synced",
        "canonical_dir": str(canonical_dir),
        "local_state_file": str(canonical_dir / LOCAL_STATE_FILENAME),
        "projects_indexed": project_count,
        "synced_count": len(synced),
        "synced": synced,
        "skipped_not_installed": skipped,
    }


def refresh_harness_state_if_installed(state_root, *, home=None):
    """Best-effort refresh of LOCAL_STATE.md after register/join when using default state."""
    home_path = Path(home).expanduser() if home is not None else Path.home()
    state_path = Path(state_root).expanduser()
    default_state = home_path / ".sameproject"
    try:
        if state_path.resolve() != default_state.resolve():
            return False
    except OSError:
        return False
    canonical_dir = _canonical_skill_dir(home_path)
    if not canonical_dir.is_dir() or canonical_dir.is_symlink():
        return False
    try:
        local_state_md, _ = render_local_state_markdown(state_path)
        _write_text_atomic(canonical_dir / LOCAL_STATE_FILENAME, local_state_md)
        # Also refresh any copy-mode harnesses (e.g. Windows without symlink privilege)
        detected, _ = _detect_harnesses(home_path)
        for entry in detected:
            target = entry["target"]
            if entry["canonical"] or target.is_symlink() or not target.is_dir():
                continue
            if (target / "SKILL.md").is_file():
                _write_text_atomic(target / LOCAL_STATE_FILENAME, local_state_md)
        return True
    except OSError:
        return False


def harness_status(state_root, *, home=None, extra_dirs=None):
    """Inspect which local harnesses are installed and whether SameProject skill is synced."""
    home_path = Path(home).expanduser() if home is not None else Path.home()
    state_path = Path(state_root).expanduser()
    canonical_dir = _canonical_skill_dir(home_path)
    source_skill = _source_skill_file()
    source_text = source_skill.read_text(encoding="utf-8") if source_skill.is_file() else ""
    bindings = _load_local_bindings(state_path)

    detected, skipped = _detect_harnesses(home_path, extra_dirs=extra_dirs)
    items = []
    for entry in detected:
        target = entry["target"]
        skill_file = target / "SKILL.md"
        if target.is_symlink():
            if _same_resolved(target, canonical_dir) and skill_file.is_file():
                state = "synced"
                mode = "symlink"
            else:
                state = "outdated_symlink"
                mode = "symlink"
        elif target.is_dir() and skill_file.is_file():
            cur_text = skill_file.read_text(encoding="utf-8", errors="replace")
            if entry["canonical"]:
                state = "synced" if cur_text == source_text else "outdated"
                mode = "canonical"
            else:
                state = "synced" if cur_text == source_text else "outdated_copy"
                mode = "copy"
        else:
            state = "missing"
            mode = "none"
        items.append({
            "harness": entry["harness"],
            "label": entry["label"],
            "path": str(target),
            "state": state,
            "mode": mode,
            "has_local_state": (target / LOCAL_STATE_FILENAME).is_file(),
        })

    return {
        "canonical_dir": str(canonical_dir),
        "projects_bound": len(bindings),
        "harnesses": items,
        "skipped_not_installed": skipped,
    }


def uninstall_harnesses(*, home=None, extra_dirs=None):
    """Remove SameProject skill entries from all detected local harnesses (never touches project files)."""
    home_path = Path(home).expanduser() if home is not None else Path.home()
    detected, _ = _detect_harnesses(home_path, extra_dirs=extra_dirs)
    removed = []
    # Remove non-canonical symlinks/copies first, canonical hub last
    ordered = sorted(detected, key=lambda item: item["canonical"])
    for entry in ordered:
        target = entry["target"]
        if target.is_symlink() or target.exists():
            _remove_path_safe(target)
            removed.append({"harness": entry["harness"], "path": str(target)})
    return {"status": "uninstalled", "removed_count": len(removed), "removed": removed}
