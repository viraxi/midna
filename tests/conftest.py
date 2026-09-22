import urllib.request
from typing import NoReturn

import pytest


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail any test that would reach the network."""

    def urlopen(*args: object, **kwargs: object) -> NoReturn:
        raise AssertionError("tests must not use the network")

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
