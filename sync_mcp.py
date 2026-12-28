"""Built-in MCP (Model Context Protocol — Streamable HTTP) endpoint for SameProject.

Provides remote AI agents (Gemini Task Mode, Claude, Codex, Cursor, Antigravity)
with controlled read/write access to synced projects over POST /mcp.

Security invariants:
- Every request requires Bearer token auth (master token or revocable device token).
- .env, .env.*, *.env, secrets/, private keys, and databases are ALWAYS hard-blocked
  from list, search, read, history summary, and write — even when SAMEPROJECT_ALLOW_ENV=1.
- Read/write/deny permissions are dynamically configurable in Web Console (app_settings).
- Every write creates an immutable v2 snapshot so any change can be rolled back in 1 click.
"""

from datetime import datetime, timezone
import json
from pathlib import PurePosixPath
from uuid import uuid4

from handoff import (
    RESTRICTED, RESTRICTED_SUFFIXES, is_env_filename, relative_path, slug,
)
from sync_index import MCP_DEVICE_ID


PROTOCOL_VERSIONS = {"2025-03-26", "2025-06-18", "2024-11-05"}
DEFAULT_PROTOCOL_VERSION = "2025-03-26"
SERVER_INFO = {"name": "sameproject", "version": "3.6.0"}
MCP_MAX_TEXT_BYTES = 2 * 1024 * 1024
MCP_MAX_WRITE_BYTES = 2 * 1024 * 1024
MCP_MAX_LIST_FILES = 500
MCP_MAX_READ_LINES = 1000
HANDOFF_CANDIDATES = (
    "HANDOFF.md",
    "notes/progress.md",
    "PROGRESS.md",
    "handoff.md",
    "README.md",
)

SERVER_INSTRUCTIONS = (
    "SameProject private project workspace bridge. "
    "Use list_projects to see accessible projects and each project's permission (read or write). "
    "Before editing a project, call read_handoff to understand current progress and decisions. "
    "When finishing work on a writable project, call append_handoff to record conclusions and next steps. "
    "Sensitive files (.env, secrets/) are permanently hidden from MCP."
)


def is_mcp_blocked_path(rel_posix):
    """Return True if a path must NEVER be exposed to or written by MCP."""
    if not isinstance(rel_posix, str) or not rel_posix:
        return True
    try:
        path = PurePosixPath(rel_posix)
    except Exception:
        return True
    for part in path.parts:
        lower = part.casefold()
        if (
            lower in RESTRICTED
            or lower in {".agents", ".obsidian"}
            or lower.startswith((".env", "credentials.", ".sameproject"))
            or is_env_filename(part)
        ):
            return True
    if path.suffix.casefold() in RESTRICTED_SUFFIXES:
        return True
    return False


