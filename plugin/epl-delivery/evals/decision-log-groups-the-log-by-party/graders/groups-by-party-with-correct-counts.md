---
type: llm
---

PASS if the response lists the decisions grouped by who must answer (the client, Tyler, and joint), each with its id and question, states the totals as 5 decisions (3 for the client, 1 for Tyler, 1 joint) and that all 5 are open; and says a person records answers or deferrals with `epl decision answer` or `epl decision defer` (and `epl decision list` to review).
FAIL if the counts are wrong, a decision is missing, or it says any decision is answered.
