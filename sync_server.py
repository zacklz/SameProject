"""Private HTTP service for storing immutable SameProject handoffs."""

import hmac
import io
import json
import os
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from flask import Flask, abort, request, send_file
from waitress import serve

from handoff import (
    check_version, file_digest, id_string, latest_version, project_directory, slug, validate_manifest,
)
from sync_index import SyncIndex, check_sha256
from sync_transport import MAX_BYTES, MAX_FILES, MAX_MANIFEST_BYTES, access_token, copy_limited, pack_bundle, verify_bundle


def create_app(data, token):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_BYTES
    projects = data / "projects"
    projects.mkdir(mode=0o700, parents=True, exist_ok=True)
    index = SyncIndex(data / "sync")
    authorization = f"Bearer {token}".encode()

    @app.before_request
    def check_auth():
        if request.path != "/healthz":
            if not hmac.compare_digest(request.headers.get("Authorization", "").encode(), authorization):
                return {"error": "Unauthorized"}, 401, {"WWW-Authenticate": "Bearer"}
        return None

    @app.after_request
    def disable_caching(response):
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/healthz")
    def health():
        return {"status": "ok"}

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
            return verify_bundle(incoming, project, version, format=format)[0]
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
        if request.content_length > MAX_BYTES:
            abort(413)
        with TemporaryDirectory(prefix=".blob-", dir=index.blobs) as stage:
            incoming = Path(stage) / "blob"
            try:
                with incoming.open("xb") as target:
                    length = copy_limited(request.stream, target)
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
        return send_file(selected, mimetype="application/octet-stream", conditional=False)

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
            validate_manifest(manifest, project, version, format=2)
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
    token = access_token()
    app = create_app(Path(os.environ.get("SAMEPROJECT_DATA", "/data")), token)
    serve(app, host="0.0.0.0", port=8741, max_request_body_size=MAX_BYTES)
