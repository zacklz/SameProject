"""Private HTTP service and Web Console for SameProject handoffs and continuous sync."""

from collections import defaultdict
import hmac
import hashlib
import stat
import threading
import io
import json
import mimetypes
import os
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
import time

from flask import Flask, Response, abort, g, make_response, request, send_file
from waitress import serve

from handoff import (
    check_version, env_sync_enabled, file_digest, id_string, latest_version, project_directory, relative_path, slug,
    validate_manifest,
)
from workspace_fs import entry_stat
from sync_index import MAX_PROJECT_BYTES, MCP_DEVICE_ID, SyncIndex, check_sha256, mcp_device_id_for_token
from sync_mcp import (
    DEFAULT_PROTOCOL_VERSION, handle_rpc_message, mcp_cors_headers,
)
from sync_transport import (
    UPLOAD_CHUNK, MAX_BLOB_BYTES, MAX_BYTES, MAX_FILES, MAX_MANIFEST_BYTES, access_token, copy_limited, pack_bundle, verify_bundle,
)
from web_ui import WEB_HTML


LOGIN_WINDOW_SECONDS = 300
MAX_LOGIN_FAILURES = 10


def create_app(data, token=None, *, web_user=None, web_password=None, storage=None, mirror=None,
               allow_env=None, mcp_enabled=None, mcp_readonly=None):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_BLOB_BYTES
    data = Path(data)
    allow_env_flag = env_sync_enabled(allow_env)
    mcp_default_enabled = (
        bool(mcp_enabled) if mcp_enabled is not None
        else os.environ.get("SAMEPROJECT_MCP_ENABLED", "1").strip().lower() not in {"0", "false", "no", "off"}
    )
    mcp_default_readonly = (
        bool(mcp_readonly) if mcp_readonly is not None
        else os.environ.get("SAMEPROJECT_MCP_READONLY", "").strip().lower() in {"1", "true", "yes", "on"}
    )
    mcp_default_access = "read" if mcp_default_readonly else "write"
    raw_storage = storage if storage is not None else os.environ.get("SAMEPROJECT_STORAGE", "").strip()
    raw_mirror = mirror if mirror is not None else os.environ.get("SAMEPROJECT_MIRROR", "").strip()
    storage_path = Path(raw_storage) if raw_storage else None
    mirror_path = Path(raw_mirror) if raw_mirror else None
    projects = (storage_path / "v1-projects") if storage_path is not None else (data / "projects")
    projects.mkdir(mode=0o700, parents=True, exist_ok=True)
    index = SyncIndex(data / "sync", storage_root=storage_path, mirror_root=mirror_path, allow_env=allow_env_flag)
    master_auth = f"Bearer {token}".encode() if token else None
    web_user = (web_user if web_user is not None else os.environ.get("SAMEPROJECT_WEB_USER", "")).strip()
    web_password = web_password if web_password is not None else os.environ.get("SAMEPROJECT_WEB_PASSWORD", "")
    password_auth_enabled = bool(web_user and web_password)
    if not master_auth and not password_auth_enabled:
        raise ValueError("Configure SAMEPROJECT_TOKEN or SAMEPROJECT_WEB_USER/SAMEPROJECT_WEB_PASSWORD.")
    login_failures = defaultdict(list)

    def client_ip():
        forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        return forwarded or request.remote_addr or "unknown"

    def rate_limited(ip):
        now_ts = time.monotonic()
        recent = [ts for ts in login_failures[ip] if now_ts - ts < LOGIN_WINDOW_SECONDS]
        login_failures[ip] = recent
        return len(recent) >= MAX_LOGIN_FAILURES

    def verify_credentials(payload):
        if not isinstance(payload, dict):
            return None
        if password_auth_enabled:
            user = str(payload.get("username", "")).strip()
            pwd = str(payload.get("password", ""))
            if not user:
                return None
            stored_ok = index.verify_web_account(user, pwd)
            if stored_ok is not None:
                return user if stored_ok else None
            if hmac.compare_digest(user.encode(), web_user.encode()) and hmac.compare_digest(pwd.encode(), web_password.encode()):
                return web_user
            return None
        raw_tok = str(payload.get("token", ""))
        if master_auth and hmac.compare_digest(f"Bearer {raw_tok}".encode(), master_auth):
            return "admin"
        return None

    def current_session_user():
        raw = request.cookies.get("sp_session", "")
        return index.verify_session(raw) if raw else None

    def resolve_bearer():
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return None
        if master_auth and hmac.compare_digest(header.encode(), master_auth):
            return {"kind": "master", "device_id": MCP_DEVICE_ID, "label": "MCP 远程代理"}
        tok = index.verify_device_token(header[7:])
        if tok is None:
            return None
        return {
            "kind": "device_token",
            "token_id": tok["token_id"],
            "device_id": mcp_device_id_for_token(tok["token_id"]),
            "label": f"MCP · {tok['label']}",
        }

    def current_mcp_config():
        return index.get_mcp_config(default_enabled=mcp_default_enabled, default_access=mcp_default_access)

    @app.before_request
    def check_auth():
        public = {
            "/healthz", "/", "/favicon.svg", "/favicon.ico",
            "/api/auth/status", "/api/auth/login", "/api/auth/logout", "/api/auth/token",
        }
        if request.path in public:
            return None
        if request.path == "/mcp" and request.method == "OPTIONS":
            return Response("", status=204, headers=mcp_cors_headers())
        actor = resolve_bearer()
        if actor is not None:
            g.bearer_actor = actor
            return None
        if request.path == "/mcp":
            headers = {**mcp_cors_headers(), "WWW-Authenticate": 'Bearer realm="SameProject MCP"'}
            return {"error": "Unauthorized"}, 401, headers
        if request.path.startswith("/api/"):
            user = current_session_user()
            if user is not None:
                if request.method not in {"GET", "HEAD", "OPTIONS"}:
                    if request.headers.get("X-Requested-With") != "sameproject-web":
                        return {"error": "Missing CSRF header"}, 403
                return None
            return {"error": "Unauthorized"}, 401
        return {"error": "Unauthorized"}, 401, {"WWW-Authenticate": "Bearer"}

    @app.after_request
    def disable_caching(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.path == "/":
            response.headers["X-Frame-Options"] = "SAMEORIGIN"
        return response

    @app.get("/healthz")
    def health():
        return {"status": "ok"}

    @app.get("/")
    def web_console():
        return Response(WEB_HTML, mimetype="text/html; charset=utf-8")

    @app.get("/favicon.svg")
    @app.get("/favicon.ico")
    def web_favicon():
        from web_ui import ICON_SVG
        return Response(ICON_SVG, mimetype="image/svg+xml; charset=utf-8")

    @app.get("/api/auth/status")
    def auth_status():
        user = current_session_user()
        return {
            "authenticated": user is not None,
            "user": user,
            "mode": "password" if password_auth_enabled else "token",
        }

    @app.post("/api/auth/login")
    def auth_login():
        ip = client_ip()
        if rate_limited(ip):
            return {"error": "登录失败次数过多，请 5 分钟后再试"}, 429
        payload = request.get_json(silent=True)
        user = verify_credentials(payload)
        if user is None:
            login_failures[ip].append(time.monotonic())
            return {"error": "账号或密码错误" if password_auth_enabled else "令牌无效"}, 401
        login_failures.pop(ip, None)
        sid = index.create_session(user)
        resp = make_response({"authenticated": True, "user": user})
        is_https = request.is_secure or request.headers.get("X-Forwarded-Proto", "").lower() == "https"
        resp.set_cookie(
            "sp_session", sid, max_age=30 * 86400, httponly=True, samesite="Strict", secure=is_https, path="/",
        )
        return resp

    @app.post("/api/auth/logout")
    def auth_logout():
        index.delete_session(request.cookies.get("sp_session", ""))
        resp = make_response({"authenticated": False})
        resp.delete_cookie("sp_session", path="/")
        return resp

    @app.post("/api/auth/password")
    def auth_change_password():
        if not password_auth_enabled:
            return {"error": "当前实例未启用账密登录模式"}, 400
        user = current_session_user()
        if user is None:
            return {"error": "请先使用网页账密登录"}, 401
        payload = request.get_json(silent=True) or {}
        current_pwd = str(payload.get("current_password", ""))
        new_pwd = str(payload.get("new_password", ""))
        if verify_credentials({"username": user, "password": current_pwd}) != user:
            return {"error": "当前密码不正确"}, 401
        try:
            res = index.set_web_password(user, new_pwd, keep_session=request.cookies.get("sp_session", ""))
        except ValueError as error:
            return {"error": str(error)}, 400
        return {"status": "password_updated", **res}

    @app.post("/api/auth/token")
    def auth_issue_cli_token():
        ip = client_ip()
        if rate_limited(ip):
            return {"error": "Too many failed login attempts. Try again later."}, 429
        payload = request.get_json(silent=True)
        user = verify_credentials(payload)
        if user is None:
            login_failures[ip].append(time.monotonic())
            return {"error": "Invalid credentials."}, 401
        login_failures.pop(ip, None)
        label = str(payload.get("label", "")).strip() or "CLI 设备"
        device_id = payload.get("device_id")
        if device_id is not None:
            try:
                device_id = id_string(device_id)
            except ValueError:
                abort(400)
        issued = index.create_device_token(label, device_id=device_id)
        return issued, 201

    # --- Web Console APIs ---
    @app.get("/api/projects")
    def api_projects():
        return {"projects": index.list_projects()}

    @app.get("/api/projects/<project>/meta")
    def api_get_project_meta(project):
        try:
            slug(project)
        except ValueError:
            abort(400)
        return index.get_project_meta(project)

    @app.put("/api/projects/<project>/meta")
    def api_set_project_meta(project):
        try:
            slug(project)
        except ValueError:
            abort(400)
        payload = request.get_json(silent=True) or {}
        return index.set_project_meta(
            project,
            group_name=payload.get("group_name", ""),
            display_name=payload.get("display_name", ""),
            description=payload.get("description", ""),
        )

    @app.get("/api/projects/<project>/files")
    def api_project_files(project):
        try:
            slug(project)
            version = request.args.get("version")
            if version:
                check_version(version)
        except ValueError:
            abort(400)
        head = index.head(project)
        target_version = version or (head["version"] if head else None)
        if target_version is None:
            return {"project": project, "head": None, "version": None, "files": []}
        manifest = index.manifest(project, target_version)
        if manifest is None:
            abort(404)
        files = [{
            "path": item["path"],
            "sha256": item["sha256"],
            "size": index.file_size(project, target_version, item["path"], item["sha256"]),
        } for item in manifest["files"]]
        return {"project": project, "head": head["version"] if head else None, "version": target_version, "files": files}

    @app.get("/api/projects/<project>/raw")
    def api_project_raw(project):
        try:
            slug(project)
            rel = relative_path(request.args.get("path", ""), portable=True, allow_env=allow_env_flag).as_posix()
            version = request.args.get("version")
            if version:
                check_version(version)
        except ValueError:
            abort(400)
        head = index.head(project)
        target_version = version or (head["version"] if head else None)
        if target_version is None:
            abort(404)
        blob_path, legacy_bytes, _ = index.open_version_file(project, target_version, rel)
        if blob_path is None and legacy_bytes is None:
            abort(404)
        download = request.args.get("download") == "1"
        mime, _ = mimetypes.guess_type(rel)
        if rel.lower().endswith((".md", ".markdown")):
            mime = "text/plain; charset=utf-8"
        elif rel.lower().endswith((".html", ".htm")):
            mime = "text/plain; charset=utf-8" if not download else "text/html"
        elif mime is None:
            mime = "application/octet-stream"
        source = blob_path if blob_path is not None else io.BytesIO(legacy_bytes)
        return send_file(
            source, mimetype=mime, as_attachment=download,
            download_name=PurePosixPath(rel).name, conditional=False,
        )

    @app.put("/api/projects/<project>/file")
    def api_put_file(project):
        try:
            slug(project)
            payload = request.get_json(silent=True) or {}
            rel = relative_path(str(payload.get("path", "")), portable=True, allow_env=allow_env_flag).as_posix()
            content = payload.get("content")
            if not isinstance(content, str):
                abort(400)
            raw_bytes = content.encode("utf-8")
            if len(raw_bytes) > MAX_BYTES:
                abort(413)
        except ValueError as error:
            return {"error": str(error)}, 400
        try:
            return index.commit_web_change(project, put_files={rel: raw_bytes}, action="web-edit")
        except ValueError as error:
            return {"error": str(error)}, 400

    @app.post("/api/projects/<project>/upload")
    def api_upload_files(project):
        try:
            slug(project)
        except ValueError:
            abort(400)
        uploaded = request.files.getlist("file")
        if not uploaded:
            return {"error": "No files uploaded."}, 400
        put_files = {}
        try:
            for item in uploaded:
                rel = relative_path(item.filename or "", portable=True, allow_env=allow_env_flag).as_posix()
                raw_bytes = item.read(MAX_BYTES + 1)
                if len(raw_bytes) > MAX_BYTES:
                    abort(413)
                put_files[rel] = raw_bytes
        except ValueError as error:
            return {"error": str(error)}, 400
        try:
            return index.commit_web_change(project, put_files=put_files, action="web-upload")
        except ValueError as error:
            return {"error": str(error)}, 400

    @app.post("/api/projects/<project>/rename")
    def api_rename_file(project):
        try:
            slug(project)
            payload = request.get_json(silent=True) or {}
            src = relative_path(str(payload.get("source", "")), portable=True, allow_env=allow_env_flag).as_posix()
            dst = relative_path(str(payload.get("target", "")), portable=True, allow_env=allow_env_flag).as_posix()
        except ValueError as error:
            return {"error": str(error)}, 400
        try:
            return index.commit_web_change(project, rename_pair=(src, dst), action="web-rename")
        except ValueError as error:
            return {"error": str(error)}, 400

    @app.delete("/api/projects/<project>/file")
    def api_delete_file(project):
        try:
            slug(project)
            rel = relative_path(request.args.get("path", ""), portable=True, allow_env=allow_env_flag).as_posix()
        except ValueError as error:
            return {"error": str(error)}, 400
        try:
            return index.commit_web_change(project, delete_paths=[rel], action="web-delete")
        except ValueError as error:
            return {"error": str(error)}, 400

    @app.get("/api/projects/<project>/history")
    def api_project_history(project):
        try:
            slug(project)
            limit = min(max(int(request.args.get("limit", 50)), 1), 200)
        except ValueError:
            abort(400)
        return {"project": project, "history": index.history(project, limit=limit)}

    @app.post("/api/projects/<project>/restore")
    def api_restore(project):
        try:
            slug(project)
            payload = request.get_json(silent=True) or {}
            version = check_version(payload.get("version"))
            target_file = payload.get("file")
            if target_file is not None:
                target_file = relative_path(str(target_file), portable=True, allow_env=allow_env_flag).as_posix()
        except ValueError as error:
            return {"error": str(error)}, 400
        return index.commit_web_change(
            project, restore_version=version, restore_file=target_file, action="web-restore",
        )

    @app.get("/api/events")
    def api_events():
        project = request.args.get("project")
        try:
            if project:
                slug(project)
            limit = min(max(int(request.args.get("limit", 100)), 1), 300)
        except ValueError:
            abort(400)
        return {"events": index.list_events(project=project, limit=limit)}

    @app.post("/api/devices/label")
    def api_device_label():
        payload = request.get_json(silent=True) or {}
        try:
            device_id = id_string(payload.get("device_id"))
            label = str(payload.get("label", ""))
            return index.set_device_label(device_id, label)
        except ValueError as error:
            return {"error": str(error)}, 400

    @app.get("/api/tokens")
    def api_list_tokens():
        return {"tokens": index.list_device_tokens()}

    @app.post("/api/tokens")
    def api_create_token():
        payload = request.get_json(silent=True) or {}
        label = str(payload.get("label", "")).strip() or "未命名设备"
        return index.create_device_token(label), 201

    @app.post("/api/tokens/<token_id>/rotate")
    def api_rotate_token(token_id):
        rotated = index.rotate_device_token(token_id)
        if rotated is None:
            abort(404)
        return rotated

    @app.delete("/api/tokens/<token_id>")
    def api_revoke_token(token_id):
        if not index.revoke_device_token(token_id):
            abort(404)
        return {"revoked": token_id}

    @app.get("/api/mcp/config")
    def api_get_mcp_config():
        return current_mcp_config()

    @app.put("/api/mcp/config")
    def api_set_mcp_config():
        payload = request.get_json(silent=True)
        try:
            return index.set_mcp_config(payload)
        except ValueError as error:
            return {"error": str(error)}, 400

    # --- MCP Streamable HTTP Endpoint (/mcp) ---
    @app.route("/mcp", methods=["POST", "GET", "DELETE", "OPTIONS"])
    def mcp_endpoint():
        cors = mcp_cors_headers()
        if request.method == "OPTIONS":
            return Response("", status=204, headers=cors)
        if request.method == "GET":
            return Response(
                json.dumps({"error": "Use POST /mcp for JSON-RPC requests; standalone SSE is not enabled."}),
                status=405,
                mimetype="application/json",
                headers={**cors, "Allow": "POST, DELETE, OPTIONS"},
            )
        if request.method == "DELETE":
            return Response("", status=204, headers=cors)

        config = current_mcp_config()
        raw_body = request.get_data(cache=False)
        try:
            payload = json.loads(raw_body.decode("utf-8")) if raw_body else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error: invalid JSON."}}
            return Response(json.dumps(err), status=400, mimetype="application/json", headers=cors)

        if not config.get("enabled", True):
            req_id = payload.get("id") if isinstance(payload, dict) else None
            err = {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32000, "message": "MCP endpoint is disabled in SameProject Web Console."},
            }
            return Response(json.dumps(err, ensure_ascii=False), status=403, mimetype="application/json", headers=cors)

        actor = getattr(g, "bearer_actor", None)
        session_id = request.headers.get("Mcp-Session-Id") or None

        if isinstance(payload, list):
            if not payload:
                err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request: empty batch."}}
                return Response(json.dumps(err), status=400, mimetype="application/json", headers=cors)
            responses = []
            for item in payload:
                resp_obj, session_id = handle_rpc_message(
                    item, index=index, config=config, actor=actor, session_id=session_id,
                )
                if resp_obj is not None:
                    responses.append(resp_obj)
            headers = dict(cors)
            if session_id:
                headers["Mcp-Session-Id"] = session_id
            headers["Mcp-Protocol-Version"] = DEFAULT_PROTOCOL_VERSION
            if not responses:
                return Response("", status=202, headers=headers)
            return Response(
                json.dumps(responses, ensure_ascii=False), status=200, mimetype="application/json", headers=headers,
            )

        resp_obj, session_id = handle_rpc_message(
            payload, index=index, config=config, actor=actor, session_id=session_id,
        )
        headers = dict(cors)
        if session_id:
            headers["Mcp-Session-Id"] = session_id
        if isinstance(resp_obj, dict) and isinstance(resp_obj.get("result"), dict) and "protocolVersion" in resp_obj["result"]:
            headers["Mcp-Protocol-Version"] = resp_obj["result"]["protocolVersion"]
        else:
            headers["Mcp-Protocol-Version"] = request.headers.get("Mcp-Protocol-Version") or DEFAULT_PROTOCOL_VERSION
        if resp_obj is None:
            return Response("", status=202, headers=headers)
        return Response(
            json.dumps(resp_obj, ensure_ascii=False), status=200, mimetype="application/json", headers=headers,
        )

    # --- Sync Protocol v2 & v1 Endpoints ---
    def receive(incoming, project, version=None, *, format=1):
        if request.mimetype != "application/zip":
            abort(415)
        if request.content_length is None:
            abort(411)
        if request.content_length > MAX_BYTES:
            abort(413)
        try:
            with incoming.open("xb") as target:
                length = copy_limited(request.stream, target)
                if length != request.content_length:
                    abort(400)
                if format == 2:
                    target.flush()
                    os.fsync(target.fileno())
            return verify_bundle(incoming, project, version, format=format, allow_env=allow_env_flag)[0]
        except ValueError:
            abort(400)

    @app.get("/v2/projects")
    def sync_projects():
        return {"projects": index.list_projects()}

    @app.get("/v2/projects/<project>/head")
    def sync_head(project):
        try:
            slug(project)
        except ValueError:
            abort(400)
        return {"head": index.head(project)}

    @app.get("/v2/projects/<project>/history")
    def sync_history(project):
        try:
            slug(project)
            limit = min(max(int(request.args.get("limit", 30)), 1), 200)
        except ValueError:
            abort(400)
        return {"project": project, "history": index.history(project, limit=limit)}

    @app.post("/v2/projects/<project>/restore")
    def sync_restore(project):
        try:
            slug(project)
            payload = request.get_json(silent=True) or {}
            version = check_version(payload.get("version"))
            target_file = payload.get("file")
            if target_file is not None:
                target_file = relative_path(str(target_file), portable=True, allow_env=allow_env_flag).as_posix()
        except ValueError as error:
            return {"error": str(error)}, 400
        return index.commit_web_change(
            project, restore_version=version, restore_file=target_file, action="restore",
        )

    @app.get("/v2/projects/<project>/manifests/<version>")
    def sync_manifest(project, version):
        try:
            slug(project)
            check_version(version)
        except ValueError:
            abort(400)
        manifest = index.manifest(project, version)
        if manifest is None:
            abort(404)
        return manifest

    @app.post("/v2/projects/<project>/blobs/missing")
    def sync_missing_blobs(project):
        try:
            slug(project)
        except ValueError:
            abort(400)
        if request.mimetype != "application/json":
            abort(415)
        if request.content_length is None:
            abort(411)
        if request.content_length > MAX_MANIFEST_BYTES:
            abort(413)
        try:
            payload = json.loads(request.get_data(cache=False))
            hashes = payload.get("hashes") if isinstance(payload, dict) else None
            if not isinstance(hashes, list) or len(hashes) > MAX_FILES:
                abort(400)
            return {"missing": index.missing_blobs(hashes)}
        except ValueError:
            abort(400)

    # The app runs in a threaded Waitress process. Incomplete uploads are never
    # added to project_blobs, and never appear in manifests or readable mirrors.
    upload_lock = threading.Lock()

    @app.get("/v2/projects/<project>/limits")
    def transfer_limits(project):
        try:
            slug(project)
        except ValueError:
            abort(400)
        return {"file_bytes": min(MAX_PROJECT_BYTES, MAX_BLOB_BYTES), "chunk_bytes": UPLOAD_CHUNK}

    @app.route("/v2/projects/<project>/uploads/<digest>/<int:total>", methods=["GET", "PUT"])
    def transfer_part(project, digest, total):
        try:
            slug(project)
            check_sha256(digest)
        except ValueError:
            abort(400)
        if total < 1 or total > min(MAX_BLOB_BYTES, MAX_PROJECT_BYTES):
            abort(413)
        chunk = None
        if request.method == "PUT":
            if request.mimetype != "application/octet-stream":
                abort(415)
            start = request.args.get("offset", type=int)
            length = request.content_length
            if start is None or not 0 <= start < total or not length:
                abort(400)
            if length > UPLOAD_CHUNK or start + length > total:
                abort(413)
            chunk = request.get_data(cache=False)
            if len(chunk) != length or hashlib.sha256(chunk).hexdigest() != request.args.get("checksum"):
                abort(400)
        with upload_lock:
            base = index.blobs / ".partial"
            folder = base / project
            for parent in (base, folder):
                if entry_stat(parent) is None:
                    parent.mkdir(mode=0o700)
            path = folder / f"{digest}.{total}.part"
            target = entry_stat(index.blob_path(digest))
            if target is not None:
                if target.st_size != total:
                    abort(409)
                path.unlink(missing_ok=True)
                return {"offset": total, "sha256": digest}
            current = entry_stat(path)
            if current and (not stat.S_ISREG(current.st_mode) or current.st_nlink != 1):
                abort(409)
            offset = current.st_size if current else 0
            if chunk is not None:
                if start != offset:
                    return {"error": "offset_changed", "offset": offset}, 409
                # Bound abandoned transfers independently of published versions.
                if offset == 0:
                    reserved = 0
                    for staged in folder.glob("*.part"):
                        info = entry_stat(staged)
                        if info and stat.S_ISREG(info.st_mode):
                            if info.st_mtime < time.time() - 7 * 86400:
                                staged.unlink()
                            elif staged != path:
                                reserved += int(staged.name.split(".")[-2])
                    if reserved + total > MAX_PROJECT_BYTES:
                        abort(413)
                flags = os.O_WRONLY | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
                if current is None:
                    flags |= os.O_CREAT | os.O_EXCL
                with os.fdopen(os.open(path, flags, 0o600), "ab") as handle:
                    handle.write(chunk)
                    handle.flush()
                    os.fsync(handle.fileno())
                offset += len(chunk)
            if offset == total:
                try:
                    index.store_blob(digest, path)
                except ValueError:
                    path.unlink(missing_ok=True)
                    abort(400)
                path.unlink(missing_ok=True)
                return {"offset": total, "sha256": digest}
            return {"offset": offset, "chunk_bytes": UPLOAD_CHUNK}

    @app.put("/v2/projects/<project>/blobs/<digest>")
    def sync_upload_blob(project, digest):
        try:
            slug(project)
            digest = check_sha256(digest)
        except ValueError:
            abort(400)
        if request.mimetype != "application/octet-stream":
            abort(415)
        if request.content_length is None:
            abort(411)
        if request.content_length > MAX_BLOB_BYTES:
            abort(413)
        with TemporaryDirectory(prefix=".blob-", dir=index.blobs) as stage:
            incoming = Path(stage) / "blob"
            try:
                with incoming.open("xb") as target:
                    length = copy_limited(request.stream, target, limit=MAX_BLOB_BYTES)
                    if length != request.content_length:
                        abort(400)
                    target.flush()
                    os.fsync(target.fileno())
                created = index.store_blob(digest, incoming)
            except ValueError:
                abort(400)
        return {"sha256": digest}, 201 if created else 200

    @app.get("/v2/projects/<project>/blobs/<digest>")
    def sync_download_blob(project, digest):
        try:
            slug(project)
            digest = check_sha256(digest)
        except ValueError:
            abort(400)
        selected = index.project_blob(project, digest)
        if selected is None:
            abort(404)
        return send_file(selected, mimetype="application/octet-stream", conditional=True)

    @app.put("/v2/projects/<project>/commits/<request_id>")
    def sync_commit(project, request_id):
        try:
            slug(project)
            id_string(request_id)
        except ValueError:
            abort(400)
        if request.mimetype != "application/json":
            abort(415)
        if request.content_length is None:
            abort(411)
        if request.content_length > MAX_MANIFEST_BYTES:
            abort(413)
        try:
            manifest = json.loads(request.get_data(cache=False))
            version = manifest.get("version") if isinstance(manifest, dict) else None
            validate_manifest(manifest, project, version, format=2, allow_env=allow_env_flag)
            if manifest["request_id"] != request_id:
                abort(400)
        except ValueError:
            abort(400)
        return index.publish_blobs(manifest)

    @app.get("/v2/projects/<project>/versions/<version>")
    def sync_version(project, version):
        try:
            slug(project)
            check_version(version)
        except ValueError:
            abort(400)
        selected = index.archive(project, version)
        if selected is None:
            abort(404)
        if not selected.is_symlink() and selected.is_file():
            return send_file(selected, mimetype="application/zip", conditional=False)
        manifest = index.manifest(project, version)
        if manifest is None:
            abort(404)
        entries = []
        for item in manifest["files"]:
            blob = index.project_blob(project, item["sha256"])
            if blob is None:
                abort(404)
            entries.append((PurePosixPath(item["path"]), blob, item["sha256"]))
        with TemporaryDirectory(prefix=".export-", dir=index.root) as stage:
            exported = Path(stage) / "export.zip"
            try:
                pack_bundle(exported, manifest, entries)
            except ValueError:
                abort(413)
            data = exported.read_bytes()
        return send_file(io.BytesIO(data), mimetype="application/zip", conditional=False)

    @app.put("/v2/projects/<project>/updates/<request_id>")
    def sync_upload(project, request_id):
        try:
            directory = index.bundles(project)
            id_string(request_id)
        except ValueError:
            abort(400)
        directory.mkdir(mode=0o700, exist_ok=True)
        with TemporaryDirectory(prefix=".upload-", dir=directory) as stage:
            incoming = Path(stage) / "update.zip"
            manifest = receive(incoming, project, format=2)
            if manifest["request_id"] != request_id:
                abort(400)
            return index.publish(manifest, incoming)

    @app.put("/v1/projects/<project>/handoffs/<version>")
    def upload(project, version):
        try:
            directory = project_directory(projects, project)
            check_version(version)
        except ValueError:
            abort(400)
        directory.mkdir(mode=0o700, exist_ok=True)
        destination = directory / f"{version}.zip"
        with TemporaryDirectory(prefix=".upload-", dir=directory) as stage:
            incoming = Path(stage) / "handoff.zip"
            receive(incoming, project, version)

            try:
                os.link(incoming, destination)
            except FileExistsError:
                if destination.is_symlink() or file_digest(destination) != file_digest(incoming):
                    abort(409)
                return {"version": version}, 200
        return {"version": version}, 201

    @app.get("/v1/projects/<project>/handoffs/<version>")
    def download(project, version):
        try:
            directory = project_directory(projects, project)
            if version == "latest":
                version = latest_version(
                    entry.stem for entry in directory.glob("*.zip") if not entry.is_symlink() and entry.is_file()
                )
                if version is None:
                    abort(404)
            else:
                check_version(version)
        except ValueError:
            abort(400)
        selected = directory / f"{version}.zip"
        if selected.is_symlink() or not selected.is_file():
            abort(404)
        return send_file(selected, mimetype="application/zip", conditional=False)

    return app


if __name__ == "__main__":
    raw_token = os.environ.get("SAMEPROJECT_TOKEN", "")
    token = access_token() if raw_token else None
    app = create_app(Path(os.environ.get("SAMEPROJECT_DATA", "/data")), token)
    serve(app, host="0.0.0.0", port=8741, max_request_body_size=MAX_BLOB_BYTES)
