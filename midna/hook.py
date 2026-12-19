"""Claude Code PreToolUse hook that checks packages before Bash installs them.

Blocked packages deny the command and tell Claude why. Packages that need a
look ask the user. Anything else stays silent, leaving the decision to the
normal permission flow.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .check import BLOCK, WARN, check
from .commands import packages_to_install


def decide(event: dict[str, Any]) -> dict[str, Any] | None:
    """The hook output for one PreToolUse event, or None to stay silent."""
    if event.get("tool_name") != "Bash":
        return None
    command = event.get("tool_input", {}).get("command", "")
    cwd = Path(event.get("cwd") or ".")
    installs = packages_to_install(command, cwd)
    results = [check(r) for r in installs.packages]

    blocked = [r.summary() for r in results if r.verdict == BLOCK]
    if blocked:
        decision = "deny"
        lines = ["midna blocked this install:", *blocked]
    else:
        flagged = [r.summary() for r in results if r.verdict == WARN]
        # What could not be checked must not pass silently.
        flagged += [f"not checked: {p}" for p in installs.problems]
        if not flagged:
            return None
        decision = "ask"
        lines = ["midna found packages that need a look:", *flagged]
    reason = "\n- ".join(lines)
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }


def run(stdin: str) -> str:
    """Process the hook's stdin and return what to print on stdout."""
    output = decide(json.loads(stdin))
    return json.dumps(output) if output else ""
