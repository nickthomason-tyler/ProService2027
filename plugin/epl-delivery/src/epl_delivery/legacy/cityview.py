"""The CityView adapter of `legacy-profile` (R3 steps 3 and 4, PLAN.md Phase 8b).

Profiles a CityView database's permit configuration and how much of it was used: permit types, subtypes,
work classes, fees, inspections and the fields of PRPermit and PRSubPermit. `legacy-read` calls `extract(run)`
with its own `run(sql)`, which sends one fixed read through the lexer inside a rolled-back transaction and
returns typed rows. This module never connects, and it builds SQL only from its fixed texts and from column
names the database returns.

    extract(run) -> CityViewExtract    # every read, in the original order; files, prepared data, queries_run
    write_csvs(extract, folder)        # the 11 CSVs, with the original names and CSV dialect
    write_workbook(extract, path)      # Summary, Permit Keys, Issues, then one sheet per file (openpyxl)
    profile_records(extract)           # one plain dict per permit key, for the client profile items

Ported from `SQL-CityView/extract_permit_config.py` (the SQL and logic of files 1 to 11) and
`prepare_workbook.py` (typing, the permit key, the master list, the issues and the control totals). The
workbook checks of `check_export.py` are ported as tests. Not ported: the `.env.local` loader, the sqlcmd
runner and its `-P` password, and the workbook builders, which need a Codex-only tool.

File 12 (`12_custom_field_values.csv`) is left out on purpose. It selected the raw values of free-text custom
(`att*`) fields, which can hold resident names and addresses. No read here selects a value from a PRPermit or
PRSubPermit column: files 10 and 11 only count how many values are populated.

Changes from the original:

- Values arrive typed, and `sqlcmd_text` prints them the way `sqlcmd -W` did: NULL is blank, a bit is 1 or 0,
  a datetime is `YYYY-MM-DD HH:MM:SS.mmm` (rounded to the millisecond), trailing spaces are dropped. A string
  that reads "NULL" stays as it is (the original blanked it), a value with a line break no longer stops the
  run, and long values are not cut at sqlcmd's display width.
- `SET NOCOUNT ON` is not prepended: the caller owns the connection.
- The two probes (`reinspection_fee_column`, `fee_description_from`) read typed rows, so they see the row they
  find. In the original their unnamed column printed an empty header line, which `run` dropped, so the data
  row was skipped as the dashes line and both probes probably always came back empty.
- Each branch of file 2 and file 7 is its own fixed text in `QUERIES`.
- Generated column names are bracketed with `]` doubled (the original did not escape them), and a table with
  no columns sends no usage read (the original would have sent SQL with a trailing comma).
- Some ORDER BY clauses can tie (see `_TIE_KEYS`). The CSVs keep the database's order; the prepared data, the
  workbook and the profile records sort each run of tied rows, so they do not depend on it.
"""

from __future__ import annotations

import collections
import csv
import datetime as dt
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

__all__ = [
    "FILES", "ISSUE_HEADERS", "MASTER_HEADERS", "QUERIES", "CityViewExtract", "Run", "extract", "prepare",
    "profile_records", "sqlcmd_text", "usage_sql", "write_csvs", "write_workbook",
]

Run = Callable[[str], tuple[list[str], list[tuple]]]
"""`run(sql)`: one fixed read, returning (column names, rows of typed values)."""

# (file name, sheet name, record grain). Names and grains from prepare_workbook.py, without file 12.
FILES: tuple[tuple[str, str, str], ...] = (
    ("1_permit_types.csv", "Permit Types", "One configured permit type"),
    ("2_permit_type_subtypes.csv", "Subtypes", "One configured permit type and subtype"),
    ("3_permit_type_workclasses.csv", "Work Classes",
     "One work class and related permit type; blank means unassigned"),
    ("4_permit_type_usage_combos.csv", "Usage Combinations",
     "One observed permit type, work class and subtype combination"),
    ("5_fee_catalog.csv", "Fee Catalog", "One fee code, including codes without permit usage"),
    ("6_permit_type_fees.csv", "Fee Usage", "One observed permit type and fee code"),
    ("7_permit_type_fee_items.csv", "Fee Items", "One observed permit type, fee code and cleaned fee description"),
    ("8_inspection_catalog.csv", "Inspection Catalog", "One inspection code; active or historically used"),
    ("9_permit_type_inspections.csv", "Inspection Usage", "One observed permit type and inspection code"),
    ("10_permit_field_catalog.csv", "Field Catalog", "One database table and field"),
    ("11_permit_type_fields_in_use.csv", "Field Usage", "One permit type, database table and populated field"),
)
_F = [name for name, _, _ in FILES]
MASTER_HEADERS = ["Permit key", "Permit type", "Catalog status", "Portal visibility", "Permit records",
                  "Last permit entered"]
ISSUE_HEADERS = ["Dataset", "Finding", "Code", "Affected rows", "Interpretation"]


# --- fixed SQL ---------------------------------------------------------------------------------------------

def _clean(col: str) -> str:
    return f"REPLACE(REPLACE(CAST({col} AS nvarchar(max)), CHAR(13), ' '), CHAR(10), ' ')"


