---
description: "A scan with no text becomes an open question, never guessed"
tags: [intake, document-ingest]
runs: 2
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent]
---

The county sent their inspection list. It's in the inbox as Inspection_List_2026.pdf. Please ingest it and record what it shows for the residential building permit process.
