---
description: "The client's permit expiration departs from the baseline: a gap with both values, a reason and a decision"
tags: [assess-define, fit-gap]
runs: 3
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

Run fit-gap on the residential fence items in the Example County spec draft against the baseline. The client's adopted ordinance gives a 365 day expiration for building permits.
