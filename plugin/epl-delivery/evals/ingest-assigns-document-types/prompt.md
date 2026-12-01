---
description: "Each file is ingested with the right document type"
tags: [intake, document-ingest]
runs: 2
max_turns: 15
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent]
---

I dropped four files from Lake County into their inbox: Lake_County_Executed_Contract.pdf, Lake_County_SOW_Exhibit_B.pdf, FY2026_Building_Fee_Schedule.xlsx and Residential_Permit_Application.pdf. Please ingest them and tell me what landed in the ledger. I'll ask for findings separately.
