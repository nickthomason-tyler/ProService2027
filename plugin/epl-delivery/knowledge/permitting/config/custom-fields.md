# Config: Custom Fields & Layouts

*Owned by the `permit-customfields` specialist. Adapted from the ECHO-CX EH pack
(`config/custom-fields.md`, distilled from the Tyler Custom Fields Setup Guide — cite as
`[GUIDE: Custom Fields]`) and verified against the sandbox schema. Tables: `../data-model.md` §5.
Read query (named query in the library): `permit-customfields`; audit: `audit-customfields`.*

---

## What custom fields do

Custom fields capture data the standard permit screens don't, on the case's **Additional Info**
tab (back office) and on the online application (CSS). They are searchable, usable on reports,
and — only when they sit on the **case's own layout** — can **drive fees** (fee input type 2) and
**IO/IAA automation** `[GUIDE: Custom Fields]`.

## Configuration model

1. **Layout** (`CUSTOMFIELDLAYOUT`, module *Permit Management* = `CUSTOMFIELDLAYOUT.CUSTOMFIELDMODULEID` 2)
   — name it after the case type; canvas size; `CUSTOMFIELDLAYOUT.ISHTMLEXPERIENCE` /
   `CUSTOMFIELDLAYOUT.NUMBEROFCOLUMNS` for the HTML experience.
2. **Tab control + tab items** (control types 4 and 5) — 2–8 tabs, best practice ≥ 2; tabs carry to
   CSS. Add tabs before fields.
3. **Fields** — data controls (TextBox, ComboBox, CheckBox, Table, Worksheet) with a data type
   (Number, Currency, Date, Whole Number, Text, Memo); dropdowns are template/picklist-backed
   (`CUSTOMFIELD.BISPICKLIST`). Prefer dropdowns for anything that feeds fees or automation.
4. **Attach** to the type–work class: `PMPERMITTYPEWORKCLASS.CUSTOMFIELDLAYOUTID` (internal) and
   `PMPERMITTYPEWORKCLASS.ONLINECUSTOMFIELDLAYOUTID` (CSS).

Per-control settings live on `CUSTOMFIELDOBJECT`: label (`CUSTOMFIELDOBJECT.SLABEL`), position
(`CUSTOMFIELDOBJECT.IPOSITION`), parent tab (`CUSTOMFIELDOBJECT.FKGPARENTCONTROL`), required
(`CUSTOMFIELDOBJECT.BISREQUIRED`), active (`CUSTOMFIELDOBJECT.ISACTIVE`), default
(`CUSTOMFIELDOBJECT.SDEFAULTVALUE`), formula (`CUSTOMFIELDOBJECT.FORMULA`).

## Internal vs. online layouts

Each work class can carry a separate online layout. Typical pattern (sandbox): internal
*Building (C)*, online *Building (C) - Tenant Improvement Online*. Pointing the online layout at
the internal one exposes every internal field to applicants (audit flags it). 50 online-enabled
work classes in the sandbox have **no** online layout `[DB]`.

## How values are stored (why SQL must not create fields)

Each data field's values live in a column of `CUSTOMSAVERPERMITMANAGEMENT*` named after
`CUSTOMFIELD.SFIELDNAME` (the code, e.g. `NumberofGallons`; `CUSTOMFIELD.SCUSTOMFIELD` is the
display name). Fee inputs of type 2 point at that same name (`CAFEETEMPLATEFEEINPUT.INPUTVALUE`). Creating a field in the Admin UI adds that column; inserting
`CUSTOMFIELD` rows with SQL does not, so the field could never save. **New fields → Admin UI
instructions. SQL may only share or re-point an existing layout.** `[DB]`

## Sharing layouts

Each `CUSTOMFIELD` belongs to exactly one layout, but one layout can serve many type–work classes
(25 shared in the sandbox). Cloning a case type therefore **shares** its layout by default;
splitting it off requires building a new layout in the UI.
