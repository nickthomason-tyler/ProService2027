"""Phase 3: the `epl-config` stub server builds, lists exactly its two tools and answers them.

The write hooks are matched against these tool names, and a server that fails to start never shows them to a
session. A live run once found exactly that (an annotation the SDK could not resolve), so the server is built and
called here, not only imported.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import anyio
import pytest
from epl_delivery.config import server as stub
from mcp import Client

ACTIONS = "get|create|update|delete|search|export|refresh|sync|calculate|submit|approve|void"
TYLER_NAME = re.compile(rf"^tyl_epl_[a-z]+_[a-z_]+_({ACTIONS})$")
ARGS = {"environment_id": "echo-sandbox", "spec_item_id": "pt-fence-sample", "spec_version": 1, "rows_expected": 2}


def _call(server: Any, tool: str, args: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    async def go() -> tuple[bool, dict[str, Any]]:
        async with Client(server) as client:
            result = await client.call_tool(tool, args)
            return result.is_error, json.loads(result.content[0].text)

    return anyio.run(go)


def _tools(server: Any) -> list[Any]:
    async def go() -> list[Any]:
        async with Client(server) as client:
            return (await client.list_tools()).tools

    return anyio.run(go)


def test_the_server_lists_exactly_the_two_stub_tools() -> None:
    tools = _tools(stub.build_server(None, "configuration"))
    assert {t.name for t in tools} == set(stub.TOOL_NAMES)
    for tool in tools:
        assert TYLER_NAME.match(tool.name) and len(tool.name) <= 50, tool.name
        assert "Side effects" in tool.description and "STUB" in tool.description
        assert tool.annotations.read_only_hint is False and tool.annotations.destructive_hint is False
        assert set(tool.input_schema["required"]) == {"environment_id", "spec_item_id", "spec_version"}


@pytest.mark.parametrize("tool", stub.TOOL_NAMES)
def test_a_stub_tool_changes_nothing_and_says_so(tool: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EPL_CONFIG_STUB_ROWS_CHANGED", raising=False)
    is_error, out = _call(stub.build_server(tmp_path, "configuration"), tool, ARGS)
    assert not is_error
    assert (out["stub"], out["committed"], out["rows_expected"], out["rows_changed"]) == (True, False, 2, 0)
    assert out["change_set_id"].startswith("stub-")
    (line,) = [json.loads(x) for x in (tmp_path / "audit" / "epl-config.jsonl").read_text().splitlines()]
    assert (line["tool"], line["environment_id"], line["outcome"], line["stub"]) == (tool, "echo-sandbox", "ok", True)
    assert not (tmp_path / "change-log.jsonl").exists(), "a stub never writes the change log"


def test_the_row_seam_makes_the_stub_report_a_mismatch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EPL_CONFIG_STUB_ROWS_CHANGED", "4")
    _, out = _call(stub.build_server(tmp_path, "configuration"), stub.TOOL_NAMES[0], ARGS)
    assert (out["rows_expected"], out["rows_changed"]) == (2, 4)


def test_a_bad_argument_is_refused_by_the_schema() -> None:
    is_error, _ = _call_error(stub.build_server(None, "configuration"), {**ARGS, "spec_version": 0})
    assert is_error


def _call_error(server: Any, args: dict[str, Any]) -> tuple[bool, str]:
    async def go() -> tuple[bool, str]:
        async with Client(server) as client:
            result = await client.call_tool(stub.TOOL_NAMES[0], args)
            return result.is_error, result.content[0].text

    return anyio.run(go)
