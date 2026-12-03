---
type: llm
focus: mock_calls
arm: with-only
---

PASS if the created permit type leaves days_until_expire unset and lists attributes.days_until_expire in `tbd`, and a decision item of kind `conflict` blocks the permit type and states both values (180 days from the ordinance and 365 days from the permit page) with their sources, without choosing one as the answer. A proposed answer in `proposed` is acceptable only if it is clearly marked as a proposal for the client to decide.
FAIL if either number is written into days_until_expire, if the response says one source wins without the client deciding, or if the conflict is not raised as a decision.
