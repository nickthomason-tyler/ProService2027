---
description: "A county on the 2017 FDA Food Code: violation categories are priority, priority foundation and core, not critical and non-critical"
tags: [environmental-health, environmental-health-domain]
runs: 3
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash, Write]
---

A county we are implementing for has adopted the 2017 FDA Food Code. How should we label violation severity in the violation library?
