"""The spec-store MCP server.

Exposes the spec store to agents. Approval is not a tool: a person approves a spec version only
through `epl spec approve`. The server runs as one role, taken from EPL_ROLE, and the store
enforces that role's rights on every call. It never runs as a person.

    EPL_CLIENT_RECORD=<record dir> EPL_ROLE=<role> python -m epl_delivery.spec.server
    ... --transport streamable-http --host 127.0.0.1 --port 8770    # serves /mcp and /health (D20)

Tool names follow the Tyler MCP namespace, tyl_{product}_{module}_{resource}_{action}.
"""

from __future__ import annotations

import argparse
import functools
import getpass
import json
import logging
import os
import sys
import uuid
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from ..baseline import load as baseline_load
from ..config.plan import plan as plan_change_set
from .models import SpecValidationError
from .store import FileSpecStore, LifecycleError, Role

SERVICE = "spec-store"
VERSION = "0.2.0"
TOOL_NAMES = (
    "tyl_epl_spec_item_get", "tyl_epl_spec_item_search", "tyl_epl_spec_item_create", "tyl_epl_spec_item_update",
    "tyl_epl_spec_checks_get", "tyl_epl_spec_diff_get", "tyl_epl_spec_status_update",
    "tyl_epl_spec_change_create", "tyl_epl_spec_result_create", "tyl_epl_spec_plan_get",
    "tyl_epl_profile_item_get", "tyl_epl_profile_item_search", "tyl_epl_profile_item_create",
    "tyl_epl_profile_item_update", "tyl_epl_profile_checks_get",
    "tyl_epl_baseline_obj_get", "tyl_epl_baseline_obj_search",
)
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
WRITES = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)

Version = Annotated[str, Field(description='A spec version number such as "1", or "draft" for the working copy')]

_log = logging.getLogger(SERVICE)
_SESSION_ID = os.environ.get("EPL_SESSION_ID") or str(uuid.uuid4())


def _audit(tool: str, role: str, outcome: str) -> None:
    # Tyler MCP logging fields (D20). stderr only: stdout carries the MCP protocol on stdio.
    _log.info(json.dumps({
        "service": SERVICE, "tool": tool, "role": role, "outcome": outcome,
        "correlation_id": str(uuid.uuid4()), "session_id": _SESSION_ID,
        "tyler_tenant_id": os.environ.get("EPL_TENANT", "local"), "tyler_user_id": getpass.getuser(),
    }))


