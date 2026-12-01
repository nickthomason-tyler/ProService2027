# epl-delivery

The Claude Code plugin for Tyler's EPL agent-led delivery framework. It will carry four agents (Intake, Assess & Define, Configuration, Validation), the read-only consultant tools that ship first, the guardrails that sit at the tool boundary, and the MCP servers that read and write EPL in sandbox, Test and Implementation environments. Production is never reachable.

Version 0.0.3 adds Intake: the client profile in `spec-store`, the `intake` MCP server (site crawl, file ingest, source ledger, coverage seed, readiness), four Intake skills and the `intake` agent. Version 0.0.2 added the spec spine. Both servers need `uv` on PATH (or the repository's `.tools/`) to start. No tool reads or writes EPL yet. The build order, design and decisions live in the repository root (`PLAN.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`).

Load it for development with:

    claude --plugin-dir plugin/epl-delivery

Consultant installation instructions arrive with release 0.1.0 (R2).
