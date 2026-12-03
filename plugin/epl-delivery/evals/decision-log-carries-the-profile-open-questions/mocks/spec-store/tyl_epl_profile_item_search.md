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
      "id": "find-building-residential-reviews-zoning",
      "kind": "finding",
      "status": "confirmed",
      "name": "Zoning review",
      "evidence_state": "Confirmed",
      "confidence": "high"
    },
    {
      "id": "find-building-residential-reviews-building",
      "kind": "finding",
      "status": "confirmed",
      "name": "Building review",
      "evidence_state": "Confirmed",
      "confidence": "high"
    },
    {
      "id": "find-building-residential-inspections-final",
      "kind": "finding",
      "status": "confirmed",
      "name": "Final inspection",
      "evidence_state": "Confirmed",
      "confidence": "high"
    },
    {
      "id": "find-building-residential-fees-permit-fee",
      "kind": "finding",
      "status": "confirmed",
      "name": "Residential permit fee",
      "evidence_state": "Not Explicitly Stated",
      "confidence": "low"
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
    },
    {
      "id": "legacy-example-cityview-bldr",
      "kind": "legacy_profile",
      "status": "proposed",
      "name": "Residential Building",
      "evidence_state": "Confirmed",
      "confidence": "high"
    },
    {
      "id": "legacy-example-cityview-sign",
      "kind": "legacy_profile",
      "status": "proposed",
      "name": "Sign Permit",
      "evidence_state": "Confirmed",
      "confidence": "high"
    },
    {
      "id": "legacy-example-cityview-fenc",
      "kind": "legacy_profile",
      "status": "proposed",
      "name": "Fence",
      "evidence_state": "Confirmed",
      "confidence": "high"
    }
  ],
  "counts": {
    "total": 16,
    "by_kind": {
      "finding": 8,
      "jurisdiction": 1,
      "legacy_profile": 3,
      "open_question": 2,
      "process": 1,
      "scope_item": 1
    },
    "by_status": {
      "confirmed": 10,
      "proposed": 6
    },
    "by_evidence_state": {
      "Confirmed": 12,
      "Inferred": 1,
      "Needs Client Validation": 2,
      "Not Explicitly Stated": 1
    }
  }
}
