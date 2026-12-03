"""The item shapes reference for `spec-authoring` is generated from the models; it must not drift."""

from __future__ import annotations

from pathlib import Path

from epl_delivery.spec import shapes

REFERENCE = Path(__file__).resolve().parents[2] / "plugin/epl-delivery/skills/spec-authoring/references/item-shapes.md"


def test_the_reference_equals_the_rendering_of_the_models() -> None:
    assert REFERENCE.read_text() == shapes.render(), (
        "regenerate with: python -m epl_delivery.spec.shapes > " + str(REFERENCE.relative_to(REFERENCE.parents[4])))


def test_every_kind_and_field_appears() -> None:
    text = shapes.render()
    for heading in ("permit_type", "work_class", "workflow", "fee_template", "fee", "custom_field_layout",
                    "custom_field", "pick_list", "inspection_type", "review_type", "decision"):
        assert f"## {heading}\n" in text
    for field in ("days_until_expire", "rate", "effective_date", "decision_kind", "party", "defer_reason", "action"):
        assert f"`{field}`" in text
    assert "item id" in text