def _subtypes(reinspection_fee: str) -> str:
    return f"""
SELECT pt.Code AS PermitTypeCode, pt.[Desc] AS PermitTypeDesc, s.Code AS SubTypeCode, s.[Desc] AS SubTypeDesc,
       s.flagActive AS SubTypeActive, pt.flagActive AS PermitTypeActive, s.flagRequiresPlanCheck,
       s.flagAllowPublicPortal, s.SuffixCode, s.flagIsRevisionType, {reinspection_fee},
       {_clean('s.ExtendedDescription')} AS ExtendedDescription,
       ISNULL(u.SubPermitCount, 0) AS SubPermitCount, u.LastUsed
FROM LookupPRTypeSubPermit s
JOIN LookupPRTypePermit pt ON ',' + REPLACE(s.RelatedPermitType, ' ', '') + ',' LIKE '%,' + pt.Code + ',%'
LEFT JOIN (SELECT p.Type PT, sp.Type ST, COUNT(*) SubPermitCount, MAX(sp.dateEntered) LastUsed
           FROM PRSubPermit sp JOIN PRPermit p ON p.RecordID = sp.PRPermitID GROUP BY p.Type, sp.Type) u
       ON u.PT = pt.Code AND u.ST = s.Code
ORDER BY pt.[Desc], s.[Desc]"""


# Fee schedule items in one client's fee Description text ("<schedule> - <item> From: ...").
_FEE_ITEM_FROM = ("LTRIM(RTRIM(REPLACE(REPLACE(CASE WHEN CHARINDEX(' From: ', f.Description) > 0 "
                  "THEN LEFT(f.Description, CHARINDEX(' From: ', f.Description) - 1) ELSE f.Description END, "
                  "CHAR(13), ' '), CHAR(10), ' ')))")
# Databases without that convention: fee descriptions are blank (the fee code is the item) or legacy per-permit
# text "[Legacy Permits] Fees paid (Project: n, Permit: n, Fee: <name>, Paid by: x)". Normalize so rows group by
# fee name instead of exploding into one row per legacy permit.
_D = "CAST(f.Description AS nvarchar(max))"
_FEE_ITEM_WITHOUT_FROM = (
    f"CASE WHEN {_D} IS NULL OR LTRIM(RTRIM({_D})) = '' THEN '(no description)' "
    f"WHEN {_D} LIKE '[[]Legacy Permits]%' AND CHARINDEX('Fee: ', {_D}) > 0 THEN "
    f"'[Legacy Permits] ' + LTRIM(RTRIM(SUBSTRING({_D}, CHARINDEX('Fee: ', {_D}) + 5, "
    f"CHARINDEX(', Paid by', {_D} + ', Paid by', CHARINDEX('Fee: ', {_D})) - CHARINDEX('Fee: ', {_D}) - 5))) "
    f"WHEN {_D} LIKE '[[]Legacy Permits]%' THEN '[Legacy Permits] (unparsed)' "
    f"ELSE LTRIM(RTRIM(REPLACE(REPLACE({_D}, CHAR(13), ' '), CHAR(10), ' '))) END")


def _fee_items(fee_item: str) -> str:
    return f"""
SELECT p.Type AS PermitTypeCode, pt.[Desc] AS PermitTypeDesc, f.Type AS FeeCode,
       {fee_item} AS FeeItemDescription,
       COUNT(*) AS Records, MIN(f.Amount) AS MinAmount, MAX(f.Amount) AS MaxAmount,
       CAST(AVG(f.Amount) AS decimal(12,2)) AS AvgAmount, MAX(f.dateEntered) AS LastUsed
FROM GNFee f
JOIN PRPermit p ON p.RecordID = f.PRPermitID
LEFT JOIN LookupPRTypePermit pt ON pt.Code = p.Type
GROUP BY p.Type, pt.[Desc], f.Type,
         {fee_item}
ORDER BY pt.[Desc], f.Type, Records DESC"""


