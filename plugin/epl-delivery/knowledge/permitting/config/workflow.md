# Config: Workflow (Templates, Steps, Actions, Reviews, Inspections)

*Owned by the `permit-workflow` specialist. Adapted from the ECHO-CX EH pack
(`config/workflow.md`, distilled from the Tyler Workflow Setup / Functionality and Review
Management guides — cite as `[GUIDE: Workflow Setup]` etc.), re-pointed at Permitting and
verified against the sandbox schema. Tables: `../data-model.md` §3. Read query:
`permit-workflow`; audit: `audit-workflow`.*

---

## The model: Templates → Steps → Actions

- A **workflow template** (module = *Permit Management*, `WFTEMPLATE.WFENTITYID` = 1) is attached
  to each type–work class (`PMPERMITTYPEWORKCLASS.WFTEMPLATEID`, exactly one, NOT NULL).
- A **step** groups actions (e.g. *Review*, *Issue Permit*, *Trade Permits*, *Inspections*).
- An **action** does something: receives a submittal (starts reviews), creates an inspection,
  assesses fees, creates a sub-permit, generates a report, logs an activity, etc.
- Steps and actions are **library rows reused across templates**; the template only holds the
  placement rows (`WFTEMPLATESTEP`, `WFTEMPLATESTEPACTION`). See gotcha 5.

**Build order** `[GUIDE: Workflow Setup]`: actions → steps → template (attach steps + actions) →
attach template to the work class.

## Priority vs. sort order

- **Priority** (`WFTEMPLATESTEP.PRIORITYORDER`, `WFTEMPLATESTEPACTION.PRIORITYORDER`) = logical
  order; lower priority must complete first. **Priority beats sort.**
- **Sort** (`WFTEMPLATESTEP.SORTORDER`, `WFTEMPLATESTEPACTION.SORTORDER`) = display order among
  items with the same priority; does not force order.
- Same priority + same sort → alphabetical, any order.
- **Auto Fill** (`WFTEMPLATESTEP.AUTOFILL`, `WFTEMPLATESTEPACTION.AUTOFILL`) adds the item to the
  case automatically; off = user adds it manually.
- Sandbox pattern: most permit templates use priority 0 everywhere and drive order with sort only
  (sequence suggested, not enforced) `[DB]`.

## Action types that matter for Permitting

| Action type (id) | Does | Prerequisite |
|---|---|---|
| **Receive Submittal** (1) | Receives plans and starts item reviews (Building, Fire, Planning/Zoning …); review types auto-add or are optional per `PLSUBMITTALTYPEITEMREVIEWTYPEX.AUTOADD` | Submittal type + item review types |
| **Inspection** (6) | Creates an inspection to schedule; **Inspection Set** (`WFTEMPLATESTEPACTION.INSPECTIONSET`) gates scheduling order; **Auto Receive** auto-creates the next version on fail | Inspection type |
| **Assess Fees** (20) | *Optional, for specific scenarios only*: computes fees at a workflow point per *Compute Fees On* (`WFACTION.COMPUTEFEEACTIONTYPEID`), from the work class template or its own template. Normal fee assessment needs no action | Fee template |
| **Create Sub Permit** (8) | Spawns a trade permit (e.g. Electrical/Mechanical/Plumbing (Non-Residential, New)) | Target type + work class pair must exist |
| **Create Report** (13) | Generates e.g. the permit document (`PM_Standard_Permit.rpt`) | Report |
| **Generic Action** (5) | A manual gate ("Confirm Application Completeness") | — |
| Permit Activity (11), Task (15), Create Plan/Code/Object case, Hold Meeting/Hearing | as named | the respective type |

Non-functional per the guide: Create Work Order, Stop Workflow, and several *Compute Fees On*
options (Delete, Link, Load Action, None, Receive Submittal) `[GUIDE: Workflow Setup]`.

## Reviews (Permitting is where they belong)

Review Management's **standard reviews** (Manage My Reviews) and **eReviews** (Review
Coordinator + Bluebeam Studio Prime) are documented for **Plan and Permit** `[GUIDE: Review
Management]`. A Receive Submittal action's submittal type lists the item reviews; review due days
come from `PLSUBMITTALTYPE.DAYSUNTILDUE` / `PLITEMREVIEWTYPE.DAYSUNTILDUE`. eReviews also needs
Bluebeam licensing and a Tyler install request. *(This reverses the EH caveat: reviews don't work
for operational permits, but they are core for building permits.)*

## Assess Fees action (only when a scenario needs it)

**A workflow does not need an Assess Fees action for fees to be assessed.** The interface computes
fees from the work class fee template on its own `[NOTE: Nick 2026-11-02]`; the sandbox *Pool* and
*Spa* templates have none. Don't flag its absence. Use one only when fees must fire at a specific
workflow point, or re-fire per action version. When you do, these are the options:

- **Compute Fees On:** Approve / Create / Fail / Redo / Skip are the functional ones.
- **Auto Invoice** and **Require Full Payment** on completion.
- **Use Main Fee Template** vs. an action-attached template: re-firing fees (each re-inspection or
  resubmittal) belong on a separate template attached to the action; one-time fees on the main
  template.
- **Re-Calculate Fees** (2023.1+) reruns after valuation or custom field inputs change.

## Completion behaviour

- **Complete Type** (`WFACTION.WORKFLOWCOMPLETETYPEID`): Manual / Automatic / **Both** (sandbox
  default).
- **Allow Redo** + the inspection re-inspection flag → v.2, v.3 inspections; **Auto Receive**
  creates the next version on fail.

## Typical building-permit template (sandbox *Building (Non-Residential)* / New)

1. **Review** — Confirm Application Completeness (Generic) → Building Review (Receive Submittal:
   Fire, Building, Planning/Zoning auto-add)
2. **Issue Permit** — Create Report `PM_Standard_Permit.rpt`
3. **Trade Permits** — Create Sub Permit: Electrical / Mechanical / Plumbing (Non-Residential, New)
4. **Inspections** … (run the `permit-workflow` query for the full list)
