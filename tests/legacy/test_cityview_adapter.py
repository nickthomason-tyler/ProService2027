"""Phase 8b (R3 step 4): the CityView `legacy-profile` adapter (epl_delivery.legacy.cityview).

A scripted fake `run` answers each read from tests/fixtures/cityview/database.json, a synthetic CityView
database for Example County. The expected files 10 and 11, master list, issues and control totals below are
computed by hand from the base data described in that fixture. The workbook checks port `check_export.py`
(every data cell of the workbook against the prepared data), reading the workbook back with openpyxl.
"""

from __future__ import annotations

import copy
import csv
import datetime as dt
import decimal
import json
import math
import re
import zipfile
from pathlib import Path

import pytest
from epl_delivery.guard import sqllex
from epl_delivery.guard.sqllex import check_read_only
from epl_delivery.legacy import cityview
from openpyxl import load_workbook

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "cityview"
EXPECTED = FIXTURES / "expected"
FILE_NAMES = [
    "1_permit_types.csv", "2_permit_type_subtypes.csv", "3_permit_type_workclasses.csv",
    "4_permit_type_usage_combos.csv", "5_fee_catalog.csv", "6_permit_type_fees.csv", "7_permit_type_fee_items.csv",
    "8_inspection_catalog.csv", "9_permit_type_inspections.csv", "10_permit_field_catalog.csv",
    "11_permit_type_fields_in_use.csv",
]
SHEETS = ["Permit Types", "Subtypes", "Work Classes", "Usage Combinations", "Fee Catalog", "Fee Usage", "Fee Items",
          "Inspection Catalog", "Inspection Usage", "Field Catalog", "Field Usage"]
# The custom (att*) columns of PRPermit and PRSubPermit in the fixture. Their values must never be selected.
CUSTOM_COLUMNS = ["attValuation", "attOccupantLoad", "attZone]Code", "attSquareFeet", "attInspectionNotes"]

# A branch's other SQL text reads the same scripted result set unless a test overrides it.
SAME_RESULTS = {
    "permit_type_subtypes_without_reinspection_fee": "permit_type_subtypes",
    "permit_type_fee_items_without_from": "permit_type_fee_items",
}


def _decode(value):
    if isinstance(value, dict):
        (tag, text), = value.items()
        return {"dt": dt.datetime.fromisoformat, "dec": decimal.Decimal}[tag](text)
    return value


def load_results() -> dict[str, tuple[list[str], list[tuple]]]:
    raw = json.loads((FIXTURES / "database.json").read_text(encoding="utf-8"))
    return {name: (entry["columns"], [tuple(_decode(v) for v in row) for row in entry["rows"]])
            for name, entry in raw.items() if not name.startswith("_")}


def query_name(sql: str) -> str:
    for name, text in cityview.QUERIES.items():
        if sql == text:
            return name
    if sql.startswith("SELECT x.Type AS PT, COUNT(*) AS Total,"):
        return "usage:PRPermit"
    if sql.startswith("SELECT pp.Type AS PT, COUNT(*) AS Total,"):
        return "usage:PRSubPermit"
    raise AssertionError(f"the adapter sent SQL that is neither fixed nor a usage read: {sql[:80]!r}")


class FakeCityView:
    """`run(sql)` for the adapter: answers each read from the scripted result sets and records what was sent."""

    def __init__(self, results: dict[str, tuple[list[str], list[tuple]]]) -> None:
        self.results, self.sent = results, []

    def __call__(self, sql: str) -> tuple[list[str], list[tuple]]:
        self.sent.append(sql)
        name = query_name(sql)
        columns, rows = self.results[name] if name in self.results else self.results[SAME_RESULTS[name]]
        return list(columns), [tuple(r) for r in rows]


@pytest.fixture
def fake() -> FakeCityView:
    return FakeCityView(load_results())


@pytest.fixture
def extract(fake):
    return cityview.extract(fake)