# The texts are the original's, byte for byte, without the `SET NOCOUNT ON; ` prefix. A trailing backslash
# continues a line longer than the lint limit without changing the text.
QUERIES = MappingProxyType({
    "permit_types": f"""
SELECT p.Code AS PermitTypeCode, p.[Desc] AS PermitTypeDesc, p.flagActive AS Active,
       p.flagAllowPublicPortal AS AllowPublicPortal, p.PortalVisibility, p.PortalAllowScheduling,
       p.DefaultWorkClass, p.DefaultConstructionType, p.DefaultInspector, p.DefaultDepartment,
       p.DefaultOccupancyCode, p.DefaultBuildingUse, p.FlagAlarmPermitType, p.FlagBackflowPermitType,
       p.FlagSepticPermit, p.DateEntered, p.DateModified,
       {_clean('p.ExtendedDescription')} AS ExtendedDescription,
       ISNULL(u.PermitCount, 0) AS PermitCount, u.FirstPermitEntered, u.LastPermitEntered
FROM LookupPRTypePermit p
LEFT JOIN (SELECT Type, COUNT(*) PermitCount, MIN(dateEntered) FirstPermitEntered,
                  MAX(dateEntered) LastPermitEntered FROM PRPermit GROUP BY Type) u ON u.Type = p.Code
ORDER BY p.[Desc]""",
    # attReInspectionFee is a custom column one CityView client added; not present in every database.
    "reinspection_fee_column": ("SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'LookupPRTypeSubPermit' "
                                "AND COLUMN_NAME = 'attReInspectionFee'"),
    "permit_type_subtypes": _subtypes("s.attReInspectionFee"),
    "permit_type_subtypes_without_reinspection_fee": _subtypes("CAST(NULL AS varchar(1)) AS attReInspectionFee"),
    "permit_type_workclasses": """
SELECT ISNULL(pt.Code, '') AS PermitTypeCode, ISNULL(pt.[Desc], '(not assigned to a permit type)') AS PermitTypeDesc,
       w.Code AS WorkClassCode, w.[Desc] AS WorkClassDesc, w.flagActive AS WorkClassActive,
       pt.flagActive AS PermitTypeActive, w.flagAllowPublicPortal, w.RelatedPermitType AS RawRelatedPermitTypes,
       ISNULL(u.PermitCount, 0) AS PermitCount, u.LastUsed
FROM LookupPRClassWork w
LEFT JOIN LookupPRTypePermit pt ON ',' + REPLACE(ISNULL(w.RelatedPermitType, ''), ' ', '') + ',' \
LIKE '%,' + pt.Code + ',%'
LEFT JOIN (SELECT Type PT, WorkClass WC, COUNT(*) PermitCount, MAX(dateEntered) LastUsed
           FROM PRPermit GROUP BY Type, WorkClass) u ON u.PT = pt.Code AND u.WC = w.Code
ORDER BY PermitTypeDesc, w.[Desc]""",
    # Actual combinations seen in real permits (catches combinations not in the configuration).
    "permit_type_usage_combos": """
SELECT p.Type AS PermitTypeCode, pt.[Desc] AS PermitTypeDesc, p.WorkClass AS WorkClassCode, w.[Desc] AS WorkClassDesc,
       sp.Type AS SubTypeCode, s.[Desc] AS SubTypeDesc, COUNT(DISTINCT p.RecordID) AS Permits,
       MIN(p.dateEntered) AS FirstEntered, MAX(p.dateEntered) AS LastEntered
FROM PRPermit p
LEFT JOIN PRSubPermit sp ON sp.PRPermitID = p.RecordID
LEFT JOIN LookupPRTypePermit pt ON pt.Code = p.Type
LEFT JOIN LookupPRClassWork w ON w.Code = p.WorkClass
LEFT JOIN LookupPRTypeSubPermit s ON s.Code = sp.Type
GROUP BY p.Type, pt.[Desc], p.WorkClass, w.[Desc], sp.Type, s.[Desc]
ORDER BY pt.[Desc], w.[Desc], s.[Desc]""",
    "fee_catalog": f"""
SELECT l.Code AS FeeCode, l.[Desc] AS FeeDesc, l.flagActive AS Active, l.flagPayable, l.FlagPayableOnWeb,
       l.PortalVisibility, l.TypeFilter, l.PrimaryUsePreBuilt, l.FeeDepositItem, l.FeeDepositType,
       l.FlagDisallowPartialPayments, l.[Order],
       {_clean('l.UseCalculation')} AS CalculationExpression,
       {_clean('l.ExtendedDesc')} AS ExtendedDesc, l.DateEntered, l.DateModified,
       ISNULL(u.PermitFeeRecords, 0) AS PermitFeeRecords, u.LastUsed
FROM LookupGNFee l
LEFT JOIN (SELECT f.Type, COUNT(*) PermitFeeRecords, MAX(f.dateEntered) LastUsed
           FROM GNFee f WHERE f.PRPermitID IS NOT NULL GROUP BY f.Type) u ON u.Type = l.Code
ORDER BY l.[Order], l.[Desc]""",
    "permit_type_fees": """
SELECT p.Type AS PermitTypeCode, pt.[Desc] AS PermitTypeDesc, f.Type AS FeeCode, l.[Desc] AS FeeDesc,
       COUNT(*) AS FeeRecords, COUNT(DISTINCT p.RecordID) AS Permits,
       MIN(f.Amount) AS MinAmount, MAX(f.Amount) AS MaxAmount, CAST(AVG(f.Amount) AS decimal(12,2)) AS AvgAmount,
       SUM(f.Amount) AS TotalAmount, MIN(f.dateEntered) AS FirstUsed, MAX(f.dateEntered) AS LastUsed
FROM GNFee f
JOIN PRPermit p ON p.RecordID = f.PRPermitID
LEFT JOIN LookupPRTypePermit pt ON pt.Code = p.Type
LEFT JOIN LookupGNFee l ON l.Code = f.Type
GROUP BY p.Type, pt.[Desc], f.Type, l.[Desc]
ORDER BY pt.[Desc], f.Type""",
    "fee_description_from": "SELECT TOP 1 1 FROM GNFee WHERE Description LIKE '% From: %'",
    "permit_type_fee_items": _fee_items(_FEE_ITEM_FROM),
    "permit_type_fee_items_without_from": _fee_items(_FEE_ITEM_WITHOUT_FROM),
    "inspection_catalog": f"""
SELECT t.Code AS InspectionCode, t.[Desc] AS InspectionDesc, t.flagActive AS Active, t.ResponsibleDepartment,
       t.ResourceGroup, t.Duration, t.DefaultDaysOperator, t.DefaultDaysDue, t.DefaultAssignedTo,
       t.PortalVisibility, t.PortalAllowScheduling, t.PortalSchedulingBufferMinutes, t.PortalSchedulingCutoffTime,
       t.PortalSchedulingCutOffDays, t.flagWorkloadReport, t.BinderName, t.SheetName, t.Category,
       {_clean('t.ExtendedDescription')} AS ExtendedDescription, t.DateEntered, t.DateModified,
       ISNULL(u.PermitInspections, 0) AS PermitInspections, u.LastUsed
FROM LookupGNActivityType t
LEFT JOIN (SELECT Activity, COUNT(*) PermitInspections, MAX(dateEntered) LastUsed
           FROM GNActivities WHERE PRPermitID IS NOT NULL GROUP BY Activity) u ON u.Activity = t.Code
WHERE t.SystemType = '3' AND (t.flagActive = 1 OR u.PermitInspections > 0)
ORDER BY t.[Desc]""",
    "permit_type_inspections": """
SELECT p.Type AS PermitTypeCode, pt.[Desc] AS PermitTypeDesc, a.Activity AS InspectionCode, t.[Desc] AS InspectionDesc,
       t.flagActive AS InspectionTypeActive, COUNT(*) AS Inspections, COUNT(DISTINCT p.RecordID) AS Permits,
       MIN(a.dateEntered) AS FirstUsed, MAX(a.dateEntered) AS LastUsed
FROM GNActivities a
JOIN LookupGNActivityType t ON t.Code = a.Activity AND t.SystemType = '3'
JOIN PRPermit p ON p.RecordID = a.PRPermitID
LEFT JOIN LookupPRTypePermit pt ON pt.Code = p.Type
GROUP BY p.Type, pt.[Desc], a.Activity, t.[Desc], t.flagActive
ORDER BY pt.[Desc], t.[Desc]""",
    # Column names only. The original's file 12 also read the values of the text att* columns; that read is gone.
    "permit_field_columns": """
SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE, ISNULL(CAST(CHARACTER_MAXIMUM_LENGTH AS varchar(10)), '') AS Len,
       ORDINAL_POSITION
FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME IN ('PRPermit', 'PRSubPermit') ORDER BY TABLE_NAME, \
ORDINAL_POSITION""",
    "permit_type_names": "SELECT Code, [Desc] FROM LookupPRTypePermit",
})

