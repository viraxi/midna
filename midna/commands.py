"""Find the packages that a shell command would install."""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path

from .names import requirement_name

_PIP = re.compile(r"pip(\d+(\.\d+)?)?")
_PYTHON = re.compile(r"python(\d+(\.\d+)?)?")
_INSTALLER = re.compile(r"\b(pip\d*(\.\d+)?|uvx?|poetry|pdm|pipx)\b")
_ARCHIVES = (".whl", ".tar.gz", ".zip")
SHELLS = {"sh", "bash", "zsh", "dash"}
_SHELL_COMMAND_FLAG = re.compile(r"-[A-Za-z]*c[A-Za-z]*")

# Options whose value is a requirements file to read.
FILE_OPTIONS = {"-r", "--requirement", "--with-requirements"}
# Options whose value is a package to install.
PACKAGE_OPTIONS = {"--with", "--from", "--spec"}
# Options whose value names the package, so the next word is a command.
SOURCE_OPTIONS = {"--from", "--spec"}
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
    "--only-binary", "--use-feature", "-p", "--python", "--group",
    "--optional", "--extra", "--rev", "--tag", "--branch", "--package",
    "--script", "--directory", "--project", "-m", "--marker", "--bounds",
    "--resolution", "--prerelease", "--exclude-newer", "--index-strategy",
    "--keyring-provider", "--link-mode", "--config-file", "--color",
    "--python-platform", "--python-preference", "--torch-backend",
    "--allow-insecure-host", "--env-file", "-G", "--source", "-E",
    "--extras", "--suffix", "--pip-args",
}  # fmt: skip
TAKES_VALUE = VALUE_OPTIONS | FILE_OPTIONS | PACKAGE_OPTIONS

# How an installer's positional arguments are read.
ALL = "all"  # every one is a package: pip install a b
RUN = "run"  # the first is a package, the rest its arguments: uvx tool
COMMAND = "command"  # the first starts a command to run: uv run python


@dataclass
class Installs:
    packages: list[str] = field(default_factory=list)
    # Why some packages could not be found, e.g. an unreadable file.
    problems: list[str] = field(default_factory=list)


def strip_comments(command: str) -> str:
    """Remove shell comments: a ``#`` that starts a word, outside quotes."""
    kept = []
    quote = ""
    i = 0
    while i < len(command):
        char = command[i]
        if char == "\\" and quote != "'":
            kept.append(command[i : i + 2])
            i += 2
            continue
        if quote:
            if char == quote:
                quote = ""
        elif char in "'\"":
            quote = char
        elif char == "#" and (i == 0 or command[i - 1] in " \t\n;&|()"):
            end = command.find("\n", i)
            if end == -1:
                break
            i = end
            continue
        kept.append(char)
        i += 1
    return "".join(kept)


def segments(command: str) -> list[tuple[int, list[str]]]:
    """Split a shell command into simple commands, as lists of words, each
    with its subshell depth. Redirections and their targets are dropped.

    Raises ValueError when the quoting cannot be parsed.
    """
    command = strip_comments(command.replace("\\\n", " "))
    lexer = shlex.shlex(
        command.replace("`", " ; "),
        posix=True,
        punctuation_chars="();<>|&\n",
    )
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    result: list[tuple[int, list[str]]] = [(0, [])]
    depth = 0
    redirect_target = False
    for word in lexer:
        if not word or not set(word) <= set("();<>|&\n"):
            if redirect_target:
                redirect_target = False
            else:
                result[-1][1].append(word)
        elif set(word) <= set("<>&|") and ("<" in word or ">" in word):
            words = result[-1][1]
            if words and words[-1].isdigit():  # the 2 in 2>&1
                words.pop()
            redirect_target = True
        else:
            depth = max(0, depth + word.count("(") - word.count(")"))
            result.append((depth, []))
    return [(depth, words) for depth, words in result if words]


def installer(name: str, rest: list[str]) -> tuple[list[str], str] | None:
    """The arguments of an install command and how to read them."""
    if _PIP.fullmatch(name) and rest[:1] == ["install"]:
        return rest[1:], ALL
    if _PYTHON.fullmatch(name) and rest[:3] == ["-m", "pip", "install"]:
        return rest[3:], ALL
    if name == "uv":
        if rest[:1] == ["add"]:
            return rest[1:], ALL
        if rest[:2] in (["pip", "install"], ["tool", "install"]):
            return rest[2:], ALL
        if rest[:2] == ["tool", "run"]:
            return rest[2:], RUN
        if rest[:1] == ["run"]:
            return rest[1:], COMMAND
    if name in ("poetry", "pdm") and rest[:1] == ["add"]:
        return rest[1:], ALL
    if name == "pipx" and rest[:1] == ["install"]:
        return rest[1:], ALL
    if name == "pipx" and rest[:1] == ["run"]:
        return rest[1:], RUN
    if name == "uvx":
        return rest, RUN
    return None


