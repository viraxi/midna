import subprocess
import sys

import pytest

from midna import __version__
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
