"""Find the third-party modules that Python source files import."""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field
from pathlib import Path

from .resolve import is_stdlib

SKIP_DIRS = {"__pycache__", "build", "dist", "node_modules", "site-packages"}


@dataclass
class Scan:
    modules: set[str] = field(default_factory=set)
    unreadable: list[Path] = field(default_factory=list)


def python_files(root: Path) -> list[Path]:
    """Python files under ``root``, skipping hidden dirs and virtualenvs."""
    found: list[Path] = []
    for directory, subdirs, filenames in os.walk(root):
        subdirs[:] = sorted(
            name
            for name in subdirs
            if not name.startswith(".")
            and name not in SKIP_DIRS
            and not (Path(directory, name) / "pyvenv.cfg").exists()
        )
        found.extend(
            Path(directory, name)
            for name in sorted(filenames)
            if name.endswith(".py")
        )
    return found


def imported_modules(source: bytes) -> set[str]:
    """Top-level names of the absolute imports in ``source``."""
    modules: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            if node.module:
                modules.add(node.module.split(".")[0])
    return modules


def local_modules(path: Path, sources: list[Path]) -> set[str]:
    """Names that refer to the scanned code itself rather than a package."""
    if path.is_file():
        siblings = path.parent
        return {p.stem for p in siblings.glob("*.py")} | {
            p.parent.name for p in siblings.glob("*/__init__.py")
        }
    return {p.stem for p in sources} | {p.parent.name for p in sources}


def scan(path: Path) -> Scan:
    """Collect the third-party modules imported by a file or directory."""
    sources = [path] if path.is_file() else python_files(path)
    result = Scan()
    for source in sources:
        try:
            result.modules |= imported_modules(source.read_bytes())
        except (OSError, SyntaxError, ValueError):
            result.unreadable.append(source)
    local = local_modules(path, sources)
    result.modules = {
        module
        for module in result.modules
        if not is_stdlib(module)
        and module not in local
        and not module.startswith("_")
    }
    return result
