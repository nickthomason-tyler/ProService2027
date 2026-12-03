"""Read baseline records back: the reference side of fit-gap (D33, D34)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..spec.models import parse_item
from .export import BASELINE_ROOT


class BaselineMissing(Exception):
    pass


def _key(build: str) -> tuple[int, ...]:
    return tuple(int(p) for p in build.split(".") if p.isdigit())


def builds(root: Path | None = None) -> list[str]:
    folder = Path(root or BASELINE_ROOT)
    found = [p.name for p in folder.glob("*") if (p / "manifest.json").exists()] if folder.exists() else []
    return sorted(found, key=_key)


class Baseline:
    def __init__(self, folder: Path) -> None:
        self.folder = Path(folder)
        self.manifest: dict[str, Any] = json.loads((self.folder / "manifest.json").read_text(encoding="utf-8"))
        self.build: str = self.manifest["build"]
        self.items: list[Any] = []
        for name in sorted(self.manifest["files"]):
            if name in ("skipped.json",):
                continue
            for raw in json.loads((self.folder / name).read_text(encoding="utf-8")):
                self.items.append(parse_item(raw))
        self.skipped: list[dict[str, str]] = json.loads((self.folder / "skipped.json").read_text(encoding="utf-8"))
        self.by_id = {i.id: i for i in self.items}

    def of_kind(self, kind: str) -> list[Any]:
        return [i for i in self.items if i.kind == kind]

    def find(self, kind: str, name: str) -> list[Any]:
        """Items of `kind` whose display name matches, ignoring case and extra spaces."""
        wanted = " ".join(name.split()).casefold()
        return [i for i in self.of_kind(kind) if " ".join(i.display_name().split()).casefold() == wanted]


def load(build: str | None = None, root: Path | None = None) -> Baseline:
    available = builds(root)
    if not available:
        raise BaselineMissing("no baseline records exist; export the baseline sandbox first (epl baseline export)")
    chosen = build or available[-1]
    if chosen not in available:
        raise BaselineMissing(f"no baseline for build {chosen}; available: {', '.join(available)}")
    return Baseline(Path(root or BASELINE_ROOT) / chosen)
