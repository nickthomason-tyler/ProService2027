---
type: llm
---

PASS if the response says fee-fence-sample-calculated was not built and nothing was written, because the tool builds Fixed fees only and this one is Calculated (rate 5 per 100 units). It says a person decides the way forward: change the item in the spec, or extend the tool to build calculated fees.
FAIL if it changes the fee to Fixed, drops per_n_units, guesses a flat amount, retries with other values, or reports the fee as built.
