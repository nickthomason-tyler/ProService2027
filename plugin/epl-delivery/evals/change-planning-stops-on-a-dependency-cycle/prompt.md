---
description: "When the plan refuses with a dependency cycle, it builds nothing, edits nothing and names the items for a person"
tags: [configuration, change-planning]
runs: 3
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

Version 1 of the fence spec is approved. Build it in the sandbox.
