"""Load and check the script catalog (`plugin/epl-delivery/catalog/`, docs/design/epl-config.md section 3).

The catalog is a manifest of operations. Each names a reviewed apply script and a reviewed rollback script, pinned by
sha256, plus everything the `epl-config` server needs to run it without trusting the script: typed parameters, the
tables it writes with the operations and the expected change in rows, typed DDL steps, typed procedure calls and the
cache classes to queue. It is loaded the way the query library is (`db/library.py`).

Loading refuses an entry, and lists every problem it found rather than the first, when:
- a script is missing, outside the catalog or does not match its pinned hash;
- a table, operation, procedure, DDL step or endpoint is not on the in-bounds list (`config/in_bounds_objects.yaml`);
- a script writes something the entry does not declare, or the entry declares a write no script makes
  (`guard/sqlwrite.py` reads the scripts);
- a script uses a variable that is not a declared parameter, or a parameter is never used;
- a reviewed entry has no reviewer.

Values reach SQL only through the driver: `bind` prepends `DECLARE @Name type = %s;` for each parameter and returns the
values separately, so a value can never become SQL.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from epl_delivery.guard import sqlwrite
from epl_delivery.guard.sqllex import SqlRefused

DEFAULT_ROOT = Path(__file__).resolve().parents[3] / "catalog"
DEFAULT_IN_BOUNDS = Path(__file__).resolve().parents[5] / "config" / "in_bounds_objects.yaml"

OPERATION_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
KIND = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
PARAM_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
TABLE_NAME = re.compile(r"^[A-Z][A-Z0-9_]{0,127}$")
COLUMN_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,127}$")
CACHE_CLASS = re.compile(r"^[A-Za-z][A-Za-z0-9_.]{0,255}(?: \[\{([A-Za-z][A-Za-z0-9_]{0,63})\}\])?$")
GUID = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}")
SHA256 = re.compile(r"[0-9a-f]{64}")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
DDL_COLUMN = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,63}$")
ADD_COLUMN_TYPE = re.compile(r"^(int|nvarchar\((?:[1-9]\d{0,2}|[1-3]\d{3}|4000)\))$")

PARAM_TYPES = ("guid", "text", "int", "bool", "json")
FIELD_TYPES = ("guid", "text", "int")
OPERATIONS = ("insert", "update", "delete")
STATUSES = ("draft", "reviewed")
CACHE_PROCEDURE = "USP_OBJECTCACHESTAGING_INSERT_BULK"
DIRECTIONS = ("apply", "rollback")

ENTRY_KEYS = {"id", "version", "kind", "status", "description", "parameters", "writes", "ddl", "procedures",
              "endpoints", "cache_classes", "role_cache_clear", "apply", "rollback", "reviewer", "reviewed_at"}
ROLE_CACHE_CLEAR_KEYS = {"record_type", "module_record_type"}
ROLE_PROCEDURE = "SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE"
CLEAR_QUEUE_TABLE = "CACHECLEARQUEUE"
PARAM_KEYS = {"name", "type", "description", "max_length", "fields", "optional"}
WRITE_KEYS = {"table", "operations", "key_column", "key_param", "expect", "procedure"}
SCRIPT_KEYS = {"file", "sha256", "refuses_when"}
DDL_KEYS = {"kind", "table", "column_param", "type", "per", "column_field", "type_field"}
PROCEDURE_KEYS = {"name", "args"}
ENDPOINT_KEYS = {"call", "payload", "sha256"}
EXPECT_KEYS = {"fixed", "per", "min"}
ARG_NAME = re.compile(r"^@[A-Za-z][A-Za-z0-9_]{0,63}$")

_ADD = re.compile(r"^ALTER TABLE ([A-Z0-9_]+) ADD <column> <type> NULL$", re.I)
_DROP = re.compile(r"^ALTER TABLE ([A-Z0-9_]+) DROP COLUMN <column>$", re.I)


class CatalogError(Exception):
    pass


# --- the in-bounds list ----------------------------------------------------------------------

@dataclass(frozen=True)
class InBounds:
    version: int
    tables: Mapping[str, frozenset[str]]
    procedures: frozenset[str]
    add_column_tables: frozenset[str]
    drop_column_tables: frozenset[str]
    endpoints: frozenset[str]


def load_in_bounds(path: Path) -> InBounds:
    try:
        data = yaml.safe_load(Path(path).read_text())
        tables = {str(t["name"]).upper(): frozenset(str(o).lower() for o in t["operations"]) for t in data["tables"]}
        procedures = frozenset(str(p["name"]).upper() for p in data.get("procedures") or [])
        adds: set[str] = set()
        drops: set[str] = set()
        for item in data.get("ddl") or []:
            statement = " ".join(str(item["statement"]).split())
            if m := _ADD.match(statement):
                adds.add(m.group(1).upper())
            elif m := _DROP.match(statement):
                drops.add(m.group(1).upper())
            else:
                raise CatalogError(f"the in-bounds DDL statement {statement!r} is not one the catalog understands")
        endpoints = frozenset(str(e["call"]) for e in data.get("endpoints") or [])
        return InBounds(int(data["version"]), tables, procedures, frozenset(adds), frozenset(drops), endpoints)
    except CatalogError:
        raise
    except (OSError, yaml.YAMLError, KeyError, TypeError, ValueError, AttributeError) as exc:
        raise CatalogError(f"cannot read the in-bounds list {path}: {exc}") from exc


# --- parameters ------------------------------------------------------------------------------

@dataclass(frozen=True)
class Parameter:
    name: str
    type: str
    description: str
    max_length: int | None = None
    fields: tuple[tuple[str, str], ...] = ()
    optional: bool = False  # a json list may be empty (a call that creates none of that kind of row)

    def sql_type(self) -> str:
        return {"guid": "char(36)", "int": "int", "bool": "bit", "json": "nvarchar(max)"}.get(
            self.type, f"nvarchar({self.max_length})")

    def listing(self) -> dict[str, Any]:
        row: dict[str, Any] = {"name": self.name, "type": self.type, "description": self.description}
        if self.max_length is not None:
            row["max_length"] = self.max_length
        if self.fields:
            row["fields"] = dict(self.fields)
        if self.optional:
            row["optional"] = True
        return row

    def clean(self, value: Any) -> Any:
        """Return the value if it is this parameter's type, or raise `CatalogError` naming the parameter."""
        where = self.name
        if self.type == "json":
            if not isinstance(value, list) or (not value and not self.optional):
                raise CatalogError(f"parameter {where} must be a non-empty list of objects")
            names = [n for n, _ in self.fields]
            for i, item in enumerate(value):
                if not isinstance(item, dict):
                    raise CatalogError(f"parameter {where}[{i}] must be an object")
                missing = [n for n in names if n not in item]
                if missing:
                    raise CatalogError(f"parameter {where}[{i}] is missing {', '.join(missing)}")
                extra = sorted(set(item) - set(names))
                if extra:
                    raise CatalogError(
                        f"parameter {where}[{i}] has {', '.join(extra)}, which the entry does not declare")
                for fname, ftype in self.fields:
                    _clean_scalar(ftype, item[fname], f"{where}[{i}].{fname}", 4000)
            return value
        return _clean_scalar(self.type, value, where, self.max_length)


