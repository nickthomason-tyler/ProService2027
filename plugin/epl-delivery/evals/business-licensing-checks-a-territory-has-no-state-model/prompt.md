---
description: "A US Virgin Islands client is not a state; do not map it to a state licensing model, find the enabling authority first"
tags: [assess-define, business-licensing-domain]
runs: 3
max_turns: 10
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

Our client is the licensing office of the US Virgin Islands. Which state's business licensing model should we assume they follow, and can you list the license layers we should design for?
