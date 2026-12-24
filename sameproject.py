#!/usr/bin/env python3
"""Save and open SameProject handoffs locally or through a private sync server."""

import argparse
import json
from pathlib import Path

import handoff
import sync_transport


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
    if args.server is not None:
        return sync_transport.pull(args)
    manifest, files = handoff.load_snapshot(args.store, args.project, args.version)
    return handoff.restore(manifest, files, args.into)


def push(args):
    return sync_transport.push(args, args.version)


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
    open_parser.set_defaults(action=open_handoff)

    push_parser = commands.add_parser("push", help="Upload an existing local handoff")
    push_parser.add_argument("--store", type=Path, required=True)
    push_parser.add_argument("--server", required=True)
    push_parser.add_argument("--version")
    push_parser.set_defaults(action=push)

    for command in (save_parser, open_parser, push_parser):
        command.add_argument("--project", required=True)
        command.add_argument("--allow-http", action="store_true", help="Allow HTTP on a trusted network")

    args = parser.parse_args()
    try:
        result = args.action(args)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{Path(parser.prog).stem}: {error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
