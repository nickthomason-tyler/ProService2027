"""`change-planning`: the order to build an approved spec's items in (PLAN.md Phase 5, step 3).

The order comes from the build tiers (a library object before the template that uses it, a workflow before the permit
type that points at it, the way `CSProServices/knowledge/permitting/build-sequence.md` orders them), refined by each
item's `depends_on` inside a tier. Items in the same tier with no dependency keep the spec's order, so a plan is the
same every time.

The planner refuses, with the item ids in the message and nothing planned, a dependency cycle, a `depends_on` that
points at an item the spec does not hold, and a `depends_on` the tiers contradict (an inspection type that depends on a
fee template, which is built after it). It never reads or writes EPL.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .builders import OPERATIONS

# Build tier per kind. Lower builds first. These are the kinds a catalog operation builds.
TIER: dict[str, int] = {
    "inspection_type": 0, "review_type": 0, "pick_list": 0, "fee": 0,
    "fee_template": 1,
    "custom_field_layout": 2,
    "workflow": 3,
    "permit_type": 4,
}

# Kinds with no operation of their own, and where they are built.
FOLDED = {
    "work_class": "built with its permit type",
    "custom_field": "built with its custom field layout",
}


@dataclass(frozen=True)
class Step:
    item_id: str
    kind: str
    operation: str
    after: list[str] = field(default_factory=list)


@dataclass
class Plan:
    steps: list[Step] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def _skip_reason(item: Any, logged: Mapping[str, str]) -> str | None:
    """Why an item has nothing to build, or None when it is a step."""
    status = item.status.value
    if status in ("built", "validated"):
        return "already built"
    if status == "confirmed" and item.id in logged:
        return (f"change set {logged[item.id]} is already logged for it but it is not marked built; mark it built, "
                "do not rebuild it")
    if status != "confirmed":
        return f"not confirmed (status {status})"
    if item.kind in FOLDED:
        return FOLDED[item.kind]
    if item.kind not in OPERATIONS:
        return f"a {item.kind} is not a configuration change a catalog operation builds"
    attrs = item.attributes
    if item.kind == "fee":
        if getattr(attrs, "library_fee_existing", None):
            return "names an existing library fee, so there is no library fee to create"
        if not getattr(attrs, "library_fee_name", None):
            return "names no new library fee to create"
    if item.kind == "fee_template" and getattr(attrs, "action", "new") != "new":
        return "the fee template is not new"
    return None


def plan(items: list[Any], logged: Mapping[str, str] | None = None) -> Plan:
    """Order `items` (the items of one approved spec version, in spec order) for building.

    `logged` maps an item id to the change set already logged for it, so an item whose write happened but was never
    marked built is reported, not planned a second time."""
    logged = logged or {}
    result = Plan()
    by_id = {i.id: i for i in items}
    nodes: list[Any] = []
    for item in items:
        reason = _skip_reason(item, logged)
        if reason:
            result.skipped.append((item.id, reason))
        else:
            nodes.append(item)
    node_ids = {n.id for n in nodes}
    index = {n.id: pos for pos, n in enumerate(nodes)}

    after: dict[str, list[str]] = {n.id: [] for n in nodes}
    for node in nodes:
        for dep in node.depends_on:
            if dep not in by_id:
                result.problems.append(f"{node.id} depends_on {dep}, which is not in the spec; add {dep} or remove it "
                                       f"from depends_on")
            elif dep in node_ids:
                if TIER[by_id[dep].kind] > TIER[node.kind]:
                    result.problems.append(
                        f"{node.id} (a {node.kind}) depends_on {dep} (a {by_id[dep].kind}), but a "
                        f"{by_id[dep].kind} is built after a {node.kind}, never before it; remove the dependency or "
                        f"correct the kinds")
                else:
                    after[node.id].append(dep)
    if result.problems:
        return result

    # Kahn's algorithm, always taking the ready item with the lowest (tier, spec position).
    remaining = {n.id: set(after[n.id]) for n in nodes}
    ordered: list[str] = []
    while remaining:
        ready = [i for i, deps in remaining.items() if not deps]
        if not ready:
            cycle = sorted(remaining, key=lambda i: index[i])
            result.problems.append(
                "a dependency cycle through " + ", ".join(cycle) + ": each waits for another in the list; "
                "remove one depends_on to break the cycle")
            return result
        nxt = min(ready, key=lambda i: (TIER[by_id[i].kind], index[i]))
        ordered.append(nxt)
        del remaining[nxt]
        for deps in remaining.values():
            deps.discard(nxt)
    result.steps = [Step(i, by_id[i].kind, OPERATIONS[by_id[i].kind], sorted(after[i], key=lambda d: index[d]))
                    for i in ordered]
    return result