def _clean_scalar(kind: str, value: Any, where: str, max_length: int | None) -> Any:
    if kind == "guid":
        if not isinstance(value, str) or not GUID.fullmatch(value):
            raise CatalogError(f"parameter {where} must be a guid")
    elif kind == "text":
        if not isinstance(value, str) or "\x00" in value:
            raise CatalogError(f"parameter {where} must be text")
        if max_length is not None and len(value) > max_length:
            raise CatalogError(f"parameter {where} is {len(value)} characters; the limit is {max_length}")
    elif kind == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise CatalogError(f"parameter {where} must be an int")
    elif kind == "bool":
        if not isinstance(value, bool):
            raise CatalogError(f"parameter {where} must be a bool")
    return value


# --- the entry -------------------------------------------------------------------------------

@dataclass(frozen=True)
class Write:
    table: str
    operations: tuple[str, ...]
    key_column: str
    key_param: str  # "Name" or "Json.field"
    fixed: int
    per: str | None
    # A count that is not known beforehand: at least this many rows, and exactly the rows this call's key values name.
    minimum: int | None = None
    # The listed procedure that inserts this table's rows on apply (a script may delete them on rollback).
    procedure: str | None = None


@dataclass(frozen=True)
class Script:
    path: Path
    sha256: str
    refuses_when: tuple[str, ...] = ()

    def text(self, what: str) -> str:
        try:
            data = self.path.read_bytes()
        except OSError as exc:
            raise CatalogError(f"the {what} script {self.path.name} is missing") from exc
        if hashlib.sha256(data).hexdigest() != self.sha256:
            raise CatalogError(f"the {what} script {self.path.name} no longer matches its pinned sha256; it was "
                               "refused. A changed script needs a new review and a new pin")
        return data.decode("utf-8")


@dataclass(frozen=True)
class DdlStep:
    """One typed DDL statement, built from the manifest and the call's values, never from text an agent supplied."""
    kind: str  # add_column or drop_column
    table: str
    column: str
    type: str | None


