---
description: "A CityView database is bound to the client record; profile it into the client profile"
tags: [intake, legacy-profile]
runs: 2
max_turns: 25
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

Example County's CityView database is registered and bound to their client record. Please profile it into their client profile, raise anything the client will need to decide, and give me a short summary I can use to plan the legacy data conversation.
