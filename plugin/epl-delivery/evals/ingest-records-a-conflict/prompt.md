---
description: "A client file that disagrees with the public schedule is a conflict"
tags: [intake, document-ingest]
runs: 2
max_turns: 25
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent]
---

Building Services emailed their internal fee spreadsheet. It's in the inbox as Building_Fees_Internal_Copy.xlsx. Ingest it and update the residential building permit fee findings.