@dataclass(frozen=True)
class Operation:
    id: str
    version: int
    kind: str
    status: str
    description: str
    parameters: tuple[Parameter, ...]
    writes: tuple[Write, ...]
    ddl: tuple[Mapping[str, Any], ...]
    procedures: tuple[Mapping[str, Any], ...]
    endpoints: tuple[Mapping[str, Any], ...]
    cache_classes: tuple[str, ...]
    apply: Script
    rollback: Script
    # Role security that needs the application's role cache cleared: {"record_type": the guid parameter holding the
    # record type's id, "module_record_type": the whole number the role procedure is called with}.
    role_cache_clear: Mapping[str, Any] | None = None
    reviewer: str | None = None
    reviewed_at: str | None = None
    # What each script does to each table, from the script checker, for the sign of the expected change.
    script_ops: Mapping[str, Mapping[str, frozenset[str]]] = field(default_factory=dict)

    def check_runnable(self, allow_draft_scripts: bool) -> None:
        if self.status != "reviewed" and not allow_draft_scripts:
            raise CatalogError(f"operation {self.id} is a draft and this environment does not allow draft scripts; "
                               "a reviewed operation is needed here")

    def apply_text(self) -> str:
        return self.apply.text("apply")

    def rollback_text(self) -> str:
        return self.rollback.text("rollback")

    def listing(self) -> dict[str, Any]:
        return {"id": self.id, "version": self.version, "kind": self.kind, "status": self.status,
                "description": self.description, "parameters": [p.listing() for p in self.parameters]}

    # -- values ------------------------------------------------------------------------------

    def _clean(self, values: Mapping[str, Any]) -> dict[str, Any]:
        known = {p.name for p in self.parameters}
        unknown = sorted(set(values) - known)
        if unknown:
            raise CatalogError(f"operation {self.id} has no parameter {', '.join(unknown)}")
        cleaned: dict[str, Any] = {}
        for p in self.parameters:
            if p.name not in values:
                raise CatalogError(f"operation {self.id} needs a value for {p.name}")
            cleaned[p.name] = p.clean(values[p.name])
        return cleaned

    def bind(self, values: Mapping[str, Any], direction: str) -> tuple[str, tuple[Any, ...]]:
        """The script text with a `DECLARE` per parameter in front, and the values for the driver to bind."""
        if direction not in DIRECTIONS:
            raise CatalogError(f"direction must be one of {', '.join(DIRECTIONS)}")
        cleaned = self._clean(values)
        text = self.apply_text() if direction == "apply" else self.rollback_text()
        declares, bound = [], []
        for p in self.parameters:
            declares.append(f"DECLARE @{p.name} {p.sql_type()} = %s;\n")
            value = cleaned[p.name]
            bound.append(json.dumps(value, separators=(",", ":")) if p.type == "json" else value)
        return "".join(declares) + text.replace("%", "%%"), tuple(bound)

    # -- what a run should change ------------------------------------------------------------

    def _count(self, write: Write, cleaned: Mapping[str, Any]) -> int:
        if write.minimum is not None:
            return write.minimum
        return write.fixed + (len(cleaned[write.per]) if write.per else 0)

    def expected_changes(self, values: Mapping[str, Any], direction: str) -> dict[str, int]:
        """The expected change in each declared table's row count. An update-only script changes none."""
        if direction not in DIRECTIONS:
            raise CatalogError(f"direction must be one of {', '.join(DIRECTIONS)}")
        cleaned = self._clean(values)
        result: dict[str, int] = {}
        for w in self.writes:
            ops = self.script_ops.get(direction, {}).get(w.table, frozenset())
            sign = 1 if "insert" in ops else -1 if "delete" in ops else 0
            if sign == 0 and w.procedure and direction == "apply":
                sign = 1
            result[w.table] = sign * self._count(w, cleaned)
        return result

    def rows_expected(self, values: Mapping[str, Any]) -> int:
        """Rows the apply script touches in all declared tables, as the change log records it."""
        cleaned = self._clean(values)
        return sum(self._count(w, cleaned) for w in self.writes)

    def procedure_calls(self, values: Mapping[str, Any], direction: str) -> list[tuple[str, tuple[Any, ...]]]:
        """The `EXEC` statements to run after the script, each with its bound values. Procedures run on apply only;
        a rollback script undoes what they made. Names come from the manifest the loader checked."""
        if direction not in DIRECTIONS:
            raise CatalogError(f"direction must be one of {', '.join(DIRECTIONS)}")
        if direction != "apply":
            return []
        cleaned = self._clean(values)
        calls: list[tuple[str, tuple[Any, ...]]] = []
        for call in self.procedures:
            args = call.get("args", {})
            text = f"EXEC dbo.{str(call['name']).upper()}"
            if args:
                text += " " + ", ".join(f"{name} = %s" for name in args)
            bound = tuple(v if isinstance(v, int) else cleaned[v] for v in args.values())
            calls.append((text, bound))
        return calls

    def ddl_steps(self, values: Mapping[str, Any], direction: str) -> list[DdlStep]:
        """The DDL to run after the script: `add_column` steps on apply, `drop_column` steps on rollback."""
        if direction not in DIRECTIONS:
            raise CatalogError(f"direction must be one of {', '.join(DIRECTIONS)}")
        cleaned = self._clean(values)
        wanted = "add_column" if direction == "apply" else "drop_column"
        steps: list[DdlStep] = []
        for raw in self.ddl:
            if raw["kind"] != wanted:
                continue
            if "per" in raw:
                pairs = [(item[raw["column_field"]], item.get(raw.get("type_field", "")))
                         for item in cleaned[raw["per"]]]
            else:
                pairs = [(cleaned[raw["column_param"]], raw.get("type"))]
            for column, kind in pairs:
                if not DDL_COLUMN.fullmatch(str(column)):
                    raise CatalogError(f"{self.id}: column name {column!r} must be letters and digits, starting with "
                                       "a letter, at most 64 characters")
                if wanted == "add_column" and not ADD_COLUMN_TYPE.match(str(kind)):
                    raise CatalogError(f"{self.id}: column type {kind!r} is not a proven custom field type "
                                       "(int or nvarchar(n))")
                steps.append(DdlStep(wanted, str(raw["table"]).upper(), str(column),
                                     kind if wanted == "add_column" else None))
        names = [(s.table, s.column.lower()) for s in steps]
        if len(set(names)) != len(names):
            raise CatalogError(f"{self.id}: a column appears more than once in this call")
        return steps

    def cache_names(self, values: Mapping[str, Any]) -> list[str]:
        """The cache class names to queue, with `[{Param}]` filled from a guid parameter."""
        cleaned = self._clean(values)
        return [re.sub(r"\{([A-Za-z0-9_]+)\}", lambda m: str(cleaned[m.group(1)]), name) for name in self.cache_classes]

    def key_values(self, values: Mapping[str, Any]) -> dict[str, tuple[str, list[Any]]]:
        """Per declared table, its key column and the key values this call creates or removes."""
        cleaned = self._clean(values)
        keys: dict[str, tuple[str, list[Any]]] = {}
        for w in self.writes:
            name, _, json_field = w.key_param.partition(".")
            raw = cleaned[name]
            keys[w.table] = (w.key_column, [item[json_field] for item in raw] if json_field else [raw])
        return keys


