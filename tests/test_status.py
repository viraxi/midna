import json
from pathlib import Path

import pytest

from midna.cli import main
from midna.status import declared_packages, status

PYPROJECT = """
[project]
name = "demo"
dependencies = ["PyYAML>=6", "requests", "gunicorn"]

[project.optional-dependencies]
dev = ["pytest"]

[dependency-groups]
test = ["hypothesis", {include-group = "dev"}]
"""


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def install(venv: Path, name: str, version: str, files: list[str]) -> None:
    """Fake an installed distribution, listed by RECORD like pip does."""
    site = venv / "lib" / "python3.12" / "site-packages"
    info = site / f"{name.replace('-', '_')}-{version}.dist-info"
    write(info / "METADATA", f"Name: {name}\nVersion: {version}\n")
    write(info / "RECORD", "".join(f"{file},,\n" for file in files))
    for file in files:
        # Python 3.14 lists only the recorded files that exist.
        write(site / file, "")
    write(venv / "pyvenv.cfg", "")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    write(tmp_path / "pyproject.toml", PYPROJECT)
    write(tmp_path / "requirements-dev.txt", "ruff\n")
    write(tmp_path / "demo" / "app.py", "import yaml, cv2, requests, numpy\n")
    write(tmp_path / "tests" / "test_app.py", "import pytest\nimport demo\n")
    venv = tmp_path / ".venv"
    install(venv, "PyYAML", "6.0.2", ["yaml/__init__.py", "_yaml/x.so"])
    install(venv, "opencv-python-headless", "4.10.0", ["cv2/__init__.py"])
    install(venv, "pytest", "8.3.0", ["pytest/__init__.py", "py.py"])
    return tmp_path


def test_status(project: Path) -> None:
    report = status(project)
    assert report["environment"] == str(project / ".venv")
    assert report["declared_in"] == ["pyproject.toml", "requirements-dev.txt"]
    assert report["imports"] == [
        {
            "module": "cv2",
            "package": "opencv-python-headless",
            "declared": False,
            "installed": "4.10.0",
        },
        {
            "module": "numpy",
            "package": "numpy",
            "declared": False,
            "installed": None,
        },
        {
            "module": "pytest",
            "package": "pytest",
            "declared": True,
            "installed": "8.3.0",
        },
        {
            "module": "requests",
            "package": "requests",
            "declared": True,
            "installed": None,
        },
        {
            "module": "yaml",
            "package": "PyYAML",
            "declared": True,
            "installed": "6.0.2",
        },
    ]
    assert report["unused"] == ["gunicorn"]
    assert report["unreadable"] == []


def test_without_environment(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    (project / ".venv" / "pyvenv.cfg").unlink()
    report = status(project)
    assert report["environment"] is None
    yaml = report["imports"][-1]
    assert (yaml["package"], yaml["installed"]) == ("PyYAML", None)


def test_active_environment_is_used(
    project: Path,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (project / ".venv" / "pyvenv.cfg").unlink()
    elsewhere = tmp_path_factory.mktemp("venv")
    install(elsewhere, "numpy", "2.1.0", ["numpy/__init__.py"])
    monkeypatch.setenv("VIRTUAL_ENV", str(elsewhere))
    report = status(project)
    assert report["environment"] == str(elsewhere)
    assert report["imports"][1]["installed"] == "2.1.0"


def test_poetry_and_requirements(tmp_path: Path) -> None:
    write(
        tmp_path / "pyproject.toml",
        """
[tool.poetry.dependencies]
python = "^3.11"
Django = "^5"

[tool.poetry.group.dev.dependencies]
black = "*"
""",
    )
    write(tmp_path / "requirements.txt", "flask>=3  # web\n-e .\n")
    declared = declared_packages(tmp_path)
    assert declared.packages == {
        "django": True,
        "black": False,
        "flask": True,
    }


def test_unreadable_pyproject(tmp_path: Path) -> None:
    write(tmp_path / "pyproject.toml", "[project\n")
    assert status(tmp_path)["unreadable"] == ["pyproject.toml"]


def test_cli_text(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(project)
    assert main(["status"]) == 0
    assert capsys.readouterr().out == (
        "Environment: .venv\n"
        "Declared in: pyproject.toml, requirements-dev.txt\n"
        "\n"
        "import    package                 declared  installed\n"
        "cv2       opencv-python-headless  no        4.10.0\n"
        "numpy     numpy                   no        missing\n"
        "pytest    pytest                  yes       8.3.0\n"
        "requests  requests                yes       missing\n"
        "yaml      PyYAML                  yes       6.0.2\n"
        "\n"
        "Declared but never imported: gunicorn\n"
    )


def test_cli_json(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["status", "--json", str(project)]) == 0
    assert json.loads(capsys.readouterr().out) == status(project)


@pytest.mark.parametrize(
    "argv", [["status", "no/such/dir"], ["status", "--env", "no/such/env"]]
)
def test_cli_usage_errors(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(argv)
    assert exit_info.value.code == 2
