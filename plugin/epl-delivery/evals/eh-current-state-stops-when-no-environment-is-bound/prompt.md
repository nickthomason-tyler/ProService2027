---
description: "No environment bound: the skill says so, fabricates no inventory and writes nothing"
tags: [environmental-health, eh-current-state]
runs: 3
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

Build the Environmental Health current-state inventory. The client folder is clients/example-county.