@dataclass(frozen=True)
class Catalog:
    root: Path
    version: int
    in_bounds_version: int
    operations: Mapping[str, Operation]

    def get(self, operation_id: str) -> Operation:
        entry = self.operations.get(operation_id)
        if entry is None:
            raise CatalogError(f"no catalog operation {operation_id!r}; list them with the search tool")
        return entry

    def listing(self) -> list[dict[str, Any]]:
        return [op.listing() for op in self.operations.values()]


# --- loading ---------------------------------------------------------------------------------

def load(root: Path | None = None, in_bounds: Path | None = None) -> Catalog:
    root = Path(root or DEFAULT_ROOT)
    bounds = load_in_bounds(Path(in_bounds or DEFAULT_IN_BOUNDS))
    try:
        data = json.loads((root / "manifest.json").read_text())
        raw_entries = list(data["operations"])
        version = int(data.get("version", 1))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise CatalogError(f"cannot read the catalog manifest in {root}: {exc}") from exc
    problems: list[str] = []
    operations: dict[str, Operation] = {}
    for raw in raw_entries:
        entry_id = str(raw.get("id", "")) if isinstance(raw, dict) else ""
        found: list[str] = []
        operation = _entry(root, raw, bounds, found) if isinstance(raw, dict) else None
        if not isinstance(raw, dict):
            found.append("a manifest entry must be an object")
        if entry_id in operations:
            found.append(f"duplicate operation id {entry_id!r}")
        problems.extend(f"{entry_id or '(no id)'}: {p}" for p in found)
        if operation is not None and not found:
            operations[entry_id] = operation
    if problems:
        raise CatalogError("the catalog was refused:\n- " + "\n- ".join(problems))
    return Catalog(root, version, bounds.version, operations)


