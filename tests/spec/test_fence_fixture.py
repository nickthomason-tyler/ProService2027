"""Phase 2 Done-when: the fence fixture validates and approval freezes it as version 1."""

from __future__ import annotations


def test_fence_fixture_validates_and_approves_as_version_1(loaded, confirm_all, store_as) -> None:
    observer = store_as("observer")
    # No errors. The fixture names no default permit status, so two draft setup-guide rules warn (D34).
    assert [f for f in observer.validate() if f.severity == "error"] == []
    confirm_all()
    manifest = store_as("person").approve(by="Test Person")
    assert manifest.version == 1
    assert manifest.item_count == 15
    assert observer.verify_version(1)
    assert {i.status.value for i in observer.list_items(version=1)} == {"confirmed"}
