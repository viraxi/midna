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


def modules_in(directory: Path) -> set[str]:
    """Modules and packages importable from ``directory``."""
    if not directory.is_dir():
        return set()
    return {p.stem for p in directory.glob("*.py")} | {
        p.parent.name for p in directory.glob("*/*.py")
    }


def scan(path: Path) -> Scan:
    """Collect the third-party modules imported by a file or directory.

    Local names are those Python could import from the project itself:
    any directory holding Python files (a package, wherever it is run
    from), modules at the top of the project or its src/ directory, and,
    for a script outside a package, the modules next to it.
    """
    root = path if path.is_dir() else path.parent
    sources = [path] if path.is_file() else python_files(path)
    local = modules_in(root) | modules_in(root / "src") | {root.name}
    local |= {source.parent.name for source in sources}
    beside: dict[Path, set[str]] = {}
    result = Scan()
    for source in sources:
        try:
            modules = imported_modules(source.read_bytes())
        except (OSError, SyntaxError, ValueError):
            result.unreadable.append(source)
            continue
        folder = source.parent
        if folder not in beside:
            # Inside a package, imports are absolute, not from siblings.
            # A single file is taken to be a script, run from its folder.
            in_package = path.is_dir() and (folder / "__init__.py").is_file()
            beside[folder] = set() if in_package else modules_in(folder)
        result.modules |= {
            module
            for module in modules
            if not is_stdlib(module)
            and module not in local
            and module not in beside[folder]
            and not module.startswith("_")
        }
    return result