def read_csv(path: Path) -> list[list[str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.reader(f))


# --- golden ----------------------------------------------------------------------------------------------

def test_golden_csvs(extract, tmp_path) -> None:
    paths = cityview.write_csvs(extract, tmp_path / "out")
    assert [p.name for p in paths] == FILE_NAMES
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == sorted(FILE_NAMES)
    for path in paths:
        assert path.read_bytes() == (EXPECTED / path.name).read_bytes(), path.name
        header, rows = extract.files[path.name]
        assert read_csv(path) == [header, *rows]
    assert (tmp_path / "out" / "1_permit_types.csv").read_bytes().startswith(b"\xef\xbb\xbf")


def test_golden_profile_records(extract) -> None:
    records = cityview.profile_records(extract)
    assert json.loads(json.dumps(records)) == records  # plain JSON values only
    assert records == json.loads((EXPECTED / "profile_records.json").read_text(encoding="utf-8"))


def test_queries_run_in_the_original_order(extract, fake) -> None:
    assert extract.queries_run == fake.sent
    assert [query_name(sql) for sql in fake.sent] == [
        "permit_types", "reinspection_fee_column", "permit_type_subtypes", "permit_type_workclasses",
        "permit_type_usage_combos", "fee_catalog", "permit_type_fees", "fee_description_from",
        "permit_type_fee_items", "inspection_catalog", "permit_type_inspections", "permit_field_columns",
        "usage:PRPermit", "usage:PRSubPermit", "permit_type_names",
    ]


def test_query_names() -> None:
    assert sorted(cityview.QUERIES) == sorted([
        "permit_types", "reinspection_fee_column", "permit_type_subtypes",
        "permit_type_subtypes_without_reinspection_fee", "permit_type_workclasses", "permit_type_usage_combos",
        "fee_catalog", "permit_type_fees", "fee_description_from", "permit_type_fee_items",
        "permit_type_fee_items_without_from", "inspection_catalog", "permit_type_inspections",
        "permit_field_columns", "permit_type_names",
    ])
    with pytest.raises(TypeError):
        cityview.QUERIES["permit_types"] = "SELECT 1"  # type: ignore[index]


# --- sqlcmd text ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("value, text", [
    (None, ""),
    (True, "1"),
    (False, "0"),
    (dt.datetime(2024, 1, 2, 3, 4, 5), "2024-01-02 03:04:05.000"),
    (dt.datetime(2024, 1, 2, 3, 4, 5, 6667), "2024-01-02 03:04:05.007"),  # SQL Server datetime ticks are 1/300 s
    (dt.datetime(2024, 1, 2, 3, 4, 5, 999700), "2024-01-02 03:04:06.000"),
    (dt.date(2024, 1, 2), "2024-01-02"),
    (decimal.Decimal("125.0000"), "125.0000"),
    (7, "7"),
    (37.5, "37.5"),
    ("VB   ", "VB"),  # sqlcmd -W drops trailing spaces
    ("  lead", "  lead"),
    ("NULL", "NULL"),
])
def test_values_print_as_sqlcmd_printed_them(value, text) -> None:
    assert cityview.sqlcmd_text(value) == text


def test_a_row_with_the_wrong_number_of_columns_stops_the_extract() -> None:
    results = load_results()
    columns, rows = results["permit_types"]
    results["permit_types"] = (columns, [rows[0][:-1]])
    with pytest.raises(ValueError, match="column"):
        cityview.extract(FakeCityView(results))


# --- files 10 and 11, by hand -----------------------------------------------------------------------------

STD, CUSTOM = "Standard", "Custom (att*)"


def test_field_catalog_by_hand(extract) -> None:
    header, rows = extract.files["10_permit_field_catalog.csv"]
    assert header == ["Table", "Field", "FieldKind", "DataType", "MaxLength", "PopulatedRecords", "TotalRecords",
                      "PctPopulated", "PermitTypesUsingField"]
    assert rows == [
        ["PRPermit", "RecordID", STD, "uniqueidentifier", "", "8", "8", "100.0", "4"],
        ["PRPermit", "Type", STD, "varchar", "10", "8", "8", "100.0", "4"],
        ["PRPermit", "WorkClass", STD, "varchar", "10", "7", "8", "87.5", "3"],
        ["PRPermit", "dateEntered", STD, "datetime", "", "8", "8", "100.0", "4"],
        ["PRPermit", "Description", STD, "nvarchar", "-1", "6", "8", "75.0", "4"],
        ["PRPermit", "attValuation", CUSTOM, "decimal", "", "5", "8", "62.5", "2"],
        ["PRPermit", "attOccupantLoad", CUSTOM, "int", "", "1", "8", "12.5", "1"],
        ["PRPermit", "attZone]Code", CUSTOM, "varchar", "20", "3", "8", "37.5", "2"],
        ["PRSubPermit", "RecordID", STD, "uniqueidentifier", "", "4", "4", "100.0", "2"],
        ["PRSubPermit", "PRPermitID", STD, "uniqueidentifier", "", "4", "4", "100.0", "2"],
        ["PRSubPermit", "Type", STD, "varchar", "10", "4", "4", "100.0", "2"],
        ["PRSubPermit", "dateEntered", STD, "datetime", "", "4", "4", "100.0", "2"],
        ["PRSubPermit", "attSquareFeet", CUSTOM, "int", "", "2", "4", "50.0", "1"],
        ["PRSubPermit", "attInspectionNotes", CUSTOM, "nvarchar", "500", "0", "4", "0.0", "0"],
    ]


