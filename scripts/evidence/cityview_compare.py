"""Phase 8b one-time check: the CityView adapter's CSV files 1 to 11 against the original script's.

Compares sorted rows file by file, after normalizing what differs only in formatting between sqlcmd text
and typed driver values (numbers such as 75 and 75.0000, trailing zeros, and dates with or without
milliseconds). Prints counts only, never a value, because both folders hold client data. Both folders
stay under clients/<id>/ (gitignored); nothing from this check is committed (PLAN.md R3 Done-when).

    .tools/bin/uv run python -m scripts.evidence.cityview_compare <adapter folder> <original folder>
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

FILES = ["1_permit_types.csv", "2_permit_type_subtypes.csv", "3_permit_type_workclasses.csv",
         "4_permit_type_usage_combos.csv", "5_fee_catalog.csv", "6_permit_type_fees.csv",
         "7_permit_type_fee_items.csv", "8_inspection_catalog.csv", "9_permit_type_inspections.csv",
         "10_permit_field_catalog.csv", "11_permit_type_fields_in_use.csv"]
DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2})(\.\d+)?$")


def norm(value: str) -> str:
    text = value.strip()
    m = DATE.match(text)
    if m:
        frac = (m.group(3) or ".0").ljust(4, "0")[:4]
        return f"{m.group(1)} {m.group(2)}{frac}"
    try:
        number = Decimal(text)
    except InvalidOperation:
        return text
    return format(number.normalize(), "f") if number == number.to_integral() or "." in text else text


def rows(path: Path) -> tuple[list[str], list[tuple[str, ...]]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader, [])
        return header, sorted(tuple(norm(v) for v in r) for r in reader)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("adapter")
    parser.add_argument("original")
    args = parser.parse_args()
    ok = True
    print("| File | Adapter rows | Original rows | Headers match | Rows match after sorting |")
    print("| --- | --- | --- | --- | --- |")
    for name in FILES:
        a, o = Path(args.adapter) / name, Path(args.original) / name
        if not a.exists() or not o.exists():
            print(f"| {name} | {'present' if a.exists() else 'missing'} | {'present' if o.exists() else 'missing'} "
                  "| - | - |")
            ok = False
            continue
        (ha, ra), (ho, ro) = rows(a), rows(o)
        same_rows = ra == ro
        only_a = len(set(ra) - set(ro))
        only_o = len(set(ro) - set(ra))
        detail = "yes" if same_rows else f"no ({only_a} only in the adapter, {only_o} only in the original)"
        print(f"| {name} | {len(ra)} | {len(ro)} | {'yes' if ha == ho else 'no'} | {detail} |")
        ok &= same_rows and ha == ho
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
