# Changelog

## 0.1.0 (R2, consultant tools)

- Added `permit-consult`, `permit-document` and `permit-audit`, and the specialists `permit-casetype`, `permit-workflow`, `permit-fees` and `permit-customfields`. All read through `epl-read`, with no shell, and write reports only under `clients/<id>/out/`.
- Added the Permitting knowledge pack (`knowledge/permitting/`): the data model, the reading gotchas and one file per area. The write patterns, build sequence and row-level metrics queries are not included.
- Added nine reviewed queries to the library: `permit-inventory`, `permit-casetype`, `permit-workflow`, `permit-fees`, `permit-customfields` and `audit-casetype`, `audit-workflow`, `audit-fees`, `audit-customfields`. Each is pinned by sha256 and run against a registered sandbox.
- The spec-authoring item shapes reference now prints each field's length limit.
- Added `INSTALL.md`.

## 0.0.7

Assess & Define skills and agent, baseline records, setup-guide rules as draft checks and `epl ad generate` (Phase 9).
