"""Portable polling watcher (single-project or multi-project daemon) and harness launcher."""

from datetime import datetime, timezone
import json
from pathlib import Path
import signal
import subprocess
from time import monotonic, sleep
from types import SimpleNamespace

from sync_transport import RemoteUnavailable
from sync_workspace import WorkspaceBusy
from workspace_merge import MergeConflict


MAX_LOG_BYTES = 2 * 1024 * 1024


def make_log_reporter(log_file=None, fallback=print):
    if log_file is None:
        return fallback
    target = Path(log_file).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)

    def emit(event):
        if target.is_file() and target.stat().st_size > MAX_LOG_BYTES:
            rotated = target.with_suffix(target.suffix + ".1")
            target.replace(rotated)
        line = json.dumps(
            {"ts": datetime.now(timezone.utc).isoformat(), **(event if isinstance(event, dict) else {"msg": str(event)})},
            ensure_ascii=False,
        )
        with target.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    return emit


def watch(client, *, poll=0.5, debounce=1.0, interval=60, report=print, stop=None):
    if not (0 < poll <= interval and 0 <= debounce <= interval):
        raise ValueError("Use a positive poll and interval, with a debounce no greater than the interval.")
    stopping = False

    def signal_stop(*_):
        nonlocal stopping
        stopping = True

    handlers = {}
    if stop is None:
        for signum in (signal.SIGINT, signal.SIGTERM):
            handlers[signum] = signal.signal(signum, signal_stop)

    def stopped():
        return stopping or (stop is not None and stop())

    def cycle():
        try:
            result = client.sync()
        except (RemoteUnavailable, WorkspaceBusy, BlockingIOError) as error:
            report({"status": "queued", "project": client.project, "error": str(error)})
            return None
        report(result)
        return result

    def sample():
        try:
            return client.stat_signature()
        except WorkspaceBusy:
            return None

    try:
        cycle()
        previous = sample()
        next_cycle = monotonic() + interval
        changed_at = None
        while not stopped():
            observed = sample()
            if observed is None:
                sleep(poll)
                continue
            current = monotonic()
            if previous is None or previous != observed:
                changed_at = current
            previous = observed
            if current >= next_cycle or (changed_at is not None and current - changed_at >= debounce):
                cycle()
                previous = sample()
                next_cycle = monotonic() + interval
                changed_at = None
            sleep(poll)
        return client.sync()
    finally:
        for signum, original in handlers.items():
            signal.signal(signum, original)


def watch_all(state_root, *, poll=1.0, debounce=1.5, interval=20.0, report=print, stop=None):
    """Watch every project registered in state_root inside one silent process."""
    from sync_client import SyncClient

    if not (0 < poll <= interval and 0 <= debounce <= interval):
        raise ValueError("Use a positive poll and interval, with a debounce no greater than the interval.")
    root = Path(state_root).expanduser().resolve()
    projects_dir = root / "projects"
    stopping = False

    def signal_stop(*_):
        nonlocal stopping
        stopping = True

    handlers = {}
    if stop is None:
        for signum in (signal.SIGINT, signal.SIGTERM):
            handlers[signum] = signal.signal(signum, signal_stop)

    def stopped():
        return stopping or (stop is not None and stop())

    trackers = {}  # project -> {"client": ..., "sig": ..., "changed_at": ..., "next_cycle": ...}

    def discover_projects():
        if not projects_dir.is_dir():
            return []
        return sorted(
            entry.name for entry in projects_dir.iterdir()
            if not entry.name.startswith(".") and (entry / "binding.json").is_file()
        )

    def run_sync(name, tracker):
        client = tracker["client"]
        try:
            result = client.sync()
            tracker["failures"] = 0
            report(result)
        except MergeConflict as error:
            report({"status": "conflict", "project": name, "error": str(error),
                    "conflict_directory": error.report.get("conflict_directory")})
        except (RemoteUnavailable, WorkspaceBusy, BlockingIOError) as error:
            tracker["failures"] = min(5, tracker.get("failures", 0) + 1)
            report({"status": "queued", "project": name, "error": str(error)})
        except (OSError, ValueError) as error:
            tracker["failures"] = min(5, tracker.get("failures", 0) + 1)
            report({"status": "error", "project": name, "error": str(error)})
        try:
            tracker["sig"] = client.stat_signature()
        except (OSError, ValueError):
            tracker["sig"] = None
        tracker["changed_at"] = None
        # Back off repeated failures per project. A real edit still triggers debounce.
        delay = interval * 2 ** max(0, tracker.get("failures", 0) - 1)
        tracker["next_cycle"] = monotonic() + min(delay, max(interval, 300))

    try:
        while not stopped():
            active_names = set(discover_projects())
            for gone in list(trackers):
                if gone not in active_names:
                    trackers.pop(gone, None)
            now_ts = monotonic()
            for name in sorted(active_names):
                if name not in trackers:
                    try:
                        client = SyncClient(SimpleNamespace(project=name, state=root))
                    except (OSError, ValueError) as error:
                        report({"status": "error", "project": name, "error": str(error)})
                        continue
                    tracker = {"client": client, "sig": None, "changed_at": None, "next_cycle": now_ts}
                    trackers[name] = tracker
                    run_sync(name, tracker)
                    continue
                tracker = trackers[name]
                client = tracker["client"]
                try:
                    observed = client.stat_signature()
                except (WorkspaceBusy, OSError, ValueError):
                    observed = None
                if observed is not None:
                    if tracker["sig"] is None or tracker["sig"] != observed:
                        tracker["changed_at"] = now_ts
                    tracker["sig"] = observed
                due_interval = now_ts >= tracker["next_cycle"]
                due_debounce = tracker["changed_at"] is not None and (now_ts - tracker["changed_at"]) >= debounce
                if due_interval or due_debounce:
                    run_sync(name, tracker)
            if not stopped():
                sleep(poll)
        for name, tracker in sorted(trackers.items()):
            run_sync(name, tracker)
        return {"status": "stopped", "projects": sorted(trackers)}
    finally:
        for signum, original in handlers.items():
            signal.signal(signum, original)


def sync_with_lock_wait(client, *, timeout=15):
    deadline = monotonic() + timeout
    while True:
        try:
            return client.sync()
        except BlockingIOError:
            if monotonic() >= deadline:
                raise
            sleep(0.2)


def run_agent(client, command, report):
    if not command:
        raise ValueError("Provide a harness command after --.")
    try:
        report(sync_with_lock_wait(client))
    except RemoteUnavailable as error:
        report({"status": "offline", "project": client.project, "error": str(error)})
    try:
        return subprocess.run(command, cwd=client.workspace, check=False).returncode
    finally:
        report(sync_with_lock_wait(client))