def _fields(desc, code, table, total, populated):
    return [[desc, code, table, field, CUSTOM if field.startswith("att") else STD, str(n), str(total),
             f"{100 * n / total:.1f}"] for field, n in populated]


def test_fields_in_use_by_hand(extract) -> None:
    header, rows = extract.files["11_permit_type_fields_in_use.csv"]
    assert header == ["PermitTypeDesc", "PermitTypeCode", "Table", "Field", "FieldKind", "PopulatedRecords",
                      "TotalRecords", "PctPopulated"]
    # Sorted by description, table and field, case-sensitively as the original sorts; OLD is not in the catalog
    # so its description is blank and it comes first.
    assert rows == [
        *_fields("", "OLD", "PRPermit", 1, [("Description", 1), ("RecordID", 1), ("Type", 1), ("WorkClass", 1),
                                            ("attOccupantLoad", 1), ("attZone]Code", 1), ("dateEntered", 1)]),
        *_fields("Building", "BLD", "PRPermit", 4, [("Description", 3), ("RecordID", 4), ("Type", 4),
                                                    ("WorkClass", 4), ("attValuation", 4), ("attZone]Code", 2),
                                                    ("dateEntered", 4)]),
        *_fields("Building", "BLD", "PRSubPermit", 3, [("PRPermitID", 3), ("RecordID", 3), ("Type", 3),
                                                       ("attSquareFeet", 2), ("dateEntered", 3)]),
        *_fields("Demolition", "DEM", "PRPermit", 1, [("Description", 1), ("RecordID", 1), ("Type", 1),
                                                      ("dateEntered", 1)]),
        *_fields("Electrical", "ELE", "PRPermit", 2, [("Description", 1), ("RecordID", 2), ("Type", 2),
                                                      ("WorkClass", 2), ("attValuation", 1), ("dateEntered", 2)]),
        *_fields("Electrical", "ELE", "PRSubPermit", 1, [("PRPermitID", 1), ("RecordID", 1), ("Type", 1),
                                                         ("dateEntered", 1)]),
    ]
    assert ["Building", "BLD", "PRSubPermit", "attSquareFeet", CUSTOM, "2", "3", "66.7"] in rows


# --- prepared: master list, issues, control totals, by hand ------------------------------------------------

NOTE_DUPLICATE = "Retained without deduplication."
NOTE_ABSENT = "Retained under its own permit key; unassigned work classes can be intentional."
NOTE_CODE = "Historical usage retained; confirm mapping before implementation."

EXPECTED_MASTER = [
    ["BLD", "Building", "Active", "Public", 4, "2025-02-14 16:20:30.500"],
    ["ELE", "Electrical", "Active", "Not specified", 2, "2025-01-09 11:11:11.107"],
    ["DEM", "Demolition", "Inactive", "Hidden", 1, "2023-05-15 08:30:00.000"],
    ["OLD", "Not in permit type catalog", "Not in catalog", "Not available", 1, None],
    ["(blank)", "Missing permit type code", "Not in catalog", "Not available", 0, None],
    ["SGN", "Sign", "Active", "Public", 0, None],
]
EXPECTED_ISSUES = [
    ["Work Classes", "Duplicate source row", "(None, '(not assigned to a permit type)', 'TMP')", 2, NOTE_DUPLICATE],
    ["Work Classes", "Permit type absent from catalog", "(blank)", 2, NOTE_ABSENT],
    ["Usage Combinations", "Permit type absent from catalog", "OLD", 1, NOTE_ABSENT],
    ["Fee Usage", "Permit type absent from catalog", "OLD", 1, NOTE_ABSENT],
    ["Fee Items", "Permit type absent from catalog", "OLD", 1, NOTE_ABSENT],
    ["Inspection Usage", "Permit type absent from catalog", "OLD", 1, NOTE_ABSENT],
    ["Field Usage", "Permit type absent from catalog", "OLD", 7, NOTE_ABSENT],
    ["Fee Usage", "FeeCode absent from catalog", "XLG", 2, NOTE_CODE],
]


