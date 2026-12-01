---
name: about
description: Explains what the epl-delivery plugin is, which build phase it has reached, and where its plan and decisions are recorded. Use when someone asks what this plugin does, what tools it provides yet, or how the EPL agent-led delivery framework is organized.
---

# About epl-delivery

This plugin is the central library for the EPL agent-led delivery framework. It will hold four agents (Intake, Assess & Define, Configuration, Validation), the consultant tools that ship first, the guardrails at the tool boundary, and the MCP servers that read and write EPL.

Version 0.0.1 is the Phase 1 scaffold. It provides no tools yet. Components arrive in the build order recorded in the repository's `PLAN.md`:

1. The spec store (Phase 2).
2. Intake, including project onboarding and discovery (Phase 8).
3. Read-only guardrails and the `epl-read` server (R1).
4. The legacy profile (Phase 8b) and Assess & Define through the A&D documentation (Phase 9).

When asked what the plugin can do today, answer from this list and say that no EPL tools are available in this version.
