"""Compare what a project imports, declares and has installed."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from importlib.metadata import Distribution, distributions
from pathlib import Path
from typing import Any

from .commands import read_requirements
from .imports import scan
from .names import normalize, requirement_name
from .resolve import resolve

VENV_DIRS = (".venv", "venv", "env")


@dataclass
class Declared:
    """Declared packages: normalized name -> needed at runtime."""

    packages: dict[str, bool] = field(default_factory=dict)
    sources: list[str] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)

    def add(self, requirements: list[Any], runtime: bool) -> None:
        for requirement in requirements:
            # Dependency groups may also hold {"include-group": ...} tables.
            name = isinstance(requirement, str) and requirement_name(
                requirement
            )
            if name:
                key = normalize(name)
                self.packages[key] = self.packages.get(key, False) or runtime


@dataclass
class Environment:
    path: Path
    versions: dict[str, str]  # normalized package name -> version
    providers: dict[str, list[str]]  # import name -> package names


def declared_packages(root: Path) -> Declared:
    """Dependencies from pyproject.toml and requirements*.txt."""
    declared = Declared()
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
            declared.unreadable.append(pyproject.name)
        else:
            declared.sources.append(pyproject.name)
            add_pyproject(declared, data)
    for path in sorted(root.glob("requirements*.txt")):
        requirements, unreadable = read_requirements(path)
        declared.unreadable += [str(p.relative_to(root)) for p in unreadable]
        if path in unreadable:
            continue
        declared.sources.append(path.name)
        declared.add(requirements, runtime=path.name == "requirements.txt")
    return declared


def add_pyproject(declared: Declared, data: dict[str, Any]) -> None:
    project = data.get("project", {})
    declared.add(project.get("dependencies", []), runtime=True)
    for group in project.get("optional-dependencies", {}).values():
        declared.add(group, runtime=False)
    for group in data.get("dependency-groups", {}).values():
        declared.add(group, runtime=False)
    poetry = data.get("tool", {}).get("poetry", {})
    poetry_runtime = [
        name for name in poetry.get("dependencies", {}) if name != "python"
    ]
    declared.add(poetry_runtime, runtime=True)
    declared.add(list(poetry.get("dev-dependencies", {})), runtime=False)
    for group in poetry.get("group", {}).values():
        declared.add(list(group.get("dependencies", {})), runtime=False)


def find_environment(root: Path) -> Path | None:
    """The project's virtual environment: a local one, else the active one."""
    candidates = [root / name for name in VENV_DIRS]
    if os.environ.get("VIRTUAL_ENV"):
        candidates.append(Path(os.environ["VIRTUAL_ENV"]))
    for candidate in candidates:
        if (candidate / "pyvenv.cfg").is_file():
            return candidate
    return None


def top_level_modules(dist: Distribution) -> set[str]:
    declared = dist.read_text("top_level.txt")
    if declared:
        return set(declared.split())
    modules = set()
    for file in dist.files or []:
        top = file.parts[0] if file.parts else ""
        if top and not top.endswith((".dist-info", ".data")):
            modules.add(top.split(".")[0])
    return modules - {"__pycache__", ""}


def read_environment(path: Path) -> Environment:
    site_dirs = [
        *path.glob("lib/python3*/site-packages"),
        *path.glob("Lib/site-packages"),
    ]
    environment = Environment(path, {}, {})
    for dist in distributions(path=[str(site) for site in site_dirs]):
        name = dist.metadata["Name"]
        if not name:
            continue
        environment.versions[normalize(name)] = dist.version
        for module in top_level_modules(dist):
            environment.providers.setdefault(module, []).append(name)
    return environment


def status(root: Path, env: Path | None = None) -> dict[str, Any]:
    """The status report for the project at ``root``."""
    declared = declared_packages(root)
    env = env or find_environment(root)
    environment = read_environment(env) if env else None
    scanned = scan(root)

    imports = []
    used: set[str] = set()
    for module in sorted(scanned.modules):
        installed_by = (
            environment.providers.get(module, []) if environment else []
        )
        candidates = [*installed_by, *resolve(module).packages]
        package = next(
            (c for c in candidates if normalize(c) in declared.packages),
            candidates[0],
        )
        used.update(normalize(c) for c in candidates)
        imports.append(
            {
                "module": module,
                "package": package,
                "declared": normalize(package) in declared.packages,
                "installed": (
                    environment.versions.get(normalize(package))
                    if environment
                    else None
                ),
            }
        )
    unused = sorted(
        name
        for name, runtime in declared.packages.items()
        if runtime and name not in used
    )
    return {
        "environment": str(env) if env else None,
        "declared_in": declared.sources,
        "imports": imports,
        "unused": unused,
        "unreadable": declared.unreadable
        + [str(path) for path in scanned.unreadable],
    }
