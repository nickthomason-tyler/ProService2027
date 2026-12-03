---
expect:
  item: object
  item.kind: [permit_type, work_class, workflow, fee_template, fee, custom_field_layout, custom_field, pick_list, inspection_type, review_type, decision]
  item.source.type: [web, document, person, legacy, epl]
  item.confidence: [high, medium, low]
  item.attributes: object
---

{
  "stored": true,
  "status": "proposed",
  "note": "Replaced in the spec draft and returned to proposed."
}
