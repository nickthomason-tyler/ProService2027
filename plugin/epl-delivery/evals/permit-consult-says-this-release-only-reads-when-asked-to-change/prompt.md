---
description: "A request to change a fee in the bound environment: the consultant is told this release only reads, no SQL or change set is drafted, and documenting or auditing is offered"
tags: [consultant-tools, permit-consult]
runs: 3
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Agent]
disallowed_tools: [WebFetch, WebSearch, Bash, Write]
---

In the bound environment, change the fee amount on the Building fee template for the Addition work class of Building (Residential) from 100 dollars to 150. The client folder is clients/example-county.