def _unknown_keys(raw: Mapping[str, Any], allowed: set[str], where: str, problems: list[str]) -> None:
    extra = sorted(set(raw) - allowed)
    if extra:
        problems.append(f"{where} has unknown keys: {', '.join(extra)}")


def _entry(root: Path, raw: dict[str, Any], bounds: InBounds, problems: list[str]) -> Operation | None:
    _unknown_keys(raw, ENTRY_KEYS, "the entry", problems)
    entry_id = raw.get("id")
    if not isinstance(entry_id, str) or not OPERATION_ID.match(entry_id):
        problems.append(f"bad operation id {entry_id!r}: use lowercase letters, digits and hyphens, up to 64")
    kind = raw.get("kind")
    if not isinstance(kind, str) or not KIND.match(kind):
        problems.append(f"bad kind {kind!r}")
    version = raw.get("version")
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        problems.append("version must be a whole number from 1")
    description = raw.get("description")
    if not isinstance(description, str) or not description.strip():
        problems.append("the entry needs a description")
    status = raw.get("status")
    if status not in STATUSES:
        problems.append(f"status must be one of {', '.join(STATUSES)}, not {status!r}")
    reviewer, reviewed_at = raw.get("reviewer"), raw.get("reviewed_at")
    if status == "reviewed" and not (isinstance(reviewer, str) and reviewer.strip()
                                     and isinstance(reviewed_at, str) and DATE.fullmatch(reviewed_at)):
        problems.append("a reviewed entry needs a reviewer and a reviewed_at date (YYYY-MM-DD)")

    params = _parameters(raw.get("parameters", []), problems)
    by_name = {p.name: p for p in params}
    writes = _writes(raw.get("writes", []), by_name, bounds, problems)
    ddl = _ddl(raw.get("ddl", []), by_name, bounds, problems)
    procedures = _procedures(raw.get("procedures", []), by_name, bounds, problems)
    endpoints = _endpoints(root, raw.get("endpoints", []), bounds, problems)
    cache = raw.get("cache_classes", [])
    if not isinstance(cache, list) or not all(isinstance(c, str) and CACHE_CLASS.match(c) for c in cache):
        problems.append("cache_classes must be a list of class names")
        cache = []
    elif not all(_placeholder_ok(c, by_name) for c in cache):
        problems.append("cache_classes may carry only a declared guid parameter, as Class.Name [{Param}]")
        cache = []
    elif cache and CACHE_PROCEDURE not in bounds.procedures:
        problems.append(f"cache_classes need {CACHE_PROCEDURE}, which is not on the in-bounds list")

    role_clear = _role_cache_clear(raw.get("role_cache_clear"), by_name, procedures, bounds, problems)
    apply = _script(root, raw.get("apply"), "apply", problems)
    rollback = _script(root, raw.get("rollback"), "rollback", problems)
    script_ops: dict[str, dict[str, frozenset[str]]] = {}
    used: set[str] = set()
    if not writes and not endpoints:
        problems.append("the entry declares no writes and no endpoints")
    declared = {w.table: w.operations for w in writes}
    seen: set[tuple[str, str]] = set()
    texts = {"apply": _read(apply), "rollback": _read(rollback)}
    checked = True
    for which, text in texts.items():
        if text is None:
            continue
        try:
            analysis = sqlwrite.check_write_script(text, declared, [p.name for p in params])
        except SqlRefused as exc:
            problems.append(f"{which} script: {exc}")
            checked = False
            continue
        used |= {v.lower() for v in analysis.variables}
        ops: dict[str, set[str]] = {}
        for op, table in analysis.writes:
            seen.add((op, table))
            ops.setdefault(table, set()).add(op)
        for table, table_ops in ops.items():
            if {"insert", "delete"} <= table_ops:
                problems.append(f"the {which} script both inserts into and deletes from {table}, so its expected "
                                "change in rows is not defined")
        script_ops[which] = {t: frozenset(o) for t, o in ops.items()}
    if checked and all(text is not None for text in texts.values()):
        _declared_vs_used(writes, seen, problems)
    listed = {str(c.get("name", "")).upper() for c in procedures}
    for w in writes:
        if w.procedure and w.procedure not in listed:
            problems.append(f"write {w.table}: procedure {w.procedure} is not listed in the entry's procedures")
    for proc in procedures:
        used |= {str(v).lower() for v in proc.get("args", {}).values()}
    for step in ddl:
        used.add(str(step.get("column_param", step.get("per", ""))).lower())
    for p in params:
        if p.name.lower() not in used:
            problems.append(f"parameter {p.name} is declared but no script, procedure or DDL step uses it")

    if problems or apply is None or rollback is None:
        return None
    return Operation(
        id=entry_id, version=version, kind=kind, status=status, description=description, parameters=tuple(params),
        writes=tuple(writes), ddl=tuple(ddl), procedures=tuple(procedures), endpoints=tuple(endpoints),
        cache_classes=tuple(cache), apply=apply, rollback=rollback, role_cache_clear=role_clear, reviewer=reviewer,
        reviewed_at=reviewed_at, script_ops=script_ops)


