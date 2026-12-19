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
        ("uv pip install --color always requests", ["requests"]),
        ("uv tool install ruff@0.6", ["ruff"]),
        ("poetry add reqeusts@latest", ["reqeusts"]),
        ("uvx --from httpie http --verbose", ["httpie"]),
        ("uvx ruff@0.6 check .", ["ruff"]),
        ("uv tool run --with numpy ipython", ["numpy", "ipython"]),
        ("uv run --with evilpkg python x.py", ["evilpkg"]),
        ("uv run python -m pip install evilpkg", ["evilpkg"]),
        ("pipx run --spec black==24 black .", ["black==24"]),
        ("pipx install poetry", ["poetry"]),
        ("poetry add -G dev mypy", ["mypy"]),
        ("pdm add httpx", ["httpx"]),
        (
            "pip install a \\\n  b\npip install c; pip install a",
            ["a", "b", "c"],
        ),
        ('pip install "" evilpkg', ["evilpkg"]),
        ('git commit -m "a\nb" && pip install evilpkg', ["evilpkg"]),
        ('bash -c "pip install evilpkg"', ["evilpkg"]),
        ("echo `pip install evilpkg`", ["evilpkg"]),
        ("# install deps\npip install evilpkg", ["evilpkg"]),
        ("echo hi # x\npip install evilpkg", ["evilpkg"]),
        ("curl https://a/b#frag; pip install evilpkg", ["evilpkg"]),
        ('git commit -m "#12 fix"; pip install evilpkg', ["evilpkg"]),
        ("# pip install commented-out", []),
        ("pip install -- evilpkg", ["evilpkg"]),
        ("poetry add -- evilpkg", ["evilpkg"]),
        ("uvx -- evilpkg --help", ["evilpkg"]),
        ("bash -lc 'pip install evilpkg'", ["evilpkg"]),
        ("sh -ec 'pip install evilpkg'", ["evilpkg"]),
        ("bash -l -c 'pip install evilpkg'", ["evilpkg"]),
        ("pip install requests 2>&1 | tee log", ["requests"]),
        ("pip install requests > out.txt", ["requests"]),
        ("pip install ./pkg pkg-1.0.tar.gz git+https://h/a/b@main x.whl", []),
        ("echo hi; git commit -m 'pip install x'", []),
        ("pip list", []),
    ],
)
def test_packages_to_install(command: str, expected: list[str]) -> None:
    installs = packages_to_install(command, Path("."))
    assert installs.packages == expected
    assert installs.problems == []


def test_reads_requirements_files(tmp_path: Path) -> None:
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "req.txt").write_text(
        "requests>=2\n# comment\n-e .\nflask  # web\n\n"
    )
    for command in [
        "pip install -r app/req.txt cv2",
        "pip install -qr app/req.txt cv2",
        "pip install -rapp/req.txt cv2",
        "pip install --requirement=app/req.txt cv2",
        "cd app && pip install -r req.txt cv2",
    ]:
        installs = packages_to_install(command, tmp_path)
        assert installs.packages == ["requests>=2", "flask", "cv2"], command


def test_cd_lasts_until_the_end_of_its_subshell(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "requirements.txt").write_text("a\n")
    (tmp_path / "requirements.txt").write_text("b\n")
    installs = packages_to_install(
        "(cd sub && pip install -r requirements.txt); "
        "pip install -r requirements.txt",
        tmp_path,
    )
    assert installs.packages == ["a", "b"]


def test_follows_included_requirements_files(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("-r base.txt\nx\n")
    (tmp_path / "base.txt").write_text("evilpkg\n--requirement=loop.txt\n")
    (tmp_path / "loop.txt").write_text("-r base.txt\n-r gone.txt\n")
    installs = packages_to_install("pip install -r requirements.txt", tmp_path)
    assert installs.packages == ["evilpkg", "x"]
    assert installs.problems == [f"could not read {tmp_path / 'gone.txt'}"]


@pytest.mark.parametrize(
    ("command", "problem"),
    [
        ("pip install -r missing.txt", "could not read missing.txt"),
        ("pip install 'unbalanced", "could not parse the command"),
        ('pip install "$PKG"', "$PKG is expanded by the shell"),
        ("pip install $(cat deps.txt)", "$(...) is expanded by the shell"),
    ],
)
def test_problems(command: str, problem: str) -> None:
    assert packages_to_install(command, Path(".")).problems == [problem]


def test_unparsable_command_without_installer_is_ignored() -> None:
    assert packages_to_install("echo 'unbalanced", Path(".")).problems == []
