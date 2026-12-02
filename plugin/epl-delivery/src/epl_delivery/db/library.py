"""The named query library (`queries/` in the plugin, docs/ARCHITECTURE.md, Read path).

Each query is a reviewed `.sql` file pinned by its sha256 in `queries/manifest.json`. A file that no longer
matches its pinned hash is refused, so a reviewed query cannot change without a new review. Parameters
are declared in the manifest and bound by the driver: the server prepends `DECLARE @Name <type> = %s;`
for each one and passes the values separately, so a value can never become SQL. With parameters, a `%`
in the query text is doubled, because pyformat drivers read `%` as a placeholder.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_ROOT = Path(__file__).resolve().parents[3] / "queries"
QUERY_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
PARAM_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
SQL_TYPES = {"string": "nvarchar(4000)", "int": "int", "bool": "bit"}
PY_TYPES: dict[str, tuple[type, ...]] = {"string": (str,), "int": (int,), "bool": (bool,)}


class LibraryError(Exception):
    pass


@dataclass(frozen=True)
class Parameter:
    name: str
    type: str
    description: str
    default: Any = None

    def check(self, value: Any) -> Any:
        if self.type == "int" and isinstance(value, bool):
            raise LibraryError(f"parameter {self.name} must be an int")
        if not isinstance(value, PY_TYPES[self.type]):
            raise LibraryError(f"parameter {self.name} must be a {self.type}")
        return value


@dataclass(frozen=True)
class NamedQuery:
    id: str
    path: Path
    sha256: str
    description: str
    parameters: tuple[Parameter, ...]
    proven: tuple[str, ...]

    @property
    def text(self) -> str:
        return self.path.read_text()

    def required(self) -> list[str]:
        return [p.name for p in self.parameters if p.default is None]

    def bind(self, values: dict[str, Any]) -> tuple[str, tuple]:
        known = {p.name for p in self.parameters}
        unknown = sorted(set(values) - known)
        if unknown:
            raise LibraryError(f"query {self.id} has no parameter {', '.join(unknown)}")
        bound, declares = [], []
        for p in self.parameters:
            if p.name in values:
                value = p.check(values[p.name])
            elif p.default is not None:
                value = p.default
            else:
                raise LibraryError(f"query {self.id} needs a value for {p.name}")
            declares.append(f"DECLARE @{p.name} {SQL_TYPES[p.type]} = %s;\n")
            bound.append(value)
        if not bound:
            return self.text, ()
        return "".join(declares) + self.text.replace("%", "%%"), tuple(bound)


class Library:
    def __init__(self, root: Path, queries: dict[str, NamedQuery], version: int) -> None:
        self.root = root
        self.queries = queries
        self.version = version

    def get(self, query_id: str) -> NamedQuery:
        query = self.queries.get(query_id)
        if query is None:
            raise LibraryError(f"no named query {query_id!r} in the library; list them with the search tool")
        if not query.path.is_file():
            raise LibraryError(f"the file for query {query_id} is missing")
        actual = hashlib.sha256(query.path.read_bytes()).hexdigest()
        if actual != query.sha256:
            raise LibraryError(
                f"query {query_id} no longer matches its pinned hash in the manifest; it was refused. A changed "
                "query needs a new review and a new pin"
            )
        return query

    def listing(self) -> list[dict[str, Any]]:
        return [
            {"id": q.id, "description": q.description, "proven": list(q.proven),
             "parameters": [{"name": p.name, "type": p.type, "description": p.description, "default": p.default}
                            for p in q.parameters]}
            for q in self.queries.values()
        ]

    def manifest_sha256(self) -> str:
        return hashlib.sha256((self.root / "manifest.json").read_bytes()).hexdigest()


def load(root: Path | None = None) -> Library:
    root = Path(root or DEFAULT_ROOT)
    data = json.loads((root / "manifest.json").read_text())
    queries: dict[str, NamedQuery] = {}
    for entry in data["queries"]:
        if not QUERY_ID.match(entry["id"]) or entry["id"] in queries:
            raise LibraryError(f"bad or duplicate query id {entry['id']!r} in the manifest")
        params = []
        for p in entry.get("parameters", []):
            if not PARAM_NAME.match(p["name"]) or p["type"] not in SQL_TYPES:
                raise LibraryError(f"query {entry['id']} declares a bad parameter {p['name']!r}")
            params.append(Parameter(p["name"], p["type"], p["description"], p.get("default")))
        file = root / entry["file"]
        if file.resolve().parent != root.resolve():
            raise LibraryError(f"query {entry['id']} points outside the library folder")
        queries[entry["id"]] = NamedQuery(entry["id"], file, entry["sha256"], entry["description"], tuple(params),
                                          tuple(entry.get("proven", [])))
    return Library(root, queries, int(data.get("version", 1)))
