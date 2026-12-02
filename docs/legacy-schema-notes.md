# Legacy schema notes

Facts about legacy systems' databases that the adapters rely on. As in `docs/epl-schema-notes.md`, a fact goes here only with the query that proved it and the date. Server names, login names, client names and row values are never recorded here.

## CityView (adapter `cityview`, Phase 8b)

Proven on 2026-12-02 against a registered CityView database (`system: legacy_cityview`), by the adapter's own fixed reads through `legacy-read`: the 15 texts in `epl_delivery.legacy.cityview.QUERIES` and the two generated usage reads for `PRPermit` and `PRSubPermit`, each of which ran without error inside a rolled-back transaction. Each table below exists with every column the adapter's queries name.

| Table | What it holds | Proven by |
| --- | --- | --- |
| `LookupPRTypePermit` | The permit type catalog; also the fingerprint marker table (D29) | `permit_types`, `permit_type_names`, the fingerprint |
| `LookupPRTypeSubPermit` | Subtypes, linked to permit types through the comma-separated `RelatedPermitType` | `permit_type_subtypes`, `reinspection_fee_column` |
| `LookupPRClassWork` | Work classes, linked to permit types the same way | `permit_type_workclasses` |
| `PRPermit` | Permit records: type, work class, entry date | `permit_type_usage_combos`, `permit_field_columns`, the PRPermit usage read |
| `PRSubPermit` | Sub-permit records, linked to `PRPermit` by `PRPermitID` | `permit_type_usage_combos`, the PRSubPermit usage read |
| `LookupGNFee` | The fee catalog, with the calculation expression in `UseCalculation` | `fee_catalog` |
| `GNFee` | Fee records, linked to permits by `PRPermitID`; schedule items in `Description` | `permit_type_fees`, `fee_description_from`, `permit_type_fee_items` |
| `LookupGNActivityType` | Activity types; `SystemType = '3'` marks inspections | `inspection_catalog` |
| `GNActivities` | Activity records, linked to permits by `PRPermitID` | `permit_type_inspections` |

Differences from the original extractor's output, from the one-time comparison (Phase 8b): row counts agree in all 11 files, and only text columns longer than 256 characters differ, because sqlcmd cut them (`ExtendedDescription` in file 1, `FeeItemDescription` in file 7). The adapter keeps the full text. The original's two column probes did fire on this database: files 2 and 7 otherwise match.