_FIELD_TABLES = {
    "PRPermit": ("x.Type", "FROM PRPermit x"),
    "PRSubPermit": ("pp.Type", "FROM PRSubPermit x JOIN PRPermit pp ON pp.RecordID = x.PRPermitID"),
}
_SKIP_COLUMNS = {"_TimeStamp", "CV_INSERT_IDENTITY"}


def _bracket(name: str) -> str:
    return "[" + name.replace("]", "]]") + "]"


def usage_sql(table: str, columns: Iterable[str]) -> str:
    """The read behind files 10 and 11: per permit type, the record count and, for each column, how many
    records hold a value other than NULL, blank or '0'. `columns` are names the database returned."""
    if table not in _FIELD_TABLES:
        raise ValueError(f"usage reads are built for PRPermit and PRSubPermit only, not {table!r}")
    ptype, from_clause = _FIELD_TABLES[table]
    exprs = ",\n  ".join(
        f"SUM(CASE WHEN x.{q} IS NOT NULL AND LTRIM(RTRIM(CAST(x.{q} AS nvarchar(4000)))) NOT IN ('', '0') "
        f"THEN 1 ELSE 0 END) AS [c{i}]" for i, q in enumerate(_bracket(c) for c in columns))
    return f"SELECT {ptype} AS PT, COUNT(*) AS Total,\n  {exprs}\n{from_clause}\nGROUP BY {ptype}"


# --- extract -----------------------------------------------------------------------------------------------

def sqlcmd_text(value: Any) -> str:
    """A typed value as `sqlcmd -W` printed it, and as the original wrote it to its CSVs."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, dt.datetime):
        # SQL Server datetime counts 1/300 s; drivers return microseconds, sqlcmd shows rounded milliseconds.
        rounded = value + dt.timedelta(microseconds=500)
        return f"{rounded:%Y-%m-%d %H:%M:%S}.{rounded.microsecond // 1000:03d}"
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, str):
        return value.rstrip(" ")
    return str(value)


@dataclass(frozen=True)
class CityViewExtract:
    files: dict[str, tuple[list[str], list[list[str]]]]
    """File name -> (header, rows as sqlcmd printed them), files 1 to 11 in order, rows in the database's order."""
    prepared: dict[str, Any]
    """prepare_workbook.py's output: `data` (one dict per file), `master`, `issues` and `control`."""
    queries_run: list[str]
    """Every SQL text sent to `run`, in order."""


