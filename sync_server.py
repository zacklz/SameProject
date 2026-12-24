"""Private HTTP service for storing immutable SameProject handoffs."""

import hmac
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from flask import Flask, abort, request, send_file
from waitress import serve

from handoff import VERSION, check_version, file_digest, project_directory
from sync_transport import MAX_BYTES, access_token, copy_limited, verify_bundle


def create_app(data, token):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_BYTES
    projects = data / "projects"
    projects.mkdir(mode=0o700, parents=True, exist_ok=True)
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

    @app.put("/v1/projects/<project>/handoffs/<version>")
    def upload(project, version):
        try:
            directory = project_directory(projects, project)
            check_version(version)
        except ValueError:
            abort(400)
        if request.mimetype != "application/zip":
            abort(415)
        if request.content_length is None:
            abort(411)
        if request.content_length > MAX_BYTES:
            abort(413)

        directory.mkdir(mode=0o700, exist_ok=True)
        destination = directory / f"{version}.zip"
        with TemporaryDirectory(prefix=".upload-", dir=directory) as stage:
            incoming = Path(stage) / "handoff.zip"
            try:
                with incoming.open("xb") as target:
                    length = copy_limited(request.stream, target)
                if length != request.content_length:
                    abort(400)
                verify_bundle(incoming, project, version)
            except ValueError:
                abort(400)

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
                versions = [
                    entry.stem for entry in directory.glob("*.zip")
                    if VERSION.fullmatch(entry.stem) and entry.is_file() and not entry.is_symlink()
                ]
                if not versions:
                    abort(404)
                version = max(versions)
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
    app = create_app(Path(os.environ.get("SAMEPROJECT_DATA") or os.environ.get("ONWARDDESK_DATA", "/data")), token)
    serve(app, host="0.0.0.0", port=8741, max_request_body_size=MAX_BYTES)
