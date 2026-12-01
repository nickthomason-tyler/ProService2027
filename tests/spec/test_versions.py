"""Phase 2: drafts, frozen numbered versions with a content hash, and diffs."""

from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path


def _tree_digest(folder: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            digest.update(str(path.relative_to(folder)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def _fee_change(store, item_id: str, rate: str) -> None:
    item = store.get_item(item_id).model_dump(mode="json")
    item["attributes"]["rate"] = rate
    store.update_item(item)


def test_proposed_items_start_at_version_1(loaded, store_as) -> None:
    items = store_as("observer").list_items()
    assert len(items) == 15
    assert {i.status.value for i in items} == {"proposed"}
    assert {i.version for i in items} == {1}


def test_approve_freezes_version_1_with_a_content_hash(approved, store_as, record: Path) -> None:
    store = store_as("observer")
    manifest = store.manifest(1)
    assert manifest.version == 1
    assert manifest.item_count == 15
    assert manifest.approved_by == "Test Person"
    assert store.verify_version(1)
    files = list((record / "spec" / "versions" / "1").rglob("*.json"))
    assert files and all(not os.stat(f).st_mode & stat.S_IWUSR for f in files)


def test_editing_after_approval_creates_a_new_draft_and_leaves_the_version_byte_identical(
    approved, store_as, record: Path
) -> None:
    frozen = record / "spec" / "versions" / "1"
    before = _tree_digest(frozen)
    _fee_change(store_as("assess_define"), "fee-fence-sample-permit", "80")
    draft = store_as("observer").get_item("fee-fence-sample-permit")
    assert draft.status.value == "proposed"
    assert draft.version == 2
    assert draft.confirmation is None
    assert _tree_digest(frozen) == before
    assert str(store_as("observer").get_item("fee-fence-sample-permit", version=1).attributes.rate) == "75"
    assert store_as("observer").verify_version(1)


def test_diff_names_the_changed_field(approved, store_as) -> None:
    _fee_change(store_as("assess_define"), "fee-fence-sample-permit", "80")
    diff = store_as("observer").diff("1", "draft")
    changes = {c["field"]: (c["from"], c["to"]) for c in diff["changed"]["fee-fence-sample-permit"]}
    assert changes["attributes.rate"] == ("75", "80")
    assert changes["status"] == ("confirmed", "proposed")
    assert diff["added"] == [] and diff["removed"] == []


def test_tampering_with_an_approved_version_is_detected(approved, store_as, record: Path) -> None:
    target = record / "spec" / "versions" / "1" / "items" / "it-final-fence.json"
    target.chmod(0o644)
    target.write_text(target.read_text().replace("Final Fence", "Final Fence X"))
    assert not store_as("observer").verify_version(1)