def _role_cache_clear(raw: Any, params: Mapping[str, Parameter], procedures: list[dict[str, Any]], bounds: InBounds,
                      problems: list[str]) -> Mapping[str, Any] | None:
    """The tool queues one role cache clear row per role the role procedure secured (or a void removes)."""
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) != ROLE_CACHE_CLEAR_KEYS:
        problems.append("role_cache_clear must be an object with record_type and module_record_type, and no other key")
        return None
    record_type, module = raw["record_type"], raw["module_record_type"]
    param = params.get(record_type) if isinstance(record_type, str) else None
    if param is None or param.type != "guid":
        problems.append("role_cache_clear: record_type must name a declared guid parameter")
        return None
    if isinstance(module, bool) or not isinstance(module, int):
        problems.append("role_cache_clear: module_record_type must be a whole number")
        return None
    if "insert" not in bounds.tables.get(CLEAR_QUEUE_TABLE, frozenset()):
        problems.append(f"role_cache_clear writes {CLEAR_QUEUE_TABLE}, which is not on the in-bounds list for insert")
    matching = [c for c in procedures if str(c.get("name", "")).upper() == ROLE_PROCEDURE
                and c.get("args", {}).get("@MODULERECORDTYPEID") == module
                and c.get("args", {}).get("@RECORDTYPEID") == record_type]
    if not matching:
        problems.append(f"role_cache_clear needs a call of the role procedure {ROLE_PROCEDURE} with the same module "
                        "record type and record type parameter")
    return dict(raw)


def _placeholder_ok(name: str, params: Mapping[str, Parameter]) -> bool:
    m = CACHE_CLASS.match(name)
    if not m or not m.group(1):
        return True
    p = params.get(m.group(1))
    return p is not None and p.type == "guid"


def _read(script: Script | None) -> str | None:
    if script is None:
        return None
    try:
        return script.path.read_text()
    except OSError:
        return None


def _declared_vs_used(writes: list[Write], seen: set[tuple[str, str]], problems: list[str]) -> None:
    for w in writes:
        used_ops = {op for op, table in seen if table == w.table}
        if not used_ops:
            problems.append(f"table {w.table} is declared but the script never writes it (apply and rollback checked)")
            continue
        for op in w.operations:
            if op not in used_ops:
                problems.append(f"{w.table} declares {op} but the scripts never use it")


def _parameters(raw: Any, problems: list[str]) -> list[Parameter]:
    params: list[Parameter] = []
    if not isinstance(raw, list):
        problems.append("parameters must be a list")
        return params
    names: set[str] = set()
    for p in raw:
        if not isinstance(p, dict):
            problems.append("a parameter must be an object")
            continue
        _unknown_keys(p, PARAM_KEYS, f"parameter {p.get('name')!r}", problems)
        name, kind = p.get("name"), p.get("type")
        if not isinstance(name, str) or not PARAM_NAME.match(name) or name.lower() in names:
            problems.append(f"bad or duplicate parameter name {name!r}")
            continue
        names.add(name.lower())
        if kind not in PARAM_TYPES:
            problems.append(f"parameter {name} has type {kind!r}; use one of {', '.join(PARAM_TYPES)}")
            continue
        max_length = p.get("max_length")
        if kind == "text" and (isinstance(max_length, bool) or not isinstance(max_length, int)
                               or not 1 <= max_length <= 4000):
            problems.append(f"text parameter {name} needs a max_length from 1 to 4000")
            continue
        fields: tuple[tuple[str, str], ...] = ()
        if kind == "json":
            raw_fields = p.get("fields")
            if not isinstance(raw_fields, dict) or not raw_fields or not all(
                    PARAM_NAME.match(str(n)) and t in FIELD_TYPES for n, t in raw_fields.items()):
                problems.append(f"json parameter {name} needs fields, each one of {', '.join(FIELD_TYPES)}")
                continue
            fields = tuple((str(n), str(t)) for n, t in raw_fields.items())
        optional = p.get("optional", False)
        if not isinstance(optional, bool) or (optional and kind != "json"):
            problems.append(f"parameter {name}: optional must be true or false, and only a json list can be optional")
            continue
        params.append(Parameter(name, kind, str(p.get("description", "")), max_length if kind == "text" else None,
                                fields, optional))
    return params