def split_option(word: str) -> tuple[str | None, str | None]:
    """The value-taking option in ``word`` and its attached value, if any.

    Handles ``--opt=value``, ``-rFILE`` and bundled flags like ``-qr``.
    """
    if word.startswith("--"):
        option, has_value, value = word.partition("=")
        if option in TAKES_VALUE:
            return option, value if has_value else None
        return None, None
    for i in range(1, len(word)):
        option = "-" + word[i]
        if option in TAKES_VALUE:
            return option, word[i + 1 :] or None
    return None, None


def read_requirements(
    path: Path, seen: frozenset[Path] = frozenset()
) -> tuple[list[str], list[Path]]:
    """Requirements in a requirements file and the files it includes,
    and the paths that could not be read."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return [], [path]
    requirements: list[str] = []
    unreadable: list[Path] = []
    for line in lines:
        words = line.split(" #")[0].split()
        if not words:
            continue
        if words[0].startswith("-"):
            option, value = split_option(words[0])
            if option in ("-r", "--requirement"):
                value = value or (words[1] if len(words) > 1 else "")
                included = path.parent / value
                if included not in seen:
                    found, missing = read_requirements(included, seen | {path})
                    requirements += found
                    unreadable += missing
        elif not words[0].startswith("#"):
            requirements.append(" ".join(words))
    return requirements, unreadable


def without_version(word: str) -> str:
    """Drop a ``@version`` suffix (``ruff@0.6``, ``pkg@latest``)."""
    name, at, spec = word.partition("@")
    return name if at and name and "/" not in spec else word


def add_package(word: str, installs: Installs) -> None:
    if "$" in word:
        shown = "$(...)" if word == "$" else word
        installs.problems.append(f"{shown} is expanded by the shell")
    else:
        installs.packages.append(without_version(word))


def read_arguments(
    arguments: list[str], mode: str, cwd: Path, installs: Installs
) -> list[str]:
    """Collect requested packages; return the words of a command it runs."""
    named_by_option = False
    options_done = False
    i = 0
    while i < len(arguments):
        word = arguments[i]
        i += 1
        if word == "--" and not options_done:
            options_done = True
            continue
        if word.startswith("-") and word != "-" and not options_done:
            option, value = split_option(word)
            if option is None:
                continue
            if value is None:
                value = arguments[i] if i < len(arguments) else ""
                i += 1
            if option in FILE_OPTIONS:
                found, unreadable = read_requirements(cwd / value)
                installs.packages += found
                installs.problems += [
                    f"could not read {p}" for p in unreadable
                ]
            elif option in PACKAGE_OPTIONS:
                add_package(value, installs)
                named_by_option |= option in SOURCE_OPTIONS
            continue
        if mode == ALL:
            add_package(word, installs)
        elif mode == RUN and not named_by_option:
            add_package(word, installs)
            return arguments[i:]
        else:
            return arguments[i - 1 :]
    return []


def shell_script(arguments: list[str]) -> str | None:
    """The script of ``sh -c SCRIPT``, also with flags like ``-lc``."""
    for i, word in enumerate(arguments):
        if not word.startswith("-"):
            return None
        if _SHELL_COMMAND_FLAG.fullmatch(word) and i + 1 < len(arguments):
            return arguments[i + 1]
    return None


def scan_words(words: list[str], cwd: Path, installs: Installs) -> None:
    for i, word in enumerate(words):
        name = Path(word).name
        rest = words[i + 1 :]
        if name in SHELLS:
            script = shell_script(rest)
            if script is not None:
                inner = packages_to_install(script, cwd)
                installs.packages += inner.packages
                installs.problems += inner.problems
                return
        found = installer(name, rest)
        if found is not None:
            remainder = read_arguments(*found, cwd, installs)
            scan_words(remainder, cwd, installs)
            return


def packages_to_install(command: str, cwd: Path) -> Installs:
    """Requirements that ``command`` would install from a package index.

    Local paths, archives and URLs are left out. A command that cannot be
    parsed but mentions an installer is reported as a problem.
    """
    installs = Installs()
    try:
        simple_commands = segments(command)
    except ValueError:
        if _INSTALLER.search(command):
            installs.problems.append("could not parse the command")
        return installs
    # A cd lasts until the end of the subshell it runs in.
    directories = [cwd]
    for depth, words in simple_commands:
        del directories[depth + 1 :]
        while len(directories) <= depth:
            directories.append(directories[-1])
        if words[0] == "cd" and len(words) == 2:
            directories[-1] = directories[-1] / Path(words[1]).expanduser()
        else:
            scan_words(words, directories[-1], installs)
    installs.packages = [
        requirement
        for requirement in dict.fromkeys(installs.packages)
        if requirement_name(requirement) is not None
        and not requirement.endswith(_ARCHIVES)
    ]
    return installs
