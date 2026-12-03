"""The spec item shapes, rendered from the models as a reference for `spec-authoring`.

    python -m epl_delivery.spec.shapes > plugin/epl-delivery/skills/spec-authoring/references/item-shapes.md

A test keeps the committed file equal to this output, so the reference cannot drift from the models.
"""

from __future__ import annotations

import sys
import types
import typing
from typing import Any

from pydantic import BaseModel
from pydantic_core import PydanticUndefined

from .models import ID_PATTERN, ITEM_CLASSES, ItemBase

_COMMON = ("id", "kind", "status", "source", "confidence", "owner", "process", "depends_on", "evidence",
           "derived_from", "fit_gap", "notes", "tbd")


def _type(annotation: Any) -> str:
    origin, args = typing.get_origin(annotation), typing.get_args(annotation)
    if origin is typing.Annotated:
        marks = [x for m in args[1:] for x in (m, *getattr(m, "metadata", []))]
        if any(getattr(m, "pattern", None) == ID_PATTERN for m in marks):
            return "item id"
        return _type(args[0])
    if origin is typing.Literal:
        return " | ".join(repr(a) for a in args)
    if origin in (typing.Union, types.UnionType):
        return " | ".join(_type(a) for a in args)
    if origin is list:
        return f"list[{_type(args[0])}]"
    if annotation is type(None):
        return "None"
    return getattr(annotation, "__name__", str(annotation))


def _fields(model: type[BaseModel]) -> list[str]:
    hints = typing.get_type_hints(model, include_extras=True)
    rows = []
    for name, info in model.model_fields.items():
        required = info.is_required()
        shown = getattr(info.default, "value", info.default)
        default = "" if required or info.default is PydanticUndefined else f", default {shown!r}"
        if info.default_factory is not None:
            default = ", default empty"
        limit = next((m.max_length for m in info.metadata if getattr(m, "max_length", None)), None)
        size = f", at most {limit} characters" if limit else ""
        rows.append(f"- `{name}`: {_type(hints[name])} ({'required' if required else 'optional'}{default}{size})")
    return rows


def _nested(model: type[BaseModel], seen: list[type[BaseModel]]) -> None:
    for annotation in typing.get_type_hints(model, include_extras=True).values():
        stack = [annotation]
        while stack:
            current = stack.pop()
            stack.extend(typing.get_args(current))
            if isinstance(current, type) and issubclass(current, BaseModel) and current not in seen:
                seen.append(current)
                _nested(current, seen)


def render() -> str:
    out = [
        "# Spec item shapes",
        "",
        "Generated from the models (`python -m epl_delivery.spec.shapes`). Do not edit by hand. Every item has the "
        "common fields below at the top level; the kind's own fields go inside `attributes`. A field that is not "
        "listed is refused.",
        "",
        "## Common fields (top level of every item)",
        "",
        "- `kind`: the item kind, one of the headings below (required)",
        *_fields(ItemBase),
        "",
        "Template kinds (`permit_type` aside) carry `action` (`new`, `copy_existing` or `reuse_existing`) and "
        "`copy_from_existing` inside `attributes`, never at the top level.",
    ]
    for cls in ITEM_CLASSES:
        kind = cls.model_fields["kind"].annotation.__args__[0]
        attributes = cls.model_fields["attributes"].annotation
        out += ["", f"## {kind}", "", "`attributes`:", "", *_fields(attributes)]
        nested: list[type[BaseModel]] = []
        _nested(attributes, nested)
        for model in nested:
            out += ["", f"Nested `{model.__name__}`:", "", *_fields(model)]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.stdout.write(render())
