"""Minimal client for the PyPI Simple API (PEP 691)."""

from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from . import __version__

INDEX_URL = "https://pypi.org/simple/"
TIMEOUT = 10


class PyPIError(Exception):
    """PyPI could not be reached or returned an unexpected answer."""


@dataclass(frozen=True)
class Project:
    name: str
    status: str
    first_upload: datetime | None
    files: int
    yanked_files: int


def fetch(name: str) -> Project | None:
    """Look up a project by normalized name. Return None if PyPI has none."""
    request = urllib.request.Request(
        INDEX_URL + name + "/",
        headers={
            "Accept": "application/vnd.pypi.simple.v1+json",
            "User-Agent": f"midna/{__version__}",
        },
    )
    try:
        # The URL is always https://pypi.org/simple/<normalized name>/.
        with urllib.request.urlopen(  # nosec B310
            request, timeout=TIMEOUT
        ) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise PyPIError(f"PyPI answered HTTP {error.code}") from error
    except ValueError as error:
        raise PyPIError("PyPI sent a response that is not JSON") from error
    except (OSError, http.client.HTTPException) as error:
        # URLError, timeouts, resets and TLS errors are all OSErrors.
        reason = getattr(error, "reason", None) or error
        raise PyPIError(f"could not reach PyPI ({reason})") from error
    try:
        return parse(data, name)
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise PyPIError("PyPI sent an unexpected response") from error


def parse(data: dict[str, Any], name: str) -> Project:
    files = data.get("files", [])
    uploads = [
        datetime.fromisoformat(file["upload-time"].replace("Z", "+00:00"))
        for file in files
        if file.get("upload-time")
    ]
    return Project(
        name=data.get("name", name),
        status=data.get("project-status", {}).get("status", "active"),
        first_upload=min(uploads, default=None),
        files=len(files),
        yanked_files=sum(1 for file in files if file.get("yanked")),
    )
