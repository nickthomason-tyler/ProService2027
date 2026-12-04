"""The `epl-config` MCP server, Phase 3 STUB (docs/ARCHITECTURE.md "Hooks", PLAN.md Phase 3 step 4, D38).

    EPL_CLIENT_RECORD=<record dir> EPL_ROLE=configuration python -m epl_delivery.config.server

Two tools that change nothing, so the write hooks have real tool names to match in a live session:

- `tyl_epl_config_change_set_create`: reports an empty change set.
- `tyl_epl_config_change_set_void`: reports that nothing was rolled back.

They never connect to a database, never read a `.env` and never commit. Phase 4 replaces them with the catalog
tools (each running validate, begin, snapshot, execute, snapshot, compare, commit or roll back) and the same
names carry over where they fit. Until then the checks on these calls live in the hooks (`guard/write.py`); the
real server repeats them (D20).

`EPL_CONFIG_STUB_ROWS_CHANGED` makes the stub report that many rows changed, so a test or a live session can
show the hooks flagging a row count that does not match. It exists only in the stub.

Do not release a plugin build that carries this server (CHANGELOG "Unreleased").
"""

from __future__ import annotations

import argparse
import fcntl
import getpass
import json
import logging
import os
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

SERVICE = "epl-config"
VERSION = "0.2.0"
TOOL_NAMES = ("tyl_epl_config_change_set_create", "tyl_epl_config_change_set_void")
ROLES = ("intake", "assess_define", "configuration", "validation", "observer")
# The hints the Phase 4 tools will carry, so permissions treat the stubs as writes even though they change nothing.
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)
# Defined here, not inside build_server: with `from __future__ import annotations` the SDK resolves a tool's
# annotations by name from the module, and a local alias cannot be found.
Environment = Annotated[str, Field(description="The registered environment to write to")]
SpecItem = Annotated[str, Field(description="The spec item the change builds")]
SpecVersion = Annotated[int, Field(ge=1, description="The approved spec version the item comes from")]
Rows = Annotated[int, Field(ge=0, description="Rows the change is expected to change")]

_log = logging.getLogger(SERVICE)
_SESSION_ID = os.environ.get("EPL_SESSION_ID") or str(uuid.uuid4())


def _append(path: Path, line: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            fh.write(json.dumps(line, sort_keys=True, default=str) + "\n")
            fh.flush()
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def _rows_changed() -> int:
    value = os.environ.get("EPL_CONFIG_STUB_ROWS_CHANGED", "")
    return int(value) if value.isdigit() else 0


def build_server(record: Path | None, role: str = "observer") -> MCPServer:
    server = MCPServer(SERVICE, instructions=(
        "STUB. These tools change nothing. They exist so the write hooks have tool names to match."))

    def run(tool: str, environment_id: str, spec_item_id: str, spec_version: int, rows_expected: int) -> dict[str, Any]:
        change_set_id = f"stub-{uuid.uuid4().hex[:12]}"
        out = {
            "stub": True, "tool": tool, "change_set_id": change_set_id, "committed": False,
            "environment_id": environment_id, "spec_item_id": spec_item_id, "spec_version": spec_version,
            "rows_expected": rows_expected, "rows_changed": _rows_changed(),
            "message": "Stub: nothing was written, rolled back or logged to the change log.",
        }
        if record is not None:
            _append(record / "audit" / "epl-config.jsonl", {
                "time": datetime.now(UTC).isoformat(), "service": SERVICE, "tool": tool, "session_id": _SESSION_ID,
                "role": role, "os_user": getpass.getuser(), "environment_id": environment_id,
                "inputs": {"spec_item_id": spec_item_id, "spec_version": spec_version,
                           "rows_expected": rows_expected},
                "change_set_id": change_set_id, "outcome": "ok", "stub": True,
            })
        return out

    @server.tool(
        name=TOOL_NAMES[0],
        description=("STUB (Phase 3). Reports an empty change set for a spec item and changes nothing in any "
                     "environment. Configuration role only; the write hooks check the role, the target "
                     "environment and the approved, pinned spec item before it runs. Side effects: appends one line "
                     "to the client record's audit/epl-config.jsonl; changes nothing else."),
        annotations=WRITE,
    )
    def change_set_create(environment_id: Environment, spec_item_id: SpecItem, spec_version: SpecVersion,
                          rows_expected: Rows = 0) -> dict[str, Any]:
        return run(TOOL_NAMES[0], environment_id, spec_item_id, spec_version, rows_expected)

    @server.tool(
        name=TOOL_NAMES[1],
        description=("STUB (Phase 3). Reports that nothing was rolled back for a spec item. Changes nothing in any "
                     "environment. Configuration role only. Side effects: appends one line to the client record's "
                     "audit/epl-config.jsonl; changes nothing else."),
        annotations=WRITE,
    )
    def change_set_void(environment_id: Environment, spec_item_id: SpecItem, spec_version: SpecVersion,
                        rows_expected: Rows = 0) -> dict[str, Any]:
        return run(TOOL_NAMES[1], environment_id, spec_item_id, spec_version, rows_expected)

    @server.custom_route("/health", methods=["GET"])
    async def health(request: Any) -> Any:
        from starlette.responses import JSONResponse

        return JSONResponse({"status": "ok", "service": SERVICE, "version": VERSION, "stub": True})

    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8774)
    args = parser.parse_args(argv)
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
    role = os.environ.get("EPL_ROLE", "observer")
    if role not in ROLES:
        print(f"epl-config: role {role!r} is not served; the server never runs as a person", file=sys.stderr)
        return 2
    record = os.environ.get("EPL_CLIENT_RECORD")
    server = build_server(Path(record) if record else None, role)
    if args.transport == "stdio":
        server.run("stdio")
    else:
        server.run("streamable-http", host=args.host, port=args.port, streamable_http_path="/mcp")
    return 0


if __name__ == "__main__":
    sys.exit(main())
