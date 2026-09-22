"""Map import names to the PyPI packages that provide them."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from functools import cache
from importlib.resources import files

from .names import normalize

STDLIB = "stdlib"
KNOWN = "known"
SAME_NAME = "same-name"


@dataclass(frozen=True)
class Resolution:
    module: str
    packages: list[str]
    source: str


@cache
def known_imports() -> dict[str, list[str]]:
    """Import names whose package has another name, keyed by normalized name.

    The first package listed is the usual choice.
    """
    data = files("midna").joinpath("data/import_names.json")
    mapping: dict[str, list[str]] = json.loads(data.read_text("utf-8"))
    return {
        normalize(module): packages for module, packages in mapping.items()
    }


def is_stdlib(module: str) -> bool:
    return module.split(".")[0] in sys.stdlib_module_names


def resolve(module: str) -> Resolution:
    """Return the packages that provide ``module`` (or its top level)."""
    top = module.split(".")[0]
    if is_stdlib(top):
        return Resolution(top, [], STDLIB)
    packages = known_imports().get(normalize(top))
    if packages:
        return Resolution(top, packages, KNOWN)
    return Resolution(top, [normalize(top)], SAME_NAME)
