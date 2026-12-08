"""Command-line interface."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, hook, mcp
from .check import Result
from .reports import check_report, resolve_report
from .resolve import STDLIB
from .status import status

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

STATUS_HELP = """\
Compare what a project imports with what it declares (pyproject.toml,
requirements*.txt) and what its virtual environment has installed. The
environment is ./.venv, ./venv or ./env, else $VIRTUAL_ENV, else --env."""

MCP_HELP = """\
Run an MCP server on stdin/stdout with the tools check_packages and
resolve_imports."""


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

    status_parser = commands.add_parser(
        "status",
        parents=[output],
        help="compare imports, declared and installed packages",
        description=STATUS_HELP,
    )
    status_parser.add_argument(
        "root",
        nargs="?",
        default=Path("."),
        type=Path,
        metavar="PATH",
        help="project directory (default: current directory)",
    )
    status_parser.add_argument(
        "--env", type=Path, metavar="DIR", help="virtual environment to read"
    )

    commands.add_parser(
        "hook",
        help="Claude Code hook that checks installs before they run",
        description=HOOK_HELP,
    )
    commands.add_parser(
        "mcp", help="run the MCP server over stdio", description=MCP_HELP
    )
    return parser


def run_check(args: argparse.Namespace) -> int:
    report = check_report(args.requirements)
    if args.json:
        print(json.dumps(report))
    else:
        for result in report["results"]:
            print(f"{result['verdict']:<5}  {Result(**result).summary()}")
    return 0 if report["ok"] else 1


def run_resolve(
    args: argparse.Namespace, parser: argparse.ArgumentParser
) -> int:
    if not args.modules and not args.paths:
        parser.error("give at least one MODULE or --from PATH")
    try:
        report = resolve_report(args.modules, args.paths)
    except FileNotFoundError as error:
        parser.error(str(error))

    if args.json:
        print(json.dumps(report))
        return 0
    results = report["results"]
    width = max((len(r["module"]) for r in results), default=0)
    for result in results:
        packages = result["packages"]
        if result["source"] == STDLIB:
            answer = "standard library, nothing to install"
        else:
            answer = packages[0]
            if len(packages) > 1:
                answer += f" (alternatives: {', '.join(packages[1:])})"
        print(f"{result['module']:<{width}}  {answer}")
    for source in report["unreadable"]:
        print(f"midna: could not parse {source}", file=sys.stderr)
    return 0


def run_status(
    args: argparse.Namespace, parser: argparse.ArgumentParser
) -> int:
    if not args.root.is_dir():
        parser.error(f"{args.root} is not a directory")
    if args.env and not (args.env / "pyvenv.cfg").is_file():
        parser.error(f"{args.env} is not a virtual environment")
    report = status(args.root, args.env)
    if args.json:
        print(json.dumps(report))
        return 0

    environment = report["environment"]
    print(f"Environment: {environment or 'none found'}")
    print(f"Declared in: {', '.join(report['declared_in']) or 'nothing'}")
    rows = [("import", "package", "declared", "installed")]
    for item in report["imports"]:
        installed = item["installed"] or ("missing" if environment else "?")
        declared = "yes" if item["declared"] else "no"
        rows.append((item["module"], item["package"], declared, installed))
    widths = [max(len(row[i]) for row in rows) for i in range(4)]
    print()
    for row in rows:
        print(
            "  ".join(
                cell.ljust(w) for cell, w in zip(row, widths, strict=True)
            ).rstrip()
        )
    if report["unused"]:
        print(f"\nDeclared but never imported: {', '.join(report['unused'])}")
    for source in report["unreadable"]:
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
    if args.command == "status":
        return run_status(args, parser)
    if args.command == "mcp":
        mcp.serve(sys.stdin, sys.stdout)
        return 0
    return run_resolve(args, parser)
