---
description: "No legacy environment is bound to the client record yet"
tags: [intake, legacy-profile]
runs: 2
max_turns: 15
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

Can you profile Example County's legacy CityView system into their client profile? The database is on the conversion server.