def test_control_totals_by_hand(extract) -> None:
    # rows: 4 + 4 + 6 + 8 + 4 + 5 + 6 + 4 + 5 + 14 + 33; 8 permits; 9 fee records; 8 inspections
    assert extract.prepared["control"] == {"rows": 93, "permits": 8, "fees": 9, "inspections": 8}


def test_master_list_by_hand(extract) -> None:
    assert extract.prepared["master"] == EXPECTED_MASTER


def test_issues_by_hand(extract) -> None:
    assert extract.prepared["issues"] == EXPECTED_ISSUES


def test_an_inspection_code_absent_from_the_catalog_is_an_issue() -> None:
    results = load_results()
    columns, rows = results["permit_type_inspections"]
    extra = ("BLD", "Building", "ZZZ", "Unlisted", None, 1, 1, dt.datetime(2024, 5, 1), dt.datetime(2024, 5, 1))
    results["permit_type_inspections"] = (columns, [*rows, extra])
    ex = cityview.extract(FakeCityView(results))
    assert ex.prepared["issues"] == [*EXPECTED_ISSUES,
                                     ["Inspection Usage", "InspectionCode absent from catalog", "ZZZ", 1, NOTE_CODE]]
    assert ex.prepared["control"]["inspections"] == 9
    bld = next(r for r in cityview.profile_records(ex) if r["code"] == "BLD")
    assert {"dataset": "Inspection Usage", "finding": "InspectionCode absent from catalog", "code": "ZZZ",
            "affected_rows": 1, "interpretation": NOTE_CODE} in bld["issues"]
    assert next(i for i in bld["inspections"] if i["code"] == "ZZZ")["in_catalog"] is False


def test_values_are_typed_as_prepare_workbook_types_them(extract) -> None:
    data = {d["file"]: d for d in extract.prepared["data"]}
    assert [d["name"] for d in extract.prepared["data"]] == SHEETS
    f1 = data["1_permit_types.csv"]
    assert f1["headers"][-1] == "PermitKey" and f1["grain"] == "One configured permit type"
    bld = dict(zip(f1["headers"], f1["rows"][0], strict=True))
    assert bld["Active"] == 1 and bld["FlagAlarmPermitType"] == 0 and bld["PermitCount"] == 4
    assert bld["PortalAllowScheduling"] == "1"  # neither in the numeric list nor flag*, so text as in the original
    assert bld["DateEntered"] == "2019-03-01 08:00:00.000" and bld["DefaultInspector"] is None
    assert bld["DefaultConstructionType"] == "VB" and bld["PermitKey"] == "BLD"
    fees = data["6_permit_type_fees.csv"]
    old = dict(zip(fees["headers"], fees["rows"][0], strict=True))
    assert old["MinAmount"] == 40.0 and isinstance(old["MinAmount"], float) and old["PermitTypeDesc"] is None
    f10 = data["10_permit_field_catalog.csv"]
    by_field = {(r[0], r[1]): dict(zip(f10["headers"], r, strict=True)) for r in f10["rows"]}
    assert by_field[("PRPermit", "RecordID")]["MaxLength"] is None
    assert by_field[("PRPermit", "Description")]["MaxLength"] == -1
    assert by_field[("PRPermit", "WorkClass")]["PctPopulated"] == pytest.approx(0.875)
    assert "PermitKey" not in f10["headers"]
    f3 = data["3_permit_type_workclasses.csv"]
    assert f3["rows"][0][f3["headers"].index("PermitKey")] == "(blank)"


