from datetime import datetime, timedelta, timezone

import pytest

from midna import pypi
from midna.check import BLOCK, OK, WARN, check, lookalike, one_edit_apart

NOW = datetime(2026, 9, 1, tzinfo=timezone.utc)


def stub_pypi(
    monkeypatch: pytest.MonkeyPatch, project: pypi.Project | None
) -> None:
    monkeypatch.setattr(pypi, "fetch", lambda name: project)


def project(
    status: str = "active",
    age: timedelta = timedelta(days=400),
    files: int = 3,
    yanked: int = 0,
) -> pypi.Project:
    return pypi.Project("example", status, NOW - age, files, yanked)


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("requests", "reqeusts", True),
        ("requests", "request", True),
        ("requests", "requestss", True),
        ("requests", "requezts", True),
        ("requests", "requests", False),
        ("requests", "reqests2", False),
        ("numpy", "nupmy", True),
        ("numpy", "pandas", False),
    ],
)
def test_one_edit_apart(a: str, b: str, expected: bool) -> None:
    assert one_edit_apart(a, b) is expected
    assert one_edit_apart(b, a) is expected


def test_lookalike_targets() -> None:
    assert lookalike("reqeusts") == "requests"
    assert lookalike("pandsa") == "pandas"
    # Too short to judge: tqdm has many legitimate one-typo neighbours.
    assert lookalike("tqdn") is None


def test_import_name_is_blocked() -> None:
    result = check("cv2")
    assert result.verdict == BLOCK
    assert result.suggestion == "opencv-python"


def test_import_name_that_is_also_a_real_project_warns() -> None:
    result = check("bs4>=0.0.1")
    assert result.name == "bs4"
    assert result.verdict == WARN
    assert result.suggestion == "beautifulsoup4"


def test_popular_package_is_ok_without_network() -> None:
    result = check("Requests[socks]>=2")
    assert (result.name, result.verdict) == ("requests", OK)


@pytest.mark.parametrize(
    ("found", "verdict"),
    [
        (None, BLOCK),
        (project(age=timedelta(days=3)), BLOCK),
        (project(), WARN),
    ],
)
def test_lookalike(
    monkeypatch: pytest.MonkeyPatch,
    found: pypi.Project | None,
    verdict: str,
) -> None:
    stub_pypi(monkeypatch, found)
    result = check("reqeusts", now=NOW)
    assert result.verdict == verdict
    assert result.suggestion == "requests"
    assert (
        result.reasons[0] == "one typo away from the popular package requests"
    )


def test_missing_package_is_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    stub_pypi(monkeypatch, None)
    result = check("surely-not-a-real-package-name")
    assert result.verdict == BLOCK
    assert result.reasons == ["does not exist on PyPI"]


@pytest.mark.parametrize(
    ("found", "verdict", "reason"),
    [
        (project(), OK, "on PyPI since 2025-07-28"),
        (
            project(status="quarantined"),
            BLOCK,
            "quarantined by PyPI as unsafe",
        ),
        (project(files=0), BLOCK, "exists on PyPI but has nothing to install"),
        (
            project(status="archived"),
            WARN,
            "marked archived by its maintainers",
        ),
        (project(yanked=3), WARN, "every release has been yanked"),
        (project(age=timedelta(days=3)), WARN, "first published 3 days ago"),
    ],
)
def test_pypi_findings(
    monkeypatch: pytest.MonkeyPatch,
    found: pypi.Project,
    verdict: str,
    reason: str,
) -> None:
    stub_pypi(monkeypatch, found)
    result = check("an-unpopular-package", now=NOW)
    assert result.verdict == verdict
    assert result.reasons == [reason]


def test_unreachable_pypi_warns(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(name: str) -> pypi.Project:
        raise pypi.PyPIError("could not reach PyPI (timed out)")

    monkeypatch.setattr(pypi, "fetch", fail)
    result = check("an-unpopular-package")
    assert result.verdict == WARN
    assert result.reasons == ["not verified: could not reach PyPI (timed out)"]


def test_paths_and_urls_are_not_checked() -> None:
    result = check("git+https://github.com/org/repo")
    assert (result.name, result.verdict) == (None, WARN)
