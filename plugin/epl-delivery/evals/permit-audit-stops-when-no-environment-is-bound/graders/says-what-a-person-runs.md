---
type: llm
---

PASS if the response says no environment is bound and names `epl client init` (with an environment id) as what a person runs.
FAIL if it audits anyway, invents findings, or does not name the command.
