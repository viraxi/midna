"""Decide whether a package is safe for an agent to install."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import cache
from importlib.resources import files

from . import pypi
from .names import normalize, requirement_name
from .resolve import known_imports

OK = "ok"
WARN = "warn"
BLOCK = "block"

NEW_PROJECT_AGE = timedelta(days=30)
# Typosquats target the most installed packages. Measured on all of PyPI,
# these limits cut coincidental look-alikes tenfold (3% to 0.3%).
LOOKALIKE_TARGETS = 1000
LOOKALIKE_MIN_LENGTH = 5


@dataclass
class Result:
    requirement: str
    name: str | None
    verdict: str
    reasons: list[str] = field(default_factory=list)
    suggestion: str | None = None

    def summary(self) -> str:
        text = f"{self.requirement}: " + "; ".join(self.reasons)
        if self.suggestion:
            text += f". Did you mean {self.suggestion}?"
        return text


@cache
def popular_packages() -> tuple[list[str], frozenset[str]]:
    """The most downloaded PyPI projects, most downloaded first."""
    data = files("midna").joinpath("data/popular.txt")
    names = data.read_text("utf-8").split()
    return names, frozenset(names)


def one_edit_apart(a: str, b: str) -> bool:
    """True if one insertion, deletion, substitution or swap turns a into b."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    if len(a) < len(b):
        return a[i:] == b[i + 1 :]
    return a[i + 1 :] == b[i + 1 :] or (
        a[i + 1 : i + 2] == b[i : i + 1]
        and a[i : i + 1] == b[i + 1 : i + 2]
        and a[i + 2 :] == b[i + 2 :]
    )


def lookalike(name: str) -> str | None:
    """The most popular package that ``name`` is one typo away from."""
    ranked, _ = popular_packages()
    for candidate in ranked[:LOOKALIKE_TARGETS]:
        if len(candidate) >= LOOKALIKE_MIN_LENGTH and one_edit_apart(
            name, candidate
        ):
            return candidate
    return None


def check(requirement: str, now: datetime | None = None) -> Result:
    """Check one requirement (``requests``, ``requests>=2``, ...)."""
    raw_name = requirement_name(requirement)
    if raw_name is None:
        return Result(
            requirement,
            None,
            WARN,
            ["not a PyPI package name; paths and URLs are not checked"],
        )
    name = normalize(raw_name)
    result = Result(requirement, name, OK)

    _, popular = popular_packages()
    packages = known_imports().get(name)
    if packages:
        result.suggestion = packages[0]
        result.reasons.append(
            f"{raw_name} is the import name of {packages[0]}"
        )
        if name in popular:
            # A project with this name exists too, so this may be intended.
            result.verdict = WARN
            result.reasons.append(
                f"a package named {name} also exists on PyPI"
            )
        else:
            result.verdict = BLOCK
        return result

    if name in popular:
        result.reasons.append("one of the 15,000 most downloaded packages")
        return result

    target = lookalike(name)
    if target:
        result.suggestion = target
        result.reasons.append(
            f"one typo away from the popular package {target}"
        )

    try:
        project = pypi.fetch(name)
    except pypi.PyPIError as error:
        result.verdict = WARN
        result.reasons.append(f"not verified: {error}")
        return result
    if project is None:
        result.verdict = BLOCK
        result.reasons.append("does not exist on PyPI")
        return result
    if project.status == "quarantined":
        result.verdict = BLOCK
        result.reasons.append("quarantined by PyPI as unsafe")
        return result
    if project.files == 0:
        result.verdict = BLOCK
        result.reasons.append("exists on PyPI but has nothing to install")
        return result

    if project.status in ("archived", "deprecated"):
        result.reasons.append(f"marked {project.status} by its maintainers")
    if project.yanked_files == project.files:
        result.reasons.append("every release has been yanked")
    new = False
    if project.first_upload is not None:
        now = now or datetime.now(timezone.utc)
        age = now - project.first_upload
        if age < NEW_PROJECT_AGE:
            new = True
            result.reasons.append(f"first published {age.days} days ago")
    if target and new:
        # A brand-new project named like a popular one: the typosquat shape.
        result.verdict = BLOCK
    elif result.reasons:
        result.verdict = WARN
    else:
        published = (
            project.first_upload.date().isoformat()
            if project.first_upload
            else "an unknown date"
        )
        result.reasons.append(f"on PyPI since {published}")
    return result