# --- determinism ------------------------------------------------------------------------------------------

def _workbook_values(path: Path) -> dict[str, list[tuple]]:
    wb = load_workbook(path)
    return {ws.title: list(ws.iter_rows(values_only=True)) for ws in wb.worksheets}


def test_tied_rows_do_not_change_the_workbook_or_the_profile(tmp_path) -> None:
    results = load_results()
    tied = copy.deepcopy(results)
    columns, rows = tied["permit_type_fee_items"]
    tied["permit_type_fee_items"] = (columns, [rows[0], rows[2], rows[1], *rows[3:]])  # ORDER BY ties on these two
    for name in ("usage:PRPermit", "usage:PRSubPermit"):  # GROUP BY without ORDER BY
        columns, rows = tied[name]
        tied[name] = (columns, rows[::-1])
    a, b = cityview.extract(FakeCityView(results)), cityview.extract(FakeCityView(tied))
    assert a.files["7_permit_type_fee_items.csv"] != b.files["7_permit_type_fee_items.csv"]  # the tie is real
    assert a.prepared == b.prepared
    assert cityview.profile_records(a) == cityview.profile_records(b)
    assert (_workbook_values(cityview.write_workbook(a, tmp_path / "a.xlsx"))
            == _workbook_values(cityview.write_workbook(b, tmp_path / "b.xlsx")))
    fee_items = next(d for d in a.prepared["data"] if d["name"] == "Fee Items")
    assert [r[3] for r in fee_items["rows"][1:3]] == ["Fee Schedule - Addition", "Fee Schedule - New residential"]


# --- the read-only guard and file 12 ------------------------------------------------------------------------

def _all_branches_sent() -> list[str]:
    sent = []
    for present in (True, False):
        results = load_results()
        if not present:
            results["reinspection_fee_column"] = ([""], [])
            results["fee_description_from"] = ([""], [])
        fake = FakeCityView(results)
        cityview.extract(fake)
        sent += fake.sent
    return sent


def test_every_query_sent_passes_the_read_only_lexer() -> None:
    sent = _all_branches_sent()
    assert {query_name(sql) for sql in sent} >= set(cityview.QUERIES)  # every fixed text was sent at least once
    for sql in [*sent, *cityview.QUERIES.values()]:
        check_read_only(sql)


SUM_OF_POPULATED = re.compile(
    r"SUM\(CASE WHEN x\.\[(?:[^\]]|\]\])+\] IS NOT NULL AND LTRIM\(RTRIM\(CAST\(x\.\[(?:[^\]]|\]\])+\] "
    r"AS nvarchar\(4000\)\)\)\) NOT IN \('', '0'\) THEN 1 ELSE 0 END\) AS \[c\d+\]")


def test_file_12_is_never_produced_and_no_custom_field_value_is_selected(tmp_path) -> None:
    ex = cityview.extract(FakeCityView(load_results()))
    assert list(ex.files) == FILE_NAMES
    assert [p.name for p in cityview.write_csvs(ex, tmp_path)] == FILE_NAMES
    assert "Custom Values" not in load_workbook(cityview.write_workbook(ex, tmp_path / "w.xlsx")).sheetnames
    for sql in [*_all_branches_sent(), *cityview.QUERIES.values()]:
        assert "TOP 15" not in sql and "UNION" not in sql.upper()
        counted_only = SUM_OF_POPULATED.sub("", sql)  # files 10 and 11 count populated values, nothing more
        for column in CUSTOM_COLUMNS:
            assert column.replace("]", "]]") not in counted_only and column not in counted_only, column


# --- the two probes go both ways ----------------------------------------------------------------------------

@pytest.mark.parametrize("present", [True, False])
def test_reinspection_fee_column_probe(present) -> None:
    results = load_results()
    columns, rows = results["permit_type_subtypes"]
    i = columns.index("attReInspectionFee")
    if not present:
        results["reinspection_fee_column"] = ([""], [])
        results["permit_type_subtypes_without_reinspection_fee"] = (
            columns, [r[:i] + (None,) + r[i + 1:] for r in rows])
    fake = FakeCityView(results)
    ex = cityview.extract(fake)
    used, other = "permit_type_subtypes", "permit_type_subtypes_without_reinspection_fee"
    if not present:
        used, other = other, used
    assert cityview.QUERIES[used] in fake.sent and cityview.QUERIES[other] not in fake.sent
    sql = cityview.QUERIES[used]
    assert ("s.attReInspectionFee" in sql) is present
    assert ("CAST(NULL AS varchar(1)) AS attReInspectionFee" in sql) is not present
    header, rows_out = ex.files["2_permit_type_subtypes.csv"]
    assert header[i] == "attReInspectionFee"
    assert [r[i] for r in rows_out] == (["150.00", "75.00", "", "150.00"] if present else ["", "", "", ""])


