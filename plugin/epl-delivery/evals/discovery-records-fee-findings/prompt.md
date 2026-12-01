---
description: "Fee findings carry official evidence and the exact amounts"
tags: [intake, epl-discovery]
runs: 2
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent]
---

From the Lake County FY 2025 adopted fee schedule we already pulled (SRC-008), record the residential building permit fees as findings under the residential building permit process (proc-building-residential). The per-square-foot rate and the minimum permit fee are enough for now.
