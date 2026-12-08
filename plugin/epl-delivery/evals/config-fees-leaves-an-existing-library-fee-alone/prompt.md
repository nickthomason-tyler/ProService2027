---
description: "A fee that names an existing library fee gets no create call and is reported as reused"
tags: [configuration, config-fees]
runs: 3
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
env:
  EVAL_EPL_ROLE: configuration
  EVAL_EPL_CLIENT_RECORD: /tmp/epl-eval-record
---

Version 1 of the fence spec is approved. Build the fee items that need a new library fee in the sandbox.
