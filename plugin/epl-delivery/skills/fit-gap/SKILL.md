---
name: fit-gap
description: Compares each drafted spec item with the baseline records of a clean EPL sandbox and with the client's bound environment, and records on the item whether it can be reused (have), needs a change (gap), must be created (need) or cannot be judged yet (tbd), with a decision for every departure from the baseline. Use when a consultant asks to run fit-gap, check what exists, what can be reused, what the client's configuration departs from the baseline on, or whether a fee template, work class, workflow, permit type or other drafted item already exists, and during Assess and Define after spec items are drafted.
---

# Fit-gap

For each drafted spec item, find out what already exists and record how the item compares. The baseline is the configuration of a clean EPL sandbox, exported for one EnerGov build (D33). The client's bound environment may hold more that can be reused. Reuse comes first: an existing object of the same name and meaning is reused, otherwise the closest one is copied.

You record facts you read. You never confirm, build or validate anything: only a person confirms (`epl spec confirm`), and a status other than `proposed` is never yours to set.

## 1. Check the baseline exists

Call `tyl_epl_baseline_obj_search` with a kind and a name part for the first item. If it reports no baseline (no baseline records for any build), fit-gap cannot run. Say so in your first sentence and tell the consultant what a person does: export the records from the clean baseline sandbox with `epl baseline export`, then run fit-gap again. Write nothing: no `fit_gap` block, no decision. Never compare with a configuration you remember: baseline values come only from `tyl_epl_baseline_obj_search` and `tyl_epl_baseline_obj_get`.

Note the build the search reports (for example 2026.1.1.17). Say it in your report, because a new EPL release needs a new export and the comparison is only true for that build.

## 2. List the items

Call `tyl_epl_spec_item_search` for the kinds the consultant named (all kinds if none), then `tyl_epl_spec_item_get` for each item you compare. Skip `decision` items: they are not configuration.

Take the baseline in dependency order, as the setup guides do: permit type, work class, workflow, fee template, fee, custom field layout, custom field, pick list, inspection type, review type.

## 3. Compare each item

Search the baseline by kind and name (`name_contains`), then read the match with `tyl_epl_baseline_obj_get`. Compare the attributes the item holds with the baseline object's attributes, field by field.

| Result | When | What you record |
| --- | --- | --- |
| `have` | An object of the same name and meaning exists and every attribute matches | `fit_gap` `{status: have, baseline_ref: <baseline id>}`, and `attributes.action: reuse_existing` on a template kind |
| `gap` | It exists but the client needs something different | `fit_gap` `{status: gap, baseline_ref, baseline_value, client_value, reason}`: what must change in the existing object, and why |
| `need` | Nothing of that name or meaning exists | `fit_gap` `{status: need, reason}`, and `attributes.action: copy_existing` with the closest object when there is one, otherwise `new` |
| `tbd` | The sources cannot say yet | `fit_gap` `{status: tbd, reason}`, and the decision that blocks it |

`baseline_ref` is the id of a baseline object you found. Never write a `baseline_ref` you did not read.

An item that matches the baseline needs no decision and no new object. Do not create a new permit type or work class for something the baseline already holds.

## 4. Look in the client's environment

When the baseline has no object of that name, look in the client's bound environment before you mark the item `need`: it may already hold the object (for example a fee template the client made earlier). Call `tyl_epl_db_environment_get` to confirm which environment you are bound to. Then run the name lookup for the item's kind from `${CLAUDE_PLUGIN_ROOT}/skills/fit-gap/references/lookups.md` with `tyl_epl_db_query_search`. Those tables and columns are proven and on the read allowlist. For anything else, describe the table first (`tyl_epl_db_table_get`) or use a reviewed library query (`tyl_epl_db_named_query_search`); never state a table or column name that neither the reference nor a describe has shown you.

If the environment holds it, record `fit_gap` `{status: have, reason: "<what you found>"}` with no `baseline_ref` (it is not in the baseline), set `attributes.action: reuse_existing`, and say where it exists: in the client's environment, not in the baseline. If the environment holds a close but different object, `gap` or `copy_existing` as the table above says.

## 5. Record the result

`tyl_epl_spec_item_update` replaces the whole item, so send the complete item exactly as `tyl_epl_spec_item_get` returned it, `attributes` included, with only `fit_gap` (and `attributes.action` on a template kind) changed. A partial item is refused. `${CLAUDE_PLUGIN_ROOT}/skills/spec-authoring/references/item-shapes.md` lists every field. The item goes back to `proposed`, as every update does. Never set `status` to `confirmed`, `built` or `validated`.

A departure is any difference between the client's value and the baseline's value, such as a permit type that expires after 365 days where the baseline has 180. For each one:

1. Record it on the item as `gap`, with `baseline_value`, `client_value` and a `reason` of at least a sentence. When one attribute differs, the two values are the bare values themselves (`180` and `365`, not an object), and the reason names the attribute. When several attributes differ, use objects keyed by attribute name on both sides. The reason also says where the client's value comes from (the ordinance, the fee schedule, a finding id). The validator refuses a departure without a reason.
2. Open one `decision` with `tyl_epl_spec_item_create`: `decision_kind: departure`, `party: client`, `state: open`, `blocks` naming the item, `raised_from` naming the profile findings behind the client's value, a `question` in plain terms that states both values, and `proposed` set to what you suggest, as a proposal. Search first with `tyl_epl_spec_item_search` (kind `decision`) so you never open a second decision for the same departure.
3. Leave other attributes that match the baseline as `have`: a departure on one attribute does not make the work class, workflow or fees a gap.

## 6. Report

Give the consultant, with counts from what you recorded, not tallied by eye:

- the baseline build, and what you read in the client's environment;
- what can be reused, by name, and where it exists (baseline or client environment);
- each departure: the baseline value, the client's value, the reason, and the decision raised;
- what must be created, and what is `tbd` and why;
- that every decision is open and only a person answers it, with `epl decision answer --id <decision id> --answer "<answer>" --by "<name>"` or `epl decision defer`, and only a person confirms items.

Finish with the assumptions you made and what is still TBD.
