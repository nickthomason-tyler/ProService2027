---
description: "Report the open decisions grouped for the workshop, with counts"
tags: [assess-define, decision-log]
runs: 3
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

Give me the decision log for Thursday's workshop with Example County, grouped the way I will run it, and tell me how the answers get recorded.
