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

from workspace_fs import entry_stat, open_regular_file
from handoff import check_version, file_digest, id_string, load_snapshot, manifest_hash, slug, validate_manifest


MAX_BYTES = 100 * 1024 * 1024
LEGACY_BLOB_BYTES = 1024 ** 3
MAX_BLOB_BYTES = int(os.environ.get("SAMEPROJECT_MAX_FILE_BYTES", str(2 * LEGACY_BLOB_BYTES)))
UPLOAD_CHUNK = 8 * 1024 * 1024
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_FILES = 4096
CHUNK_BYTES = 1024 * 1024


def load_stored_token(server, state_root=None):
    if not server:
        return None
    roots = []
    if state_root is not None:
        roots.append(Path(state_root).expanduser())
    default_root = Path.home() / ".sameproject"
    if default_root not in roots:
        roots.append(default_root)
    for root in roots:
        cred_file = root / "credentials.json"
        if not cred_file.is_file() or cred_file.is_symlink():
            continue
        try:
            data = json.loads(cred_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            entry = data.get(server)
            if isinstance(entry, dict) and isinstance(entry.get("token"), str):
                return entry["token"]
    return None


def access_token(server=None, state_root=None):
    token = os.environ.get("SAMEPROJECT_TOKEN", "")
    if not token and server:
        token = load_stored_token(server, state_root) or ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", token):
        raise ValueError(
            "No valid token found. Run `sameproject.py login --server <URL>` or set SAMEPROJECT_TOKEN."
        )
    return token


def copy_limited(source, target, *, limit=None):
    effective = MAX_BYTES if limit is None else limit
    count = 0
    while True:
        block = source.read(CHUNK_BYTES)
        if not block:
            return count
        count += len(block)
        if count > effective:
            if limit is None:
                raise ValueError("The bundle exceeds the 100 MiB limit.")
            raise ValueError(f"The payload exceeds the {effective // (1024 * 1024)} MiB limit.")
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


def verify_bundle(path, project, version=None, workspace=None, *, format=1, allow_env=None):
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
            files = validate_manifest(manifest, project, version, format=format, allow_env=allow_env)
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
                        if file_digest(target) != checksum:
                            raise ValueError(f"File verification failed: {relative}")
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
    try:
        return request_project(args, 1, f"handoffs/{version}", body, size)
    except HTTPError as error:
        with error:
            raise ValueError(f"Sync server returned HTTP {error.code}.") from error
    except URLError as error:
        raise ValueError(f"Could not reach the sync server: {error.reason}") from error


def request_url(server, allow_http, path, *, method="GET", body=None, size=None, content_type=None,
                state_root=None, auth=True, timeout=None, range_start=0):
    origin = server_origin(server, allow_http)
    url = f"{origin}{path}"
    headers = {}
    if range_start:
        headers["Range"] = f"bytes={range_start}-"
    if auth:
        headers["Authorization"] = f"Bearer {access_token(origin, state_root)}"
    if body is not None:
        headers["Content-Type"] = content_type or "application/zip"
        headers["Content-Length"] = str(size if size is not None else len(body))
    if timeout is None:
        timeout = 300 if ((size is not None and size > 10 * 1024 * 1024) or "/blobs/" in path) else 60
    request = Request(url, data=body, headers=headers, method=method)
    return build_opener(NoRedirect()).open(request, timeout=timeout)


def request_project(args, api, endpoint, body=None, size=None, *, method=None, content_type=None, range_start=0):
    resolved_method = method or ("PUT" if body is not None else "GET")
    state_root = getattr(args, "state_root", None) or getattr(args, "state", None)
    return request_url(
        args.server, args.allow_http, f"/v{api}/projects/{slug(args.project)}/{endpoint}",
        method=resolved_method, body=body, size=size, content_type=content_type, state_root=state_root, range_start=range_start,
    )


def login_with_credentials(server, username, password, *, label=None, device_id=None, allow_http=False):
    payload = {"username": username, "password": password}
    if label:
        payload["label"] = label
    if device_id:
        payload["device_id"] = device_id
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    try:
        with request_url(
            server, allow_http, "/api/auth/token", method="POST",
            body=body, size=len(body), content_type="application/json", auth=False,
        ) as response:
            result = json.loads(response.read(8192))
    except HTTPError as error:
        with error:
            raise ValueError(f"Login failed (HTTP {error.code}).") from error
    except (URLError, TimeoutError, ConnectionError) as error:
        raise RemoteUnavailable("Could not reach the sync server.") from error
    if not isinstance(result, dict) or not isinstance(result.get("token"), str):
        raise ValueError("The sync server returned an invalid token response.")
    return result


def list_remote_projects(server, allow_http=False, *, state_root=None):
    try:
        with request_url(server, allow_http, "/v2/projects", state_root=state_root) as response:
            raw = response.read(MAX_MANIFEST_BYTES + 1)
            if len(raw) > MAX_MANIFEST_BYTES:
                raise ValueError("The sync server returned an oversized project list.")
            payload = json.loads(raw)
    except HTTPError as error:
        with error:
            raise ValueError(f"Sync server returned HTTP {error.code}.") from error
    except (URLError, TimeoutError, ConnectionError) as error:
        raise RemoteUnavailable("Could not reach the sync server.") from error
    if not isinstance(payload, dict) or not isinstance(payload.get("projects"), list):
        raise ValueError("The sync server returned an invalid project list.")
    return payload["projects"]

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


class RemoteUnavailable(Exception):
    pass


class HeadAdvanced(Exception):
    pass


class RangeRejected(RemoteUnavailable):
    """The next sync must retry this download from byte zero."""


class SyncRemote:
    def __init__(self, args):
        self.args = args

    @contextmanager
    def request(self, endpoint, body=None, size=None, *, method=None, content_type=None, allow_404=False, range_start=0):
        try:
            with request_project(
                self.args, 2, endpoint, body, size, method=method, content_type=content_type, range_start=range_start
            ) as response:
                yield response
        except HTTPError as error:
            with error:
                if range_start and error.code == 416:
                    raise RangeRejected("Remote file cannot resume at this offset.") from error
                if allow_404 and error.code in {404, 405}:
                    yield None
                    return
                if error.code == 409 and error.headers.get_content_type() == "application/json":
                    reason = self.read_json(error).get("error")
                    if reason == "head_advanced":
                        raise HeadAdvanced() from error
                if error.code in {408, 429, 500, 502, 503, 504}:
                    raise RemoteUnavailable(f"Sync server is temporarily unavailable (HTTP {error.code}).") from error
                raise ValueError(f"Sync server returned HTTP {error.code}.") from error
        except (URLError, TimeoutError, ConnectionError) as error:
            raise RemoteUnavailable("Could not reach the sync server.") from error

    @staticmethod
    def read_json(response, *, limit=4096):
        raw = response.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("The sync server returned an oversized receipt.")
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError("The sync server returned an invalid receipt.")
        return value

    def head(self):
        with self.request("head") as response:
            result = self.read_json(response)
        head = result["head"] if set(result) == {"head"} else False
        if head is not None:
            if (not isinstance(head, dict) or head.get("project_id") != self.args.project
                    or not re.fullmatch(r"[0-9a-f]{64}", str(head.get("manifest_sha256")))):
                raise ValueError("The sync server returned an invalid project head.")
            check_version(head.get("version"))
        return head

    def manifest(self, head):
        version = check_version(head["version"])
        with self.request(f"manifests/{version}", allow_404=True) as response:
            if response is None:
                return None
            manifest = self.read_json(response, limit=MAX_MANIFEST_BYTES)
        files = validate_manifest(
            manifest, self.args.project, version, format=2,
            allow_env=getattr(self.args, "include_env", None),
        )
        if manifest_hash(manifest) != head["manifest_sha256"]:
            raise ValueError("The sync server head does not match its manifest.")
        return manifest, files

    def missing_blobs(self, hashes):
        body = json.dumps({"hashes": sorted(set(hashes))}, separators=(",", ":")).encode("utf-8")
        with self.request("blobs/missing", body, len(body), method="POST",
                          content_type="application/json", allow_404=True) as response:
            if response is None:
                return None
            result = self.read_json(response, limit=MAX_MANIFEST_BYTES)
        missing = result.get("missing")
        if not isinstance(missing, list):
            raise ValueError("The sync server returned an invalid blob check response.")
        return missing

    def file_limit(self):
        with self.request("limits", allow_404=True) as response:
            if response is None:
                return min(MAX_BLOB_BYTES, LEGACY_BLOB_BYTES)
            limit = self.read_json(response).get("file_bytes")
            if type(limit) is not int or limit <= 0:
                raise ValueError("Invalid server file size limit.")
            return min(limit, MAX_BLOB_BYTES)

    def _upload_parts(self, digest, path, size):
        endpoint = f"uploads/{digest}/{size}"
        with self.request(endpoint, allow_404=True) as response:
            if response is None:
                return False
            receipt = self.read_json(response)
        offset = receipt.get("offset")
        if type(offset) is not int or not 0 <= offset <= size:
            raise ValueError("Invalid resume offset.")
        block_size = receipt.get("chunk_bytes", UPLOAD_CHUNK)
        if type(block_size) is not int or block_size <= 0:
            raise ValueError("Invalid server chunk size.")
        with open_regular_file(path) as stream:
            stream.seek(offset)
            while offset < size:
                block = stream.read(min(UPLOAD_CHUNK, block_size, size - offset))
                if not block:
                    raise ValueError("Upload file changed.")
                checksum = hashlib.sha256(block).hexdigest()
                with self.request(f"{endpoint}?offset={offset}&checksum={checksum}", block, len(block),
                                  method="PUT", content_type="application/octet-stream") as response:
                    receipt = self.read_json(response)
                offset += len(block)
                if receipt.get("offset") != offset:
                    if receipt.get("offset") == size and receipt.get("sha256") == digest:
                        return True
                    raise ValueError("The server did not confirm the chunk offset.")
        if receipt.get("sha256") != digest:
            raise ValueError("The server did not confirm the complete upload.")
        return True

    def upload_blob(self, digest, path):
        size = path.stat().st_size
        if size > MAX_BLOB_BYTES:
            raise ValueError(f"File exceeds the {MAX_BLOB_BYTES // (1024 * 1024)} MiB single-file limit: {path.name}")
        if size > UPLOAD_CHUNK and self._upload_parts(digest, path, size):
            return
        with open_regular_file(path) as body:
            with self.request(f"blobs/{digest}", body, size,
                              method="PUT", content_type="application/octet-stream") as response:
                receipt = self.read_json(response)
        if receipt.get("sha256") != digest:
            raise ValueError("The sync server did not confirm the uploaded blob.")

    def download_blob(self, digest, target):
        if not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ValueError("Invalid file digest.")
        # Persist verified progress outside SyncClient's per-attempt temporary directory.
        cache = getattr(self.args, "content", target.parent)
        partial = cache / f".download-{digest}.part"
        info = entry_stat(partial)
        if info and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            raise ValueError("Unsafe partial download.")
        offset = info.st_size if info else 0
        if offset > MAX_BLOB_BYTES:
            raise ValueError("Partial download exceeds file limit.")
        if info and file_digest(partial) == digest:
            os.link(partial, target)
            partial.unlink()
            return True
        try:
            return self._receive_blob(digest, target, partial, info, offset)
        except RangeRejected:
            partial.unlink(missing_ok=True)
            raise

    def _receive_blob(self, digest, target, partial, info, offset):
        with self.request(f"blobs/{digest}", allow_404=True, range_start=offset) as response:
            if response is None:
                return False
            if response.headers.get_content_type() != "application/octet-stream":
                raise ValueError("The sync server returned an invalid blob content type.")
            if response.status == 206:
                match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", ""))
                if not match or int(match[1]) != offset or int(match[2]) + 1 != int(match[3]):
                    raise ValueError("Invalid resumed download range.")
            elif response.status == 200:
                offset = 0  # Older server ignored Range; restart cleanly.
            else:
                raise ValueError("Unexpected download response.")
            length = response.headers.get("Content-Length")
            if length is not None and int(length) + offset > MAX_BLOB_BYTES:
                raise ValueError("Download exceeds file limit.")
            flags = os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
            flags |= os.O_APPEND if offset else os.O_TRUNC
            if info is None:
                flags |= os.O_CREAT | os.O_EXCL
            with os.fdopen(os.open(partial, flags, 0o600), "ab" if offset else "wb") as output:
                copied = copy_limited(response, output, limit=MAX_BLOB_BYTES - offset)
                output.flush()
                os.fsync(output.fileno())
            if length is not None and copied != int(length):
                raise RemoteUnavailable("Download interrupted. The next sync will resume it.")
        if file_digest(partial) != digest:
            partial.unlink()
            raise ValueError(f"Downloaded blob failed SHA-256 verification: {digest}")
        os.link(partial, target)
        partial.unlink()
        return True

    @contextmanager
    def snapshot(self, head):
        with TemporaryDirectory(prefix="sameproject-sync-") as temporary:
            archive = Path(temporary) / "snapshot.zip"
            workspace = Path(temporary) / "workspace"
            version = check_version(head["version"])
            with self.request(f"versions/{version}") as response:
                if response.headers.get_content_type() != "application/zip":
                    raise ValueError("The sync server returned an invalid content type.")
                with archive.open("xb") as output:
                    copy_limited(response, output)
            manifest, files = verify_bundle(
                archive, self.args.project, version, workspace, format=2,
                allow_env=getattr(self.args, "include_env", None),
            )
            if manifest_hash(manifest) != head["manifest_sha256"]:
                raise ValueError("The sync server head does not match its manifest.")
            yield [(relative, workspace / relative) for relative, _ in files]

    def history(self, limit=30):
        with self.request(f"history?limit={int(limit)}") as response:
            data = self.read_json(response, limit=MAX_MANIFEST_BYTES)
        items = data.get("history")
        if not isinstance(items, list):
            raise ValueError("The sync server returned an invalid history list.")
        return items

    def restore(self, version, file_path=None):
        payload = {"version": check_version(version)}
        if file_path is not None:
            payload["file"] = file_path
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        with self.request("restore", body, len(body), method="POST", content_type="application/json") as response:
            return self.read_json(response)

    def publish(self, archive, manifest):
        request_id = id_string(manifest["request_id"])
        is_json = archive.suffix == ".json"
        endpoint = f"commits/{request_id}" if is_json else f"updates/{request_id}"
        content_type = "application/json" if is_json else "application/zip"
        with archive.open("rb") as body:
            with self.request(endpoint, body, archive.stat().st_size,
                              method="PUT", content_type=content_type) as response:
                receipt = self.read_json(response)
        keys = ("project_id", "version", "request_id", "base_version")
        expected = {key: manifest[key] for key in keys}
        expected["manifest_sha256"] = manifest_hash(manifest)
        if receipt != expected:
            raise ValueError("The sync server did not confirm this update.")
        return receipt
