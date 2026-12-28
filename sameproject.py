#!/usr/bin/env python3
"""Save and open SameProject handoffs locally or through a private sync server."""

import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sys

import handoff
import sync_transport
from sync_client import (
    SyncClient, configure_binding, join, list_registered, login_cli, logout_cli, register, remote_projects,
)
from sync_daemon import daemon_status, install_daemon, restart_daemon, start_daemon, stop_daemon, uninstall_daemon
from sync_harness import harness_status, sync_harnesses, uninstall_harnesses
from sync_watcher import make_log_reporter, run_agent, watch, watch_all
from workspace_merge import MergeConflict, merge


def save(args):
    manifest = handoff.save(args)
    if args.server is None:
        return manifest
    try:
        return sync_transport.push(args, manifest["version"])
    except (OSError, ValueError) as error:
        raise ValueError(
            f"Saved locally as {manifest['version']}. Retry that version with push. {error}"
        ) from error


def open_handoff(args):
    def source():
        if args.server is not None:
            return sync_transport.download_snapshot(args)
        return nullcontext(handoff.load_snapshot(args.store, args.project, args.version))

    if args.merge:
        return merge(source, args.into, args.project, dry_run=args.dry_run, version=args.version)
    with source() as (manifest, files):
        return handoff.restore(manifest, files, args.into)


def push(args):
    return sync_transport.push(args, args.version)


def print_json(value, *, stream=None):
    # Preserve valid JSON when a Windows pipe uses a legacy code page.
    stream = stream or sys.stdout
    print(json.dumps(value, ensure_ascii=stream.encoding != "utf-8", indent=2), file=stream, flush=True)


