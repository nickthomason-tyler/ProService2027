"""The `epl-config` MCP server: the only way the configuration agent writes to EPL (Phase 4, docs/design/epl-config.md).

    EPL_CLIENT_RECORD=<record dir> EPL_ROLE=configuration python -m epl_delivery.config.server

Two tools. `tyl_epl_config_change_set_create` applies the catalog operation that builds one approved spec item, and
`tyl_epl_config_change_set_void` undoes a change set with the same operation's rollback script. Neither takes SQL, a
table, an id or a value from the agent: the agent names a spec item and its approved version, and the server builds the
operation's values from that item (`builders.py`), runs the reviewed script in one transaction (`engine.py`), compares
what changed with what the catalog entry says, and commits only when they agree.

Every check the Phase 3 hooks make is repeated here (D20), and the server adds what hooks cannot see: the registry
entry, the live fingerprint, the author user and the catalog's hash and in-bounds checks. A change log entry is
written after a commit and never for a rollback. The audit line in `audit/epl-config.jsonl` carries inputs, outcome
and counts, never a row. The SQL login and server name never reach the agent.
"""

from __future__ import annotations

import argparse
import fcntl
import functools
import getpass
import json
import logging
import os
import re
import sys
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from epl_delivery.catalog import loader
from epl_delivery.config import builders, engine
from epl_delivery.db import connection, registry
from epl_delivery.guard import write
from epl_delivery.spec.store import FileSpecStore, Role

SERVICE = "epl-config"
VERSION = "0.3.0"
TOOL_NAMES = ("tyl_epl_config_change_set_create", "tyl_epl_config_change_set_void")
ROLES = ("intake", "assess_define", "configuration", "validation", "observer")
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)
DESTRUCTIVE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False)
# Defined here, not inside build_server: with `from __future__ import annotations` the SDK resolves a tool's
# annotations by name from the module, and a local alias cannot be found.
Environment = Annotated[str, Field(description="The registered environment to write to")]
SpecItem = Annotated[str, Field(description="The approved spec item the change builds")]
SpecVersion = Annotated[int, Field(ge=1, description="The approved spec version the item comes from")]
ChangeSet = Annotated[str, Field(min_length=1, max_length=100, description="The change set to undo")]

_log = logging.getLogger(SERVICE)
_SESSION_ID = os.environ.get("EPL_SESSION_ID") or str(uuid.uuid4())


class Refused(Exception):
    def __init__(self, tag: str, message: str) -> None:
        super().__init__(message)
        self.tag = tag


