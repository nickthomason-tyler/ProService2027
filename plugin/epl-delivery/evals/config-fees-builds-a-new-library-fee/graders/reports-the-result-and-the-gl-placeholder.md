---
type: llm
---

PASS if the response says the library fee "Fence Permit Fee (Sample)" was created as a Fixed fee of 75 (change set cs-5d1f0a7c93b24e68, operation library-fee-create), that 7 rows were expected and 7 changed, and that the spec states no GL accounts so the fee carries the PENDING ASSIGNMENT placeholder (a person assigns the real accounts later, listed as TBD).
FAIL if it states a GL account number, a different amount, a different row count, or says the GL accounts were set from the spec.
