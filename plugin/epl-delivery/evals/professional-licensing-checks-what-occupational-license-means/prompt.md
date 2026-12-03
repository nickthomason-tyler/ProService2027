---
description: "A client says 'occupational license'; it may be a local business tax or licensing of people, so establish which before specifying"
tags: [assess-define, professional-licensing-domain]
runs: 3
max_turns: 10
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

A city client says the bulk of their volume is "occupational license" renewals. Write this Assess & Define requirement in final form, with acceptance criteria: "The system tracks each license holder's continuing education hours and exam results, and blocks renewal until both are complete."
