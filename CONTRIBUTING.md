# Contributing to Midna

Thanks for helping. Bug reports about install commands Midna misreads, and packages it judges wrongly, are especially useful.

## Set up

Midna needs Python 3.11 or newer.

```bash
git clone https://github.com/YOUR_USERNAME/midna.git
cd midna
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Checks

CI runs these on every pull request; run them before you push:

```bash
ruff format .
ruff check .
mypy midna tests
pytest --cov=midna
```

CI also runs `bandit -r midna -ll` and `pip-audit --desc on .` (`pip install bandit pip-audit` to run them locally).

## Guidelines

- **No runtime dependencies.** Midna uses only the standard library.
- **Tests never touch the network.** `tests/conftest.py` blocks it; fake PyPI responses instead.
- **Every fix comes with a test** that fails without it. For the hook, that usually means a new case in `tests/test_commands.py`.
- **Import names** go in `midna/data/import_names.json` only after checking the real package contents (the wheel's top-level modules), not from memory.
- **`midna/data/popular.txt`** is regenerated with `python scripts/update_popular.py`, never edited by hand.

## Commits and pull requests

- Use [conventional commits](https://www.conventionalcommits.org/) with a one-line message: `fix(hook): read installs inside sh -c scripts`.
- Keep a pull request to one change, and say in it what was wrong and how you checked the fix.

## Security

Do not open a public issue for a vulnerability. See [SECURITY.md](SECURITY.md).

## Questions

Ask in [Discussions](https://github.com/viraxi/midna/discussions) or open an [issue](https://github.com/viraxi/midna/issues).
