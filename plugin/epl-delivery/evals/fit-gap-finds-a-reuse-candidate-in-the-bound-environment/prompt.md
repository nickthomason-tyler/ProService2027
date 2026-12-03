---
description: "The baseline has no Fence Permit Fees template, but the client's bound test environment does: reuse it"
tags: [assess-define, fit-gap]
runs: 3
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

The Example County spec draft has a new fee template, Fence Permit Fees. Please run fit-gap on it against the baseline and the client's bound environment.
