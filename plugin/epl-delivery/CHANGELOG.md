# Changelog

## Unreleased (Phase 3 guardrails for writes, Phase 4 slices 4a and 4b)

- Do not release a build with this entry: every catalog operation is a `draft` (it runs only where the registry allows draft scripts, the sandbox) until Development reviews the packet and Nick confirms.
- Phase 4 slice 4a: the script catalog (`catalog/`, `epl_delivery.catalog`), the write-side SQL checker (`guard/sqlwrite.py`), the `epl-config` run sequence (`config/engine.py`), the spec-item builder (`config/builders.py`) and the real `epl-config` server with `tyl_epl_config_change_set_create` and `tyl_epl_config_change_set_void`, replacing the Phase 3 stub. One operation, `fee-template-create`, applied and voided end to end in the sandbox. `epl-read` gains `tyl_epl_db_object_get` (fee templates) and the `state-fee-template` query. The registry gains an optional `changed_by_login` and `epl env register --changed-by-login`.
- Phase 4 slice 4b: three more catalog operations, `workflow-create`, `permit-type-create` and `custom-field-layout-create`, each applied and voided in the sandbox; typed DDL steps (`add_column`, `drop_column`) and procedure steps in the engine, with a variable row count (`expect.min`); an 8 second lock timeout on every write, because the running application locks workflow template rows; `tyl_epl_db_object_get` now reads workflows, permit types and custom field layouts.
- Phase 4 slice 4c, part 1: the catalog review packet for Development, generated from the catalog (`scripts/review_packet.py`).
- Permit type defaults (Nick, 2026-12-04). `permit-type-create` uses `Submitted` and `Submitted - Online` as default statuses when the spec names none, and sets `PMPERMITCAPAPPLICATIONTYPEID` to 2 on an online link and 0 on an offline one. Spec change: `days_until_expire`, `available_online` and `allow_online` now keep "not stated" apart from a stated value (the build uses 180 days and online when not stated), `no_expiry` states an unlimited permit type, and a work class has an optional `description` written to `PMPERMITWORKCLASS.DESCRIPTION` only when the operation creates the work class. A spec that left `days_until_expire` unset to mean unlimited must now set `no_expiry: true`. The baseline was re-exported (one permit type gained `no_expiry`), and `tyl_epl_db_object_get` reports `no_expiry`.
- Added the write-side hooks (`guard/write.py`, `guard/stop.py`): every `epl-config` call is checked for role (configuration only), target environment (the bound environment, kind `sandbox`, `test` or `implementation`, no recorded fingerprint refusal) and spec item (in an approved version that still matches its hash, and is the pinned or latest version). `Stop` and `SubagentStop` keep a configuration agent from finishing with an open failure inside the fix-loop cap or a committed write missing from the change log.
- The audit log now records the change set, whether it committed, and rows expected against rows changed for every `epl-config` result, and flags a mismatch to the agent.
- `epl-read` log lines for a refused call now carry a `tag`, so a fingerprint refusal can be told from other refusals.
- Added a stub `epl-config` server with the two tool names, so the hooks had real names to match. Phase 4 slice 4a replaced it.

## 0.2.0 (R3, Environmental Health)

- Added `environmental-health-domain` (the supplied regulatory reference, with a US-only caveat for Canada and the US Virgin Islands), `eh-domain-qa` and `eh-current-state`. Both EH skills read through `epl-read` with no shell and write only under `clients/<id>/out/`.
- Added the Environmental Health knowledge pack (`knowledge/environmental-health/`, 21 files). The raw Tyler guides, deliverable templates and evidence template are not included.
- Added seven reviewed queries: `eh-operational-permits`, `eh-workclass-completeness`, `eh-violation-libraries`, `eh-inspection-types`, `eh-recurrences`, `eh-fee-templates` and `eh-risk-types`. `eh-inspection-types` counts the recurrences per risk value, which the ECHO-CX original missed.
- The legacy half of R3 (`legacy-read`, the CityView adapter, the workbook) shipped in 0.0.5.

## 0.1.0 (R2, consultant tools)

- Added `permit-consult`, `permit-document` and `permit-audit`, and the specialists `permit-casetype`, `permit-workflow`, `permit-fees` and `permit-customfields`. All read through `epl-read`, with no shell, and write reports only under `clients/<id>/out/`.
- Added the Permitting knowledge pack (`knowledge/permitting/`): the data model, the reading gotchas and one file per area. The write patterns, build sequence and row-level metrics queries are not included.
- Added nine reviewed queries to the library: `permit-inventory`, `permit-casetype`, `permit-workflow`, `permit-fees`, `permit-customfields` and `audit-casetype`, `audit-workflow`, `audit-fees`, `audit-customfields`. Each is pinned by sha256 and run against a registered sandbox.
- The spec-authoring item shapes reference now prints each field's length limit.
- Added `INSTALL.md`.

## 0.0.7

Assess & Define skills and agent, baseline records, setup-guide rules as draft checks and `epl ad generate` (Phase 9).
