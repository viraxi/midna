"""MCP server over stdio, written against the spec with no dependencies.

Serves both protocol eras. Modern clients (2026-07-28) send the version in
each request's ``_meta``; legacy clients (2025-11-25 and earlier) open with
an ``initialize`` handshake.
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path
from typing import Any, TextIO

from . import __version__
from .reports import check_report, resolve_report

MODERN_VERSIONS = ["2026-07-28"]
LEGACY_VERSIONS = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]
VERSION_KEY = "io.modelcontextprotocol/protocolVersion"

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
UNSUPPORTED_VERSION = -32022

SERVER_INFO = {"name": "midna", "version": __version__}
INSTRUCTIONS = (
    "Call check_packages before installing any Python package. Install "
    "only when ok is true; on block, do not install and use the "
    "suggestion if there is one; on warn, show the user the reasons and "
    "ask first. Call resolve_imports to find which package provides an "
    "import, for example cv2 -> opencv-python."
)

STRING_LIST = {"type": "array", "items": {"type": "string"}}
TOOLS = [
    {
        "name": "check_packages",
        "title": "Check packages before installing",
        "description": (
            "Check Python packages before installing them. Each gets a "
            "verdict: ok (install), warn (ask the user first) or block (do "
            "not install), with reasons and a suggested name when the "
            "requested one is wrong, invented or a look-alike."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "packages": {
                    **STRING_LIST,
                    "minItems": 1,
                    "description": "names or requirements, e.g. 'numpy>=2'",
                }
            },
            "required": ["packages"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": True},
    },
    {
        "name": "resolve_imports",
        "title": "Find the package behind an import",
        "description": (
            "Find which PyPI package provides each import, for module "
            "names and for every third-party import in the given Python "
            "files or directories."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "modules": {
                    **STRING_LIST,
                    "description": "module names, e.g. cv2",
                },
                "paths": {
                    **STRING_LIST,
                    "description": "Python files or directories to scan",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
]


class RPCError(Exception):
    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.data = data


def string_list(arguments: dict[str, Any], key: str) -> list[str]:
    value = arguments.get(key, [])
    if not isinstance(value, list) or not all(
        isinstance(item, str) for item in value
    ):
        raise ValueError(f"{key} must be a list of strings")
    return value


def call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Run a tool; input problems become a tool error the model can fix."""
    try:
        if name == "check_packages":
            packages = string_list(arguments, "packages")
            if not packages:
                raise ValueError("packages must not be empty")
            report = check_report(packages)
        elif name == "resolve_imports":
            modules = string_list(arguments, "modules")
            paths = [Path(p) for p in string_list(arguments, "paths")]
            if not modules and not paths:
                raise ValueError("give modules, paths or both")
            report = resolve_report(modules, paths)
        else:
            raise RPCError(INVALID_PARAMS, f"Unknown tool: {name}")
    except (ValueError, FileNotFoundError) as error:
        return {
            "content": [{"type": "text", "text": str(error)}],
            "isError": True,
        }
    return {
        "content": [{"type": "text", "text": json.dumps(report)}],
        "structuredContent": report,
        "isError": False,
    }


def result(method: str, params: dict[str, Any]) -> dict[str, Any]:
    if method == "initialize":
        requested = params.get("protocolVersion")
        return {
            "protocolVersion": (
                requested
                if requested in LEGACY_VERSIONS
                else LEGACY_VERSIONS[0]
            ),
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
            "instructions": INSTRUCTIONS,
        }
    if method == "server/discover":
        return {
            "supportedVersions": MODERN_VERSIONS + LEGACY_VERSIONS,
            "capabilities": {"tools": {}},
            "_meta": {"io.modelcontextprotocol/serverInfo": SERVER_INFO},
            "instructions": INSTRUCTIONS,
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            raise RPCError(INVALID_PARAMS, "arguments must be an object")
        return call_tool(str(params.get("name")), arguments)
    raise RPCError(METHOD_NOT_FOUND, f"Method not found: {method}")


def handle(message: Any) -> dict[str, Any] | None:
    """Answer one JSON-RPC message; notifications get no answer.

    Requests that carry a protocol version in ``_meta`` are modern and
    get ``resultType``; the rest are served as legacy.
    """
    if not isinstance(message, dict) or "method" not in message:
        return error_response(None, INVALID_REQUEST, "Invalid request")
    if "id" not in message:
        return None
    request_id = message["id"]
    params = message.get("params") or {}
    if not isinstance(params, dict):
        return error_response(
            request_id, INVALID_PARAMS, "params must be an object"
        )
    meta = params.get("_meta") or {}
    if not isinstance(meta, dict):
        return error_response(
            request_id, INVALID_PARAMS, "_meta must be an object"
        )
    version = meta.get(VERSION_KEY)
    try:
        if version is not None and version not in MODERN_VERSIONS:
            raise RPCError(
                UNSUPPORTED_VERSION,
                "Unsupported protocol version",
                {
                    "supported": MODERN_VERSIONS + LEGACY_VERSIONS,
                    "requested": version,
                },
            )
        answer = result(str(message["method"]), params)
    except RPCError as error:
        return error_response(request_id, error.code, str(error), error.data)
    if version is not None:
        answer = {"resultType": "complete", **answer}
    return {"jsonrpc": "2.0", "id": request_id, "result": answer}


def error_response(
    request_id: Any, code: int, message: str, data: Any = None
) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": error}


def serve(stdin: TextIO, stdout: TextIO) -> None:
    """Answer newline-delimited JSON-RPC messages until stdin closes."""
    for line in stdin:
        if not line.strip():
            continue
        response: dict[str, Any] | None
        try:
            message = json.loads(line)
        except ValueError:
            response = error_response(None, PARSE_ERROR, "Parse error")
        else:
            try:
                response = handle(message)
            except Exception:  # one bad request must not end the server
                traceback.print_exc(file=sys.stderr)
                request_id = (
                    message.get("id") if isinstance(message, dict) else None
                )
                response = error_response(
                    request_id, INTERNAL_ERROR, "Internal error"
                )
        if response is not None:
            stdout.write(json.dumps(response) + "\n")
            stdout.flush()
