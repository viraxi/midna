"""Find the packages that a shell command would install."""

from __future__ import annotations

import re
import shlex
from collections.abc import Iterator
from pathlib import Path

from .names import requirement_name

_PIP = re.compile(r"pip(\d+(\.\d+)?)?")
_PYTHON = re.compile(r"python(\d+(\.\d+)?)?")
_ARCHIVES = (".whl", ".tar.gz", ".zip")

# Options whose value is a requirements file to read.
FILE_OPTIONS = {"-r", "--requirement", "--with-requirements"}
# Options whose value is a package to install.
PACKAGE_OPTIONS = {"--with", "--from", "--spec"}
# Options of pip, uv, poetry, pdm and pipx whose value is not a package.
VALUE_OPTIONS = {
    "-c", "--constraint", "-e", "--editable", "-i", "--index-url",
    "--extra-index-url", "--index", "--default-index", "-f",
    "--find-links", "-t", "--target", "--prefix", "--root", "--src",
    "--platform", "--python-version", "--implementation", "--abi",
    "--upgrade-strategy", "--progress-bar", "--log", "--proxy",
    "--retries", "--timeout", "--exists-action", "--trusted-host",
    "--cert", "--client-cert", "--cache-dir", "--report",
    "--root-user-action", "-C", "--config-settings", "--no-binary",
    "--only-binary", "-p", "--python", "--group", "--optional", "--extra",
    "--rev", "--tag", "--branch", "--package", "--script", "--directory",
    "--project", "-m", "--marker", "--bounds", "--resolution",
    "--prerelease", "--exclude-newer", "--index-strategy",
    "--keyring-provider", "--link-mode", "--config-file", "-G", "--source",
    "-E", "--extras", "--suffix", "--pip-args",
}  # fmt: skip


def segments(command: str) -> Iterator[list[str]]:
    """Split a shell command into simple commands, as lists of words."""
    for line in command.replace("\\\n", " ").splitlines():
        lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        try:
            words = list(lexer)
        except ValueError:  # unbalanced quotes
            continue
        segment: list[str] = []
        for word in words:
            if set(word) <= set("();<>|&"):
                yield segment
                segment = []
            else:
                segment.append(word)
        yield segment


def installer_arguments(words: list[str]) -> tuple[list[str], bool] | None:
    """The arguments of an install command, and whether only the first
    positional argument is a package (as in ``uvx tool --flag``)."""
    for i, word in enumerate(words):
        name = Path(word).name
        rest = words[i + 1 :]
        if _PIP.fullmatch(name) and rest[:1] == ["install"]:
            return rest[1:], False
        if _PYTHON.fullmatch(name) and rest[:3] == ["-m", "pip", "install"]:
            return rest[3:], False
        if name == "uv":
            if rest[:1] == ["add"]:
                return rest[1:], False
            if rest[:2] in (["pip", "install"], ["tool", "install"]):
                return rest[2:], False
            if rest[:2] == ["tool", "run"]:
                return rest[2:], True
        if name in ("poetry", "pdm") and rest[:1] == ["add"]:
            return rest[1:], False
        if name == "pipx" and rest[:1] in (["install"], ["run"]):
            return rest[1:], rest[0] == "run"
        if name == "uvx":
            return rest, True
    return None


def read_requirements(path: Path) -> list[str]:
    """Requirements listed in a requirements file, or none if unreadable."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    requirements = []
    for line in lines:
        line = line.split(" #")[0].strip()
        if line and not line.startswith(("#", "-")):
            requirements.append(line)
    return requirements


def requested_packages(
    arguments: list[str], first_only: bool, cwd: Path
) -> list[str]:
    found = []
    words = iter(arguments)
    for word in words:
        if word.startswith("-"):
            option, has_value, value = word.partition("=")
            if option in VALUE_OPTIONS | FILE_OPTIONS | PACKAGE_OPTIONS:
                if not has_value:
                    value = next(words, "")
                if option in FILE_OPTIONS:
                    found += read_requirements(cwd / value)
                elif option in PACKAGE_OPTIONS:
                    found.append(value)
            continue
        if first_only:
            found.append(word.partition("@")[0])
            break
        found.append(word)
    return found


def packages_to_install(command: str, cwd: Path) -> list[str]:
    """Requirements that ``command`` would install from a package index.

    Local paths, archives and URLs are left out.
    """
    found: list[str] = []
    for words in segments(command):
        parsed = installer_arguments(words)
        if parsed is not None:
            found += requested_packages(*parsed, cwd)
    return [
        requirement
        for requirement in dict.fromkeys(found)
        if requirement_name(requirement) is not None
        and not requirement.endswith(_ARCHIVES)
    ]