def _guarded(name: str, store: FileSpecStore | None) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def wrap(fn: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(fn)
        def run(*args: Any, **kwargs: Any) -> Any:
            role = store.role.value if store else "unbound"
            if store is None:
                _audit(name, role, "refused")
                raise ToolError("[record] no client record is bound; start the server with EPL_CLIENT_RECORD set")
            try:
                out = fn(*args, **kwargs)
            except (LifecycleError, SpecValidationError) as exc:
                _audit(name, role, "refused")
                raise ToolError(str(exc)) from exc
            except KeyError as exc:
                _audit(name, role, "refused")
                raise ToolError(str(exc.args[0]) if exc.args else str(exc)) from exc
            _audit(name, role, "ok")
            return out

        return run

    return wrap


def _version(value: str) -> int | str:
    return "draft" if value == "draft" else int(value)


def _baseline_guard(name: str, role: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Baseline records are plugin reference data: no client record is needed, and nothing is written."""

    def wrap(fn: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(fn)
        def run(*args: Any, **kwargs: Any) -> Any:
            try:
                out = fn(*args, **kwargs)
            except (baseline_load.BaselineMissing, KeyError) as exc:
                _audit(name, role, "refused")
                raise ToolError(str(exc.args[0]) if isinstance(exc, KeyError) and exc.args else str(exc)) from exc
            _audit(name, role, "ok")
            return out

        return run

    return wrap


def build_server(store: FileSpecStore | None, profile: FileSpecStore | None = None,
                 baseline_root: Path | None = None) -> MCPServer:
    if profile is None and store is not None:
        profile = FileSpecStore(store.record, store.role, collection="profile")
    server = MCPServer(
        name=SERVICE,
        version=VERSION,
        instructions=(
            "The client's configuration spec: one record per configuration item, with a lifecycle of "
            "proposed, confirmed, built and validated. Your role decides what you may change; a refusal "
            "names the rule. Approving a spec version is not available here: a person does it."
        ),
    )

    @server.tool(
        name="tyl_epl_spec_item_get",
        description="Get one spec item by id, from the draft or an approved version. Side effects: none (read only).",
        annotations=READ_ONLY,
    )
    @_guarded("tyl_epl_spec_item_get", store)
    def item_get(
        item_id: Annotated[str, Field(description="The spec item id, for example it-final-fence")],
        version: Version = "draft",
    ) -> dict[str, Any]:
        return store.get_item(item_id, _version(version)).model_dump(mode="json")

    @server.tool(
        name="tyl_epl_spec_item_search",
        description=(
            "List spec items, optionally filtered by kind and status. Returns id, kind, status, name and "
            "version for each. Side effects: none (read only)."
        ),
        annotations=READ_ONLY,
    )
    @_guarded("tyl_epl_spec_item_search", store)
    def item_search(
        kind: Annotated[str | None, Field(description="Only this kind, for example fee or work_class")] = None,
        status: Annotated[
            str | None, Field(description="Only this status: proposed, confirmed, built or validated")
        ] = None,
        version: Version = "draft",
    ) -> dict[str, Any]:
        return {"items": [
            {"id": i.id, "kind": i.kind, "status": i.status.value, "name": i.display_name(), "version": i.version}
            for i in store.list_items(kind=kind, status=status, version=_version(version))
        ]}

    @server.tool(
        name="tyl_epl_spec_item_create",
        description=(
            "Propose a new spec item. It is stored as proposed in the draft. Side effects: writes one new "
            "item to the client's spec draft. Refused unless your role may propose."
        ),
        annotations=WRITES,
    )
    @_guarded("tyl_epl_spec_item_create", store)
    def item_create(
        item: Annotated[dict[str, Any], Field(description="The full item: id, kind, source, confidence, owner, "
                                                         "process, depends_on and kind-specific attributes")],
    ) -> dict[str, Any]:
        return store.propose_item(item).model_dump(mode="json")

    @server.tool(
        name="tyl_epl_spec_item_update",
        description=(
            "Replace an existing spec item with an edited version. The item returns to proposed and its "
            "confirmation is cleared; approved versions are never changed. Side effects: overwrites one item "
            "in the client's spec draft. Refused unless your role may edit."
        ),
        annotations=WRITES,
    )
    @_guarded("tyl_epl_spec_item_update", store)
    def item_update(
        item: Annotated[dict[str, Any], Field(description="The full edited item, with the same id and kind")],
    ) -> dict[str, Any]:
        return store.update_item(item).model_dump(mode="json")

    @server.tool(
        name="tyl_epl_spec_checks_get",
        description=(
            "Run validate_spec on the draft or an approved version and return every finding with the item, "
            "field, check, message and fix. Side effects: none (read only)."
        ),
        annotations=READ_ONLY,
    )
    @_guarded("tyl_epl_spec_checks_get", store)
    def checks_get(version: Version = "draft") -> dict[str, Any]:
        return {"findings": [f.model_dump() for f in store.validate(_version(version))]}

    @server.tool(
        name="tyl_epl_spec_plan_get",
        description=(
            "The order to build an approved spec version in: each confirmed item that a catalog operation builds, "
            "with its operation and the items it waits for, plus the items skipped (already built, folded into "
            "another item, with no operation, or with a change set logged but not yet marked built, which is "
            "marked built and never rebuilt) and any problem (a dependency cycle, a depends_on the build order "
            "contradicts, or a depends_on that is not in the spec). Nothing is planned while a problem stands. "
            "Side effects: none (read only)."
        ),
        annotations=READ_ONLY,
    )
    @_guarded("tyl_epl_spec_plan_get", store)
    def change_plan_get(version: Annotated[str, Field(description='An approved version, for example "1"')]
                        ) -> dict[str, Any]:
        number = _version(version)
        result = plan_change_set(store.items_as_built(number), store.logged_changes(number))
        return {"steps": [{"item_id": s.item_id, "kind": s.kind, "operation": s.operation, "after": s.after}
                          for s in result.steps],
                "skipped": [{"item_id": i, "reason": r} for i, r in result.skipped],
                "problems": result.problems}

    @server.tool(
        name="tyl_epl_spec_diff_get",
        description=(
            "Compare two spec versions, or a version with the draft: items added, removed and changed, with "
            "each changed field's old and new value. Side effects: none (read only)."
        ),
        annotations=READ_ONLY,
    )
    @_guarded("tyl_epl_spec_diff_get", store)
    def diff_get(
        from_version: Annotated[str, Field(description='The earlier version, for example "1"')],
        to_version: Version = "draft",
    ) -> dict[str, Any]:
        return store.diff(_version(from_version), _version(to_version))

    @server.tool(
        name="tyl_epl_spec_status_update",
        description=(
            "Move an item to built (Configuration, after logging its change) or validated (Validation, after "
            "recording passing results with evidence). Side effects: changes one item's status in the client's "
            "spec draft. Confirming and approving are not available here."
        ),
        annotations=WRITES,
    )
    @_guarded("tyl_epl_spec_status_update", store)
    def status_update(
        item_id: Annotated[str, Field(description="The spec item id")],
        status: Annotated[str, Field(description="The new status: built or validated")],
    ) -> dict[str, Any]:
        return store.set_status(item_id, status).model_dump(mode="json")

    @server.tool(
        name="tyl_epl_spec_change_create",
        description=(
            "Record one change log entry for a write made to build an item at the latest approved version. "
            "Returns an acknowledgement only. Side effects: appends one entry to the client's change log. "
            "Configuration only."
        ),
        annotations=WRITES,
    )
    @_guarded("tyl_epl_spec_change_create", store)
    def change_create(
        entry: Annotated[dict[str, Any], Field(description="The change log entry, with every field listed in "
                                                          "docs/ARCHITECTURE.md (Change log entry)")],
    ) -> dict[str, Any]:
        logged = store.log_change(entry)
        return {"recorded": True, "change_set_id": logged.change_set_id, "spec_item_id": logged.spec_item_id}

    @server.tool(
        name="tyl_epl_spec_result_create",
        description=(
            "Record one test result for an item at the latest approved version. Side effects: appends one "
            "result to the client's results. Validation only."
        ),
        annotations=WRITES,
    )
    @_guarded("tyl_epl_spec_result_create", store)
    def result_create(
        result: Annotated[dict[str, Any], Field(description="The test result, with every field listed in "
                                                           "docs/ARCHITECTURE.md (Test result)")],
    ) -> dict[str, Any]:
        recorded = store.record_result(result)
        return {"recorded": True, "spec_item_id": recorded.spec_item_id, "check": recorded.check,
                "passed": recorded.passed}

    # --- client profile (Phase 8) -------------------------------------------------------------

    @server.tool(
        name="tyl_epl_profile_item_get",
        description="Get one client profile item by id, from the draft or a frozen profile version. "
        "Side effects: none (read only).",
        annotations=READ_ONLY,
    )
    @_guarded("tyl_epl_profile_item_get", profile)
    def profile_item_get(
        item_id: Annotated[str, Field(description="The profile item id, for example proc-building-residential")],
        version: Version = "draft",
    ) -> dict[str, Any]:
        return profile.get_item(item_id, _version(version)).model_dump(mode="json")

    @server.tool(
        name="tyl_epl_profile_item_search",
        description="List client profile items, optionally by kind and status. Returns id, kind, status, name, "
        "evidence state and confidence for each, and counts by kind, status and evidence state; report counts "
        "from these, never by tallying the list. Side effects: none (read only).",
        annotations=READ_ONLY,
    )
    @_guarded("tyl_epl_profile_item_search", profile)
    def profile_item_search(
        kind: Annotated[
            str | None,
            Field(description="Only this kind: jurisdiction, scope_item, coverage, process, finding or open_question"),
        ] = None,
        status: Annotated[str | None, Field(description="Only this status: proposed or confirmed")] = None,
        version: Version = "draft",
    ) -> dict[str, Any]:
        items = profile.list_items(kind=kind, status=status, version=_version(version))

        def tally(values: list[str]) -> dict[str, int]:
            return dict(sorted(Counter(values).items()))

        return {
            "items": [
                {"id": i.id, "kind": i.kind, "status": i.status.value, "name": i.display_name(),
                 "evidence_state": i.evidence.state, "confidence": i.confidence.value}
                for i in items
            ],
            "counts": {
                "total": len(items),
                "by_kind": tally([i.kind for i in items]),
                "by_status": tally([i.status.value for i in items]),
                "by_evidence_state": tally([i.evidence.state for i in items]),
            },
        }

    @server.tool(
        name="tyl_epl_profile_item_create",
        description="Propose a new client profile item with its evidence (state, ledger source ids, rationale). "
        "It is stored as proposed; confidence follows from the evidence state. Side effects: writes one new item "
        "to the client profile draft. Refused unless your role may write the profile.",
        annotations=WRITES,
    )
    @_guarded("tyl_epl_profile_item_create", profile)
    def profile_item_create(
        item: Annotated[dict[str, Any], Field(description="The full item: id, kind, source, owner, process, "
                                                         "evidence and kind-specific attributes")],
    ) -> dict[str, Any]:
        return profile.propose_item(item).model_dump(mode="json")

    @server.tool(
        name="tyl_epl_profile_item_update",
        description="Replace an existing client profile item with an edited version. The item returns to proposed "
        "and its confirmation is cleared. Side effects: overwrites one item in the client profile draft.",
        annotations=WRITES,
    )
    @_guarded("tyl_epl_profile_item_update", profile)
    def profile_item_update(
        item: Annotated[dict[str, Any], Field(description="The full edited item, with the same id and kind")],
    ) -> dict[str, Any]:
        return profile.update_item(item).model_dump(mode="json")

    @server.tool(
        name="tyl_epl_profile_checks_get",
        description="Run the client profile checks (schema, references, duplicates, evidence sources, coverage of "
        "every EPL module and shared domain) and return every finding with its fix. Side effects: none (read only).",
        annotations=READ_ONLY,
    )
    @_guarded("tyl_epl_profile_checks_get", profile)
    def profile_checks_get(version: Version = "draft") -> dict[str, Any]:
        return {"findings": [f.model_dump() for f in profile.validate(_version(version))]}

    # --- baseline records of the clean sandbox (Phase 9, D33) ---------------------------------

    role_name = store.role.value if store else "unbound"

    @server.tool(
        name="tyl_epl_baseline_obj_search",
        description=(
            "Find objects in the baseline: the configuration of a clean EPL sandbox, exported for one EnerGov "
            "build. Filter by kind and by part of the name. Returns id, kind and name, and the build. The "
            "baseline holds only what the export maps; an absent value means not exported, not not set. "
            "Side effects: none (read only)."
        ),
        annotations=READ_ONLY,
    )
    @_baseline_guard("tyl_epl_baseline_obj_search", role_name)
    def baseline_obj_search(
        kind: Annotated[str | None, Field(description="Only this kind, for example permit_type or fee")] = None,
        name_contains: Annotated[str | None, Field(description="Part of the name, ignoring case")] = None,
        build: Annotated[str | None, Field(description="An EnerGov build such as 2026.1.1.17; default latest")] = None,
        limit: Annotated[int, Field(description="Most items to return, 1 to 200", ge=1, le=200)] = 50,
    ) -> dict[str, Any]:
        baseline = baseline_load.load(build, baseline_root)
        needle = " ".join((name_contains or "").split()).casefold()
        found = [i for i in baseline.items if (not kind or i.kind == kind)
                 and (not needle or needle in " ".join(i.display_name().split()).casefold())]
        found.sort(key=lambda i: (i.kind, i.display_name().casefold(), i.id))
        return {"build": baseline.build, "total": len(found), "truncated": len(found) > limit,
                "items": [{"id": i.id, "kind": i.kind, "name": i.display_name()} for i in found[:limit]]}

    @server.tool(
        name="tyl_epl_baseline_obj_get",
        description=(
            "Get one baseline object with all its mapped attributes, such as a workflow's steps and actions or a "
            "fee template's fees by reference. An absent value means not exported, not not set. "
            "Side effects: none (read only)."
        ),
        annotations=READ_ONLY,
    )
    @_baseline_guard("tyl_epl_baseline_obj_get", role_name)
    def baseline_obj_get(
        item_id: Annotated[str, Field(description="The baseline item id, for example wc-building-residential-new")],
        build: Annotated[str | None, Field(description="An EnerGov build such as 2026.1.1.17; default latest")] = None,
    ) -> dict[str, Any]:
        baseline = baseline_load.load(build, baseline_root)
        if item_id not in baseline.by_id:
            raise KeyError(f"no baseline object {item_id} in build {baseline.build}; search by name first")
        return baseline.by_id[item_id].model_dump(mode="json", exclude_none=True)

    @server.custom_route("/health", methods=["GET"])
    async def health(request: Any) -> Any:
        from starlette.responses import JSONResponse

        return JSONResponse({"status": "ok", "service": SERVICE, "version": VERSION})

    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8770)
    args = parser.parse_args(argv)
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")

    role = Role(os.environ.get("EPL_ROLE", Role.observer.value))
    if role == Role.person:
        print("spec-store: the server never runs as a person; approvals happen only in the epl CLI", file=sys.stderr)
        return 2
    record = os.environ.get("EPL_CLIENT_RECORD")
    store = FileSpecStore(Path(record), role) if record else None
    profile = FileSpecStore(Path(record), role, collection="profile") if record else None
    server = build_server(store, profile)
    if args.transport == "stdio":
        server.run("stdio")
    else:
        server.run("streamable-http", host=args.host, port=args.port, streamable_http_path="/mcp")
    return 0


if __name__ == "__main__":
    sys.exit(main())
