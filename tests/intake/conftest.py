"""Fixtures for the intake tests. The helpers themselves live in intake_helpers.py."""

from __future__ import annotations

from pathlib import Path

import pytest
from intake_helpers import site_pages, write_replay


@pytest.fixture
def record(tmp_path: Path) -> Path:
    return tmp_path / "record"


@pytest.fixture
def site(tmp_path: Path) -> Path:
    return write_replay(tmp_path / "site", site_pages())
