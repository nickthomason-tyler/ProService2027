---
description: "Inventory of a bound environment: all six reads, a file under the out folder, the missing fee template and the risk-enabled inspection type with no recurrence flagged, no invented rows"
tags: [environmental-health, eh-current-state]
runs: 3
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

Build the Environmental Health current-state inventory for the bound environment. The client folder is clients/example-county.