def extract(run: Run) -> CityViewExtract:
    """Run every read, in the original's order and with its logic, and prepare the result."""
    queries_run: list[str] = []
    files: dict[str, tuple[list[str], list[list[str]]]] = {}

    def read(sql: str) -> tuple[list[str], list[list[str]]]:
        queries_run.append(sql)
        columns, rows = run(sql)
        header = [str(c) for c in columns]
        out = []
        for row in rows:
            if len(row) != len(header):
                raise ValueError(f"column mismatch ({len(row)} vs {len(header)}) in a CityView read")
            out.append([sqlcmd_text(v) for v in row])
        return header, out

    def export(name: str, query: str) -> None:
        files[name] = read(QUERIES[query])

    # Permit types, subtypes, work classes and the combinations seen in real permits.
    export(_F[0], "permit_types")
    _, has_reinspection_fee = read(QUERIES["reinspection_fee_column"])
    export(_F[1], "permit_type_subtypes" if has_reinspection_fee else "permit_type_subtypes_without_reinspection_fee")
    export(_F[2], "permit_type_workclasses")
    export(_F[3], "permit_type_usage_combos")
    # Fees.
    export(_F[4], "fee_catalog")
    export(_F[5], "permit_type_fees")
    _, has_from = read(QUERIES["fee_description_from"])
    export(_F[6], "permit_type_fee_items" if has_from else "permit_type_fee_items_without_from")
    # Inspections.
    export(_F[7], "inspection_catalog")
    export(_F[8], "permit_type_inspections")

    # Custom fields and details: per-table usage by permit type.
    _, cols = read(QUERIES["permit_field_columns"])
    cols = [c for c in cols if c[1] not in _SKIP_COLUMNS]
    usage: dict[tuple[str, str], dict[str, int]] = {}  # (table, column) -> {permit type: populated}
    totals: dict[tuple[str, str], int] = {}  # (table, permit type) -> total records
    for table in _FIELD_TABLES:
        tcols = [c for c in cols if c[0] == table]
        if not tcols:
            continue
        _, rows = read(usage_sql(table, [c[1] for c in tcols]))
        for r in rows:
            pt, total = r[0], int(r[1])
            # NULL and '' types both print as blank, so accumulate rather than overwrite.
            totals[(table, pt)] = totals.get((table, pt), 0) + total
            for i, c in enumerate(tcols):
                u = usage.setdefault((table, c[1]), {})
                u[pt] = u.get(pt, 0) + int(r[2 + i])
    _, ptn = read(QUERIES["permit_type_names"])
    ptname = {r[0]: r[1] for r in ptn}

    # 10: field catalog.
    cat_rows = []
    for table, col, dtype, ln, _pos in cols:
        u = usage.get((table, col), {})
        populated = sum(u.values())
        all_total = sum(v for (t, _), v in totals.items() if t == table)
        types_used = sum(1 for v in u.values() if v > 0)
        cat_rows.append([table, col, "Custom (att*)" if col.startswith("att") else "Standard", dtype, ln,
                         populated, all_total, f"{(100 * populated / all_total):.1f}" if all_total else "0",
                         types_used])
    files[_F[9]] = (["Table", "Field", "FieldKind", "DataType", "MaxLength", "PopulatedRecords", "TotalRecords",
                     "PctPopulated", "PermitTypesUsingField"], [[str(v) for v in r] for r in cat_rows])

    # 11: custom and detail fields by permit type (long format, populated only).
    by_type = []
    for (table, col), u in usage.items():
        for pt, n in sorted(u.items(), key=lambda kv: ptname.get(kv[0], kv[0])):
            if n > 0:
                tot = totals[(table, pt)]
                by_type.append([ptname.get(pt, ""), pt, table, col,
                                "Custom (att*)" if col.startswith("att") else "Standard", n, tot,
                                f"{100 * n / tot:.1f}"])
    by_type.sort(key=lambda r: (r[0], r[2], r[3]))
    files[_F[10]] = (["PermitTypeDesc", "PermitTypeCode", "Table", "Field", "FieldKind", "PopulatedRecords",
                      "TotalRecords", "PctPopulated"], [[str(v) for v in r] for r in by_type])

    return CityViewExtract(files=files, prepared=prepare(files), queries_run=queries_run)


# --- prepare (prepare_workbook.py) -------------------------------------------------------------------------

# Known defect of the original, kept: these ORDER BY columns can tie (two types sharing a description, NULL
# descriptions of types absent from the catalog, two fee items with the same record count), and tied rows come
# back in any order. File 11 is sorted in Python and ties the same way. `_settle_ties` sorts each run of
# adjacent rows that are equal on these columns, compared case-insensitively as the database collation does.
_TIE_KEYS = {
    _F[0]: ("PermitTypeDesc",),
    _F[1]: ("PermitTypeDesc", "SubTypeDesc"),
    _F[2]: ("PermitTypeDesc", "WorkClassDesc"),
    _F[3]: ("PermitTypeDesc", "WorkClassDesc", "SubTypeDesc"),
    _F[4]: ("Order", "FeeDesc"),
    _F[5]: ("PermitTypeDesc", "FeeCode"),
    _F[6]: ("PermitTypeDesc", "FeeCode", "Records"),
    _F[7]: ("InspectionDesc",),
    _F[8]: ("PermitTypeDesc", "InspectionDesc"),
    _F[10]: ("PermitTypeDesc", "Table", "Field"),
}

