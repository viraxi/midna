from pathlib import Path

import pytest

from midna.commands import packages_to_install


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("pip install requests", ["requests"]),
        (
            "cd app && pip3 install -U 'numpy>=2' pandas --target vendor",
            ["numpy>=2", "pandas"],
        ),
        ("python3.12 -m pip install --user rich", ["rich"]),
        ("sudo /usr/bin/pip install reqeusts > log.txt 2>&1", ["reqeusts"]),
        ("uv add --dev pytest --group test httpx", ["pytest", "httpx"]),
        ("uv pip install --index-url https://x/simple foo .", ["foo"]),
        ("uv tool install ruff", ["ruff"]),
        ("uvx --from httpie http --verbose", ["httpie", "http"]),
        ("uvx ruff@0.6 check .", ["ruff"]),
        ("uv tool run --with numpy ipython", ["numpy", "ipython"]),
        ("pipx run --spec black==24 black .", ["black==24", "black"]),
        ("pipx install poetry", ["poetry"]),
        ("poetry add -G dev mypy", ["mypy"]),
        ("pdm add httpx", ["httpx"]),
        (
            "pip install a \\\n  b\npip install c; pip install a",
            ["a", "b", "c"],
        ),
        ("pip install ./pkg pkg-1.0.tar.gz git+https://h/a/b x.whl", []),
        ("echo hi; git commit -m 'pip install x'", []),
        ("pip list", []),
        ("pip install 'unbalanced", []),
    ],
)
def test_packages_to_install(command: str, expected: list[str]) -> None:
    assert packages_to_install(command, Path(".")) == expected


def test_reads_requirements_files(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text(
        "requests>=2\n# comment\n-e .\nflask  # web\n\n"
    )
    assert packages_to_install(
        "pip install -r requirements.txt cv2 -r missing.txt", tmp_path
    ) == ["requests>=2", "flask", "cv2"]
