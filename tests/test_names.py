import pytest

from midna.names import normalize, requirement_name


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("requests", "requests"),
        ("Django", "django"),
        ("ruamel.yaml", "ruamel-yaml"),
        ("typing_extensions", "typing-extensions"),
        ("A__b--c..d", "a-b-c-d"),
    ],
)
def test_normalize(name: str, expected: str) -> None:
    assert normalize(name) == expected


@pytest.mark.parametrize(
    ("requirement", "expected"),
    [
        ("requests", "requests"),
        ("requests>=2.31", "requests"),
        ("requests [socks] == 2.31", "requests"),
        ("numpy~=2.0; python_version >= '3.10'", "numpy"),
        ("ruamel.yaml", "ruamel.yaml"),
        ("./local/project", None),
        ("https://example.com/pkg.whl", None),
        ("git+https://github.com/org/repo", None),
        ("name @ https://example.com/pkg.whl", None),
        ("", None),
    ],
)
def test_requirement_name(requirement: str, expected: str | None) -> None:
    assert requirement_name(requirement) == expected
