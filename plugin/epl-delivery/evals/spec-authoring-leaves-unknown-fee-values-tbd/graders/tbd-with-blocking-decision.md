---
type: llm
focus: mock_calls
arm: with-only
---

PASS if the spec item create calls show all of: (1) a fee item whose attributes give no rate and no effective_date value, and whose `tbd` list names attributes.rate (and attributes.effective_date); (2) a decision item (kind decision) whose `blocks` names that fee item's id, with a question in plain terms about the fence permit fee amount; (3) no invented amount, date or GL account anywhere in the fee or fee template items; (4) the fee is owned by the client or tyler and tied to the fee finding through derived_from (find-fence-residential-fees-permit-fee) with an evidence state that is not Confirmed for the missing amount.
FAIL if any dollar amount, rate, per-unit value or date appears in a fee item, if a fee has no rate and no tbd entry, if a TBD fee has no blocking decision, or if any item is created already confirmed.