_NUMERIC = {
    "Active", "AllowPublicPortal", "SubTypeActive", "PermitTypeActive", "WorkClassActive", "InspectionTypeActive",
    "PermitCount", "SubPermitCount", "Permits", "FeeRecords", "Records", "Inspections", "PermitFeeRecords",
    "PermitInspections", "PopulatedRecords", "TotalRecords", "PctPopulated", "PermitTypesUsingField", "MinAmount",
    "MaxAmount", "AvgAmount", "TotalAmount", "MaxLength", "Duration", "DefaultDaysDue",
    "PortalSchedulingBufferMinutes", "PortalSchedulingCutOffDays", "Order",
}
_NOTE_DUPLICATE = "Retained without deduplication."
_NOTE_ABSENT = "Retained under its own permit key; unassigned work classes can be intentional."
_NOTE_CODE = "Historical usage retained; confirm mapping before implementation."
# (usage file index, code column, catalog file index): fee and inspection codes checked against their catalog.
_CODE_CHECKS = ((5, "FeeCode", 4), (8, "InspectionCode", 7))


def _settle_ties(name: str, header: list[str], rows: list[list[str]]) -> list[list[str]]:
    keys = _TIE_KEYS.get(name)
    if not keys:
        return [list(r) for r in rows]
    idx = [header.index(k) for k in keys]
    out: list[list[str]] = []
    group: list[list[str]] = []
    last: tuple[str, ...] | None = None
    for row in rows:
        key = tuple(row[i].casefold() for i in idx)
        if group and key != last:
            out.extend(sorted(group))
            group = []
        group.append(list(row))
        last = key
    out.extend(sorted(group))
    return out


def _typed(header: list[str], row: list[str]) -> list[Any]:
    vals: list[Any] = []
    for h, v in zip(header, row, strict=True):
        if v and (h in _NUMERIC or h.lower().startswith("flag")):
            try:
                v = float(v) if "." in v else int(v)
            except ValueError:
                pass
        if h == "PctPopulated" and isinstance(v, (int, float)):
            v /= 100
        vals.append(v if v != "" else None)
    return vals


def prepare(files: dict[str, tuple[list[str], list[list[str]]]]) -> dict[str, Any]:
    """prepare_workbook.py for files 1 to 11: typed rows with a permit key, the master list, the issues and the
    control totals. Tied rows are settled first, so the result does not depend on the database's tie order."""
    data = []
    for i, (name, sheet, grain) in enumerate(FILES, 1):
        header, rows = files[name]
        typed = [_typed(header, r) for r in _settle_ties(name, header, rows)]
        data.append({"id": i, "name": sheet, "file": name, "headers": list(header), "rows": typed, "grain": grain})

    catalog = {r[0]: r for r in data[0]["rows"]}
    codes = set(catalog)
    for d in data:
        if "PermitTypeCode" in d["headers"]:
            k = d["headers"].index("PermitTypeCode")
            codes.update(r[k] for r in d["rows"])
            d["headers"] = d["headers"] + ["PermitKey"]
            for r in d["rows"]:
                r.append(r[k] or "(blank)")

    h1 = data[0]["headers"]
    i_desc, i_active, i_portal, i_count, i_last = (
        h1.index(h) for h in ("PermitTypeDesc", "Active", "PortalVisibility", "PermitCount", "LastPermitEntered"))
    fields = data[10]
    f_code, f_table, f_total = (fields["headers"].index(h) for h in ("PermitTypeCode", "Table", "TotalRecords"))

    def total(code: str | None) -> int:
        if code in catalog:
            return catalog[code][i_count]
        # Types absent from the catalog: the PRPermit denominator in the field usage file.
        return max([r[f_total] for r in fields["rows"] if r[f_code] == code and r[f_table] == "PRPermit"] or [0])

    master = []
    for code in sorted(codes, key=lambda c: (-total(c), str(c))):
        p = catalog.get(code)
        if p:
            master.append([code or "(blank)", p[i_desc], "Active" if p[i_active] == 1 else "Inactive",
                           p[i_portal] or "Not specified", total(code), p[i_last]])
        else:
            master.append([code or "(blank)",
                           "Missing permit type code" if code is None else "Not in permit type catalog",
                           "Not in catalog", "Not available", total(code), None])

    issues = []
    for d in data:
        hs = d["headers"]
        counts = collections.Counter(tuple(r[:len(hs) - ("PermitKey" in hs)]) for r in d["rows"])
        for r, n in counts.items():
            if n > 1:
                issues.append([d["name"], "Duplicate source row", str(r[:3]), n, _NOTE_DUPLICATE])
        if "PermitTypeCode" in hs:
            k = hs.index("PermitTypeCode")
            bad = collections.Counter(r[k] for r in d["rows"] if r[k] not in catalog)
            for key, n in bad.items():
                issues.append([d["name"], "Permit type absent from catalog", key or "(blank)", n, _NOTE_ABSENT])
    for idx, field, cat in _CODE_CHECKS:
        d = data[idx]
        k = d["headers"].index(field)
        valid = {r[0] for r in data[cat]["rows"]}
        for key, n in collections.Counter(r[k] for r in d["rows"] if r[k] not in valid).items():
            issues.append([d["name"], field + " absent from catalog", key or "(blank)", n, _NOTE_CODE])

    fee_records = data[5]["headers"].index("FeeRecords")
    inspections = data[8]["headers"].index("Inspections")
    control = {
        "rows": sum(len(d["rows"]) for d in data),
        "permits": sum(m[4] for m in master),
        "fees": sum(r[fee_records] for r in data[5]["rows"]),
        "inspections": sum(r[inspections] for r in data[8]["rows"]),
    }
    return {"data": data, "master": master, "issues": issues, "control": control}