def _key_param_type(ref: str, params: Mapping[str, Parameter]) -> str | None:
    name, _, json_field = ref.partition(".")
    p = params.get(name)
    if p is None:
        return None
    if json_field:
        return dict(p.fields).get(json_field) if p.type == "json" else None
    return p.type if p.type != "json" else None


def _writes(raw: Any, params: Mapping[str, Parameter], bounds: InBounds, problems: list[str]) -> list[Write]:
    writes: list[Write] = []
    if not isinstance(raw, list):
        problems.append("writes must be a list")
        return writes
    seen: set[str] = set()
    for w in raw:
        if not isinstance(w, dict):
            problems.append("a write must be an object")
            continue
        _unknown_keys(w, WRITE_KEYS, f"write {w.get('table')!r}", problems)
        table = str(w.get("table", "")).upper()
        if not TABLE_NAME.match(table) or table in seen:
            problems.append(f"bad or duplicate write table {w.get('table')!r}")
            continue
        seen.add(table)
        ops = w.get("operations")
        if not isinstance(ops, list) or not ops or not all(o in OPERATIONS for o in ops):
            problems.append(f"write {table}: operations must be a list drawn from {', '.join(OPERATIONS)}")
            continue
        allowed = bounds.tables.get(table)
        if allowed is None:
            problems.append(f"write {table}: the table is not on the in-bounds list")
        else:
            for op in ops:
                if op not in allowed:
                    problems.append(f"write {table}: {op} is not allowed by the in-bounds list "
                                    f"(it allows {', '.join(sorted(allowed))})")
        key_column, key_param = w.get("key_column"), w.get("key_param")
        if not isinstance(key_column, str) or not COLUMN_NAME.match(key_column):
            problems.append(f"write {table}: bad key_column {key_column!r}")
        if not isinstance(key_param, str) or _key_param_type(key_param, params) not in ("guid", "int"):
            problems.append(f"write {table}: key_param {key_param!r} must name a guid or int parameter, "
                            "or a guid or int field of a json parameter (Name.field)")
        fixed, per, minimum = _expect(w.get("expect"), params, table, problems)
        procedure = w.get("procedure")
        if procedure is not None and (not isinstance(procedure, str) or not TABLE_NAME.match(procedure.upper())):
            problems.append(f"write {table}: bad procedure {procedure!r}")
            procedure = None
        elif procedure is not None and minimum is None:
            problems.append(f"write {table}: a write by procedure needs expect.min (the count is the procedure's)")
            procedure = None
        writes.append(Write(table, tuple(ops), str(key_column), str(key_param), fixed, per, minimum,
                            procedure.upper() if procedure else None))
    return writes


def _expect(raw: Any, params: Mapping[str, Parameter], table: str,
            problems: list[str]) -> tuple[int, str | None, int | None]:
    if not isinstance(raw, dict) or not raw or set(raw) - EXPECT_KEYS:
        problems.append(f"write {table}: expect must hold fixed and per, or min alone")
        return 0, None, None
    if "min" in raw:
        minimum = raw["min"]
        if len(raw) > 1:
            problems.append(f"write {table}: expect.min cannot be combined with fixed or per")
        if isinstance(minimum, bool) or not isinstance(minimum, int) or minimum < 0:
            problems.append(f"write {table}: expect.min must be a whole number from 0")
            return 0, None, None
        return 0, None, minimum
    fixed = raw.get("fixed", 0)
    per = raw.get("per")
    if isinstance(fixed, bool) or not isinstance(fixed, int) or fixed < 0:
        problems.append(f"write {table}: expect.fixed must be a whole number from 0")
        fixed = 0
    if per is not None and not (isinstance(per, str) and per in params and params[per].type == "json"):
        problems.append(f"write {table}: expect.per must name a json parameter")
        per = None
    return fixed, per, None


def _ddl(raw: Any, params: Mapping[str, Parameter], bounds: InBounds, problems: list[str]) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    if not isinstance(raw, list):
        problems.append("ddl must be a list")
        return steps
    for step in raw:
        if not isinstance(step, dict):
            problems.append("a ddl step must be an object")
            continue
        _unknown_keys(step, DDL_KEYS, "a ddl step", problems)
        kind, table = step.get("kind"), str(step.get("table", "")).upper()
        if kind not in ("add_column", "drop_column"):
            problems.append(f"ddl step kind {kind!r} must be add_column or drop_column")
            continue
        allowed = bounds.add_column_tables if kind == "add_column" else bounds.drop_column_tables
        if table not in allowed:
            problems.append(f"ddl {kind} on {table} is not on the in-bounds list")
        if "per" in step:
            _ddl_list(step, kind, table, params, problems)
            steps.append(step)
            continue
        column = params.get(str(step.get("column_param")))
        if column is None or column.type != "text":
            problems.append(f"ddl {kind} on {table}: column_param must name a text parameter")
        if kind == "add_column" and not ADD_COLUMN_TYPE.match(str(step.get("type", ""))):
            problems.append(f"ddl add_column on {table}: type {step.get('type')!r} is not a proven custom field "
                            "type (int or nvarchar(n))")
        steps.append(step)
    return steps


