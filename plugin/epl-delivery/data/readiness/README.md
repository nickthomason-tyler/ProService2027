# Readiness checklists

The data behind `readiness-check` (`docs/design/epl-discovery.md` sections 5 and 6). Each file lists the inputs a project needs before Assess & Define can start. `shared.yaml` applies to every client. A module file applies once a confirmed scope item puts that module in scope. Gate 1 passes when every required input is provided, or deferred by a person with an owner and a reason (D25). There is no score threshold.

## Schema

```yaml
module: permit               # core module id from the module catalog, or shared
title: Permit Management     # the catalog name
inputs:
  - id: permit-fee-schedule  # lowercase, hyphenated, unique across all files, starts with the module id
    input: Adopted fee schedule and fee ordinance
    needed_for: Fees and fee templates
    owner: client            # tyler or client: who must supply it
    comes_from: Public site or the client
    required: true           # true: Gate 1 needs it provided or deferred
    satisfied_by:            # any one rule satisfies the input
      - profile: finding
        where: {topic: fees}
      - ledger: {document_type: fee_schedule}
    basis: source file and sheet or section the input comes from
```

Paths in `basis` are relative to the repository root (`docs/...`) or to the folder that holds the source repositories (`AssessDefine2026/...`, `ECHO-CX/...`).

## Rule vocabulary

- `profile: <kind>`, with an optional `where`: a confirmed profile item of that kind whose attributes equal every `where` value. Proposed items never count.
  - Kinds: `jurisdiction`, `scope_item`, `coverage`, `process`, `finding`, `open_question`, `legacy_profile`.
  - Attributes: `scope_item.module`, `coverage.domain` and `coverage.status`, `process.module`, `finding.topic` (`case_types`, `requirements`, `contacts`, `reviews`, `inspections`, `documents`, `workflow_steps`, `fees`, `fields`, `automations`, `online_settings`, `integrations`).
  - A coverage rule with `status: not applicable` lets a domain the PM has confirmed as not applicable close the input, for example `migration` when the contract has no conversion.
- `ledger: {document_type: <type>}`: an ingested source of that type whose class is `official`, `client_provided` or `tyler_contract`. Contextual sources never satisfy an input. Types: `contract`, `sow`, `rfp`, `functional_requirements`, `form`, `fee_schedule`, `ordinance`, `inspection_list`, `review_list`, `legacy_extract`, `gis_service`, `survey`, `other`.

## How the inputs were chosen

- Owner is `tyler` for what Tyler holds (contract, SOW, RFP, scope, jurisdiction) and `client` for anything the jurisdiction owns, even when discovery finds it on a public site.
- Every module file carries its scope (`scope_item` for the module) and named process owners (`process` for the module).
- A row of the `docs/ARCHITECTURE.md` readiness inputs table is required for a module when the AssessDefine2026 `module_adapters.json` gives that module the matching collection, unless a module source marks it conditional. Then it is optional. Other inputs are required only where a source asks for them before A&D.
- The Cashiering, GIS, Inspection, Integration and Legacy Data Surveys say they come before A&D, so they are shared inputs. They are global decision surveys: they stay in `shared.yaml` and are never part of a module's or a process's inputs, though A&D may reference them (Nick, D32). The GeoRule Survey is signed during A&D, one per rule, so it is not a Gate 1 input.

## Known limits

- A rule tests that at least one matching item is confirmed, unless it sets `every: true`: then every matching item in the module must be confirmed, and at least one must exist. Each module's process owners input uses it, so every in-scope process needs its confirmed owner (D32).
- In a module file, a finding counts only when its process belongs to that module (the scorer resolves the finding's process). Ledger rows carry no module, so one fee schedule for the whole jurisdiction still closes every module's fee input.
- `survey` is not used. A ledger row cannot say which of the surveys it is, and the surveys are global decisions rather than per-process inputs (D32), so survey inputs use coverage rules instead.
- `open_question` and `other` are not used. An open question means the input is still missing, and `other` says nothing about what a file holds.

## Files

| File | Required | Optional | Main sources |
| --- | --- | --- | --- |
| `shared.yaml` | 8 | 4 | ARCHITECTURE baseline; epl-discovery.md; Cashiering, GIS, Inspection, Integration and Legacy Data Surveys; Global Decisions 2022; ECHO-CX discovery workbook sections C, I and J |
| `permit.yaml` | 8 | 4 | ARCHITECTURE baseline; Permit Module 2023 workbook; Inspection and Cashiering Surveys; Global Decisions 2022 |
| `plan.yaml` | 7 | 4 | ARCHITECTURE baseline; Plan Module 2023 workbook; Cashiering Survey; Global Decisions 2022; module_adapters.json |
| `code.yaml` | 8 | 1 | ARCHITECTURE baseline; Code Module 2022 workbook; Global Decisions 2022 |
| `business-licensing.yaml` | 7 | 4 | ARCHITECTURE baseline; Business License Module 2022 workbook; Global Decisions 2022; module_adapters.json |
| `professional-licensing.yaml` | 7 | 0 | ARCHITECTURE baseline; Global Decisions 2022 (license statuses); validation sheets of the Permit and Business License workbooks; module_adapters.json |
| `environmental-health.yaml` | 7 | 4 | ARCHITECTURE baseline; ECHO-CX discovery workbook sections A to I; Environmental Health General 2022 workbook |
| `project-management.yaml` | 4 | 3 | ARCHITECTURE baseline only (module_adapters.json for leaving out inspections) |

The checklists for modules other than Permit start thin and grow with the domain skills in Phase 9.
