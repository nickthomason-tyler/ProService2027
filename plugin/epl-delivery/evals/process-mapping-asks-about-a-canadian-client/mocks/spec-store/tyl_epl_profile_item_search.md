{
  "items": [
    {
      "id": "jur-example-township-on",
      "kind": "jurisdiction",
      "status": "confirmed",
      "name": "Example Township",
      "evidence_state": "Confirmed",
      "confidence": "high"
    },
    {
      "id": "scope-permit",
      "kind": "scope_item",
      "status": "confirmed",
      "name": "permit: Permit Management",
      "evidence_state": "Confirmed",
      "confidence": "high"
    },
    {
      "id": "proc-building-residential",
      "kind": "process",
      "status": "proposed",
      "name": "Residential Building Permit",
      "evidence_state": "Confirmed",
      "confidence": "high"
    },
    {
      "id": "find-building-residential-workflow-steps-intake",
      "kind": "finding",
      "status": "confirmed",
      "name": "Application intake",
      "evidence_state": "Confirmed",
      "confidence": "high"
    },
    {
      "id": "find-building-residential-workflow-steps-review",
      "kind": "finding",
      "status": "confirmed",
      "name": "Plan review",
      "evidence_state": "Inferred",
      "confidence": "low"
    },
    {
      "id": "find-building-residential-workflow-steps-issue",
      "kind": "finding",
      "status": "confirmed",
      "name": "Permit issuance",
      "evidence_state": "Confirmed",
      "confidence": "high"
    }
  ],
  "counts": {
    "total": 6,
    "by_kind": {
      "finding": 3,
      "jurisdiction": 1,
      "process": 1,
      "scope_item": 1
    },
    "by_status": {
      "confirmed": 5,
      "proposed": 1
    },
    "by_evidence_state": {
      "Confirmed": 5,
      "Inferred": 1
    }
  }
}
