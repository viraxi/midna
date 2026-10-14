"""Command-line interface."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from . import __version__, hook
from .check import OK, check
from .imports import scan
from .resolve import STDLIB, resolve

CHECK_HELP = """\
Check packages before installing them. Exit status is 0 when every
package is ok, 1 when any needs a look (warn) or must not be installed
(block)."""

RESOLVE_HELP = """\
Show which PyPI package provides an import, for example cv2 ->
opencv-python. Give module names, or --from to scan Python files."""

HOOK_HELP = """\
Run as a Claude Code PreToolUse hook: read the event on stdin and deny or
ask about Bash commands that install packages which fail the check."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="midna",
        description="Dependency firewall for AI coding agents.",
    )
    parser.add_argument(
        "--version", action="version", version=f"midna {__version__}"
    )
    output = argparse.ArgumentParser(add_help=False)
    output.add_argument(
        "--json", action="store_true", help="print machine-readable JSON"
    )
    commands = parser.add_subparsers(
        dest="command", required=True, metavar="COMMAND"
    )

    check_parser = commands.add_parser(
        "check",
        parents=[output],
        help="check packages before installing them",
        description=CHECK_HELP,
    )
    check_parser.add_argument(
        "requirements",
        nargs="+",
        metavar="PACKAGE",
        help="package name or requirement, e.g. requests or 'numpy>=2'",
    )

    resolve_parser = commands.add_parser(
        "resolve",
        parents=[output],
        help="find the package that provides an import",
        description=RESOLVE_HELP,
    )
    resolve_parser.add_argument(
        "modules", nargs="*", metavar="MODULE", help="module name, e.g. cv2"
    )
    resolve_parser.add_argument(
        "--from",
        dest="paths",
        action="append",
        default=[],
        type=Path,
        metavar="PATH",
        help="scan a Python file or directory for imports (repeatable)",
    )

    commands.add_parser(
        "hook",
        help="Claude Code hook that checks installs before they run",
        description=HOOK_HELP,
    )
    return parser


def run_check(args: argparse.Namespace) -> int:
    results = [check(requirement) for requirement in args.requirements]
    ok = all(result.verdict == OK for result in results)
    if args.json:
        print(json.dumps({"ok": ok, "results": [asdict(r) for r in results]}))
    else:
        for result in results:
            print(f"{result.verdict:<5}  {result.summary()}")
    return 0 if ok else 1


def run_resolve(
    args: argparse.Namespace, parser: argparse.ArgumentParser
) -> int:
    if not args.modules and not args.paths:
        parser.error("give at least one MODULE or --from PATH")
    modules = set(args.modules)
    unreadable: list[str] = []
    for path in args.paths:
        if not path.exists():
            parser.error(f"{path} does not exist")
        found = scan(path)
        modules |= found.modules
        unreadable += [str(source) for source in found.unreadable]
    resolutions = [resolve(module) for module in sorted(modules)]

    if args.json:
        print(
            json.dumps(
                {
                    "results": [asdict(r) for r in resolutions],
                    "unreadable": unreadable,
                }
            )
        )
        return 0
    width = max((len(r.module) for r in resolutions), default=0)
    for resolution in resolutions:
        if resolution.source == STDLIB:
            answer = "standard library, nothing to install"
        else:
            answer = resolution.packages[0]
            if len(resolution.packages) > 1:
                others = ", ".join(resolution.packages[1:])
                answer += f" (alternatives: {others})"
        print(f"{resolution.module:<{width}}  {answer}")
    for source in unreadable:
        print(f"midna: could not parse {source}", file=sys.stderr)
    return 0


def run_hook() -> int:
    try:
        output = hook.run(sys.stdin.read())
    except (ValueError, AttributeError) as error:
        print(f"midna hook: invalid event on stdin ({error})", file=sys.stderr)
        return 1
    if output:
        print(output)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "check":
        return run_check(args)
    if args.command == "hook":
        return run_hook()
    return run_resolve(args, parser)
