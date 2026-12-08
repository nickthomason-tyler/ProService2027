"""Phase 5: an approved spec version is frozen, so an item's `built` status lives in the draft. The planner reads the
approved version with the build status laid over it, so a second run plans nothing for what was built, and tells the
agent about a change that was logged but never marked built instead of planning it again."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import anyio
from epl_delivery.spec.server import build_server
from epl_delivery.spec.store import FileSpecStore, Role
from mcp.client.client import Client

from tests.spec.test_lifecycle import ITEM, _change


def _plan(record: Path) -> dict[str, Any]:
    async def go() -> dict[str, Any]:
        async with Client(build_server(FileSpecStore(record, Role.configuration))) as client:
            result = await client.call_tool("tyl_epl_spec_plan_get", {"version": "1"})
            assert not result.is_error, result.content
            return json.loads(result.content[0].text)

    return anyio.run(go)


def _skipped(payload: dict[str, Any]) -> dict[str, str]:
    return {s["item_id"]: s["reason"] for s in payload["skipped"]}


def _steps(payload: dict[str, Any]) -> list[str]:
    return [s["item_id"] for s in payload["steps"]]


def test_an_item_marked_built_reads_as_built_in_the_approved_version_view(approved, store_as) -> None:
    configuration = store_as("configuration")
    configuration.log_change(_change())
    configuration.set_status(ITEM, "built")
    by_id = {i.id: i for i in configuration.items_as_built(1)}
    assert by_id[ITEM].status.value == "built"
    assert configuration.get_item(ITEM, 1).status.value == "confirmed"  # the approved version stays frozen


def test_an_item_not_built_keeps_its_approved_status(approved, store_as) -> None:
    by_id = {i.id: i for i in store_as("configuration").items_as_built(1)}
    assert by_id[ITEM].status.value == "confirmed"


def test_an_item_edited_in_the_draft_after_approval_is_not_taken_as_built(approved, store_as) -> None:
    configuration = store_as("configuration")
    configuration.log_change(_change())
    configuration.set_status(ITEM, "built")
    draft = configuration.get_item(ITEM)
    changed = draft.model_copy(update={"notes": "edited after the build"})
    configuration._write_draft(changed)  # the draft now differs from the approved item
    by_id = {i.id: i for i in configuration.items_as_built(1)}
    assert by_id[ITEM].status.value == "confirmed"


def test_logged_changes_name_the_change_set_per_item(approved, store_as) -> None:
    configuration = store_as("configuration")
    assert configuration.logged_changes(1) == {}
    configuration.log_change(_change())
    assert configuration.logged_changes(1) == {ITEM: "cs-0001"}


def test_the_plan_tool_plans_nothing_for_an_item_already_built(approved, store_as, record: Path) -> None:
    assert ITEM in _steps(_plan(record))
    configuration = store_as("configuration")
    configuration.log_change(_change())
    configuration.set_status(ITEM, "built")
    payload = _plan(record)
    assert ITEM not in _steps(payload)
    assert _skipped(payload)[ITEM] == "already built"


def test_the_plan_tool_does_not_replan_a_change_that_was_logged_but_not_marked_built(approved, store_as,
                                                                                      record: Path) -> None:
    store_as("configuration").log_change(_change())
    payload = _plan(record)
    assert ITEM not in _steps(payload)
    reason = _skipped(payload)[ITEM]
    assert "cs-0001" in reason and "mark it built" in reason and "do not rebuild" in reason


def test_a_voided_change_is_not_a_logged_change_so_the_item_can_be_built_again(approved, store_as) -> None:
    configuration = store_as("configuration")
    configuration.log_change(_change())
    void = _change()
    void.update(change_set_id="cs-0002", tool="tyl_epl_config_change_set_void", parameters={"voids": "cs-0001"})
    configuration.log_change(void)
    assert configuration.logged_changes(1) == {}


def test_an_older_version_takes_no_build_status_from_the_draft(approved, store_as) -> None:
    configuration = store_as("configuration")
    configuration.log_change(_change())
    configuration.set_status(ITEM, "built")
    store_as("person").approve(by="Test Person")  # version 2 now exists; the draft is version 3
    older = {i.id: i for i in configuration.items_as_built(1)}
    assert older[ITEM].status.value == "confirmed"