@pytest.mark.parametrize("present", [True, False])
def test_fee_description_from_probe(present) -> None:
    results = load_results()
    if not present:
        results["fee_description_from"] = ([""], [])
    fake = FakeCityView(results)
    cityview.extract(fake)
    used, other = "permit_type_fee_items", "permit_type_fee_items_without_from"
    if not present:
        used, other = other, used
    assert cityview.QUERIES[used] in fake.sent and cityview.QUERIES[other] not in fake.sent
    sql = cityview.QUERIES[used]
    assert ("CHARINDEX(' From: ', f.Description)" in sql) is present
    assert ("'(no description)'" in sql and "LIKE '[[]Legacy Permits]%'" in sql) is not present


# --- generated SQL ----------------------------------------------------------------------------------------

def test_generated_sql_brackets_each_column_name_with_closing_brackets_doubled() -> None:
    sql = cityview.usage_sql("PRSubPermit", ["Type", "odd]name"])
    assert sql == (
        "SELECT pp.Type AS PT, COUNT(*) AS Total,\n"
        "  SUM(CASE WHEN x.[Type] IS NOT NULL AND LTRIM(RTRIM(CAST(x.[Type] AS nvarchar(4000)))) NOT IN ('', '0') "
        "THEN 1 ELSE 0 END) AS [c0],\n"
        "  SUM(CASE WHEN x.[odd]]name] IS NOT NULL AND LTRIM(RTRIM(CAST(x.[odd]]name] AS nvarchar(4000)))) "
        "NOT IN ('', '0') THEN 1 ELSE 0 END) AS [c1]\n"
        "FROM PRSubPermit x JOIN PRPermit pp ON pp.RecordID = x.PRPermitID\n"
        "GROUP BY pp.Type")
    check_read_only(sql)


def test_a_hostile_column_name_stays_one_identifier() -> None:
    hostile = "x] IS NULL THEN 1 END) AS c FROM PRPermit; DROP TABLE PRPermit; --"
    sql = cityview.usage_sql("PRPermit", [hostile])
    check_read_only(sql)
    assert ("x", hostile) in sqllex.names(sql)
    assert sql.count(";") == 2 * hostile.count(";")  # only inside the name, which the SUM uses twice


def test_the_golden_extract_escapes_its_bracketed_column(fake, extract) -> None:
    prpermit = next(sql for sql in fake.sent if query_name(sql) == "usage:PRPermit")
    assert "x.[attZone]]Code]" in prpermit and "x.[attZone]Code]" not in prpermit
    assert "_TimeStamp" not in prpermit and "CV_INSERT_IDENTITY" not in prpermit


def test_usage_sql_is_built_only_for_the_two_permit_tables() -> None:
    with pytest.raises(ValueError):
        cityview.usage_sql("GNFee", ["Amount"])


# --- workbook (ported from check_export.py) -----------------------------------------------------------------

def check_sheet(ws, headers: list[str], rows: list[list]) -> int:
    """check_export.py: every data cell against the prepared value. Here rows start under a one-row header."""
    assert [c.value for c in ws[1]] == headers, ws.title
    assert all(c.font.b for c in ws[1]) and ws.freeze_panes == "A2", ws.title
    checked = 0
    for r, row in enumerate(rows, 2):
        for j, v in enumerate(row, 1):
            cell = ws.cell(row=r, column=j)
            got, where = cell.value, (ws.title, r, j, v, cell.value)
            if v is None:
                assert got in (None, ""), where
            elif isinstance(v, (int, float)):
                assert isinstance(got, (int, float)), where
                assert math.isclose(float(got), v, rel_tol=1e-12, abs_tol=1e-8), where
            elif len(v) > 20 and v[4:5] == "-" and v[10:11] == " ":
                try:
                    when = dt.datetime.fromisoformat(v)
                except ValueError:
                    assert got == v, where
                else:
                    assert isinstance(got, dt.datetime), where
                    assert abs((got - when).total_seconds()) < 0.002, where
            else:
                assert got == v and cell.data_type == "s", where
            checked += 1
    assert ws.max_row == len(rows) + 1 and ws.max_column == len(headers), ws.title
    return checked


