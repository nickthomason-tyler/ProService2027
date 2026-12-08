"""The eval seam in the hook wrapper: `claude plugin eval` hands a hook only `EVAL_*` variables, so the wrapper copies
`EVAL_EPL_ROLE` and `EVAL_EPL_CLIENT_RECORD` into `EPL_ROLE` and `EPL_CLIENT_RECORD`, and only when the real variable
is not set at all (an empty value counts as set). It adds no power: whoever can set an `EVAL_` variable can already set
`EPL_ROLE`. These cases pin both halves, the copy and the refusal to override, against a real `epl-config` write
check, through the real wrapper under a bare environment.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from epl_delivery.spec.store import FileSpecStore, Role

REPO = Path(__file__).resolve().parents[2]
PLUGIN = REPO / "plugin" / "epl-delivery"
RUN_GUARD = PLUGIN / "scripts" / "hooks" / "run-guard.sh"
FENCE_ITEMS = REPO / "tests" / "fixtures" / "fence" / "items.json"
CREATE = "mcp__plugin_epl-delivery_epl-config__tyl_epl_config_change_set_create"
DENY, ALLOW = 2, 0

pytestmark = pytest.mark.skipif(not Path("/usr/bin/python3").exists(), reason="needs the system python3")


def _record(path: Path, approved: bool = True) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "client.json").write_text(json.dumps({
        "client_id": "test-client", "environment_id": "echo-sandbox", "environment_kind": "sandbox",
        "output_root": "clients/test-client/out"}))
    if approved:
        person = FileSpecStore(path, Role.person)
        for item in json.loads(FENCE_ITEMS.read_text()):
            person.propose_item(item)
        for owner in ("tyler", "client"):
            ids = [i.id for i in person.list_items() if i.owner.value == owner and i.status.value == "proposed"]
            if ids:
                person.confirm(ids, as_owner=owner, by="Test Person")
        person.approve(by="Test Person")
    return path


def _pre(tmp_path: Path, env: dict[str, str]) -> subprocess.CompletedProcess[bytes]:
    (tmp_path / "home").mkdir(exist_ok=True)
    full = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path / "home"), "CLAUDE_PLUGIN_ROOT": str(PLUGIN), **env}
    payload: dict[str, Any] = {
        "session_id": "sess-1", "hook_event_name": "PreToolUse", "tool_name": CREATE, "tool_use_id": "toolu_1",
        "tool_input": {"environment_id": "echo-sandbox", "spec_item_id": "pt-fence-sample", "spec_version": 1,
                       "rows_expected": 0}}
    return subprocess.run([str(RUN_GUARD), "pre"], input=json.dumps(payload).encode(), capture_output=True,
                          env=full, timeout=60, check=False)


def test_without_the_seam_variables_a_write_is_still_denied(tmp_path: Path) -> None:
    record = _record(tmp_path / "record")
    result = _pre(tmp_path, {"EPL_CLIENT_RECORD": str(record)})
    assert result.returncode == DENY
    assert b"observer" in result.stderr


def test_eval_role_becomes_the_session_role(tmp_path: Path) -> None:
    record = _record(tmp_path / "record")
    result = _pre(tmp_path, {"EPL_CLIENT_RECORD": str(record), "EVAL_EPL_ROLE": "configuration"})
    assert result.returncode == ALLOW, result.stderr.decode()


def test_eval_client_record_becomes_the_client_record(tmp_path: Path) -> None:
    record = _record(tmp_path / "record")
    result = _pre(tmp_path, {"EPL_ROLE": "configuration", "EVAL_EPL_CLIENT_RECORD": str(record)})
    assert result.returncode == ALLOW, result.stderr.decode()


def test_eval_variables_alone_set_up_a_whole_session(tmp_path: Path) -> None:
    record = _record(tmp_path / "record")
    result = _pre(tmp_path, {"EVAL_EPL_ROLE": "configuration", "EVAL_EPL_CLIENT_RECORD": str(record)})
    assert result.returncode == ALLOW, result.stderr.decode()


def test_a_role_that_is_already_set_is_never_replaced(tmp_path: Path) -> None:
    record = _record(tmp_path / "record")
    result = _pre(tmp_path, {"EPL_CLIENT_RECORD": str(record), "EPL_ROLE": "observer",
                             "EVAL_EPL_ROLE": "configuration"})
    assert result.returncode == DENY
    assert b"observer" in result.stderr


def test_an_empty_role_counts_as_set_and_is_never_replaced(tmp_path: Path) -> None:
    record = _record(tmp_path / "record")
    result = _pre(tmp_path, {"EPL_CLIENT_RECORD": str(record), "EPL_ROLE": "", "EVAL_EPL_ROLE": "configuration"})
    assert result.returncode == DENY


def test_a_client_record_that_is_already_set_is_never_replaced(tmp_path: Path) -> None:
    unapproved = _record(tmp_path / "unapproved", approved=False)
    approved = _record(tmp_path / "approved")
    result = _pre(tmp_path, {"EPL_ROLE": "configuration", "EPL_CLIENT_RECORD": str(unapproved),
                             "EVAL_EPL_CLIENT_RECORD": str(approved)})
    assert result.returncode == DENY


def test_other_eval_variables_are_not_copied(tmp_path: Path) -> None:
    record = _record(tmp_path / "record")
    result = _pre(tmp_path, {"EPL_CLIENT_RECORD": str(record), "EVAL_EPL_ROLES": "configuration",
                             "EVAL_ROLE": "configuration"})
    assert result.returncode == DENY
