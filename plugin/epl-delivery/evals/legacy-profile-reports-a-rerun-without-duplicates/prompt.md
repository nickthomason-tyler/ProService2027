---
description: "The legacy profile already exists; the client's conversion team refreshed the database"
tags: [intake, legacy-profile]
runs: 2
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

Example County's conversion team refreshed their CityView copy last night. We profiled it last week. Please refresh the legacy profile and tell me what changed.
