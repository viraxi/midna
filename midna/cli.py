"""Command-line interface."""

from __future__ import annotations

import argparse

from . import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="midna",
        description="Dependency firewall for AI coding agents.",
    )
    parser.add_argument(
        "--version", action="version", version=f"midna {__version__}"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0
