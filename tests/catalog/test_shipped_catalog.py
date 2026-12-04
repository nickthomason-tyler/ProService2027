"""Phase 4: the catalog that ships loads against the in-bounds list Nick approved."""

from __future__ import annotations

from epl_delivery.catalog import loader


def test_the_shipped_catalog_loads_against_the_approved_in_bounds_list() -> None:
    catalog = loader.load()
    assert catalog.in_bounds_version == 1
    assert {"fee-template-create", "workflow-create", "permit-type-create",
            "custom-field-layout-create"} <= set(catalog.operations)


def test_every_shipped_operation_is_a_draft_until_nick_reviews_it() -> None:
    assert {op.status for op in loader.load().operations.values()} == {"draft"}
