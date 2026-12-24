"""Verified handoff bundles and HTTP transport."""

from contextlib import contextmanager
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import BadZipFile, ZIP_STORED, ZipFile

from handoff import check_version, file_digest, load_snapshot, slug, validate_manifest


MAX_BYTES = 100 * 1024 * 1024
MAX_MANIFEST_BYTES = 256 * 1024
MAX_FILES = 2048
CHUNK_BYTES = 1024 * 1024


def access_token():
    token = os.environ.get("SAMEPROJECT_TOKEN", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", token):
        raise ValueError("Set SAMEPROJECT_TOKEN to a URL-safe token of at least 32 characters.")
    return token


def copy_limited(source, target):
    count = 0
    while True:
        block = source.read(CHUNK_BYTES)
        if not block:
            return count
        count += len(block)
        if count > MAX_BYTES:
            raise ValueError("The bundle exceeds the 100 MiB limit.")
        target.write(block)


def pack_bundle(path, manifest, files):
    metadata = json.dumps(manifest, ensure_ascii=False).encode("utf-8")
    if len(metadata) > MAX_MANIFEST_BYTES or len(files) > MAX_FILES:
        raise ValueError("The bundle contains too many entries.")
    if sum(source.stat().st_size for _, source, _ in files) > MAX_BYTES:
        raise ValueError("The bundle exceeds the 100 MiB limit.")
    with ZipFile(path, "w", compression=ZIP_STORED) as archive:
        archive.writestr("manifest.json", metadata)
        for relative, source, expected in files:
            if file_digest(source) != expected:
                raise ValueError(f"File verification failed: {relative}")
            archive.write(source, f"workspace/{relative.as_posix()}")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("The bundle exceeds the 100 MiB limit.")


def verify_bundle(path, project, version=None, workspace=None):
    try:
        with ZipFile(path) as archive:
            members = archive.infolist()
            by_name = {member.filename: member for member in members}
            manifest_info = by_name.get("manifest.json")
            if (
                len(members) != len(by_name)
                or len(members) > MAX_FILES + 1
                or manifest_info is None
                or manifest_info.file_size > MAX_MANIFEST_BYTES
                or sum(member.file_size for member in members) > MAX_BYTES
                or any(
                    member.compress_type != ZIP_STORED or member.flag_bits & 1 or member.is_dir()
                    or (member.create_system == 3 and stat.S_IFMT(member.external_attr >> 16)
                        not in {0, stat.S_IFREG})
                    for member in members
                )
            ):
                raise ValueError("Invalid handoff bundle.")
            manifest = json.loads(archive.read(manifest_info))
            if version is None and isinstance(manifest, dict):
                version = manifest.get("version")
            files = validate_manifest(manifest, project, version)
            names = {f"workspace/{relative.as_posix()}" for relative, _ in files}
            if names | {"manifest.json"} != set(by_name):
                raise ValueError("Bundle contents do not match the manifest.")

            for relative, checksum in files:
                with archive.open(f"workspace/{relative.as_posix()}") as source:
                    if workspace is None:
                        digest = hashlib.sha256()
                        for block in iter(lambda: source.read(CHUNK_BYTES), b""):
                            digest.update(block)
                        if digest.hexdigest() != checksum:
                            raise ValueError(f"File verification failed: {relative}")
                    else:
                        target = workspace / relative
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with target.open("xb") as output:
                            copy_limited(source, output)
            return manifest, files
    except (BadZipFile, EOFError, NotImplementedError, RuntimeError) as error:
        raise ValueError("Invalid handoff bundle.") from error


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, new_url):
        return None


def server_origin(url, allow_http):
    parsed = urlsplit(url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Use a server origin such as https://sync.example.com.")
    parsed.port
    if parsed.scheme == "http" and not allow_http:
        try:
            loopback = ipaddress.ip_address(parsed.hostname).is_loopback
        except ValueError:
            loopback = parsed.hostname == "localhost"
        if not loopback:
            raise ValueError("Use HTTPS, or add --allow-http for a trusted private network.")
    return f"{parsed.scheme}://{parsed.netloc}"


def request_handoff(args, version, body=None, size=None):
    origin = server_origin(args.server, args.allow_http)
    url = f"{origin}/v1/projects/{slug(args.project)}/handoffs/{version}"
    headers = {"Authorization": f"Bearer {access_token()}"}
    method = "GET"
    if body is not None:
        method = "PUT"
        headers.update({"Content-Type": "application/zip", "Content-Length": str(size)})
    request = Request(url, data=body, headers=headers, method=method)
    try:
        return build_opener(NoRedirect()).open(request, timeout=60)
    except HTTPError as error:
        with error:
            raise ValueError(f"Sync server returned HTTP {error.code}.") from error
    except URLError as error:
        raise ValueError(f"Could not reach the sync server: {error.reason}") from error


def push(args, version=None):
    manifest, files = load_snapshot(args.store, args.project, version)
    with TemporaryDirectory(prefix="sameproject-push-") as directory:
        archive = Path(directory) / "handoff.zip"
        pack_bundle(archive, manifest, files)
        with archive.open("rb") as body:
            with request_handoff(args, manifest["version"], body, archive.stat().st_size) as response:
                if response.status not in {200, 201}:
                    raise ValueError(f"Unexpected upload response: HTTP {response.status}.")
                receipt = json.loads(response.read(4096))
                if not isinstance(receipt, dict) or receipt.get("version") != manifest["version"]:
                    raise ValueError("The server did not confirm the uploaded version.")
    return {**manifest, "uploaded": True}


@contextmanager
def download_snapshot(args):
    version = check_version(args.version) if args.version is not None else None
    with TemporaryDirectory(prefix="sameproject-pull-") as directory:
        archive = Path(directory) / "handoff.zip"
        workspace = Path(directory) / "workspace"
        with request_handoff(args, version or "latest") as response:
            if response.status != 200 or response.headers.get_content_type() != "application/zip":
                raise ValueError("The sync server did not return a handoff bundle.")
            with archive.open("wb") as output:
                copy_limited(response, output)
        manifest, files = verify_bundle(archive, args.project, version, workspace)
        yield manifest, [(path, workspace / path, digest) for path, digest in files]