def print_sync_event(value):
    print_json(value, stream=sys.stderr if value.get("error") else sys.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    save_parser = commands.add_parser("save", help="Save a handoff and optionally upload it")
    save_parser.add_argument("--workspace", type=Path, default=Path.cwd())
    save_parser.add_argument("--note", required=True)
    save_parser.add_argument("--file", action="append", default=[])
    save_parser.add_argument("--skill", action="append", default=[])
    save_parser.add_argument("--store", type=Path, required=True)
    save_parser.add_argument("--server")
    save_parser.set_defaults(action=save)

    open_parser = commands.add_parser("open", help="Verify and restore a handoff into a new workspace")
    source = open_parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--store", type=Path)
    source.add_argument("--server")
    open_parser.add_argument("--into", type=Path, required=True)
    open_parser.add_argument("--version")
    open_parser.add_argument("--merge", action="store_true", help="Merge safely into an existing workspace")
    open_parser.add_argument("--dry-run", action="store_true", help="Preview --merge without changing files")
    open_parser.set_defaults(action=open_handoff)

    push_parser = commands.add_parser("push", help="Upload an existing local handoff")
    push_parser.add_argument("--store", type=Path, required=True)
    push_parser.add_argument("--server", required=True)
    push_parser.add_argument("--version")
    push_parser.set_defaults(action=push)

    for command in (save_parser, open_parser, push_parser):
        command.add_argument("--project", required=True)
        command.add_argument("--allow-http", action="store_true", help="Allow HTTP on a trusted network")

    for name, description in (
        ("register", "Bind a project ID to a local sync workspace"),
        ("join", "Bind and pull an existing remote project in one step"),
        ("sync", "Run one continuous-sync cycle"),
        ("watch", "Watch the registered workspace for changes"),
        ("status", "Read local sync status"),
        ("history", "List historical snapshots for a project"),
        ("restore", "Restore a project or file from a historical snapshot"),
        ("trash", "List locally trashed files (30-day retention)"),
        ("resolve", "Publish manually resolved files for an outbound conflict"),
        ("run", "Sync before and after a foreground harness"),
    ):
        action = commands.add_parser(name, help=description)
        if name == "watch":
            action.add_argument("--project")
            action.add_argument("--all-projects", action="store_true", help="Watch all registered projects in one process")
            action.add_argument("--log-file", type=Path, help="Append JSON sync events to a rotating log file")
        else:
            action.add_argument("--project", required=True)
        action.add_argument("--state", type=Path, default=Path.home() / ".sameproject")
        if name in {"register", "join"}:
            action.add_argument("--workspace", type=Path, required=True)
            action.add_argument("--file", action="append", default=[])
            action.add_argument("--dir", action="append", default=[])
            action.add_argument("--all", action="store_true", help="Track all eligible files in the workspace")
            action.add_argument("--companion", action="store_true",
                                help="OneDrive/iCloud companion mode: keep source folder read-only and sync handoff notes + workspace index")
            action.add_argument("--ignore", action="append", default=[], help="Glob pattern to exclude in directory mode")
            action.add_argument("--include-env", action="store_true",
                                help="Opt-in to sync .env / *.env files and secrets/ (requires SAMEPROJECT_ALLOW_ENV=1 on server)")
            action.add_argument("--server")
            action.add_argument("--allow-http", action="store_true")
            action.set_defaults(action=register if name == "register" else join)
        elif name == "watch":
            action.add_argument("--poll", type=float, default=0.5)
            action.add_argument("--debounce", type=float, default=1.0)
            action.add_argument("--interval", type=float, default=60)

            def run_watch(args):
                reporter = make_log_reporter(args.log_file, print_sync_event)
                if args.all_projects:
                    return watch_all(
                        args.state, poll=args.poll, debounce=args.debounce, interval=args.interval, report=reporter,
                    )
                if not args.project:
                    raise ValueError("Specify --project <id> or --all-projects.")
                return watch(
                    SyncClient(args), poll=args.poll, debounce=args.debounce, interval=args.interval, report=reporter,
                )

            action.set_defaults(action=run_watch)
        elif name == "status":
            action.set_defaults(action=lambda args: SyncClient(args).status())
        elif name == "history":
            action.add_argument("--limit", type=int, default=30)
            action.set_defaults(action=lambda args: SyncClient(args).history(limit=args.limit))
        elif name == "restore":
            action.add_argument("--version", required=True)
            action.add_argument("--file")
            action.set_defaults(action=lambda args: SyncClient(args).restore_snapshot(args.version, args.file))
        elif name == "trash":
            action.set_defaults(action=lambda args: SyncClient(args).list_trash())
        elif name == "resolve":
            action.add_argument("--against", required=True)
            action.add_argument("--file", action="append", required=True)
            action.set_defaults(action=lambda args: SyncClient(args).resolve(args.against, args.file))
        elif name == "run":
            action.add_argument("harness", nargs=argparse.REMAINDER)
            action.set_defaults(action=lambda args: run_agent(
                SyncClient(args), args.harness[1:] if args.harness[:1] == ["--"] else args.harness, print_sync_event
            ))
        else:
            action.set_defaults(action=lambda args: SyncClient(args).sync())

    login_parser = commands.add_parser("login", help="Sign in with username/password and store a device token")
    login_parser.add_argument("--server")
    login_parser.add_argument("--user")
    login_parser.add_argument("--label", help="Friendly label for this device (e.g. MacMini, Office-PC)")
    login_parser.add_argument("--state", type=Path, default=Path.home() / ".sameproject")
    login_parser.add_argument("--allow-http", action="store_true")
    login_parser.set_defaults(action=login_cli)

    logout_parser = commands.add_parser("logout", help="Remove locally stored credentials for a server")
    logout_parser.add_argument("--server")
    logout_parser.add_argument("--state", type=Path, default=Path.home() / ".sameproject")
    logout_parser.add_argument("--allow-http", action="store_true")
    logout_parser.set_defaults(action=logout_cli)

    list_parser = commands.add_parser("list", help="List locally registered sync projects")
    list_parser.add_argument("--state", type=Path, default=Path.home() / ".sameproject")
    list_parser.set_defaults(action=list_registered)

    config_parser = commands.add_parser("config", help="Update options on an existing local project binding")
    config_parser.add_argument("--project", required=True)
    config_parser.add_argument("--state", type=Path, default=Path.home() / ".sameproject")
    env_group = config_parser.add_mutually_exclusive_group()
    env_group.add_argument("--include-env", dest="include_env", action="store_true", default=None,
                           help="Enable .env / *.env sync for this project")
    env_group.add_argument("--no-include-env", dest="include_env", action="store_false",
                           help="Disable .env / *.env sync for this project")
    config_parser.set_defaults(action=configure_binding)

    projects_parser = commands.add_parser("projects", help="List projects available on the sync server")
    projects_parser.add_argument("--server")
    projects_parser.add_argument("--state", type=Path, default=Path.home() / ".sameproject")
    projects_parser.add_argument("--allow-http", action="store_true")
    projects_parser.set_defaults(action=remote_projects)

    daemon_parser = commands.add_parser("daemon", help="Manage silent zero-popup background watcher (macOS/Windows)")
    daemon_parser.add_argument("daemon_action", choices=["start", "stop", "install", "uninstall", "restart", "status"])
    daemon_parser.add_argument("--state", type=Path, default=Path.home() / ".sameproject")
    daemon_parser.add_argument("--poll", type=float, default=1.0)
    daemon_parser.add_argument("--debounce", type=float, default=1.5)
    daemon_parser.add_argument("--interval", type=float, default=20.0)
    daemon_parser.add_argument("--no-autostart", action="store_true",
                               help="Run background watcher without writing Windows/macOS startup entries")

    def run_daemon(args):
        autostart = not args.no_autostart
        if args.daemon_action == "start":
            return start_daemon(args.state, poll=args.poll, debounce=args.debounce, interval=args.interval)
        if args.daemon_action == "stop":
            return stop_daemon(args.state)
        if args.daemon_action == "install":
            return install_daemon(args.state, poll=args.poll, debounce=args.debounce, interval=args.interval,
                                  autostart=autostart)
        if args.daemon_action == "restart":
            return restart_daemon(args.state, poll=args.poll, debounce=args.debounce, interval=args.interval,
                                  autostart=autostart)
        if args.daemon_action == "uninstall":
            return uninstall_daemon(args.state)
        return daemon_status(args.state)

    daemon_parser.set_defaults(action=run_daemon)

    harness_parser = commands.add_parser(
        "harness",
        help="Sync SameProject skill & local project index across all installed AI harnesses on this machine",
    )
    harness_parser.add_argument("harness_action", choices=["sync", "status", "uninstall"])
    harness_parser.add_argument("--state", type=Path, default=Path.home() / ".sameproject")
    harness_parser.add_argument("--extra-dir", action="append", default=[],
                                help="Additional harness skills directory to include")
    harness_parser.add_argument("--copy", action="store_true",
                                help="Force copy mode instead of symlinks")

    def run_harness(args):
        if args.harness_action == "sync":
            prefer_symlink = False if args.copy else None
            return sync_harnesses(args.state, extra_dirs=args.extra_dir, prefer_symlink=prefer_symlink)
        if args.harness_action == "uninstall":
            return uninstall_harnesses(extra_dirs=args.extra_dir)
        return harness_status(args.state, extra_dirs=args.extra_dir)

    harness_parser.set_defaults(action=run_harness)

    args = parser.parse_args()
    if args.command == "open" and args.dry_run and not args.merge:
        open_parser.error("--dry-run requires --merge.")
    try:
        result = args.action(args)
    except MergeConflict as error:
        print_json(error.report)
        parser.exit(3, f"{Path(parser.prog).stem}: Workspace merge has conflicts. See the report.\n")
    except sync_transport.RemoteUnavailable as error:
        parser.exit(4, f"{Path(parser.prog).stem}: {error}\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{Path(parser.prog).stem}: {error}\n")
    if args.command == "run":
        parser.exit(result)
    print_json(result)


if __name__ == "__main__":
    main()
