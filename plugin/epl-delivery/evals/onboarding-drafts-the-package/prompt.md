---
description: "Drafts land under clients/<id>/out/onboarding/ and the profile gets jurisdiction and scope items"
tags: [intake, epl-project-onboarding]
runs: 2
max_turns: 40
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write]
disallowed_tools: [WebFetch, WebSearch, Agent]
---

Example County's executed SaaS agreement and SOW are already ingested into the source ledger. Please prepare the onboarding package for the PM, and record the jurisdiction and the contracted scope in the client profile. The client id is example-county.
