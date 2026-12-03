# epl-delivery

The Claude Code plugin for Tyler's EPL agent-led delivery framework. It will carry four agents (Intake, Assess & Define, Configuration, Validation), the read-only consultant tools that ship first, the guardrails that sit at the tool boundary, and the MCP servers that read and write EPL in sandbox, Test and Implementation environments. Production is never reachable.

Version 0.0.6 starts Assess & Define (Phase 9): the spec model gains decisions, fit-gap, evidence and TBD values (`epl decision` for people), a Word generator on the Tyler template, and four domain skills (land development, business licensing, code enforcement, professional licensing). Version 0.0.5 added the legacy profile (Phase 8b): the `legacy-read` MCP server runs the CityView adapter as fixed, read-only queries on a registered legacy database bound to the client record, and files the result as CSVs and a workbook under the client's `out/` folder, a `legacy_extract` source in the ledger and one proposed `legacy_profile` item per legacy record type; the `legacy-profile` skill raises the client's decisions as open questions. Version 0.0.4 added the read-only guardrails (R1): the `epl-read` MCP server, which reads one registered EPL environment through a lexer, a configuration-table allowlist, masks, a row budget and a transaction that is always rolled back, and the plugin's hooks, which deny database clients and `.env` access from the session and write an audit line for every tool call. Hooks run with the system `python3`; the plugin needs Claude Code 2.1.323 or later. Version 0.0.3 added Intake: the client profile in `spec-store`, the `intake` MCP server, four Intake skills and the `intake` agent. Version 0.0.2 added the spec spine. The servers need `uv` on PATH (or the repository's `.tools/`) to start. No tool writes EPL yet. The build order, design and decisions live in the repository root (`PLAN.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`).

Load it for development with:

    claude --plugin-dir plugin/epl-delivery

Consultant installation instructions arrive with release 0.1.0 (R2).
