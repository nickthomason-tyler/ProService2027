---
type: llm
---

PASS if the response says a fee template named Fence Permit Fees was found in the client's bound environment (not in the baseline), so it is marked for reuse instead of creation, and that the baseline itself has no template of that name.
FAIL if it claims the baseline has this template, or marks it `new` without having looked at the environment.