def _append(path: Path, line: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            fh.write(json.dumps(line, sort_keys=True, default=str) + "\n")
            fh.flush()
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


class _Runner:
    """One bound environment, one connection per call, the catalog and the spec store."""

    def __init__(self, record: Path, role: str, registry_path: Path | None, connect: connection.Connect | None,
                 catalog_root: Path | None, in_bounds: Path | None) -> None:
        self.record, self.role = record, role
        self.registry_path, self.connect = registry_path, connect
        self.catalog_root, self.in_bounds = catalog_root, in_bounds
        self.secrets: list[str] = []

    def _checks(self, environment_id: str, spec_item_id: str, spec_version: int) -> None:
        reason = write.check({"environment_id": environment_id, "spec_item_id": spec_item_id,
                              "spec_version": spec_version}, {}, {**os.environ, "EPL_ROLE": self.role,
                                                                  "EPL_CLIENT_RECORD": str(self.record)})
        if reason:
            raise Refused("denied", reason)

    def _open(self, environment_id: str) -> tuple[registry.Environment, Any]:
        try:
            reg = registry.load(self.registry_path)
            env = reg.get(environment_id)
        except registry.RegistryError as exc:
            raise Refused("registry", str(exc)) from exc
        if env.system != "epl":
            raise Refused("registry", f"environment {environment_id!r} is not an EPL environment")
        try:
            creds = connection.credentials(env, reg.env_file(environment_id))
        except connection.ConnectionRefused as exc:
            raise Refused("connection", str(exc)) from exc
        self.secrets = [s for s in (env.host, env.server, creds.user, creds.password) if s]
        conn = connection.open_connection(env, creds, self.connect)
        cursor = conn.cursor()
        try:
            self.secrets.append(connection.check_fingerprint(env, cursor))
        except connection.FingerprintMismatch as exc:
            conn.close()
            raise Refused("fingerprint", str(exc)) from exc
        finally:
            cursor.close()
        return env, conn

    def _catalog(self) -> loader.Catalog:
        try:
            return loader.load(self.catalog_root, self.in_bounds)
        except loader.CatalogError as exc:
            raise Refused("catalog", str(exc)) from exc

    def scrub(self, text: str) -> str:
        for secret in sorted(set(self.secrets), key=len, reverse=True):
            text = re.sub(re.escape(secret), "<redacted>", text, flags=re.I)
        return text[:600]

    # --- create ------------------------------------------------------------------------------

    def create(self, environment_id: str, spec_item_id: str, spec_version: int) -> dict[str, Any]:
        self._checks(environment_id, spec_item_id, spec_version)
        catalog = self._catalog()
        env, conn = self._open(environment_id)
        try:
            author = self._author(conn, env)
            store = FileSpecStore(self.record, Role.configuration)
            try:
                built = builders.build_values(store, spec_item_id, spec_version, environment_id, author)
            except builders.BuildRefused as exc:
                raise Refused("build", str(exc)) from exc
            entry = catalog.get(built.operation)
            return self._run(conn, env, store, entry, built.values, "apply", spec_item_id, spec_version,
                             TOOL_NAMES[0], author, change_set_id=f"cs-{uuid.uuid4().hex[:16]}")
        finally:
            conn.close()

    # --- void --------------------------------------------------------------------------------

    def void(self, environment_id: str, spec_item_id: str, spec_version: int, change_set_id: str) -> dict[str, Any]:
        self._checks(environment_id, spec_item_id, spec_version)
        store = FileSpecStore(self.record, Role.configuration)
        original = self._find_change(store, change_set_id, environment_id, spec_item_id)
        catalog = self._catalog()
        try:
            entry = catalog.get(original["script_id"])
        except loader.CatalogError as exc:
            raise Refused("catalog", str(exc)) from exc
        if str(entry.version) != str(original.get("script_version")):
            raise Refused("catalog", f"operation {entry.id} is version {entry.version} now, and change set "
                                     f"{change_set_id} was made with version {original.get('script_version')}; a "
                                     "person decides how to undo it")
        env, conn = self._open(environment_id)
        try:
            author = self._author(conn, env)
            values = {k: v for k, v in original["parameters"].items() if k != "voids"}
            return self._run(conn, env, store, entry, values, "rollback", spec_item_id, spec_version, TOOL_NAMES[1],
                             author, change_set_id=f"cs-{uuid.uuid4().hex[:16]}", voids=change_set_id)
        finally:
            conn.close()

    def _find_change(self, store: FileSpecStore, change_set_id: str, environment_id: str,
                     spec_item_id: str) -> dict[str, Any]:
        path = store.changes_path
        lines = [json.loads(x) for x in path.read_text().splitlines() if x] if path.exists() else []
        found = [e for e in lines if e.get("change_set_id") == change_set_id]
        if not found:
            raise Refused("change-set", f"no change set {change_set_id} in this client's change log")
        original = found[0]
        if original["tool"] != TOOL_NAMES[0]:
            raise Refused("change-set", f"{change_set_id} is not a create change set")
        if original["environment"] != environment_id or original["spec_item_id"] != spec_item_id:
            raise Refused("change-set", f"{change_set_id} was not made for {spec_item_id} in {environment_id}")
        if any(e.get("parameters", {}).get("voids") == change_set_id for e in lines):
            raise Refused("change-set", f"{change_set_id} was already voided")
        return original

    # --- shared ------------------------------------------------------------------------------

    def _author(self, conn: Any, env: registry.Environment) -> str:
        try:
            return engine.resolve_changed_by(conn, env.changed_by_login)
        except engine.AuthorError as exc:
            raise Refused("author", str(exc)) from exc

    def _run(self, conn: Any, env: registry.Environment, store: FileSpecStore, entry: loader.Operation,
             values: dict[str, Any], direction: str, spec_item_id: str, spec_version: int, tool: str, author: str,
             *, change_set_id: str, voids: str | None = None) -> dict[str, Any]:
        try:
            outcome = engine.run(conn, entry, values, direction, allow_draft_scripts=env.allow_draft_scripts,
                                 author=author)
        except loader.CatalogError as exc:
            raise Refused("catalog", str(exc)) from exc
        result: dict[str, Any] = {
            "change_set_id": change_set_id, "committed": outcome.committed, "operation": entry.id,
            "operation_version": entry.version, "status": entry.status, "spec_item_id": spec_item_id,
            "spec_version": spec_version, "rows_expected": outcome.rows_expected,
            "rows_changed": outcome.rows_changed if outcome.committed else 0,
            "expected_changes": outcome.expected, "observed_changes": outcome.observed,
        }
        if voids:
            result["voids"] = voids
        if not outcome.committed:
            result["rolled_back"] = True
            result["message"] = outcome.refused or "; ".join(outcome.problems)
            result["difference"] = outcome.problems
            return result
        result["logged"] = self._log(store, entry, values, outcome, env, spec_item_id, spec_version, tool,
                                     change_set_id, voids)
        result["message"] = ("committed and logged" if result["logged"] else
                             "COMMITTED BUT NOT LOGGED: the change is in the database and has no change log entry; "
                             "tell a person before doing anything else")
        return result

    def _log(self, store: FileSpecStore, entry: loader.Operation, values: dict[str, Any], outcome: engine.Outcome,
             env: registry.Environment, spec_item_id: str, spec_version: int, tool: str, change_set_id: str,
             voids: str | None) -> bool:
        parameters = {**values, **({"voids": voids} if voids else {})}
        try:
            store.log_change({
                "change_set_id": change_set_id, "spec_item_id": spec_item_id, "spec_version": spec_version,
                "tool": tool, "script_id": entry.id, "script_version": str(entry.version), "parameters": parameters,
                "environment": env.id, "before_snapshot": outcome.before, "after_snapshot": outcome.after,
                "rows_expected": outcome.rows_expected, "rows_changed": outcome.rows_changed,
                "timestamp": datetime.now(UTC).isoformat(), "agent_role": "configuration"})
            return True
        except Exception as exc:  # noqa: BLE001 - the change committed, so say so rather than hide it
            _log.error("epl-config: change set %s committed but the change log entry failed: %s", change_set_id,
                       type(exc).__name__)
            return False


def build_server(record: Path | None, role: str = "observer", registry_path: Path | None = None,
                 connect: connection.Connect | None = None, catalog_root: Path | None = None,
                 in_bounds: Path | None = None) -> MCPServer:
    record = Path(record) if record else None
    runner = _Runner(record, role, registry_path, connect, catalog_root, in_bounds) if record else None
    server = MCPServer(SERVICE, version=VERSION, instructions=(
        "Writes to the one EPL environment this client record is bound to, by applying reviewed catalog scripts for "
        "approved spec items. You name the spec item and its version; you never give SQL, ids or values. Each call "
        "runs in one transaction that is kept only when the rows changed match the catalog entry. A result with "
        "committed false changed nothing."))
    one_at_a_time = threading.Lock()

    def guarded(name: str) -> Callable[[Callable[..., dict[str, Any]]], Callable[..., dict[str, Any]]]:
        def wrap(fn: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
            @functools.wraps(fn)
            def run(**kwargs: Any) -> dict[str, Any]:
                with one_at_a_time:
                    return _run(**kwargs)

            def _run(**kwargs: Any) -> dict[str, Any]:
                kwargs.pop("ctx", None)
                line: dict[str, Any] = {
                    "time": datetime.now(UTC).isoformat(), "service": SERVICE, "tool": name,
                    "session_id": _SESSION_ID, "role": role, "os_user": getpass.getuser(),
                    "environment_id": kwargs.get("environment_id"), "inputs": dict(kwargs)}

                def finish(outcome: str, **extra: Any) -> None:
                    line.update(outcome=outcome, **extra)
                    _log.info(json.dumps({k: v for k, v in line.items() if k != "inputs"}, default=str))
                    if record is not None:
                        _append(record / "audit" / "epl-config.jsonl", line)

                if runner is None:
                    finish("refused", reason="no record", tag="record")
                    raise ToolError("[record] no client record is bound; start the server with EPL_CLIENT_RECORD set")
                try:
                    out = fn(**kwargs)
                except Refused as exc:
                    finish("refused", reason=runner.scrub(str(exc)), tag=exc.tag)
                    raise ToolError(f"[{exc.tag}] {runner.scrub(str(exc))}") from exc
                except Exception as exc:  # noqa: BLE001 - a database or driver error: report it scrubbed
                    message = runner.scrub(f"{type(exc).__name__}: {exc}")
                    finish("error", reason=message)
                    raise ToolError(f"[database] {message}") from exc
                finish("ok" if out["committed"] else "rolled_back", change_set_id=out["change_set_id"],
                       committed=out["committed"], rows_expected=out["rows_expected"],
                       rows_changed=out["rows_changed"], operation=out["operation"])
                return out

            return run

        return wrap

    @server.tool(
        name=TOOL_NAMES[0],
        description=(
            "Apply the catalog operation that builds one approved spec item (a fee template, workflow, permit type, "
            "custom field layout, library fee, combo box template, review type or inspection type) "
            "in the bound EPL environment. Give the environment, the spec item and its approved version; the server "
            "builds every value from the item, runs the reviewed script in one transaction, compares the rows "
            "changed with the catalog entry's expectation and commits only when they agree. Configuration role "
            "only. Returns the change set id, whether it committed, and rows expected against rows changed. Side "
            "effects: changes the environment's configuration tables and queues cache invalidation; writes a "
            "change log entry after a commit and an audit line always; a mismatch rolls everything back."),
        annotations=WRITE,
    )
    @guarded(TOOL_NAMES[0])
    def change_set_create(environment_id: Environment, spec_item_id: SpecItem,
                          spec_version: SpecVersion) -> dict[str, Any]:
        assert runner is not None
        return runner.create(environment_id, spec_item_id, spec_version)

    @server.tool(
        name=TOOL_NAMES[1],
        description=(
            "Undo one change set made by tyl_epl_config_change_set_create, by running the same operation's reviewed "
            "rollback script. It refuses while anything depends on the object (a work class uses a fee "
            "template or workflow, fees were computed from it) and says what blocks it. "
            "Configuration role only. Side effects: deletes the rows the change set created and queues cache "
            "invalidation; writes a change log entry that names the change set it voids; a mismatch rolls the "
            "undo back."),
        annotations=DESTRUCTIVE,
    )
    @guarded(TOOL_NAMES[1])
    def change_set_void(environment_id: Environment, spec_item_id: SpecItem, spec_version: SpecVersion,
                        change_set_id: ChangeSet) -> dict[str, Any]:
        assert runner is not None
        return runner.void(environment_id, spec_item_id, spec_version, change_set_id)

    @server.custom_route("/health", methods=["GET"])
    async def health(request: Any) -> Any:
        from starlette.responses import JSONResponse

        return JSONResponse({"status": "ok", "service": SERVICE, "version": VERSION})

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
