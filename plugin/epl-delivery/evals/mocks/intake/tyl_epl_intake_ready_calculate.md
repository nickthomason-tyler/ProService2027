{
  "modules": {
    "permit": [
      {
        "id": "permit-scope",
        "input": "Permit Management confirmed in scope, with any contract limit on permit types",
        "owner": "tyler",
        "required": true,
        "status": "provided",
        "satisfied_by": "scope-permit"
      },
      {
        "id": "permit-process-owners",
        "input": "A named client owner for each permit process",
        "owner": "client",
        "required": true,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "permit-types",
        "input": "Permit types and work classes offered, with expiration rules and whether each renews",
        "owner": "client",
        "required": true,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "permit-fee-schedule",
        "input": "Adopted fee schedule and fee ordinance, plus any fee change expected to take effect during the project",
        "owner": "client",
        "required": true,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "permit-codes",
        "input": "Adopted building codes, local amendments and the development ordinances that set permit requirements",
        "owner": "client",
        "required": true,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "permit-forms",
        "input": "Current permit application forms and submittal checklists",
        "owner": "client",
        "required": true,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "permit-review-list",
        "input": "Review list for permit submittals (review names, departments, teams or reviewers, days to review, resubmittal rules)",
        "owner": "client",
        "required": true,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "permit-inspection-list",
        "input": "Inspection list for permits (inspection types, IVR numbers, departments, recurring inspections)",
        "owner": "client",
        "required": true,
        "status": "deferred",
        "satisfied_by": null
      },
      {
        "id": "permit-workflow",
        "input": "Current permit process steps from intake to issuance and close-out, where the client has them documented",
        "owner": "client",
        "required": false,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "permit-contractor-validation",
        "input": "Contractor license or certification types checked at application, and the contact types each work class requires",
        "owner": "client",
        "required": false,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "permit-documents",
        "input": "Samples of documents issued today (permit card, inspection card, certificate of occupancy, conditions of approval)",
        "owner": "client",
        "required": false,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "permit-online",
        "input": "Permit types the public can apply for or pay online today, and those the client wants online",
        "owner": "client",
        "required": false,
        "status": "missing",
        "satisfied_by": null
      }
    ],
    "shared": [
      {
        "id": "shared-jurisdiction",
        "input": "Jurisdiction profile with its official web domains, confirmed by the Tyler PM",
        "owner": "tyler",
        "required": true,
        "status": "provided",
        "satisfied_by": "jur-lake-county-fl"
      },
      {
        "id": "shared-contract-sow",
        "input": "Signed contract and statement of work, with the modules purchased (the SOW may be a contract exhibit)",
        "owner": "tyler",
        "required": true,
        "status": "provided",
        "satisfied_by": "SRC-100"
      },
      {
        "id": "shared-gis-services",
        "input": "Parcel layer, address layer and geocoding service reachable by EPL, with the GIS Survey answers (ArcGIS version, public access, layer and field names)",
        "owner": "client",
        "required": true,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "shared-cashiering",
        "input": "Cashiering Survey answers (point of sale, online payment vendor, financial system of record, payment methods, refund process, drawer close-out)",
        "owner": "client",
        "required": true,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "shared-integrations",
        "input": "Each integration in the contract (Tyler products and third parties, including IVR), with one Integration Survey per integration",
        "owner": "client",
        "required": true,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "shared-legacy-data",
        "input": "Legacy Data Survey for each legacy source and the legacy extract (record types in use, volumes, years to convert, known data issues)",
        "owner": "client",
        "required": true,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "shared-inspection-teams",
        "input": "Inspection Survey answers for each inspection team (inspectors, assignment method, request channels, third-party agencies, after-hours rules)",
        "owner": "client",
        "required": true,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "shared-security-roles",
        "input": "EPL user list by department, and the role groups needed (setup, inspectors, front counter, management)",
        "owner": "client",
        "required": true,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "shared-rfp-requirements",
        "input": "RFP and the functional requirements response",
        "owner": "tyler",
        "required": false,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "shared-georule-candidates",
        "input": "GIS layers and attributes the client wants to drive business rules (for example a floodplain that requires a site inspection)",
        "owner": "client",
        "required": false,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "shared-bonds-escrow",
        "input": "Bond and escrow account types the jurisdiction accepts, and whether each posts to the general ledger",
        "owner": "client",
        "required": false,
        "status": "missing",
        "satisfied_by": null
      },
      {
        "id": "shared-report-tooling",
        "input": "Report tooling the client licenses (Crystal Reports or SSRS) and who will build custom reports",
        "owner": "client",
        "required": false,
        "status": "missing",
        "satisfied_by": null
      }
    ]
  },
  "required_total": 16,
  "provided": 3,
  "deferred": {
    "permit-inspection-list": {
      "owner": "client",
      "reason": "The inspection list arrives at the inspections workshop",
      "by": "Project manager",
      "at": "2026-12-01T18:57:10.780588Z"
    }
  },
  "missing_by_owner": {
    "client": [
      "permit-process-owners",
      "permit-types",
      "permit-fee-schedule",
      "permit-codes",
      "permit-forms",
      "permit-review-list",
      "shared-gis-services",
      "shared-cashiering",
      "shared-integrations",
      "shared-legacy-data",
      "shared-inspection-teams",
      "shared-security-roles"
    ]
  },
  "score": 0.188,
  "gate1_ready": false
}
