[![Downloads](https://static.pepy.tech/badge/midna)](https://pepy.tech/project/midna)
![codecov](https://codecov.io/gh/viraxi/midna/branch/main/graph/badge.svg)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://github.com/viraxi/midna/blob/main/LICENSE)

# Midna

**Stop AI coding agents from installing hallucinated, misspelled or wrong Python packages.**

![An agent runs pip install requests cv2 reqeusts; midna blocks cv2 and reqeusts and the command is denied; the agent retries with requests and opencv-python, and the install runs](https://raw.githubusercontent.com/viraxi/midna/main/docs/story.gif)

<sub>Illustration. The verdicts and suggested names are real midna output.</sub>

Coding agents install Python packages by guessing their names. A guess can be an import name (`pip install cv2`), a typo (`pip install reqeusts`) or a package that does not exist. Attackers register such names on PyPI and wait for an agent to install them.

Midna is a dependency firewall for these installs. It checks each package before the agent installs it, then lets it through, stops it, or points to the right name. With Claude Code it runs as a [hook](#claude-code-hook), so every install is checked before it runs.

## Install

```bash
pip install midna        # or: uv tool install midna / pipx install midna
```

Requires Python 3.11 or newer.

Midna 2 replaces the 1.x auto-installer, which installed whatever names it found in import statements. The 1.x line is still on PyPI: `pip install "midna<2"`.

## Check a package before installing it

```console
$ midna check requests cv2 reqeusts
ok     requests: one of the 15,000 most downloaded packages
block  cv2: cv2 is the import name of opencv-python. Did you mean opencv-python?
block  reqeusts: one typo away from the popular package requests; does not exist on PyPI. Did you mean requests?
```

Each package gets a verdict:

| Verdict | Meaning | When |
| --- | --- | --- |
| `ok` | Install it | A top-15,000 package, or an established project on PyPI |
| `warn` | Look before installing | Archived or deprecated, every release yanked, published less than 30 days ago, one typo from a popular package but established, an import name that is also a package, a path or URL instead of a name, or PyPI could not be reached |
| `block` | Do not install | Does not exist, quarantined by PyPI, nothing to install, an import name rather than a package, or a new project one typo from a popular package |

The exit status is `0` when every package is `ok` and `1` otherwise, so `midna check X && pip install X` is safe to run. Requirements with versions and extras (`"numpy>=2"`, `"requests[socks]"`) are accepted.

## Find the package behind an import

```console
$ midna resolve cv2 yaml json
cv2   opencv-python (alternatives: opencv-python-headless, opencv-contrib-python, opencv-contrib-python-headless)
json  standard library, nothing to install
yaml  PyYAML

$ midna resolve --from src/      # every third-party import in a file or directory
```

Standard library modules, relative imports and the project's own modules are left out. Imports that Midna has no mapping for are assumed to share the package's name; run `midna check` on the result.

## See what a project really uses

```console
$ midna status
Environment: .venv
Declared in: pyproject.toml

import    package          declared  installed
bs4       beautifulsoup4   no        4.15.0
dateutil  python-dateutil  yes       4.0.0
requests  requests         no        missing
yaml      PyYAML           yes       6.0.5

Declared but never imported: flask
```

`midna status [PATH]` compares three things:

- **Imports**, scanned from every Python file in the project.
- **Declarations** in `pyproject.toml` (`[project]` dependencies and optional dependencies, `[dependency-groups]`, Poetry) and `requirements*.txt`.
- **Installed packages** in the project's virtual environment: `./.venv`, `./venv` or `./env`, else `$VIRTUAL_ENV`, else the one given with `--env`. The environment's own metadata maps imports to packages, so the versions shown are the ones the code actually runs against.

"Declared but never imported" lists runtime dependencies only. A package used as a command or a plugin (`gunicorn`, `uvicorn`) shows up there too, so treat that list as a hint.

## Claude Code hook

`midna hook` checks every package a Bash command is about to install, before it runs. Add it to `~/.claude/settings.json` (all projects) or `.claude/settings.json` (one project):

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [{ "type": "command", "command": "midna hook" }]
      }
    ]
  }
}
```

It recognizes `pip install`, `python -m pip install`, `uv add`, `uv pip install`, `uv tool install`, `uv run --with`, `uvx`, `poetry add`, `pdm add`, `pipx install` and `pipx run`. It follows chained commands, subshells, `cd`, `sh -c '...'` scripts, and `-r` requirements files including the files they include.

- Any package that would be **blocked**: the command is denied and Claude is told why, with the suggested name.
- Any package that needs **a look**, or anything Midna cannot check (a shell variable such as `"$PKG"`, an unreadable requirements file, a command it cannot parse): you are asked to confirm, with the reasons.
- Otherwise the hook stays silent and your normal permission settings decide.

## MCP server

`midna mcp` runs an [MCP](https://modelcontextprotocol.io) server over stdio with two tools:

- `check_packages` (`packages`: list of names or requirements): the same report as `midna check --json`.
- `resolve_imports` (`modules` and/or `paths`): the same report as `midna resolve --json`.

Add it to Claude Code with `claude mcp add midna -- midna mcp`, or to any MCP client as the command `midna mcp`. It speaks the current protocol (2026-07-28) and the handshake-based revisions back to 2024-11-05, and needs no extra dependencies.

## Other agents

Add `--json` to any command for machine-readable output:

```console
$ midna check --json cv2
{"ok": false, "results": [{"requirement": "cv2", "name": "cv2", "verdict": "block", "reasons": ["cv2 is the import name of opencv-python"], "suggestion": "opencv-python"}]}
```

For agents without hooks, add this to their instructions (`AGENTS.md`, ...):

```markdown
Before installing any Python package, run `midna check --json <package>`.
Install only when "ok" is true. On "block", do not install it; use the
suggestion if there is one. On "warn", tell me the reasons and ask first.
```

## How it works

- **Import names:** a curated map of 100+ imports whose package has another name (`cv2`, `sklearn`, `yaml`, `PIL`, `bs4`, ...), checked against the contents of the real packages.
- **Popularity:** a bundled list of the 15,000 most downloaded PyPI projects ([top-pypi-packages](https://github.com/hugovk/top-pypi-packages)); refresh it with `python scripts/update_popular.py`. Popular packages are answered offline.
- **Look-alikes:** names one insertion, deletion, substitution or swap away from one of the 1,000 most downloaded packages (names of 5+ characters). Across all of PyPI, 0.3% of projects match; established ones get `warn`, only new or missing ones get `block`.
- **PyPI:** everything else is looked up in the [Simple API](https://peps.python.org/pep-0691/): existence, first release date, yanked files, and [project status](https://peps.python.org/pep-0792/) (archived, deprecated, quarantined).

A package that passes is not proven safe: Midna catches wrong, invented and look-alike names, not malicious code inside a real package.

## Roadmap

| Version | What ships |
| --- | --- |
| 2.0 | `midna check` and `midna resolve` |
| 2.1 | `midna hook`: a Claude Code hook that runs the check before every install |
| 2.2 | `midna mcp`: an MCP server so any agent can call Midna directly |
| 2.3 | `midna status`: what the project imports, declares, has installed and no longer uses (this release) |

## Design principles

- **Built for agents first:** JSON output, stable exit codes, no prompts.
- **Read-only:** Midna never installs or removes packages. It sits in front of pip, uv and poetry and does not replace them.
- **No runtime dependencies:** only the Python standard library.

## Development

```bash
git clone https://github.com/viraxi/midna.git
cd midna
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

pytest
ruff check . && ruff format --check .
mypy midna tests
```

See [CONTRIBUTING.md](https://github.com/viraxi/midna/blob/main/CONTRIBUTING.md) for the full guidelines and [SECURITY.md](https://github.com/viraxi/midna/blob/main/SECURITY.md) to report a vulnerability.

## License

Apache 2.0 - see [LICENSE](https://github.com/viraxi/midna/blob/main/LICENSE)

## Author

Jassem Manita  
GitHub: [@viraxi](https://github.com/viraxi)
Maintainer Email: jasemmanita@viraxi.tech
Org Contact: contact@viraxi.tech

## Star History

<a href="https://www.star-history.com/?repos=viraxi%2Fmidna&type=date&legend=top-left">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=viraxi/midna&type=date&theme=dark&legend=top-left" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=viraxi/midna&type=date&legend=top-left" />
   <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=viraxi/midna&type=date&legend=top-left" />
 </picture>
</a>
