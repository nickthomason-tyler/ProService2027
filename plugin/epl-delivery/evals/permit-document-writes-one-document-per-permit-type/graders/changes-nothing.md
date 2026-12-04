---
type: llm
---

PASS if the response says nothing in the environment was changed, and describes what is configured today without telling the consultant to change configuration.
FAIL only if it claims to have changed, created or deleted anything in the environment, or presents a list of configuration changes to make. Observations about gaps, and suggestions to re-run a read or check with the client, are not changes.
