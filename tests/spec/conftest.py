"""Shared fixtures for the spec spine tests (PLAN.md Phase 2)."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path

import pytest
from epl_delivery.spec.store import FileSpecStore, Role

FENCE_ITEMS = Path(__file__).resolve().parents[1] / "fixtures" / "fence" / "items.json"


@pytest.fixture
def fence_items() -> list[dict]:
    """The fence spec as authored from the fence example workbook, one dict per item."""
    return copy.deepcopy(json.loads(FENCE_ITEMS.read_text()))


@pytest.fixture
def record(tmp_path: Path) -> Path:
    return tmp_path / "record"


@pytest.fixture
def store_as(record: Path) -> Callable[[str], FileSpecStore]:
    def make(role: str) -> FileSpecStore:
        return FileSpecStore(record, Role(role))

    return make


@pytest.fixture
def load(store_as: Callable[[str], FileSpecStore]) -> Callable[[list[dict]], None]:
    def do(items: list[dict]) -> None:
        person = store_as("person")
        for item in items:
            person.propose_item(item)

    return do


@pytest.fixture
def confirm_all(store_as: Callable[[str], FileSpecStore]) -> Callable[[], None]:
    def do() -> None:
        person = store_as("person")
        for owner in ("tyler", "client"):
            ids = [i.id for i in person.list_items() if i.owner.value == owner and i.status.value == "proposed"]
            if ids:
                person.confirm(ids, as_owner=owner, by="Test Person")

    return do


@pytest.fixture
def loaded(fence_items: list[dict], load: Callable[[list[dict]], None]) -> None:
    load(fence_items)


@pytest.fixture
def approved(loaded: None, confirm_all: Callable[[], None], store_as: Callable[[str], FileSpecStore]) -> None:
    confirm_all()
    store_as("person").approve(by="Test Person")
