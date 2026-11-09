"""JSON-ready reports shared by the CLI and the MCP server."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from .check import OK, check
from .imports import scan
from .resolve import resolve


def check_report(requirements: list[str]) -> dict[str, Any]:
    results = [check(requirement) for requirement in requirements]
    return {
        "ok": all(result.verdict == OK for result in results),
        "results": [asdict(result) for result in results],
    }


def resolve_report(modules: list[str], paths: list[Path]) -> dict[str, Any]:
    """Resolve module names plus the imports found under ``paths``.

    Raises FileNotFoundError for a path that does not exist.
    """
    found = set(modules)
    unreadable: list[str] = []
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(f"{path} does not exist")
        scanned = scan(path)
        found |= scanned.modules
        unreadable += [str(source) for source in scanned.unreadable]
    return {
        "results": [asdict(resolve(module)) for module in sorted(found)],
        "unreadable": unreadable,
    }
