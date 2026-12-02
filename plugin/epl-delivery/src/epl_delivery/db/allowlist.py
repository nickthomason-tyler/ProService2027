"""The configuration tables an ad hoc SELECT may read, the tables it never may, and the masked columns.

Data lives in `data/epl-read/tables.yaml` (docs/ARCHITECTURE.md, Read path). Every allowed table cites
the proving query in `docs/epl-schema-notes.md` that proved it exists with the columns the spec uses.
Named library queries are reviewed and hash-pinned, so this list applies to the ad hoc tool only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "data" / "epl-read" / "tables.yaml"


@dataclass(frozen=True)
class Mask:
    table: str  # a table name, or "*" for every table
    column: str
    reason: str

    def matches(self, table: str | None, column: str | None) -> bool:
        if not column or column.upper() != self.column.upper():
            return False
        return self.table == "*" or (table or "").upper() == self.table.upper()


@dataclass(frozen=True)
class Allowlist:
    tables: set[str]
    never: dict[str, str] = field(default_factory=dict)
    masks: list[Mask] = field(default_factory=list)

    def __post_init__(self) -> None:
        object.__setattr__(self, "tables", {t.upper() for t in self.tables})
        object.__setattr__(self, "never", {k.upper(): v for k, v in self.never.items()})
        clash = self.tables & set(self.never)
        if clash:
            raise ValueError(f"tables on both the allowlist and the never list: {sorted(clash)}")


def load(path: Path | None = None) -> Allowlist:
    data = yaml.safe_load(Path(path or DEFAULT_PATH).read_text())
    return Allowlist(
        tables={t["name"] for t in data["tables"]},
        never={t["name"]: t["reason"] for t in data.get("never", [])},
        masks=[Mask(table=m["table"], column=m["column"], reason=m["reason"]) for m in data.get("masks", [])],
    )
