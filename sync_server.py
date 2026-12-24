"""Private HTTP service for storing immutable SameProject handoffs."""

import hmac
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from flask import Flask, abort, request, send_file
from waitress import serve

from handoff import check_version, file_digest, id_string, latest_version, project_directory, slug
from sync_index import SyncIndex
from sync_transport import MAX_BYTES, access_token, copy_limited, verify_bundle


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

    @app.get("/v2/projects/<project>/head")
    def sync_head(project):
        try:
            slug(project)
        except ValueError:
            abort(400)
        return {"head": index.head(project)}

    @app.get("/v2/projects/<project>/versions/<version>")
    def sync_version(project, version):
        try:
            slug(project)
            check_version(version)
        except ValueError:
            abort(400)
        selected = index.archive(project, version)
        if selected is None or selected.is_symlink() or not selected.is_file():
            abort(404)
        return send_file(selected, mimetype="application/zip", conditional=False)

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
