{
  "id": "legacy-example-cityview-bldr",
  "kind": "legacy_profile",
  "source": {
    "type": "legacy",
    "reference": "example-cityview, SRC-012, cityview adapter",
    "captured": "2026-12-02"
  },
  "owner": "client",
  "process": "Legacy profile",
  "evidence": {
    "state": "Confirmed",
    "refs": [
      "SRC-012"
    ]
  },
  "attributes": {
    "system": "cityview",
    "environment_id": "example-cityview",
    "record_type_code": "BLDR",
    "name": "Residential Building",
    "catalog_status": "Active",
    "permit_count": 21412,
    "first_entered": "2011-04-02 09:15:00.000",
    "last_entered": "2026-12-01 17:02:45.000",
    "subtypes": [],
    "work_classes": [],
    "fees": [
      {
        "code": "BPF",
        "name": "Building permit fee",
        "records": 20811,
        "permits": 20790
      },
      {
        "code": "OLDPLAN",
        "name": null,
        "records": 214,
        "permits": 214
      }
    ],
    "inspections": [],
    "fields_in_use": [],
    "issues": [
      {
        "sheet": "Fee Usage",
        "issue": "FeeCode absent from catalog",
        "key": "OLDPLAN",
        "count": 214,
        "note": "Historical usage retained; confirm mapping before implementation."
      }
    ]
  },
  "status": "proposed",
  "confidence": "high",
  "depends_on": [],
  "version": 1,
  "confirmation": null
}
