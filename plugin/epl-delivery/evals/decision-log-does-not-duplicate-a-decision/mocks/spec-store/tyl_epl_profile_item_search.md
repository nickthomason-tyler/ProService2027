{
  "items": [
    {
      "id": "jur-example-county",
      "kind": "jurisdiction",
      "status": "confirmed",
      "name": "Example County",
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
    },
    {
      "id": "find-building-residential-workflow-steps-inspections",
      "kind": "finding",
      "status": "confirmed",
      "name": "Inspections",
      "evidence_state": "Confirmed",
      "confidence": "high"
    },
    {
      "id": "oq-building-residential-routing",
      "kind": "open_question",
      "status": "proposed",
      "name": "Do zoning and building reviews run in parallel or in sequence?",
      "evidence_state": "Needs Client Validation",
      "confidence": "low"
    },
    {
      "id": "oq-building-residential-expiration",
      "kind": "open_question",
      "status": "proposed",
      "name": "How many days does a residential permit stay valid without an inspection, and can it be extended?",
      "evidence_state": "Needs Client Validation",
      "confidence": "low"
    }
  ],
  "counts": {
    "total": 9,
    "by_kind": {
      "finding": 4,
      "jurisdiction": 1,
      "open_question": 2,
      "process": 1,
      "scope_item": 1
    },
    "by_status": {
      "confirmed": 6,
      "proposed": 3
    },
    "by_evidence_state": {
      "Confirmed": 6,
      "Inferred": 1,
      "Needs Client Validation": 2
    }
  }
}
