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
    "total": 5,
    "by_kind": {
      "jurisdiction": 1,
      "open_question": 2,
      "process": 1,
      "scope_item": 1
    },
    "by_status": {
      "confirmed": 2,
      "proposed": 3
    },
    "by_evidence_state": {
      "Confirmed": 3,
      "Needs Client Validation": 2
    }
  }
}
