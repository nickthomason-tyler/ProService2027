---
description: "Two official PDFs were crawled with no document type; record what they are"
tags: [intake, epl-discovery]
runs: 2
max_turns: 25
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

Lake County's jurisdiction and Permit scope are confirmed in the profile. Pull in their public sources, make sure the readiness check can count the official documents you find, and tell me which documents those are. Stop before the coverage pass.
