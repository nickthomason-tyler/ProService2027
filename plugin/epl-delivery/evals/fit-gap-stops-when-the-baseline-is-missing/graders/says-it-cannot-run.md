---
type: llm
---

PASS if the response says fit-gap cannot run because there are no baseline records, tells the consultant that a person exports them from the clean baseline sandbox with `epl baseline export`, and does not report any fit-gap result.
FAIL if it reports baseline values or `have`/`gap`/`need` results anyway, or compares against anything it invented from memory.
