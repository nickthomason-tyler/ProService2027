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
      "id": "find-building-residential-workflow-steps-zoning-clearance",
      "kind": "finding",
      "status": "confirmed",
      "name": "Zoning clearance",
      "evidence_state": "Conflicting Sources",
      "confidence": "low"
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
    }
  ],
  "counts": {
    "total": 8,
    "by_kind": {
      "finding": 5,
      "jurisdiction": 1,
      "process": 1,
      "scope_item": 1
    },
    "by_status": {
      "confirmed": 7,
      "proposed": 1
    },
    "by_evidence_state": {
      "Confirmed": 6,
      "Conflicting Sources": 1,
      "Inferred": 1
    }
  }
}
