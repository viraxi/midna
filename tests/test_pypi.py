import http.client
import io
import json
import re
import ssl
import urllib.error
import urllib.request
from datetime import UTC, datetime
from email.message import Message

import pytest

from midna import pypi


def serve(
    monkeypatch: pytest.MonkeyPatch,
    body: bytes = b"",
    error: Exception | None = None,
) -> list[urllib.request.Request]:
    requests = []

    def urlopen(request: urllib.request.Request, timeout: int) -> io.BytesIO:
        requests.append(request)
        if error:
            raise error
        return io.BytesIO(body)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return requests


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("url", code, "error", Message(), None)


def test_parses_project(monkeypatch: pytest.MonkeyPatch) -> None:
    body = {
        "name": "demo",
        "project-status": {"status": "archived"},
        "files": [
            {"upload-time": "2024-01-02T03:04:05.123456Z", "yanked": False},
            {"upload-time": "2023-05-06T07:08:09Z", "yanked": "broken"},
        ],
    }
    requests = serve(monkeypatch, json.dumps(body).encode())

    assert pypi.fetch("demo") == pypi.Project(
        name="demo",
        status="archived",
        first_upload=datetime(2023, 5, 6, 7, 8, 9, tzinfo=UTC),
        files=2,
        yanked_files=1,
    )
    assert requests[0].full_url == "https://pypi.org/simple/demo/"
    assert requests[0].get_header("Accept") == (
        "application/vnd.pypi.simple.v1+json"
    )


def test_defaults_for_missing_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    serve(monkeypatch, b'{"files": []}')
    assert pypi.fetch("demo") == pypi.Project("demo", "active", None, 0, 0)


def test_unknown_project(monkeypatch: pytest.MonkeyPatch) -> None:
    serve(monkeypatch, error=http_error(404))
    assert pypi.fetch("demo") is None


@pytest.mark.parametrize(
    ("error", "body", "message"),
    [
        (http_error(503), b"", "PyPI answered HTTP 503"),
        (
            urllib.error.URLError("timed out"),
            b"",
            "could not reach PyPI (timed out)",
        ),
        (None, b"<html>", "PyPI sent a response that is not JSON"),
        (
            http.client.RemoteDisconnected("closed"),
            b"",
            "could not reach PyPI (closed)",
        ),
        (
            http.client.IncompleteRead(b""),
            b"",
            "could not reach PyPI (IncompleteRead(0 bytes read))",
        ),
        (ssl.SSLError("bad cert"), b"", "could not reach PyPI ("),
        (
            None,
            b'{"files": [{"upload-time": "yesterday"}]}',
            "PyPI sent an unexpected response",
        ),
        (None, b'{"files": 3}', "PyPI sent an unexpected response"),
    ],
)
def test_failures(
    monkeypatch: pytest.MonkeyPatch,
    error: Exception | None,
    body: bytes,
    message: str,
) -> None:
    serve(monkeypatch, body, error)
    with pytest.raises(pypi.PyPIError, match=re.escape(message)):
        pypi.fetch("demo")
