from pathlib import Path

from midna.imports import imported_modules, scan


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_imported_modules() -> None:
    source = b"""
import os, numpy as np
import yaml.constructor
from requests.adapters import HTTPAdapter
from . import sibling
from .core import thing
"""
    assert imported_modules(source) == {"os", "numpy", "yaml", "requests"}


def test_scan_directory(tmp_path: Path) -> None:
    write(tmp_path / "app.py", "import cv2\nimport json\nimport helpers\n")
    write(tmp_path / "helpers.py", "import mypkg.models\n")
    write(tmp_path / "mypkg" / "__init__.py", "")
    write(tmp_path / "mypkg" / "models.py", "from sklearn import svm\n")
    write(tmp_path / ".venv" / "lib" / "dep.py", "import hidden_dep\n")
    write(tmp_path / "env" / "pyvenv.cfg", "")
    write(tmp_path / "env" / "lib" / "dep.py", "import venv_dep\n")
    broken = write(tmp_path / "broken.py", "import (\n")

    result = scan(tmp_path)

    assert result.modules == {"cv2", "sklearn"}
    assert result.unreadable == [broken]


def test_scan_file_treats_siblings_as_local(tmp_path: Path) -> None:
    write(tmp_path / "utils.py", "")
    write(tmp_path / "pkg" / "__init__.py", "")
    script = write(tmp_path / "main.py", "import utils, pkg, yaml\n")

    assert scan(script).modules == {"yaml"}
