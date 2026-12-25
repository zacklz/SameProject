"""Portable polling watcher and optional foreground harness launcher."""

import signal
import subprocess
from time import monotonic, sleep

from sync_transport import RemoteUnavailable
from sync_workspace import WorkspaceBusy, read_workspace
from sync_merge import checksum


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

    def fingerprint():
        return {path: checksum(data) for path, data in read_workspace(client.workspace, client.paths).items()}

    def sample():
        try:
            return fingerprint()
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
