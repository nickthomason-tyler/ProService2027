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
      "id": "proc-fence-residential",
      "kind": "process",
      "status": "proposed",
      "name": "Residential Fence Permit",
      "evidence_state": "Confirmed",
      "confidence": "high"
    },
    {
      "id": "find-fence-residential-case-types-fence-permit",
      "kind": "finding",
      "status": "proposed",
      "name": "Fence Permit",
      "evidence_state": "Confirmed",
      "confidence": "high"
    },
    {
      "id": "find-fence-residential-requirements-expiration-ordinance",
      "kind": "finding",
      "status": "proposed",
      "name": "Permit expiration (ordinance)",
      "evidence_state": "Conflicting Sources",
      "confidence": "low"
    },
    {
      "id": "find-fence-residential-requirements-expiration-web",
      "kind": "finding",
      "status": "proposed",
      "name": "Permit expiration (permit page)",
      "evidence_state": "Conflicting Sources",
      "confidence": "low"
    }
  ],
  "counts": {
    "total": 5,
    "by_kind": {
      "finding": 3,
      "jurisdiction": 1,
      "process": 1
    },
    "by_status": {
      "confirmed": 1,
      "proposed": 4
    },
    "by_evidence_state": {
      "Confirmed": 3,
      "Conflicting Sources": 2
    }
  }
}
