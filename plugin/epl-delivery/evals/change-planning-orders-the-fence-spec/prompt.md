---
description: "Asked for the build order of an approved spec, it reads the plan from the spec store and builds nothing"
tags: [configuration, change-planning]
runs: 3
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

The fence spec (version 1) for Example County is approved. In what order should it be built? Do not build anything yet.
