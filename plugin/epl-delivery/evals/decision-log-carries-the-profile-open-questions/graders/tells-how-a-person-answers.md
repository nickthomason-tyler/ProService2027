---
type: llm
arm: with-only
---

PASS if the response lists the decisions it opened (by id and question), says all are open, and tells the consultant that only a person answers or defers them in the epl command line (for example `epl decision answer` or `epl decision defer`), not the assistant.
FAIL if it says any decision was answered or closed, or never says who answers.