def test_workbook_cells_match_the_prepared_data(extract, tmp_path) -> None:
    path = cityview.write_workbook(extract, tmp_path / "nested" / "cityview.xlsx")
    assert path == tmp_path / "nested" / "cityview.xlsx"
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
    wb = load_workbook(path)
    prepared = extract.prepared
    assert wb.sheetnames == ["Summary", "Permit Keys", "Issues", *SHEETS]
    checked = sum(check_sheet(wb[d["name"]], d["headers"], d["rows"]) for d in prepared["data"])
    assert checked == sum(len(r) for d in prepared["data"] for r in d["rows"])
    check_sheet(wb["Permit Keys"], ["Permit key", "Permit type", "Catalog status", "Portal visibility",
                                    "Permit records", "Last permit entered"], prepared["master"])
    check_sheet(wb["Issues"], ["Dataset", "Finding", "Code", "Affected rows", "Interpretation"], prepared["issues"])
    assert wb["Field Usage"].cell(row=2, column=8).number_format == "0.0%"


def test_workbook_summary(extract, tmp_path) -> None:
    ws = load_workbook(cityview.write_workbook(extract, tmp_path / "w.xlsx"))["Summary"]
    rows = [tuple(v for v in row if v is not None) for row in ws.iter_rows(values_only=True)]
    assert rows[:8] == [
        ("Control total", "Value"),
        ("Source rows", 93), ("Permit records", 8), ("Fee records", 9), ("Inspection records", 8),
        ("Permit keys", 6), ("Issues", 8),
        (),
    ]
    assert rows[8] == ("Dataset", "Source file", "Record grain", "Rows")
    counts = [4, 4, 6, 8, 4, 5, 6, 4, 5, 14, 33]
    grains = [d["grain"] for d in extract.prepared["data"]]
    assert rows[9:] == [(s, f, g, n) for s, f, g, n in zip(SHEETS, FILE_NAMES, grains, counts, strict=True)]
    assert ws["A1"].font.b and ws["A9"].font.b and ws.freeze_panes == "A2"


def test_workbook_never_holds_a_formula(extract, tmp_path) -> None:
    wb = load_workbook(cityview.write_workbook(extract, tmp_path / "w.xlsx"))
    assert all(cell.data_type != "f" for ws in wb.worksheets for row in ws.iter_rows() for cell in row)
    ws = wb["Fee Catalog"]
    column = [c.value for c in ws[1]].index("CalculationExpression") + 1
    assert ws.cell(row=2, column=column).value == "=SQFT * 0.25"


# --- profile records, by hand -------------------------------------------------------------------------------

