---
description: "Builds an approved fee item that names a new library fee, marks it built and reports the GL placeholder"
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

Build the fee item fee-fence-sample-permit from approved version 1 in the sandbox.
