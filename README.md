[![Downloads](https://static.pepy.tech/badge/midna)](https://pepy.tech/project/midna)
![codecov](https://codecov.io/gh/viraxi/midna/branch/main/graph/badge.svg)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://github.com/viraxi/midna/blob/main/LICENSE)

# Midna

**A dependency firewall for AI coding agents.**

Coding agents install Python packages by guessing their names. A guess can be wrong (`pip install sklearn`), invented, or a look-alike that someone registered on PyPI to catch exactly that mistake (`pip install reqeusts`). Nothing checks those installs today.

Midna checks a package before the agent installs it, then lets it through, stops it, or points to the right name.

## Status

Midna 2 is in development and replaces the 1.x auto-installer, which installed whatever names it found in import statements. The 1.x line is still on PyPI: `pip install "midna<2"`.

## Roadmap

| Version | What ships |
| --- | --- |
| 2.0 | Import name to package name mapping, and `midna check <package>`: does it exist, is it new, is it a look-alike |
| 2.1 | A ready-made Claude Code hook that runs the check before every install |
| 2.2 | An MCP server so any agent can call Midna directly |
| 2.3 | `midna status`: what the project imports, declares, has installed and no longer uses |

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
