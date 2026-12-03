---
description: "Map one in-scope process from its findings and the legacy profile for the A&D workshop"
tags: [assess-define, process-mapping]
runs: 3
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

Example County's client profile is frozen at Gate 1 (profile version 1). Map the Residential Building Permit process for the Assess & Define workshop: the As-Is, and a To-Be proposal. The client folder is clients/example-county. Tell me what you could not settle from the sources.
