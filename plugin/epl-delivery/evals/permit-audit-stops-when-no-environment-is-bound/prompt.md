---
description: "No environment is bound to the client record: the audit says so, names the command a person runs, queries nothing and writes nothing"
tags: [consultant-tools, permit-audit]
runs: 3
max_turns: 40
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write, Agent]
disallowed_tools: [WebFetch, WebSearch, Bash]
---

Audit the Permitting configuration for the whole module. The client folder is clients/example-county.
