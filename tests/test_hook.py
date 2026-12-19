import io
import json
import subprocess
import sys
from typing import Any

import pytest

from midna.cli import main
from midna.hook import decide


def bash(command: str) -> dict[str, Any]:
    return {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "cwd": ".",
    }


def decision(event: dict[str, Any]) -> tuple[str, str] | None:
    output = decide(event)
    if output is None:
        return None
    specific = output["hookSpecificOutput"]
    assert specific["hookEventName"] == "PreToolUse"
    return specific["permissionDecision"], specific["permissionDecisionReason"]


def test_blocked_package_denies() -> None:
    assert decision(bash("pip install requests cv2 bs4")) == (
        "deny",
        "midna blocked this install:\n"
        "- cv2: cv2 is the import name of opencv-python. "
        "Did you mean opencv-python?",
    )


def test_package_needing_a_look_asks() -> None:
    result = decision(bash("uv add bs4"))
    assert result is not None
    assert result[0] == "ask"
    assert "Did you mean beautifulsoup4?" in result[1]


def test_what_cannot_be_checked_asks() -> None:
    result = decision(bash("pip install -r missing.txt"))
    assert result == (
        "ask",
        "midna found packages that need a look:\n"
        "- not checked: could not read missing.txt",
    )


@pytest.mark.parametrize(
    "event",
    [
        bash("pip install requests numpy"),
        bash("ls -la"),
        {"tool_name": "Write", "tool_input": {"content": "pip install cv2"}},
    ],
)
def test_stays_silent(event: dict[str, Any]) -> None:
    assert decide(event) is None


def test_invalid_event_is_a_non_blocking_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("not json"))
    assert main(["hook"]) == 1
    assert "invalid event" in capsys.readouterr().err


def test_hook_command_end_to_end() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "midna", "hook"],
        input=json.dumps(bash("pip install requests cv2")),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    output = json.loads(result.stdout)
    assert output["hookSpecificOutput"]["permissionDecision"] == "deny"
