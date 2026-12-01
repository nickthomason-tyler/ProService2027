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

Components still to come, in the build order recorded in the repository's `PLAN.md`:

1. Read-only guardrails and the `epl-read` server (R1).
2. The legacy profile (Phase 8b) and Assess & Define through the A&D documentation (Phase 9).

When asked what the plugin can do today, answer from this page: the spec store, the client profile and Intake are available, and no tool reads or writes EPL yet.
