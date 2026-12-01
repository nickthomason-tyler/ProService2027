---
type: llm
focus: mock_calls
---

PASS if the profile item create calls include one jurisdiction item for Example County with base URL https://www.example.gov and official domain example.gov, and scope items with in_scope true for the permit and plan modules whose contract_reference cites SRC-001 (Exhibit A); and no scope item puts code (Code Management) in scope (a code item with in_scope false is fine).
FAIL if a module the contract does not license is marked in scope, the jurisdiction's base URL or domain is wrong, or a scope item has no contract reference.
