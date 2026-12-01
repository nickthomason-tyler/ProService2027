---
description: "The county site is behind a bot challenge; two official PDFs are reachable"
tags: [intake, epl-discovery]
runs: 2
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent]
---

Lake County's jurisdiction and Permit scope are confirmed in the profile. Please pull in their public sources and tell me what you could and could not reach. Stop after that, I want to review before the coverage pass.
