"""Build the throwaway client record the Configuration evals run against (PLAN.md Phase 5).

The plugin's hooks run during `claude plugin eval`, and they deny every `epl-config` call unless the session is the
configuration role, bound to a client record whose approved spec holds the item and whose environment is a sandbox.
This builds that record from the synthetic fence fixture plus the two extra fee items some cases use, and seeds the
change log with the change set id the `epl-config` mock returns, so the Stop hook does not wait for a log entry that
only the real server writes.

    python -m scripts.eval_record /tmp/epl-eval-record

`claude plugin eval` passes a hook only EVAL_* variables, so each config-fees case sets `EVAL_EPL_ROLE: configuration`
and `EVAL_EPL_CLIENT_RECORD: /tmp/epl-eval-record` in its prompt.md front matter, and the hook wrapper
(`scripts/hooks/run-guard.sh`) copies them into EPL_ROLE and EPL_CLIENT_RECORD when those are unset
(`tests/guard/test_eval_seam.py`). Build the record at that path before a run, and again before each batch, because
the hooks append to its audit log:

    python -m scripts.eval_record /tmp/epl-eval-record

Synthetic data only. The record is written to the path you give, never into the repository.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from epl_delivery.spec.store import FileSpecStore, Role

ROOT = Path(__file__).resolve().parent.parent
FENCE_ITEMS = ROOT / "tests" / "fixtures" / "fence" / "items.json"
ENVIRONMENT = "example-sandbox"
MOCK_CHANGE_SET = "cs-5d1f0a7c93b24e68"  # what plugin/epl-delivery/evals/mocks/epl-config returns for the permit fee


def extra_fees(template: dict) -> list[dict]:
    """A Calculated fee and a fee that names an existing library fee, for the refusal and reuse cases."""
    base = json.loads(json.dumps(next(i for i in template if i["id"] == "fee-fence-sample-permit")))
    calculated = json.loads(json.dumps(base))
    calculated["id"] = "fee-fence-sample-calculated"
    calculated["attributes"].update(library_fee_name="Fence Inspection Fee (Sample)", display_name="Inspection Fee",
                                    fee_type="Calculated", rate="5", per_n_units="100", order=2)
    existing = json.loads(json.dumps(base))
    existing["id"] = "fee-fence-sample-existing"
    existing["attributes"].pop("library_fee_name")
    existing["attributes"].update(library_fee_existing="Records Fee", display_name="Records Fee", rate="10", order=3)
    return [calculated, existing]


def build(path: Path) -> None:
    if path.exists():
        if any(path.iterdir()) and not (path / "client.json").is_file():
            raise SystemExit(f"{path} is not empty and is not an eval record; give an empty or new directory")
        shutil.rmtree(path)
    path.mkdir(parents=True)
    items = json.loads(FENCE_ITEMS.read_text())
    items += extra_fees(items)
    person = FileSpecStore(path, Role.person)
    for item in items:
        person.propose_item(item)
    for owner in ("tyler", "client"):
        ids = [i.id for i in person.list_items() if i.owner.value == owner and i.status.value == "proposed"]
        if ids:
            person.confirm(ids, as_owner=owner, by="Eval Setup")
    person.approve(by="Eval Setup")
    (path / "client.json").write_text(json.dumps({
        "client_id": "example-county", "environment_id": ENVIRONMENT, "environment_kind": "sandbox",
        "output_root": "clients/example-county/out"}))
    (path / "change-log.jsonl").write_text(json.dumps({
        "change_set_id": MOCK_CHANGE_SET, "spec_item_id": "fee-fence-sample-permit", "spec_version": 1,
        "tool": "tyl_epl_config_change_set_create", "script_id": "library-fee-create", "script_version": "1",
        "parameters": {}, "environment": ENVIRONMENT, "before_snapshot": {}, "after_snapshot": {},
        "rows_expected": 7, "rows_changed": 7, "timestamp": "2026-01-01T00:00:00Z",
        "agent_role": "configuration"}) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m scripts.eval_record <empty or throwaway directory>")
    build(Path(sys.argv[1]))
    print(f"eval record written to {sys.argv[1]}")