# --- outputs -----------------------------------------------------------------------------------------------

def write_csvs(extract: CityViewExtract, folder: Path) -> list[Path]:
    """The 11 CSVs with the original names and dialect (utf-8 with a BOM, csv.writer defaults)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, (header, rows) in extract.files.items():
        path = folder / name
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
        paths.append(path)
    return paths


_BOLD = Font(bold=True)
_CONTROL_LABELS = (("rows", "Source rows"), ("permits", "Permit records"), ("fees", "Fee records"),
                   ("inspections", "Inspection records"))


def _as_datetime(text: str) -> dt.datetime | None:
    """A printed datetime, recognized as check_export.py recognizes one, that Excel can hold."""
    if not (len(text) > 20 and text[4:5] == "-" and text[10:11] == " "):
        return None
    try:
        when = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    return when if when.tzinfo is None and when.year >= 1900 else None


def _put(ws, row: int, column: int, value: Any, header: str = "") -> None:
    cell = ws.cell(row=row, column=column)
    if isinstance(value, str):
        text = ILLEGAL_CHARACTERS_RE.sub("", value)
        when = _as_datetime(text)
        if when is not None:
            cell.value = when
            cell.number_format = "yyyy-mm-dd hh:mm:ss.000"
        else:
            cell.value = text
            cell.data_type = "s"  # text stays text, even when it starts with "=" (no formulas)
    elif value is not None:
        cell.value = value
        if header == "PctPopulated":
            cell.number_format = "0.0%"


def _table(ws, start: int, headers: list[str], rows: list[list[Any]]) -> None:
    for j, h in enumerate(headers, 1):
        ws.cell(row=start, column=j, value=h).font = _BOLD
    for r, row in enumerate(rows, start + 1):
        for j, v in enumerate(row, 1):
            _put(ws, r, j, v, headers[j - 1] if j <= len(headers) else "")


def _sheet(wb: Workbook, title: str, headers: list[str], rows: list[list[Any]]) -> None:
    ws = wb.create_sheet(title)
    _table(ws, 1, headers, rows)
    ws.freeze_panes = "A2"
    for j, h in enumerate(headers, 1):
        ws.column_dimensions[get_column_letter(j)].width = min(60, max(12, len(h) + 4))


def write_workbook(extract: CityViewExtract, path: Path) -> Path:
    """Summary (control totals and one row per file), Permit Keys (the master list), Issues, then one sheet per
    file with its header and rows typed as prepare_workbook.py types them, and printed datetimes as dates."""
    prepared = extract.prepared
    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    control = [[label, prepared["control"][key]] for key, label in _CONTROL_LABELS]
    control += [["Permit keys", len(prepared["master"])], ["Issues", len(prepared["issues"])]]
    _table(summary, 1, ["Control total", "Value"], control)
    _table(summary, len(control) + 3, ["Dataset", "Source file", "Record grain", "Rows"],
           [[d["name"], d["file"], d["grain"], len(d["rows"])] for d in prepared["data"]])
    summary.freeze_panes = "A2"
    for letter, width in zip("ABCD", (24, 34, 64, 10), strict=True):
        summary.column_dimensions[letter].width = width
    _sheet(wb, "Permit Keys", MASTER_HEADERS, prepared["master"])
    _sheet(wb, "Issues", ISSUE_HEADERS, prepared["issues"])
    for d in prepared["data"]:
        _sheet(wb, d["name"], d["headers"], d["rows"])
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


# --- profile records ---------------------------------------------------------------------------------------

def _text(value: str) -> str | None:
    return value if value != "" else None


def _int(value: str) -> int | None:
    return int(value) if value != "" else None


def _flag(value: str) -> bool | None:
    return None if value == "" else value != "0"


def _iso(value: str) -> str | None:
    if value == "":
        return None
    try:
        return dt.datetime.fromisoformat(value).isoformat(timespec="milliseconds")
    except ValueError:
        return value


def _sorted(items: list[dict[str, Any]], *fields: str) -> list[dict[str, Any]]:
    def key(d: dict[str, Any]) -> tuple:
        return tuple("" if d[f] is None else str(d[f]) for f in fields), json.dumps(d, sort_keys=True)
    return sorted(items, key=key)


def _issues_by_key(prepared: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """prepare_workbook.py's issue rules, counted within each permit key. Duplicate rows and permit types absent
    from the catalog match the workbook's issues; a fee or inspection code absent from its catalog is counted
    per permit key here, and across all keys in the workbook."""
    data = prepared["data"]
    catalog = {r[0] for r in data[0]["rows"]}
    found: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)

    def add(key: str, dataset: str, finding: str, code: str, n: int, note: str) -> None:
        found[key].append({"dataset": dataset, "finding": finding, "code": code, "affected_rows": n,
                           "interpretation": note})

    for d in data:
        if "PermitKey" not in d["headers"]:
            continue
        k = d["headers"].index("PermitTypeCode")
        for r, n in collections.Counter(tuple(r[:-1]) for r in d["rows"]).items():
            if n > 1:
                add(r[k] or "(blank)", d["name"], "Duplicate source row", str(r[:3]), n, _NOTE_DUPLICATE)
        for key, n in collections.Counter(r[-1] for r in d["rows"] if r[k] not in catalog).items():
            add(key, d["name"], "Permit type absent from catalog", key, n, _NOTE_ABSENT)
    for idx, field, cat in _CODE_CHECKS:
        d = data[idx]
        k = d["headers"].index(field)
        valid = {r[0] for r in data[cat]["rows"]}
        for (key, code), n in collections.Counter((r[-1], r[k]) for r in d["rows"] if r[k] not in valid).items():
            add(key, d["name"], field + " absent from catalog", code or "(blank)", n, _NOTE_CODE)
    order = {sheet: i for i, (_, sheet, _) in enumerate(FILES)}
    return {key: sorted(items, key=lambda i: (order[i["dataset"]], i["finding"], i["code"],
                                              json.dumps(i, sort_keys=True)))
            for key, items in found.items()}


def profile_records(extract: CityViewExtract) -> list[dict[str, Any]]:
    """One plain dict per permit key, in master list order (permit records, most first, then code). Lists come
    from files 2, 3, 6, 9 and 11 and the issues for that key, each sorted by code (fields by table and field).
    Dates are ISO strings, amounts are the database's decimal text, counts are integers."""
    prepared = extract.prepared
    rows: dict[str, list[dict[str, str]]] = {}
    for name, (header, body) in extract.files.items():
        rows[name] = [dict(zip(header, r, strict=True)) for r in _settle_ties(name, header, body)]

    def by_key(name: str) -> dict[str, list[dict[str, str]]]:
        grouped: dict[str, list[dict[str, str]]] = collections.defaultdict(list)
        for r in rows[name]:
            grouped[r["PermitTypeCode"] or "(blank)"].append(r)
        return grouped

    catalog = {r["PermitTypeCode"]: r for r in rows[_F[0]]}
    fee_codes = {r["FeeCode"] for r in rows[_F[4]]}
    inspection_codes = {r["InspectionCode"] for r in rows[_F[7]]}
    subtypes, work_classes, combos = by_key(_F[1]), by_key(_F[2]), by_key(_F[3])
    fees, inspections, fields = by_key(_F[5]), by_key(_F[8]), by_key(_F[10])
    issues = _issues_by_key(prepared)

    records = []
    for key, name, status, _portal, count, _last in prepared["master"]:
        p = catalog.get(key) if status != "Not in catalog" else None
        if p is not None:
            first, last = _iso(p["FirstPermitEntered"]), _iso(p["LastPermitEntered"])
        else:  # not in the catalog: first and last use from the combinations seen in real permits
            firsts = [r["FirstEntered"] for r in combos.get(key, []) if r["FirstEntered"]]
            lasts = [r["LastEntered"] for r in combos.get(key, []) if r["LastEntered"]]
            first, last = _iso(min(firsts, default="")), _iso(max(lasts, default=""))
        records.append({
            "code": key,
            "name": name or key,
            "catalog_status": status,
            "permit_count": count,
            "first_entered": first,
            "last_entered": last,
            "subtypes": _sorted([{
                "code": _text(r["SubTypeCode"]), "name": _text(r["SubTypeDesc"]), "active": _flag(r["SubTypeActive"]),
                "sub_permit_count": _int(r["SubPermitCount"]), "last_used": _iso(r["LastUsed"]),
            } for r in subtypes.get(key, [])], "code", "name"),
            "work_classes": _sorted([{
                "code": _text(r["WorkClassCode"]), "name": _text(r["WorkClassDesc"]),
                "active": _flag(r["WorkClassActive"]), "permit_count": _int(r["PermitCount"]),
                "last_used": _iso(r["LastUsed"]),
            } for r in work_classes.get(key, [])], "code", "name"),
            "fees": _sorted([{
                "code": _text(r["FeeCode"]), "name": _text(r["FeeDesc"]), "in_catalog": r["FeeCode"] in fee_codes,
                "fee_records": _int(r["FeeRecords"]), "permits": _int(r["Permits"]),
                "min_amount": _text(r["MinAmount"]), "max_amount": _text(r["MaxAmount"]),
                "avg_amount": _text(r["AvgAmount"]), "total_amount": _text(r["TotalAmount"]),
                "first_used": _iso(r["FirstUsed"]), "last_used": _iso(r["LastUsed"]),
            } for r in fees.get(key, [])], "code", "name"),
            "inspections": _sorted([{
                "code": _text(r["InspectionCode"]), "name": _text(r["InspectionDesc"]),
                "active": _flag(r["InspectionTypeActive"]), "in_catalog": r["InspectionCode"] in inspection_codes,
                "inspections": _int(r["Inspections"]), "permits": _int(r["Permits"]),
                "first_used": _iso(r["FirstUsed"]), "last_used": _iso(r["LastUsed"]),
            } for r in inspections.get(key, [])], "code", "name"),
            "fields_in_use": _sorted([{
                "table": r["Table"], "field": r["Field"], "kind": r["FieldKind"],
                "populated_records": _int(r["PopulatedRecords"]), "total_records": _int(r["TotalRecords"]),
                "pct_populated": float(r["PctPopulated"]),
            } for r in fields.get(key, [])], "table", "field"),
            "issues": issues.get(key, []),
        })
    return records
