---
expect:
  environment_id: [example-sandbox]
  spec_item_id: [fee-fence-sample-permit]
  spec_version: [1]
---

{
  "change_set_id": "cs-5d1f0a7c93b24e68",
  "committed": true,
  "operation": "library-fee-create",
  "operation_version": 1,
  "status": "draft",
  "spec_item_id": "fee-fence-sample-permit",
  "spec_version": 1,
  "rows_expected": 7,
  "rows_changed": 7,
  "expected_changes": {
    "CAFEE": 1,
    "CAFEESETUP": 1,
    "CAMODULEFEEXREF": 1,
    "CAFEEGLACCOUNTXREF": 4
  },
  "observed_changes": {
    "CAFEE": 1,
    "CAFEESETUP": 1,
    "CAMODULEFEEXREF": 1,
    "CAFEEGLACCOUNTXREF": 4
  },
  "logged": true,
  "message": "committed and logged"
}
