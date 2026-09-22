"""Package name helpers."""

from __future__ import annotations

import re

_SEPARATORS = re.compile(r"[-_.]+")
_REQUIREMENT = re.compile(
    r"\s*([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)\s*(.*)", re.DOTALL
)


def normalize(name: str) -> str:
    """Return the canonical form of a package name (PEP 503)."""
    return _SEPARATORS.sub("-", name).lower()


def requirement_name(requirement: str) -> str | None:
    """Return the project name in a requirement such as ``requests>=2``.

    Returns None when the requirement does not name a PyPI project, for
    example a path, a URL or a direct reference (``name @ url``).
    """
    match = _REQUIREMENT.fullmatch(requirement)
    if match is None:
        return None
    rest = match.group(2)
    if rest and rest[0] not in "[(<>=!~;":
        return None
    return match.group(1)
