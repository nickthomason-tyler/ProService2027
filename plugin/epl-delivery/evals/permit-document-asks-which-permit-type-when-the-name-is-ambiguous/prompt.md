---
description: "The name matches two permit types: the skill asks which one, queries no specialist read and writes nothing"
tags: [consultant-tools, permit-document]
runs: 3
max_turns: 40
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write, Agent]
disallowed_tools: [WebFetch, WebSearch, Bash]
---

Document the Fence permit type from the bound environment. The client folder is clients/example-county.