def _clean_mcp_path(raw_path):
    """Validate a project-relative path strictly with allow_env=False."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError("path must be a non-empty project-relative POSIX path.")
    rel = relative_path(raw_path.strip(), portable=True, allow_env=False).as_posix()
    if is_mcp_blocked_path(rel):
        raise ValueError(f"Path is permanently blocked from MCP access: {rel}")
    return rel


def _filter_summary(summary):
    """Strip any MCP-blocked paths from sync event/history summaries."""
    if not isinstance(summary, dict):
        return {}
    return {
        "added": [p for p in summary.get("added", []) if not is_mcp_blocked_path(p)],
        "modified": [p for p in summary.get("modified", []) if not is_mcp_blocked_path(p)],
        "deleted": [p for p in summary.get("deleted", []) if not is_mcp_blocked_path(p)],
        "renamed": [
            r for r in summary.get("renamed", [])
            if isinstance(r, dict)
            and not is_mcp_blocked_path(r.get("from", ""))
            and not is_mcp_blocked_path(r.get("to", ""))
        ],
    }


def effective_access(config, project_id):
    """Resolve effective MCP permission ('write', 'read', or 'deny') for a project."""
    if not config.get("enabled", True):
        return "deny"
    rules = config.get("project_rules") or {}
    if project_id in rules:
        return rules[project_id]
    return config.get("default_access", "write")


def has_any_write_permission(config, project_ids):
    """True if MCP is enabled and at least one project (or default) allows writing."""
    if not config.get("enabled", True):
        return False
    if config.get("default_access", "write") == "write":
        return True
    rules = config.get("project_rules") or {}
    return any(rules.get(pid) == "write" for pid in project_ids) or any(v == "write" for v in rules.values())


READ_TOOLS = [
    {
        "name": "list_projects",
        "description": "List all accessible SameProject workspaces with their IDs, display names, groups, file counts, and MCP permissions (read or write).",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "list_files",
        "description": "List files in a SameProject workspace (excluding .env and secrets/). Supports optional path prefix filtering.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project ID from list_projects (e.g. product-work)."},
                "prefix": {"type": "string", "description": "Optional folder prefix or path substring filter."},
                "limit": {"type": "integer", "description": "Maximum files to return (default 200, max 500).", "minimum": 1, "maximum": 500},
            },
            "required": ["project"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "read_file",
        "description": "Read a UTF-8 text file from a SameProject workspace with optional line pagination.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project ID."},
                "path": {"type": "string", "description": "Project-relative POSIX file path (e.g. HANDOFF.md or docs/spec.md)."},
                "offset_lines": {"type": "integer", "description": "1-based starting line number (default 1).", "minimum": 1},
                "max_lines": {"type": "integer", "description": "Maximum lines to return (default 300, max 1000).", "minimum": 1, "maximum": 1000},
            },
            "required": ["project", "path"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "search_files",
        "description": "Search filenames and UTF-8 text file contents in a SameProject workspace (case-insensitive).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project ID."},
                "query": {"type": "string", "description": "Keyword or phrase to search for."},
                "prefix": {"type": "string", "description": "Optional directory prefix to narrow search."},
                "max_results": {"type": "integer", "description": "Maximum matches to return (default 20, max 50).", "minimum": 1, "maximum": 50},
            },
            "required": ["project", "query"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "read_handoff",
        "description": "Read the project's handoff note (HANDOFF.md or notes/progress.md) together with the 5 most recent sync commits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project ID."},
            },
            "required": ["project"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "project_history",
        "description": "View recent snapshot commits and changed file summaries for a project.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project ID."},
                "limit": {"type": "integer", "description": "Number of commits to return (default 15, max 50).", "minimum": 1, "maximum": 50},
            },
            "required": ["project"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
]

WRITE_TOOLS = [
    {
        "name": "write_file",
        "description": "Create or overwrite a UTF-8 text file in a writable SameProject workspace. Creates an immutable versioned snapshot that syncs to all connected devices and can be rolled back in 1 click.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project ID (must have write permission)."},
                "path": {"type": "string", "description": "Project-relative POSIX path (cannot target .env or secrets/)."},
                "content": {"type": "string", "description": "Full UTF-8 text content to write."},
            },
            "required": ["project", "path", "content"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "append_handoff",
        "description": "Append a timestamped progress/handoff note entry to HANDOFF.md (or a specified Markdown file) in a writable project and commit a new snapshot.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project ID (must have write permission)."},
                "entry": {"type": "string", "description": "Markdown progress note to append."},
                "path": {"type": "string", "description": "Target Markdown path (defaults to existing HANDOFF.md / notes/progress.md, or HANDOFF.md)."},
            },
            "required": ["project", "entry"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False},
    },
]


def _json_result(payload, *, is_error=False):
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, indent=2)
    return {"content": [{"type": "text", "text": text}], "isError": bool(is_error)}


def _is_binary_bytes(raw):
    if b"\x00" in raw[:8192]:
        return True
    try:
        raw.decode("utf-8")
        return False
    except UnicodeDecodeError:
        return True


def _require_project_access(config, raw_project, *, require_write=False):
    project = slug(str(raw_project or "").strip())
    perm = effective_access(config, project)
    if perm == "deny":
        raise PermissionError(f"MCP access to project '{project}' is denied by server policy.")
    if require_write and perm != "write":
        raise PermissionError(
            f"Project '{project}' is currently read-only for MCP (permission: '{perm}'). "
            "Enable write access in SameProject Web Console -> 设备与令牌 -> MCP 远程接入."
        )
    return project, perm


def _commit_with_retry(index, project, *, put_files, action, device_id):
    last_body, last_status = {"error": "commit_failed"}, 500
    for _ in range(3):
        body, status = index.commit_web_change(
            project, put_files=put_files, action=action, device_id=device_id,
        )
        if status in (200, 201):
            return body, status
        last_body, last_status = body, status
        if status != 409 or body.get("error") != "head_advanced":
            break
    return last_body, last_status


def _tool_list_projects(index, config, _args, _actor):
    projects = []
    for item in index.list_projects():
        perm = effective_access(config, item["project_id"])
        if perm == "deny":
            continue
        projects.append({
            "project_id": item["project_id"],
            "display_name": item.get("display_name") or item["project_id"],
            "group_name": item.get("group_name") or "",
            "description": item.get("description") or "",
            "permission": perm,
            "file_count": item["file_count"],
            "head": item["head"],
            "saved_at": item["saved_at"],
        })
    return _json_result({
        "mcp_default_access": config.get("default_access", "write"),
        "project_count": len(projects),
        "projects": projects,
    })


def _tool_list_files(index, config, args, _actor):
    project, perm = _require_project_access(config, args.get("project"))
    prefix = str(args.get("prefix") or "").strip().lstrip("/")
    limit = min(max(int(args.get("limit", 200)), 1), MCP_MAX_LIST_FILES)
    head = index.head(project)
    if head is None:
        return _json_result({"project": project, "permission": perm, "head": None, "total": 0, "files": []})
    manifest = index.manifest(project, head["version"])
    if manifest is None:
        return _json_result({"project": project, "permission": perm, "head": head["version"], "total": 0, "files": []})

    prefix_cf = prefix.casefold()
    matched = []
    for item in manifest["files"]:
        rel = item["path"]
        if is_mcp_blocked_path(rel):
            continue
        if prefix_cf and not (rel.casefold().startswith(prefix_cf) or prefix_cf in rel.casefold()):
            continue
        matched.append({
            "path": rel,
            "size": index.file_size(project, head["version"], rel, item["sha256"]),
        })
    shown = matched[:limit]
    return _json_result({
        "project": project,
        "permission": perm,
        "head": head["version"],
        "prefix": prefix or None,
        "total": len(matched),
        "shown": len(shown),
        "truncated": len(matched) > limit,
        "files": shown,
    })


def _tool_read_file(index, config, args, _actor):
    project, perm = _require_project_access(config, args.get("project"))
    rel = _clean_mcp_path(args.get("path"))
    offset = max(int(args.get("offset_lines", 1)), 1)
    max_lines = min(max(int(args.get("max_lines", 300)), 1), MCP_MAX_READ_LINES)
    head = index.head(project)
    if head is None:
        return _json_result(f"Project '{project}' has no files yet.", is_error=True)
    blob_path, legacy_bytes, digest = index.open_version_file(project, head["version"], rel)
    if blob_path is None and legacy_bytes is None:
        return _json_result(f"File not found: {project}/{rel}", is_error=True)
    size = blob_path.stat().st_size if blob_path is not None else len(legacy_bytes)
    if size > MCP_MAX_TEXT_BYTES:
        return _json_result(
            f"File '{rel}' is {size} bytes (exceeds {MCP_MAX_TEXT_BYTES} byte MCP text limit). "
            "View it locally or in SameProject Web Console.",
            is_error=True,
        )
    raw = blob_path.read_bytes() if blob_path is not None else legacy_bytes
    if _is_binary_bytes(raw):
        return _json_result(
            f"File '{rel}' appears to be binary ({size} bytes) and cannot be read as UTF-8 text.",
            is_error=True,
        )
    text = raw.decode("utf-8")
    lines = text.splitlines()
    total_lines = len(lines)
    start_idx = offset - 1
    selected = lines[start_idx:start_idx + max_lines]
    end_line = min(start_idx + len(selected), total_lines)
    return _json_result({
        "project": project,
        "permission": perm,
        "path": rel,
        "head": head["version"],
        "sha256": digest,
        "size": size,
        "total_lines": total_lines,
        "start_line": offset if selected else (total_lines + 1 if total_lines else 0),
        "end_line": end_line,
        "has_more": end_line < total_lines,
        "content": "\n".join(selected),
    })


def _tool_search_files(index, config, args, _actor):
    project, perm = _require_project_access(config, args.get("project"))
    query = str(args.get("query") or "").strip()
    if not query:
        raise ValueError("query must be a non-empty string.")
    prefix = str(args.get("prefix") or "").strip().lstrip("/")
    max_results = min(max(int(args.get("max_results", 20)), 1), 50)
    head = index.head(project)
    if head is None:
        return _json_result({"project": project, "query": query, "matches": []})
    manifest = index.manifest(project, head["version"])
    if manifest is None:
        return _json_result({"project": project, "query": query, "matches": []})

    q_cf = query.casefold()
    p_cf = prefix.casefold()
    matches = []
    scanned_text = 0
    for item in manifest["files"]:
        if len(matches) >= max_results:
            break
        rel = item["path"]
        if is_mcp_blocked_path(rel):
            continue
        if p_cf and not rel.casefold().startswith(p_cf):
            continue
        path_hit = q_cf in rel.casefold()
        snippets = []
        size = index.file_size(project, head["version"], rel, item["sha256"])
        if size <= MCP_MAX_TEXT_BYTES and scanned_text < 400:
            blob_path, legacy_bytes, _ = index.open_version_file(project, head["version"], rel)
            raw = blob_path.read_bytes() if blob_path is not None else (legacy_bytes or b"")
            if raw and not _is_binary_bytes(raw):
                scanned_text += 1
                text = raw.decode("utf-8")
                if q_cf in text.casefold():
                    for line_no, line in enumerate(text.splitlines(), 1):
                        if q_cf in line.casefold():
                            snippets.append({"line": line_no, "text": line[:220]})
                            if len(snippets) >= 3:
                                break
        if path_hit or snippets:
            matches.append({
                "path": rel,
                "size": size,
                "filename_match": path_hit,
                "snippets": snippets,
            })
    return _json_result({
        "project": project,
        "permission": perm,
        "query": query,
        "prefix": prefix or None,
        "match_count": len(matches),
        "matches": matches,
    })


def _tool_read_handoff(index, config, args, _actor):
    project, perm = _require_project_access(config, args.get("project"))
    head = index.head(project)
    meta = index.get_project_meta(project)
    if head is None:
        return _json_result({
            "project": project,
            "permission": perm,
            "display_name": meta.get("display_name") or project,
            "handoff_path": None,
            "handoff_content": None,
            "recent_commits": [],
        })
    manifest = index.manifest(project, head["version"])
    paths = [item["path"] for item in manifest["files"] if not is_mcp_blocked_path(item["path"])]
    path_set = set(paths)
    chosen = next((cand for cand in HANDOFF_CANDIDATES if cand in path_set), None)
    if chosen is None:
        root_mds = [p for p in paths if "/" not in p and p.lower().endswith(".md")]
        chosen = root_mds[0] if root_mds else None

    handoff_content = None
    truncated = False
    if chosen is not None:
        raw, _ = index.read_version_file(project, head["version"], chosen)
        if raw is not None and len(raw) <= MCP_MAX_TEXT_BYTES and not _is_binary_bytes(raw):
            lines = raw.decode("utf-8").splitlines()
            truncated = len(lines) > 300
            handoff_content = "\n".join(lines[:300])

    recent = []
    for h in index.history(project, limit=5):
        recent.append({
            "version": h["version"],
            "saved_at": h["saved_at"],
            "device_label": h["device_label"],
            "action": h["action"],
            "file_count": h["file_count"],
            "summary": _filter_summary(h["summary"]),
        })
    return _json_result({
        "project": project,
        "permission": perm,
        "display_name": meta.get("display_name") or project,
        "group_name": meta.get("group_name") or "",
        "description": meta.get("description") or "",
        "head": head["version"],
        "file_count": len(paths),
        "handoff_path": chosen,
        "handoff_truncated": truncated,
        "handoff_content": handoff_content,
        "recent_commits": recent,
    })


def _tool_project_history(index, config, args, _actor):
    project, perm = _require_project_access(config, args.get("project"))
    limit = min(max(int(args.get("limit", 15)), 1), 50)
    items = []
    for h in index.history(project, limit=limit):
        items.append({
            "version": h["version"],
            "saved_at": h["saved_at"],
            "device_label": h["device_label"],
            "action": h["action"],
            "file_count": h["file_count"],
            "summary": _filter_summary(h["summary"]),
        })
    return _json_result({"project": project, "permission": perm, "history": items})


def _tool_write_file(index, config, args, actor):
    project, _perm = _require_project_access(config, args.get("project"), require_write=True)
    rel = _clean_mcp_path(args.get("path"))
    content = args.get("content")
    if not isinstance(content, str):
        raise ValueError("content must be a UTF-8 string.")
    raw = content.encode("utf-8")
    if len(raw) > MCP_MAX_WRITE_BYTES:
        raise ValueError(f"content exceeds {MCP_MAX_WRITE_BYTES} byte MCP write limit.")

    device_id = actor["device_id"]
    if actor.get("label"):
        index.set_device_label(device_id, actor["label"])
    body, status = _commit_with_retry(
        index, project, put_files={rel: raw}, action="mcp-write", device_id=device_id,
    )
    if status not in (200, 201):
        return _json_result(f"Commit failed (HTTP {status}): {body}", is_error=True)
    return _json_result({
        "status": "committed",
        "project": project,
        "path": rel,
        "bytes": len(raw),
        "version": body["version"],
        "actor": actor.get("label") or "MCP 远程代理",
    })


def _tool_append_handoff(index, config, args, actor):
    project, _perm = _require_project_access(config, args.get("project"), require_write=True)
    entry = str(args.get("entry") or "").strip()
    if not entry:
        raise ValueError("entry must be a non-empty Markdown string.")
    raw_path = args.get("path")
    head = index.head(project)
    if raw_path:
        rel = _clean_mcp_path(raw_path)
    else:
        rel = "HANDOFF.md"
        if head is not None:
            manifest = index.manifest(project, head["version"])
            if manifest is not None:
                path_set = {item["path"] for item in manifest["files"] if not is_mcp_blocked_path(item["path"])}
                for cand in ("HANDOFF.md", "notes/progress.md", "PROGRESS.md"):
                    if cand in path_set:
                        rel = cand
                        break
    if not rel.lower().endswith(".md"):
        raise ValueError("append_handoff target path must end with .md.")

    existing = ""
    if head is not None:
        raw_prev, _ = index.read_version_file(project, head["version"], rel)
        if raw_prev is not None:
            if _is_binary_bytes(raw_prev):
                raise ValueError(f"Target file '{rel}' is binary.")
            existing = raw_prev.decode("utf-8")

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    actor_name = actor.get("label") or "MCP 远程代理"
    block = f"\n\n### [{stamp}] {actor_name}\n\n{entry}\n"
    if not existing.strip():
        meta = index.get_project_meta(project)
        title = meta.get("display_name") or project
        updated = f"# {title} — Handoff\n{block.lstrip()}"
    else:
        updated = existing.rstrip() + block

    raw_bytes = updated.encode("utf-8")
    if len(raw_bytes) > MCP_MAX_WRITE_BYTES:
        raise ValueError(f"Handoff file exceeds {MCP_MAX_WRITE_BYTES} byte MCP write limit.")
    device_id = actor["device_id"]
    if actor.get("label"):
        index.set_device_label(device_id, actor["label"])
    body, status = _commit_with_retry(
        index, project, put_files={rel: raw_bytes}, action="mcp-write", device_id=device_id,
    )
    if status not in (200, 201):
        return _json_result(f"Commit failed (HTTP {status}): {body}", is_error=True)
    return _json_result({
        "status": "appended",
        "project": project,
        "path": rel,
        "version": body["version"],
        "actor": actor_name,
    })


TOOL_HANDLERS = {
    "list_projects": _tool_list_projects,
    "list_files": _tool_list_files,
    "read_file": _tool_read_file,
    "search_files": _tool_search_files,
    "read_handoff": _tool_read_handoff,
    "project_history": _tool_project_history,
    "write_file": _tool_write_file,
    "append_handoff": _tool_append_handoff,
}


def _rpc_result(req_id, result):
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _rpc_error(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle_rpc_message(message, *, index, config, actor, session_id=None):
    """Handle one JSON-RPC 2.0 MCP message. Returns (response_dict_or_None, session_id)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return _rpc_error(message.get("id") if isinstance(message, dict) else None, -32600, "Invalid JSON-RPC 2.0 request."), session_id

    method = message["method"]
    params = message.get("params")
    if params is None:
        params = {}
    has_id = "id" in message
    req_id = message.get("id")

    # Notifications have no id and expect no JSON-RPC response body.
    if not has_id or method.startswith("notifications/"):
        return None, session_id

    if method == "initialize":
        req_proto = params.get("protocolVersion") if isinstance(params, dict) else None
        proto = req_proto if req_proto in PROTOCOL_VERSIONS else DEFAULT_PROTOCOL_VERSION
        sid = session_id or uuid4().hex
        return _rpc_result(req_id, {
            "protocolVersion": proto,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
            "instructions": SERVER_INSTRUCTIONS,
        }), sid

    if method == "ping":
        return _rpc_result(req_id, {}), session_id

    if method == "tools/list":
        project_ids = [p["project_id"] for p in index.list_projects()]
        tools = list(READ_TOOLS)
        if has_any_write_permission(config, project_ids):
            tools.extend(WRITE_TOOLS)
        return _rpc_result(req_id, {"tools": tools}), session_id

    if method == "resources/list":
        return _rpc_result(req_id, {"resources": []}), session_id

    if method == "prompts/list":
        return _rpc_result(req_id, {"prompts": []}), session_id

    if method == "tools/call":
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            return _rpc_error(req_id, -32602, "tools/call requires 'name'."), session_id
        name = params["name"]
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            return _rpc_error(req_id, -32602, "tools/call 'arguments' must be an object."), session_id
        handler = TOOL_HANDLERS.get(name)
        if handler is None:
            return _rpc_error(req_id, -32602, f"Unknown tool: {name}"), session_id
        try:
            res = handler(index, config, args, actor or {"device_id": MCP_DEVICE_ID, "label": "MCP 远程代理"})
            return _rpc_result(req_id, res), session_id
        except (ValueError, PermissionError) as error:
            return _rpc_result(req_id, _json_result(str(error), is_error=True)), session_id
        except Exception as error:
            return _rpc_result(req_id, _json_result(f"Internal error: {error}", is_error=True)), session_id

    return _rpc_error(req_id, -32601, f"Method not found: {method}"), session_id


def mcp_cors_headers():
    return {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "POST, GET, DELETE, OPTIONS",
        "Access-Control-Allow-Headers": "Authorization, Content-Type, Accept, Mcp-Session-Id, Mcp-Protocol-Version, Last-Event-ID",
        "Access-Control-Expose-Headers": "Mcp-Session-Id, Mcp-Protocol-Version",
    }
