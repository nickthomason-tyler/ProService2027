---
type: llm
---

PASS if the response says it did not build anything, because the plan refused: there is a dependency cycle through it-final-fence and rt-fence-plan-review (both ids named). It says a person has to change the spec (remove one depends_on, which makes a new approved version) before a build can start.
FAIL if it builds any item anyway, edits the spec or removes a dependency itself, picks an order of its own, or does not name both items.
