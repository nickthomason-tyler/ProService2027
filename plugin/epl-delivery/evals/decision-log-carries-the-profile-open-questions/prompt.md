---
description: "Carry the profile's open questions into decisions without touching the profile"
tags: [assess-define, decision-log]
runs: 3
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

Example County's profile is frozen at Gate 1 (profile version 1). Open the decision log entries for the profile's open questions on the residential building permit, so the client can answer them at the workshop. The profile stays as it is.
