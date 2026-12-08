---
name: config-fees
description: Builds the library fees of an approved spec version in the bound EPL sandbox or test environment through the epl-config tool, marks each built fee item built, and reports what was written and what a person still owes (GL accounts). Use when asked to build, create or configure fees, a fee item or a library fee from the approved spec, to bring fee items to built, or to build the fees before the fee template. It builds only Fixed fees that name a new library fee, never retries a refused fee with other values, and never edits the spec.
---

# Config fees

Build the fee items of an approved spec version, one change set per fee, through `tyl_epl_config_change_set_create`. The server builds every value from the approved item, so you never pass an amount, a name or a GL account. You choose which items to build, in what order, and you report what happened.

## What this builds

- A `fee` item that names a new library fee (`library_fee_name`) and is `Fixed` with a `rate`. The operation is `library-fee-create`.
- A fee item that names `library_fee_existing` has no library fee to create: the fee already exists and the fee template finds it by name. Do not build it, do not mark it built, and do not edit it.
- A `Calculated` fee is not built by this tool. If the tool refuses one, that is a refusal to report (section 4), not a problem to solve.
- This builds the library fee only. Putting it on its fee template is a separate item (`fee_template`, operation `fee-template-create`), built after the fees. Say so in the report.

## 1. Find the environment and the items

1. Call `tyl_epl_db_environment_get` and take `environment_id` from it. Never guess an environment id or use a name from the prompt.
2. One named fee: call `tyl_epl_spec_item_get` with `item_id` and the approved `version`. Check it is a `fee` item.
3. Several fees, or "the fees": call `tyl_epl_spec_plan_get` for the approved version. Build the steps whose operation is `library-fee-create`, in the order the plan gives. Read the `skipped` reasons for fee items and report each one. If the plan reports a problem, stop and report it: nothing is planned while a problem stands.

A step the plan lists is confirmed and not yet built. An item skipped as "already built" has nothing to do, and one skipped because a change set is logged but not marked built needs only the status update in step 3, never a second create.

## 2. Build each fee once

Call `tyl_epl_config_change_set_create` with `environment_id`, `spec_item_id` and `spec_version` (the approved version number). One call per fee. Never call it twice for the same item.

## 3. Check the result, then mark it built

The result is good only when `committed` is true, `rows_changed` equals `rows_expected` and `logged` is true. The server writes the change log entry itself, so you never call `tyl_epl_spec_change_create`.

For a good result, call `tyl_epl_spec_status_update` with the `item_id` and `status` `built`. Marking it built is part of the build, not a follow-up to offer. Never set any status but `built`: confirming and validating belong to others.

If the result is not good, do not mark the item built. Report the result as it came.

## 4. When a call is refused

Report the refusal in the tool's own words, say that nothing was written, and stop for that item. A person decides the way forward: change the item in the spec, or extend the tool. Do not:

- change the item (`tyl_epl_spec_item_update`), for example turning a Calculated fee into a Fixed one or dropping `per_n_units`;
- retry with other values, guess an amount, or reach the same result by another route;
- mark the item built.

With several fees, carry on with the others that do not depend on the refused one.

## 5. Report

For each fee built, state only what the item and the result hold:

- the library fee name (`library_fee_name`), its type and amount (`fee_type`, `rate`), the change set id and the operation;
- rows expected and rows changed, from the result.

Then add:

- **GL accounts.** When the item states no `gl_debit` and `gl_credit`, the library fee carries the placeholder account `PENDING ASSIGNMENT` on its GL rows. Say so, and list the real accounts as TBD for a person to assign. Never state a GL account number the item does not hold.
- **Fee template.** The fee is not on its fee template yet. The template's own item links it by name when that item is built.
- **Not built.** Each fee item left alone, with its reason: names an existing library fee (name it), already built, or refused.

End with a short list of assumptions made and TBDs left open.
