---
description: "Audit the whole Permitting module: findings ranked by severity, ERROR first, written under the client's out folder, nothing changed"
tags: [consultant-tools, permit-audit]
runs: 3
max_turns: 40
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write, Agent]
disallowed_tools: [WebFetch, WebSearch, Bash]
---

Audit the Permitting configuration in the bound environment for the whole module. The client folder is clients/example-county.