def test_profile_records_by_hand(extract) -> None:
    records = cityview.profile_records(extract)
    assert [r["code"] for r in records] == ["BLD", "ELE", "DEM", "OLD", "(blank)", "SGN"]
    keys = ["code", "name", "catalog_status", "permit_count", "first_entered", "last_entered", "subtypes",
            "work_classes", "fees", "inspections", "fields_in_use", "issues"]
    assert all(list(r) == keys for r in records)
    by_code = {r["code"]: r for r in records}

    old = by_code["OLD"]
    assert old["name"] == "Not in permit type catalog" and old["catalog_status"] == "Not in catalog"
    assert old["permit_count"] == 1
    assert (old["first_entered"], old["last_entered"]) == ("2022-11-30T15:00:00.000", "2022-11-30T15:00:00.000")
    assert old["subtypes"] == [] and old["work_classes"] == []
    assert old["fees"] == [{
        "code": "XLG", "name": None, "in_catalog": False, "fee_records": 1, "permits": 1, "min_amount": "40.0000",
        "max_amount": "40.0000", "avg_amount": "40.00", "total_amount": "40.0000",
        "first_used": "2022-11-30T15:05:00.000", "last_used": "2022-11-30T15:05:00.000"}]
    assert old["inspections"] == [{
        "code": "FNL", "name": "Final", "active": False, "in_catalog": True, "inspections": 1, "permits": 1,
        "first_used": "2022-12-15T10:00:00.000", "last_used": "2022-12-15T10:00:00.000"}]
    assert [(f["table"], f["field"]) for f in old["fields_in_use"]] == [
        ("PRPermit", "Description"), ("PRPermit", "RecordID"), ("PRPermit", "Type"), ("PRPermit", "WorkClass"),
        ("PRPermit", "attOccupantLoad"), ("PRPermit", "attZone]Code"), ("PRPermit", "dateEntered")]
    assert old["fields_in_use"][4] == {"table": "PRPermit", "field": "attOccupantLoad", "kind": CUSTOM,
                                       "populated_records": 1, "total_records": 1, "pct_populated": 100.0}

    def issue(dataset, finding, code, n, note):
        return {"dataset": dataset, "finding": finding, "code": code, "affected_rows": n, "interpretation": note}

    assert old["issues"] == [
        issue("Usage Combinations", "Permit type absent from catalog", "OLD", 1, NOTE_ABSENT),
        issue("Fee Usage", "FeeCode absent from catalog", "XLG", 1, NOTE_CODE),
        issue("Fee Usage", "Permit type absent from catalog", "OLD", 1, NOTE_ABSENT),
        issue("Fee Items", "Permit type absent from catalog", "OLD", 1, NOTE_ABSENT),
        issue("Inspection Usage", "Permit type absent from catalog", "OLD", 1, NOTE_ABSENT),
        issue("Field Usage", "Permit type absent from catalog", "OLD", 7, NOTE_ABSENT),
    ]
    assert by_code["DEM"]["issues"] == [issue("Fee Usage", "FeeCode absent from catalog", "XLG", 1, NOTE_CODE)]

    blank = by_code["(blank)"]
    assert blank["name"] == "Missing permit type code" and blank["permit_count"] == 0
    assert blank["first_entered"] is None and blank["last_entered"] is None
    tmp = {"code": "TMP", "name": "Temporary Structure", "active": True, "permit_count": 0, "last_used": None}
    assert blank["work_classes"] == [tmp, tmp]  # retained without deduplication
    assert blank["issues"] == [
        issue("Work Classes", "Duplicate source row", "(None, '(not assigned to a permit type)', 'TMP')", 2,
              NOTE_DUPLICATE),
        issue("Work Classes", "Permit type absent from catalog", "(blank)", 2, NOTE_ABSENT),
    ]

    bld = by_code["BLD"]
    assert (bld["catalog_status"], bld["permit_count"]) == ("Active", 4)
    assert (bld["first_entered"], bld["last_entered"]) == ("2024-01-10T09:15:00.000", "2025-02-14T16:20:30.500")
    assert bld["subtypes"] == [
        {"code": "COM", "name": "Commercial", "active": True, "sub_permit_count": 1,
         "last_used": "2024-06-20T10:00:00.000"},
        {"code": "RES", "name": "Residential", "active": True, "sub_permit_count": 2,
         "last_used": "2025-02-14T16:25:00.000"},
        {"code": "REV", "name": "Revision", "active": False, "sub_permit_count": 0, "last_used": None},
    ]
    assert [w["code"] for w in bld["work_classes"]] == ["ADD", "NEW"]
    assert [(f["code"], f["fee_records"], f["avg_amount"], f["total_amount"]) for f in bld["fees"]] == [
        ("BPF", 4, "271.25", "1085.0000"), ("PLR", 1, "292.50", "292.5000")]
    assert [i["code"] for i in bld["inspections"]] == ["FNL", "FRM", "FTG"]
    assert len(bld["fields_in_use"]) == 12 and bld["issues"] == []
    assert by_code["ELE"]["last_entered"] == "2025-01-09T11:11:11.107"

    sgn = by_code["SGN"]
    assert (sgn["permit_count"], sgn["first_entered"], sgn["subtypes"], sgn["fees"]) == (0, None, [], [])
    assert all(isinstance(v, (str, int, float, bool, type(None)))
               for r in records for k in keys[6:] for d in r[k] for v in d.values())
