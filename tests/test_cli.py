import json
import subprocess
import sys
from pathlib import Path

import pytest

from midna import __version__, pypi
from midna.cli import main


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"midna {__version__}"


def test_runs_as_module() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "midna", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "usage: midna" in result.stdout


def test_check_exit_status(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", "requests", "numpy"]) == 0
    assert main(["check", "requests", "sklearn"]) == 1


def test_check_json(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(pypi, "fetch", lambda name: None)
    main(["check", "--json", "requests", "reqeusts"])
    output = json.loads(capsys.readouterr().out)
    assert output["ok"] is False
    assert [r["verdict"] for r in output["results"]] == ["ok", "block"]
    assert output["results"][1]["suggestion"] == "requests"


def test_check_text(capsys: pytest.CaptureFixture[str]) -> None:
    main(["check", "cv2"])
    assert capsys.readouterr().out == (
        "block  cv2: cv2 is the import name of opencv-python. "
        "Did you mean opencv-python?\n"
    )


def test_resolve_text(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["resolve", "json", "PIL", "requests", "cv2"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "PIL       pillow",
        "cv2       opencv-python (alternatives: opencv-python-headless, "
        "opencv-contrib-python, opencv-contrib-python-headless)",
        "json      standard library, nothing to install",
        "requests  requests",
    ]


def test_resolve_from_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "app.py").write_text("import yaml\nimport os\n")
    main(["resolve", "--json", "--from", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    assert output == {
        "results": [
            {"module": "yaml", "packages": ["PyYAML"], "source": "known"}
        ],
        "unreadable": [],
    }


def test_resolve_reports_unparsable_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = tmp_path / "broken.py"
    broken.write_text("import (\n")
    assert main(["resolve", "--from", str(broken)]) == 0
    assert capsys.readouterr().err == f"midna: could not parse {broken}\n"


@pytest.mark.parametrize(
    "argv", [["resolve"], ["resolve", "--from", "no/such/path"]]
)
def test_resolve_usage_errors(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(argv)
    assert exit_info.value.code == 2
