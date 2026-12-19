import io
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from midna import mcp
from midna.mcp import handle, serve

MODERN = {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}


def request(method: str, params: dict[str, Any] | None = None) -> Any:
    message: dict[str, Any] = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        message["params"] = params
    response = handle(message)
    assert response is not None
    assert response["id"] == 1
    return response


def call(name: str, arguments: Any, modern: bool = True) -> Any:
    params = {"name": name, "arguments": arguments}
    if modern:
        params.update(MODERN)
    return request("tools/call", params)["result"]


@pytest.mark.parametrize(
    ("requested", "negotiated"),
    [("2025-06-18", "2025-06-18"), ("2099-01-01", "2025-11-25")],
)
def test_legacy_initialize(requested: str, negotiated: str) -> None:
    result = request("initialize", {"protocolVersion": requested})["result"]
    assert result["protocolVersion"] == negotiated
    assert result["capabilities"] == {"tools": {}}
    assert result["serverInfo"]["name"] == "midna"
    assert "resultType" not in result


def test_modern_discover() -> None:
    result = request("server/discover", MODERN)["result"]
    assert result["resultType"] == "complete"
    assert result["supportedVersions"][0] == "2026-07-28"
    assert result["_meta"]["io.modelcontextprotocol/serverInfo"]["name"]


def test_unsupported_version() -> None:
    meta = {"_meta": {"io.modelcontextprotocol/protocolVersion": "1900-01-01"}}
    error = request("tools/list", meta)["error"]
    assert error["code"] == -32022
    assert error["data"]["requested"] == "1900-01-01"
    assert "2026-07-28" in error["data"]["supported"]


def test_tools_list() -> None:
    tools = request("tools/list")["result"]["tools"]
    assert [tool["name"] for tool in tools] == [
        "check_packages",
        "resolve_imports",
    ]


def test_check_packages() -> None:
    result = call("check_packages", {"packages": ["requests", "cv2"]})
    assert result["resultType"] == "complete"
    assert result["isError"] is False
    report = result["structuredContent"]
    assert report["ok"] is False
    assert report["results"][1]["suggestion"] == "opencv-python"
    assert json.loads(result["content"][0]["text"]) == report


def test_resolve_imports(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("import yaml\n")
    result = call(
        "resolve_imports",
        {"modules": ["cv2"], "paths": [str(tmp_path)]},
        modern=False,
    )
    assert "resultType" not in result
    modules = [r["module"] for r in result["structuredContent"]["results"]]
    assert modules == ["cv2", "yaml"]


@pytest.mark.parametrize(
    ("name", "arguments", "message"),
    [
        ("check_packages", {"packages": []}, "must not be empty"),
        ("check_packages", {"packages": "requests"}, "list of strings"),
        ("resolve_imports", {}, "give modules, paths or both"),
        ("resolve_imports", {"paths": ["no/such/dir"]}, "does not exist"),
    ],
)
def test_tool_input_errors(
    name: str, arguments: dict[str, Any], message: str
) -> None:
    result = call(name, arguments)
    assert result["isError"] is True
    assert message in result["content"][0]["text"]


@pytest.mark.parametrize(
    ("method", "params", "code"),
    [
        ("tools/call", {"name": "nope"}, -32602),
        ("tools/call", {"name": "check_packages", "arguments": [1]}, -32602),
        ("resources/list", None, -32601),
    ],
)
def test_protocol_errors(
    method: str, params: dict[str, Any] | None, code: int
) -> None:
    assert request(method, params)["error"]["code"] == code


def test_malformed_messages() -> None:
    assert handle({"jsonrpc": "2.0", "method": "notifications/x"}) is None
    assert handle([1, 2]) == {
        "jsonrpc": "2.0",
        "id": None,
        "error": {"code": -32600, "message": "Invalid request"},
    }
    bad_params = {"jsonrpc": "2.0", "id": 7, "method": "ping", "params": 3}
    assert handle(bad_params)["error"]["code"] == -32602  # type: ignore[index]


def test_meta_must_be_an_object() -> None:
    error = request("ping", {"_meta": "x"})["error"]
    assert error["code"] == -32602


def test_serve_survives_internal_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(message: Any) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(mcp, "handle", broken)
    stdout = io.StringIO()
    serve(io.StringIO('{"id": 4, "method": "ping"}\n[1]\n'), stdout)
    lines = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert [line["id"] for line in lines] == [4, None]
    assert lines[0]["error"] == {
        "code": -32603,
        "message": "Internal error",
    }


def test_serve() -> None:
    stdin = io.StringIO(
        '{"jsonrpc": "2.0", "id": 1, "method": "ping"}\n'
        "\n"
        "not json\n"
        '{"jsonrpc": "2.0", "method": "notifications/initialized"}\n'
    )
    stdout = io.StringIO()
    serve(stdin, stdout)
    lines = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert lines == [
        {"jsonrpc": "2.0", "id": 1, "result": {}},
        {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32700, "message": "Parse error"},
        },
    ]


def test_mcp_command_end_to_end() -> None:
    messages = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-11-25", "capabilities": {}},
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "check_packages",
                "arguments": {"packages": ["sklearn"]},
            },
        },
    ]
    result = subprocess.run(
        [sys.executable, "-m", "midna", "mcp"],
        input="".join(json.dumps(m) + "\n" for m in messages),
        capture_output=True,
        text=True,
        check=True,
    )
    responses = [json.loads(line) for line in result.stdout.splitlines()]
    assert [r["id"] for r in responses] == [1, 2]
    report = responses[1]["result"]["structuredContent"]
    assert report["results"][0]["suggestion"] == "scikit-learn"
