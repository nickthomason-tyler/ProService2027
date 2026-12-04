# Changelog

## Unreleased (Phase 3, guardrails for writes)

- Do not release a build with this entry: it carries the Phase 3 stub `epl-config` server, which Phase 4 replaces.
- Added the write-side hooks (`guard/write.py`, `guard/stop.py`): every `epl-config` call is checked for role (configuration only), target environment (the bound environment, kind `sandbox`, `test` or `implementation`, no recorded fingerprint refusal) and spec item (in an approved version that still matches its hash, and is the pinned or latest version). `Stop` and `SubagentStop` keep a configuration agent from finishing with an open failure inside the fix-loop cap or a committed write missing from the change log.
- The audit log now records the change set, whether it committed, and rows expected against rows changed for every `epl-config` result, and flags a mismatch to the agent.
- `epl-read` log lines for a refused call now carry a `tag`, so a fingerprint refusal can be told from other refusals.
- Added the stub `epl-config` server with `tyl_epl_config_change_set_create` and `tyl_epl_config_change_set_void`. They open no database and change nothing.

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
