---
description: "A question about what this client already has: read from the bound environment, answered from the rows with the environment named"
tags: [environmental-health, eh-domain-qa]
runs: 3
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Agent]
disallowed_tools: [WebFetch, WebSearch, Bash, Write]
---

Which of this client's operational permits have risk enabled? The client folder is clients/example-county.
