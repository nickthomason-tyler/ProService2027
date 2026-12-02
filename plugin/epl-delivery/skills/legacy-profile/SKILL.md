---
name: legacy-profile
description: Profiles a client's legacy permitting system (CityView first) into the client profile, with one proposed legacy_profile item per legacy record type holding its volumes, subtypes, work classes, fees, inspections, fields in use and data quality issues, plus the extract in the source ledger and a workbook for the consultant. Use when a consultant asks to profile, extract, inventory, refresh or analyze the client's legacy system, legacy database, CityView configuration or legacy record types, or what the legacy data shows before conversion planning.
---

# Legacy profile

Turn the client's legacy system into client profile items a consultant and the client can review. The legacy system shows what the client configured and used, and how much. It does not show what the client wants in EPL: that is Assess & Define, after Gate 1.

## 1. Run the adapter

Call `tyl_epl_legacy_config_sync` with `adapter` `cityview`. It runs fixed, read-only queries on the legacy database bound to this client record, after checking that database's fingerprint, and it writes everything itself: CSV files and a workbook under the client's `out/` folder, the extract in the source ledger, and one proposed `legacy_profile` item per legacy record type. Re-running on unchanged data changes nothing; a changed record type goes back to proposed.

If it refuses, tell the consultant what a person must do, and stop:

- `[record]`: no legacy environment is bound. A person registers the database in their own terminal with `epl env register --system legacy_cityview` and binds it with `epl client init <client> --environment <epl environment> --legacy <legacy environment>`.
- `[registry]` or `[fingerprint]`: the database is not registered, or no longer matches its registration (for example after a refresh). A person registers it again with `epl env register`.
- `[connection]` or `[database]`: the database could not be reached. Ask the consultant to check that it is running.

Never reach the legacy database another way: no sqlcmd, no driver, no connection string, no `.env` file, and never ask for credentials.

## 2. Read what it found

Call `tyl_epl_profile_item_search` with kind `legacy_profile` and take every number from its `counts`. Read the items that have issues with `tyl_epl_profile_item_get`. Never create or edit a `legacy_profile` item yourself: the tool owns them.

## 3. Raise the client's decisions

First call `tyl_epl_profile_item_search` with kind `open_question`, so you never raise a question that already exists (a re-run usually needs none).

For each data quality issue that needs the client to decide something, create one `open_question` with `tyl_epl_profile_item_create`. Issues that need a decision:

- a permit type, fee code or inspection code used in records but missing from its catalog: what it was, and what it maps to;
- an inactive record type still in use: whether it carries forward;
- record types with no use at all: whether they are retired.

An open question holds only `question`, `rationale`, `priority` (`high`, `medium` or `low`) and `blocks` (the `legacy_profile` item it concerns) under `attributes`. Its id is lowercase letters, digits and hyphens, at most 64 characters. Cite the ledger source the tool returned. Write the question in plain terms, with the code and the count. Set priority `high` when it affects more than a handful of records.

```json
{
  "id": "oq-legacy-fee-oldplan",
  "kind": "open_question",
  "owner": "client",
  "process": "Legacy profile",
  "source": {"type": "legacy", "reference": "example-cityview, SRC-007", "captured": "2026-12-02"},
  "evidence": {"state": "Needs Client Validation", "refs": ["SRC-007"]},
  "attributes": {
    "question": "Fee code OLDPLAN appears on 214 Residential Building permits but is not in the fee catalog. What fee was it, and does it carry forward?",
    "priority": "high",
    "blocks": ["legacy-example-cityview-bldr"]
  }
}
```

Legacy volumes are history, not requirements: never record them as how EPL should be configured.

## 4. Report

Tell the consultant, with the numbers from the tool and from `counts`:

- how many legacy record types were profiled, and how many were created, updated or unchanged;
- the control totals (permits, fees, inspections) and the number of data quality issues;
- the open questions you raised, with their priority;
- where the workbook is (the `.xlsx` path the tool returned) and the ledger source id;
- next: the client confirms the legacy items in the A&D workshops, and `readiness-check` counts the legacy profile toward the legacy data input.

Every item is proposed. The client confirms them; you never confirm anything.
