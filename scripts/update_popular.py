"""Regenerate midna/data/popular.txt from the top PyPI packages dataset.

The dataset (https://github.com/hugovk/top-pypi-packages) lists the 15,000
most downloaded projects of the last 30 days, most downloaded first.

Usage: python scripts/update_popular.py
"""

import json
import urllib.request
from pathlib import Path

from midna.names import normalize

SOURCE = (
    "https://raw.githubusercontent.com/hugovk/top-pypi-packages/main/"
    "top-pypi-packages.min.json"
)
TARGET = Path(__file__).parents[1] / "midna" / "data" / "popular.txt"


def main() -> None:
    with urllib.request.urlopen(SOURCE, timeout=60) as response:  # nosec B310
        rows = json.load(response)["rows"]
    names = [normalize(row["project"]) for row in rows]
    TARGET.write_text("\n".join(names) + "\n", encoding="utf-8")
    print(f"Wrote {len(names)} names to {TARGET}")


if __name__ == "__main__":
    main()