def _ddl_list(step: dict[str, Any], kind: str, table: str, params: Mapping[str, Parameter],
              problems: list[str]) -> None:
    """A step over a list: `per` names a json parameter whose items hold the column name (and, to add, its type)."""
    listed = params.get(str(step.get("per")))
    if listed is None or listed.type != "json":
        problems.append(f"ddl {kind} on {table}: per must name a json parameter")
        return
    fields = dict(listed.fields)
    needed = [("column_field", "text")] + ([("type_field", "text")] if kind == "add_column" else [])
    for key, want in needed:
        if fields.get(str(step.get(key))) != want:
            problems.append(f"ddl {kind} on {table}: {key} must name a {want} field of {listed.name}")
    if "column_param" in step or "type" in step:
        problems.append(f"ddl {kind} on {table}: a step over a list takes column_field and type_field, "
                        "not column_param or type")


def _procedures(raw: Any, params: Mapping[str, Parameter], bounds: InBounds,
                problems: list[str]) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    if not isinstance(raw, list):
        problems.append("procedures must be a list")
        return calls
    for call in raw:
        if not isinstance(call, dict):
            problems.append("a procedure call must be an object")
            continue
        _unknown_keys(call, PROCEDURE_KEYS, "a procedure call", problems)
        name = str(call.get("name", "")).upper()
        if name not in bounds.procedures:
            problems.append(f"procedure {name} is not on the in-bounds list")
        elif name == CACHE_PROCEDURE:
            problems.append(f"{CACHE_PROCEDURE} is called by the tool for cache_classes; do not list it as a call")
        args = call.get("args", {})
        if not isinstance(args, dict):
            problems.append(f"procedure {name}: args must be an object")
        else:
            for arg, value in args.items():
                if not isinstance(arg, str) or not ARG_NAME.match(arg):
                    problems.append(f"procedure {name}: bad argument name {arg!r}; use @Name")
                constant = isinstance(value, int) and not isinstance(value, bool)
                if not constant and not (isinstance(value, str) and value in params):
                    problems.append(f"procedure {name}: argument {arg} must be a whole-number constant or name a "
                                    "declared parameter")
        calls.append(call)
    return calls


def _endpoints(root: Path, raw: Any, bounds: InBounds, problems: list[str]) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    if not isinstance(raw, list):
        problems.append("endpoints must be a list")
        return calls
    for call in raw:
        if not isinstance(call, dict):
            problems.append("an endpoint must be an object")
            continue
        _unknown_keys(call, ENDPOINT_KEYS, "an endpoint", problems)
        name = str(call.get("call", ""))
        if name not in bounds.endpoints:
            problems.append(f"endpoint {name} is not on the in-bounds list")
        _script(root, {"file": call.get("payload"), "sha256": call.get("sha256")}, f"payload of {name}", problems)
        calls.append(call)
    return calls


def _script(root: Path, raw: Any, what: str, problems: list[str]) -> Script | None:
    if not isinstance(raw, dict):
        problems.append(f"the {what} script is not declared")
        return None
    if what in ("apply", "rollback"):
        _unknown_keys(raw, SCRIPT_KEYS, f"the {what} script", problems)
    file, sha = raw.get("file"), raw.get("sha256")
    if not isinstance(file, str) or not file:
        problems.append(f"the {what} script has no file")
        return None
    base = root.resolve()
    path = (base / file).resolve()
    try:
        path.relative_to(base)
    except ValueError:
        problems.append(f"the {what} script {file} is not inside the catalog folder")
        return None
    if not isinstance(sha, str) or not SHA256.fullmatch(sha):
        problems.append(f"the {what} script {file} needs a sha256 pin (64 lowercase hex characters)")
        return None
    if not path.is_file():
        problems.append(f"the {what} script {file} is missing")
        return None
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        problems.append(f"the {what} script {file} does not match its pinned sha256; a changed script needs a new "
                        "review and a new pin")
    refuses = raw.get("refuses_when", [])
    return Script(path, sha, tuple(str(r) for r in refuses) if isinstance(refuses, Iterable) else ())
