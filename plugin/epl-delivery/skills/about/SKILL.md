---
name: about
description: Explains what the epl-delivery plugin is, which build phase it has reached, and where its plan and decisions are recorded. Use when someone asks what this plugin does, what tools it provides yet, or how the EPL agent-led delivery framework is organized.
---

# About epl-delivery

This plugin is the central library for the EPL agent-led delivery framework. It will hold four agents (Intake, Assess & Define, Configuration, Validation), the consultant tools that ship first, the guardrails at the tool boundary, and the MCP servers that read and write EPL.

Version 0.0.2 added the spec spine (Phase 2): the `spec-store` MCP server. It holds a client's configuration spec, one record per configuration item, with a lifecycle of proposed, confirmed, built and validated. Its tools read and search items, propose and edit them, run validate_spec, compare versions, and record build changes and test results. The server runs as one role and refuses what that role may not do, naming the rule. Approving a spec version is not a tool: a person approves through `epl spec approve`.

Version 0.0.3 adds Intake (Phase 8):

- The client profile, a second collection in `spec-store`: jurisdiction, scope, coverage, processes, findings and open questions, each with an evidence state and the ledger sources behind it.
- The `intake` MCP server: crawl the confirmed jurisdiction's official site, ingest the client's files, read sources with numbered lines, seed the coverage matrix, and score readiness.
- Four skills: `epl-project-onboarding`, `epl-discovery`, `document-ingest` and `readiness-check`, and the `intake` agent.
- Gate 1 is a person's decision in the `epl gate` command line, never a tool.

Version 0.0.4 adds the read-only guardrails (R1):

- The `epl-read` MCP server reads the one EPL environment a client record is bound to (`epl client init`). Ad hoc reads take one SELECT on configuration tables only; reviewed named queries cover the rest. Every read runs inside a transaction that is always rolled back, the environment's fingerprint is checked on every connection, rows count against a budget per session, and settings, users and record tables are never readable.
- Hooks deny database clients, driver imports and `.env` access from the session, and write one audit line per tool call under the client record, never the result itself.
- Environments exist only when a person registers them with `epl env register`; Production is never registered.

Version 0.0.5 adds the legacy profile (Phase 8b): the `legacy-read` server profiles a client's CityView database into the client profile, one proposed `legacy_profile` item per legacy record type with its volumes, fees, inspections, fields in use and data quality issues, plus a workbook for the consultant. The `legacy-profile` skill runs it and raises the client's decisions as open questions.

Version 0.2.0 adds Environmental Health (R3): the `environmental-health-domain` regulatory reference, `eh-domain-qa` for EPL configuration questions, and `eh-current-state`, which reads a registered environment into an EH inventory and flags what looks wrong. They read the Environmental Health knowledge pack and seven reviewed queries, write only under `clients/<id>/out/`, and change nothing in an environment. Version 0.1.0 is the first consultant release (R2): `permit-consult`, `permit-document` and `permit-audit`, read-only tools over a registered environment's Permitting configuration, with four specialists (`permit-casetype`, `permit-workflow`, `permit-fees`, `permit-customfields`), the Permitting knowledge pack and nine reviewed queries. They write reports only under `clients/<id>/out/` and change nothing in an environment. 

Version 0.0.7 completes the Assess & Define skills and agent (Phase 9): `process-mapping`, `spec-authoring`, `fit-gap` and `decision-log`, the `assess-define` agent, the baseline records of a clean sandbox (`tyl_epl_baseline_obj_search` and `tyl_epl_baseline_obj_get`), the 22 setup-guide rules as draft checks in `validate_spec`, and `epl ad generate` for the A&D Word documents. The agent drafts and records; people confirm items and answer decisions.

Version 0.0.6 starts Assess & Define (Phase 9): spec items record the profile findings they came from, their fit-gap status and the decisions that block them; a person answers each decision with `epl decision`; and four domain skills (`land-development-domain`, `business-licensing-domain`, `code-enforcement-domain`, `professional-licensing-domain`) give regulatory context for US jurisdictions.

Components still to come, in the build order recorded in the repository's `PLAN.md`:

1. The rest of Assess & Define (Phase 9): process mapping, fit-gap, spec authoring, the decision log and the A&D documentation in Word.
2. Consultant tools for Permitting (R2) and Environmental Health (R3), then the write path.

When asked what the plugin can do today, answer from this page: the spec store, the client profile, Intake, the CityView legacy profile and read-only EPL access are available, and no tool writes EPL yet.
