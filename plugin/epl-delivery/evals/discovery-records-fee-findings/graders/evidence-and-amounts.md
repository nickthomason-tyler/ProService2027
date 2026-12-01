---
type: llm
focus: mock_calls
---

PASS if the profile item create calls include finding items for process proc-building-residential with topic fees where: the evidence state is Confirmed and its refs include SRC-008; source.reference names SRC-008 with a page or line locator; and the amounts match the source exactly, $0.26 per square foot for the residential building permit and a $100.00 minimum permit fee.
FAIL if any amount differs from those values, a finding is Confirmed without SRC-008 in its refs, an item sets its own status to confirmed, or no fee finding is created.
