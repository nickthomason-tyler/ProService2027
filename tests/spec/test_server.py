"""Phase 2: the spec-store MCP server exposes every store tool except approval.

Tool names follow the Tyler MCP namespace and fit inside Claude Code's 64-character limit once
the plugin prefix is added (D20).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import anyio
from epl_delivery.spec.server import TOOL_NAMES, build_server
from epl_delivery.spec.store import FileSpecStore, Role
from mcp.client.client import Client

TYLER_NAME = re.compile(
    r"^tyl_[a-z0-9]{1,5}_[a-z0-9]+(_[a-z0-9]+)*_"
    r"(get|create|update|delete|search|export|refresh|sync|calculate|submit|approve|void)$"
)
CLAUDE_PREFIX = "mcp__plugin_epl-delivery_spec-store__"
EXPECTED = {
    "tyl_epl_spec_item_get", "tyl_epl_spec_item_search", "tyl_epl_spec_item_create", "tyl_epl_spec_item_update",
    "tyl_epl_spec_checks_get", "tyl_epl_spec_diff_get", "tyl_epl_spec_status_update",
    "tyl_epl_spec_change_create", "tyl_epl_spec_result_create", "tyl_epl_spec_plan_get",
    # client profile tools (Phase 8)
    "tyl_epl_profile_item_get", "tyl_epl_profile_item_search", "tyl_epl_profile_item_create",
    "tyl_epl_profile_item_update", "tyl_epl_profile_checks_get",
    # baseline records of the clean sandbox (Phase 9, D33)
    "tyl_epl_baseline_obj_get", "tyl_epl_baseline_obj_search",
}
SPEC_TOOLS = {name for name in EXPECTED if name.startswith("tyl_epl_spec_")}


def _call(record: Path, role: str, tool: str, args: dict[str, Any], baseline_root: Path | None = None,
          ) -> tuple[bool, Any]:
    async def go() -> tuple[bool, Any]:
        server = build_server(FileSpecStore(record, Role(role)), baseline_root=baseline_root)
        async with Client(server) as client:
            result = await client.call_tool(tool, args)
            text = result.content[0].text if result.content else ""
            try:
                return result.is_error, json.loads(text)
            except json.JSONDecodeError:
                return result.is_error, text

    return anyio.run(go)


def _tools(record: Path) -> list[Any]:
    async def go() -> list[Any]:
        async with Client(build_server(FileSpecStore(record, Role.observer))) as client:
            return (await client.list_tools()).tools

    return anyio.run(go)


def test_the_server_lists_exactly_the_store_tools_and_no_approval(record: Path) -> None:
    names = {t.name for t in _tools(record)}
    assert names == EXPECTED == set(TOOL_NAMES)
    assert not any("approve" in name for name in names)


def test_tool_names_follow_the_tyler_namespace_and_fit_claude_limits(record: Path) -> None:
    for tool in _tools(record):
        assert TYLER_NAME.fullmatch(tool.name), tool.name
        assert len(tool.name) <= 50
        assert len(CLAUDE_PREFIX + tool.name) <= 64, CLAUDE_PREFIX + tool.name


def test_every_tool_states_its_side_effects_and_documents_its_parameters(record: Path) -> None:
    for tool in _tools(record):
        assert "Side effects:" in (tool.description or ""), tool.name
        for name, schema in tool.input_schema.get("properties", {}).items():
            assert schema.get("description"), f"{tool.name}.{name} has no description"


def test_every_tool_can_be_called(approved, record: Path, fence_items: list[dict]) -> None:
    new_item = dict(fence_items[-2], id="it-final-fence-reinspection")
    new_item["attributes"] = {"name": "Final Fence Reinspection"}
    edited = json.loads(json.dumps(fence_items[-1]))
    edited["attributes"]["description"] = "Edited through MCP"
    change = {
        "change_set_id": "cs-0001", "spec_item_id": "it-final-fence", "spec_version": 1,
        "tool": "tyl_epl_config_inspection_type_create", "parameters": {}, "environment": "echo-sandbox",
        "before_snapshot": {}, "after_snapshot": {}, "rows_expected": 1, "rows_changed": 1,
        "timestamp": "2026-12-01T10:00:00Z", "agent_role": "configuration",
    }
    result = {
        "spec_item_id": "it-final-fence", "spec_version": 1, "check": "state", "expected": "x",
        "observed": "x", "passed": True, "evidence": [{"kind": "query", "reference": "IN-1"}],
        "attempt": 1, "timestamp": "2026-12-01T11:00:00Z",
    }
    calls = [
        ("observer", "tyl_epl_spec_item_get", {"item_id": "it-final-fence"}),
        ("observer", "tyl_epl_spec_item_search", {"kind": "fee"}),
        ("observer", "tyl_epl_spec_checks_get", {}),
        ("observer", "tyl_epl_spec_diff_get", {"from_version": "1", "to_version": "draft"}),
        ("configuration", "tyl_epl_spec_plan_get", {"version": "1"}),
        ("assess_define", "tyl_epl_spec_item_create", {"item": new_item}),
        ("assess_define", "tyl_epl_spec_item_update", {"item": edited}),
        ("configuration", "tyl_epl_spec_change_create", {"entry": change}),
        ("configuration", "tyl_epl_spec_status_update", {"item_id": "it-final-fence", "status": "built"}),
        ("validation", "tyl_epl_spec_result_create", {"result": result}),
        ("validation", "tyl_epl_spec_status_update", {"item_id": "it-final-fence", "status": "validated"}),
    ]
    called = set()
    for role, tool, args in calls:
        is_error, payload = _call(record, role, tool, args)
        assert not is_error, f"{tool} as {role}: {payload}"
        called.add(tool)
    assert called == SPEC_TOOLS
    _, fee_list = _call(record, "observer", "tyl_epl_spec_item_search", {"kind": "fee"})
    assert len(fee_list["items"]) == 4


def test_a_refusal_comes_back_with_its_rule(approved, record: Path) -> None:
    is_error, payload = _call(
        record, "assess_define", "tyl_epl_spec_status_update", {"item_id": "it-final-fence", "status": "built"}
    )
    assert is_error
    assert "[build]" in payload


def test_the_change_log_tool_returns_an_acknowledgement_not_log_content(approved, record: Path) -> None:
    change = {
        "change_set_id": "cs-0002", "spec_item_id": "it-final-fence", "spec_version": 1, "tool": "t",
        "parameters": {"secret_detail": "x"}, "environment": "echo-sandbox", "before_snapshot": {"a": 1},
        "after_snapshot": {"a": 2}, "rows_expected": 1, "rows_changed": 1,
        "timestamp": "2026-12-01T10:00:00Z", "agent_role": "configuration",
    }
    is_error, payload = _call(record, "configuration", "tyl_epl_spec_change_create", {"entry": change})
    assert not is_error
    assert set(payload) == {"recorded", "change_set_id", "spec_item_id"}


PROFILE_ITEM = {
    "id": "proc-fence-permits", "kind": "process",
    "source": {"type": "web", "reference": "SRC-001", "captured": "2026-12-01"},
    "owner": "client", "process": "Fence permitting",
    "evidence": {"state": "Inferred", "refs": ["SRC-001"], "rationale": "A fence page links to a permit form"},
    "attributes": {"process_id": "fence-permits", "module": "permit", "name": "Fence permits"},
}


def test_intake_writes_and_reads_profile_items_through_the_server(record: Path) -> None:
    is_error, created = _call(record, "intake", "tyl_epl_profile_item_create", {"item": PROFILE_ITEM})
    assert not is_error, created
    assert created["status"] == "proposed" and created["confidence"] == "medium"
    _, found = _call(record, "observer", "tyl_epl_profile_item_search", {"kind": "process"})
    assert [i["id"] for i in found["items"]] == ["proc-fence-permits"]
    _, got = _call(record, "observer", "tyl_epl_profile_item_get", {"item_id": "proc-fence-permits"})
    assert got["attributes"]["name"] == "Fence permits"
    edited = dict(got, attributes=dict(got["attributes"], purpose="Fence permits"))
    is_error, updated = _call(record, "intake", "tyl_epl_profile_item_update", {"item": edited})
    assert not is_error, updated
    is_error, checks = _call(record, "observer", "tyl_epl_profile_checks_get", {})
    assert not is_error and {f["check"] for f in checks["findings"]} >= {"coverage_complete", "evidence_sources"}


def test_profile_search_returns_counts_so_a_report_never_tallies_by_hand(record: Path) -> None:
    second = dict(PROFILE_ITEM, id="proc-pool-permits", attributes=dict(PROFILE_ITEM["attributes"],
                  process_id="pool-permits", name="Pool permits"),
                  evidence={"state": "Confirmed", "refs": ["SRC-001"]})
    for item in (PROFILE_ITEM, second):
        assert not _call(record, "intake", "tyl_epl_profile_item_create", {"item": item})[0]
    _, found = _call(record, "observer", "tyl_epl_profile_item_search", {})
    assert found["counts"] == {
        "total": 2,
        "by_kind": {"process": 2},
        "by_status": {"proposed": 2},
        "by_evidence_state": {"Confirmed": 1, "Inferred": 1},
    }


def test_assess_define_may_not_write_the_profile(record: Path) -> None:
    is_error, payload = _call(record, "assess_define", "tyl_epl_profile_item_create", {"item": PROFILE_ITEM})
    assert is_error and "[propose]" in payload


# --- baseline tools (Phase 9) ----------------------------------------------------------------------


def _baseline_root(tmp: Path) -> Path:
    import sys
    from datetime import date

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "baseline"))
    from epl_delivery.baseline import export
    from epl_delivery.baseline.build import build
    from test_build import raw

    built = build(raw(), environment="epl-baseline", build="2026.1.1.17", captured=date(2026, 12, 2))
    export.write(built, tmp / "baseline", environment="epl-baseline", build_version="2026.1.1.17",
                 captured=date(2026, 12, 2))
    return tmp / "baseline"


def test_baseline_search_finds_objects_by_kind_and_name(record: Path, tmp_path: Path) -> None:
    root = _baseline_root(tmp_path)
    error, out = _call(record, "assess_define", "tyl_epl_baseline_obj_search",
                       {"kind": "permit_type", "name_contains": "fence"}, root)
    assert not error and out["build"] == "2026.1.1.17" and out["total"] == 1
    assert out["items"] == [{"id": "pt-fence", "kind": "permit_type", "name": "Fence"}]
    error, out = _call(record, "observer", "tyl_epl_baseline_obj_search", {"kind": "fee"}, root)
    assert not error and out["total"] == 2 and [i["name"] for i in out["items"]] == ["Permit Fee", "Plan Review"]


def test_baseline_get_returns_the_whole_item_and_refuses_an_unknown_id(record: Path, tmp_path: Path) -> None:
    root = _baseline_root(tmp_path)
    error, out = _call(record, "assess_define", "tyl_epl_baseline_obj_get", {"item_id": "wf-fence-workflow"}, root)
    assert not error and out["kind"] == "workflow" and out["attributes"]["steps"][0]["name"] == "Application"
    error, out = _call(record, "assess_define", "tyl_epl_baseline_obj_get", {"item_id": "pt-nope"}, root)
    assert error and "pt-nope" in out


def test_baseline_tools_say_when_nothing_was_exported(record: Path, tmp_path: Path) -> None:
    error, out = _call(record, "observer", "tyl_epl_baseline_obj_search", {"kind": "fee"}, tmp_path / "none")
    assert error and "export" in out


def test_baseline_tools_are_read_only_and_need_no_bound_record() -> None:
    async def go() -> list[Any]:
        async with Client(build_server(None)) as client:
            return (await client.list_tools()).tools

    tools = {t.name: t for t in anyio.run(go)}
    for name in ("tyl_epl_baseline_obj_get", "tyl_epl_baseline_obj_search"):
        assert tools[name].annotations.read_only_hint is True


def test_the_plan_tool_orders_the_approved_fence_items_and_lists_what_it_skips(approved, record: Path) -> None:
    is_error, payload = _call(record, "configuration", "tyl_epl_spec_plan_get", {"version": "1"})
    assert not is_error, payload
    assert payload["problems"] == []
    tiers = [step["kind"] for step in payload["steps"]]
    assert tiers[-1] == "permit_type" and "workflow" in tiers
    assert {s["item_id"] for s in payload["skipped"]} >= {"wc-fence-sample-residential", "cf-fence-material"}


def test_the_plan_tool_refuses_an_unknown_version(approved, record: Path) -> None:
    is_error, payload = _call(record, "configuration", "tyl_epl_spec_plan_get", {"version": "9"})
    assert is_error
