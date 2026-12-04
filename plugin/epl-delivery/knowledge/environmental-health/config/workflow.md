# Config: Workflow (Templates, Steps, Actions, Reviews)

*How workflows are configured and used in EPL. Distilled from the Workflow Setup Guide (2023),
Workflow Functionality User Guide (2023), and Review Management Setup Guide (2023). Cite as
`[GUIDE: Workflow Setup]`, `[GUIDE: Workflow Functionality]`, `[GUIDE: Review Management]`.
Workflow templates are a Tier-2 build (see `../build-sequence.md`) and every work class carries
one — this is core EH config.*

---

## The model: Templates → Steps → Actions

- A **Workflow Template** is a reusable set of steps/actions attached to a **work class** (each
  work class has exactly **one** template). Template Module for EH = **Business License**.
- A **Step** groups/categorizes actions (e.g., "Review", "Inspection", "Issuance").
- An **Action** is the unit that *does* something — creates an inspection, receives a submittal,
  assesses fees, creates a sub-record, logs an activity, etc.

**Build order** (`[Workflow Setup]`): create actions → create steps → build template attaching
steps+actions → attach template to the work class. Steps and actions are created independently
and reused across templates.

## Priority vs. sort order (the behavior consultants must understand)

- **Priority order** = logical order; forces users to complete lower-priority steps/actions
  first. **Priority takes precedence over sort.**
- **Sort order** = visual order only, among items sharing the same priority; does **not** force
  completion order.
- All same priority + same sort → items display alphabetically, completable in any order.
- **Auto Fill** adds a step/action to the visible workflow automatically; off = user adds it
  manually (must still exist on the template).

## Action types relevant to EH

From the Workflow Action Types table (`[Workflow Setup]`). Each requires its prerequisite to exist
first:

| Action Type | Does | Prerequisite |
|---|---|---|
| **Assess Fees** | Generates fees per *Compute Fees On* | Fee + fee template (see `fees.md`) |
| **Inspection** | Creates an inspection for scheduling | Inspection type (the EH violation/risk setup) |
| **License Activity** | Logs a business-license/OP activity | Activity type |
| **Create Report** | Auto-generates a report | Report (see `reports.md`) |
| **Task** | Creates a task | Task type (Global Setup) |
| **Generic Action** | Records nothing specific (a manual gate) | none |
| **Receive Submittal** | Receives a submittal (reviews) | Submittal type (Review Mgmt) — *see EH caveat below* |
| Create Business License / Sub Permit / Object Case / Plan Case | Creates linked records | the respective type |

Non-functional per the guide: **Create Work Order**, **Stop Workflow**, and several *Compute Fees
On* options (Delete, Link, Load Action, None, Receive Submittal).

## Assess Fees action — options that matter for A&D

- **Compute Fees On:** Approve / Create / Fail / Redo / Skip (these are the functional ones).
- **Auto Invoice** (generate invoice when action completes) and **Require Full Payment**.
- **Use Main Fee Template** vs. a fee template attached to the action. Rule: if a fee must
  re-fire per version of an action (e.g., each failed inspection/received submittal), put it on a
  **separate fee template attached to the action**; if once only, put it on the main template and
  toggle Use Main Fee Template.
- **Re-Calculate Fees** button (2023.1+) reruns calculation if a valuation/custom-field input
  changed after fees were assessed.

## Action completion behavior (Complete Type / Pass-Fail-Redo)

- **Complete Type:** Automatic / Manual / **Both (recommended)**.
- **Pass / Fail / Redo descriptions** control how the outcome displays (green/red text) and the
  labels users see. **Allow Redo** lets an action run more than once — works with the inspection
  **Re-Inspection flag** to auto-create v.2, v.3 of an inspection.
- **Auto Receive** on an inspection action auto-creates the next version when a user creates and
  fails an inspection in the same workflow.
- **Inspection Set** value gates scheduling: unresolved noncompliance blocks creating inspections
  with a higher set value (noncompliance codes need extra config — see inspection setup).

## Runtime color coding (`[Workflow Functionality]`)

Gray = not started · Blue = in process/under review · Green = complete/approved/passed ·
Yellow strikethrough = skipped · Purple = inspection partially passed, redo → v.2 · Red =
failed/incomplete/unresolved. Users pass/redo/skip/fail/delete via overflow actions; permissions
are granted per **User Role** (see `global-setup.md`).

## ⚠ Reviews and EH operational permits

Review Management defines two review processes — **standard reviews** (Manage My Reviews) and
**eReviews** (Review Coordinator + Bluebeam Studio Prime integration). Both are documented for
**Plan and Permit** modules. This corroborates the runtime caveat (`../runtime/permit-management-
and-renewal.md`): **item reviews / Review Coordinator are not currently functional for operational
permits.** eReviews additionally requires Bluebeam licensing and a Tyler install request. **A&D:
do not scope an eReview/review-based approval workflow for operational permits** — design OP
approvals with Generic Action gates, inspections, and fee/activity actions instead.

## A&D takeaways

- Map the client's real business process to steps/actions before building; name actions/steps
  with a convention.
- Decide fee timing via Assess Fees actions (Compute Fees On) and whether fees re-fire per
  version.
- Confirm which steps are Auto Fill vs. manual, and the priority/sort strategy (sequential vs.
  any-order).
- Reviews/approvals for OPs must use gates/inspections, not the review apps (not functional for
  OPs).
