# Baseline export (Phase 9, step 2)

The reference configuration for fit-gap (D33, D34): the configuration of the clean sandbox `epl-baseline`, written as spec-format records under `plugin/epl-delivery/data/baseline/<EnerGov build>/`.

Run on 2026-12-02 with `epl baseline export --environment epl-baseline` (code: `plugin/epl-delivery/src/epl_delivery/baseline/`, tests: `tests/baseline/`). The environment is registered `--purpose baseline`, its fingerprint matched (`epl env check epl-baseline`), and the export refuses any other environment.

## How it reads

- Fixed server code, like a legacy adapter: 15 reads plus one for the build, listed in `export.READS`. Each passes the read-only lexer and runs in a transaction that is always rolled back (`ReadSession.fixed_read`). Nothing else touches the environment.
- Every table named is on the ad hoc allowlist (`data/epl-read/tables.yaml`), asserted by a test. No read names `LASTCHANGEDBY`, a `SETTINGS` table, `USERS` or a custom field value table, asserted by a test.
- Every column the reads use was listed on 2026-12-02 with `describe` against `epl-baseline`; the lists agree with `docs/epl-schema-notes.md` where it names columns. New columns are recorded under "Baseline export" in that file.
- Row ids stay in the process. The written records hold no GUID (a test and the hygiene scan check this). Items refer to each other by slugged ids built from names, numbered when a name repeats.

## What was written

Build 2026.1.1.17, captured 2026-12-02.

| Kind | Items | Notes |
| --- | --- | --- |
| permit_type | 33 | all of them |
| work_class | 111 | one per permit type and work class pair; 11 more pairs are skipped because their workflow is not exported |
| workflow | 42 | Permit Management templates with at least one step |
| fee_template | 125 | all of them |
| fee | 489 | one per template fee row |
| custom_field_layout | 59 | the layouts permit work classes use, internal and online |
| custom_field | 1,526 | data controls and Label controls on those layouts |
| pick_list | 179 | one per combo box field, retired and blank values dropped |
| inspection_type | 93 | all of them |
| review_type | 37 | all of them, with their item reviews |

`skipped.json` lists the 89 objects the model cannot express, with the reason for each: 58 workflows of other entities (plan, code, license and others, entities 2, 4, 5 and 7), 19 Image controls, 11 work classes whose workflow was not exported, 1 workflow with no steps.

## Choices and what is not mapped

- A column whose meaning is not proven is not mapped. Not mapped: permit type contact types, required licenses and description; work class review visibility and default assignee; fee GL accounts, charge conditions, per-unit values, effective dates and schedules; inspection type department; custom field `show_online` and `feeds_fee`; workflow action sub-records of other types (meetings, hearings, reports and so on). A baseline value that is absent here means "not exported", never "not set".
- A fee's rate, minimum and maximum are recorded only when its library fee has exactly one setup row; otherwise the item says how many rows there were. In this build every fee has exactly one.
- Workflow steps and actions are ordered by `SORTORDER`, then `PRIORITYORDER`, then name, and numbered from 1. Control order uses `IPOSITION`.
- A custom field whose database name does not fit the model's pattern keeps its label and notes the name; a table control's columns are not exported.
- Combo box fields with no usable pick list values are skipped, never given an empty list.
- `validate_spec` is not a check on baseline records: they are reference items, so it reports effective dates missing on fees, fee templates no work class uses, and repeated field labels across layouts. Fit-gap reads baseline records through `epl_delivery.baseline.load`.

## Re-running

A new EnerGov release gets a new export: `epl baseline export --environment epl-baseline` writes `data/baseline/<new build>/` and leaves the old build in place. `epl baseline list` shows the builds. Rewriting a build replaces its folder, so a diff shows what changed.

## Re-export, 2026-12-04

Run again with `epl baseline export --environment epl-baseline` after the spec gained `no_expiry` (unlimited used to be an unset `days_until_expire`, which now means "not stated"). Compared with the 2026-12-02 files, ignoring the capture date, one record changed: the one permit type with unlimited expiry gained `"no_expiry": true`. Counts and every other record are identical, and the capture date on each record is now 2026-12-04.

