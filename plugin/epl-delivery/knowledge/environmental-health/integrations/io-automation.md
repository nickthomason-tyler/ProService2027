# Automation: Intelligent Objects (IO) & Intelligent Automation Agent (IAA)

*How EPL automates notifications, fee computation, status changes, holds, and alerts. Distilled
from the Intelligent Object (IO) & Intelligent Automation Agent (IAA) Setup Guide (2023). Cite as
`[GUIDE: IOIAA]`. Grounds discovery item #45 (notifications/alerts) and is the engine behind
GeoRules (`../gis/gis-and-georules.md`) and auto-invoicing (`fees.md`). IOs are configured
**after all other module configuration** is complete.*

---

## IO vs. IAA — reactive vs. proactive

- **Intelligent Object (IO)** — **reactive**. Fires each time data meets criteria (on save). Can
  trigger GeoRules, compute fees, and generate emails, errors, alerts, holds, status changes.
- **Intelligent Automation Agent (IAA)** — **proactive**. Sets values, generates emails, automates
  actions on a schedule. **Cannot** create alerts or errors. Relies on the **Intelligent Query
  Processing Windows Service task running once a day.**

*(A&D: time-based notifications — "permit expires in 30 days," "inspection due" — are typically
**IAA** and depend on that daily service task; event-driven ones — "email when status = Issued" —
are **IO**.)*

## How an IO is built

1. **Details** — Name (convention: ACTIONTYPE in caps, e.g. `EMAIL: Permit Status is Issued`),
   Module, **Data Source**, Enabled toggle, and **timing**: Client / Server / Post Process (pick
   one).
2. **Conditions** — AND/OR condition groups over standard or custom fields. Operators: `= <> is
   changed is blank is not blank`. Use **`is changed`** to prevent looping. Prefer dropdown-backed
   fields over free-text.
3. **Actions** — what fires when conditions are met (table below).

### ⚠ Timing gotchas (matter for A&D)

- **Client-side IOs do NOT run in Civic Access** (online). Anything that must fire on an online
  submission must be **Server** or **Post Process**. (Same limitation as client-side GeoRules —
  see `../gis/gis-and-georules.md`.)
- **Post Process** depends on the **Workflow Action Post Processing** Windows Service task (Tyler
  recommends every 1 minute) — so a Post-Process IO can lag up to that interval.

## Action types (the EH-relevant ones)

| Action Type | What it does |
|---|---|
| **Email / Email with Attachment** | Notify users or contacts on an event (uses Email Settings in System Settings). Variants: Email when Assigned To changes, **Email when Inspection is Finalized**, Email to Case Contact |
| **Alert** | Text-only popup reminder to a back-office user (not for Civic Access) |
| **Apply Hold** | Places a hold when conditions met — *Alert Message Only* or *Stop Action & Alert*. (Not available for Code Case module) |
| **Compute Fees** | Automates fee calculation — **required** to make fees fire (ships preconfigured per module; see `fees.md`) |
| **Set Value** | Auto-set a field — e.g., change status to Issued based on a workflow step/action |
| **Geo Rule** | Fires a configured GeoRule (required for any GeoRule to run) |
| **Auto-Receive Submittal** | Auto-receives a submittal that isn't first in priority order |
| **Attach Document** | Attaches a document on a workflow step/action |

Non-functional: **Calendar Due Dates**.

## Notifications for EH — how to think about #45

Map each desired alert to a trigger:
- **Expiration reminder** → IAA (scheduled, daily service task) emailing the billing/site contact.
- **Inspection due / overdue** → IAA scheduled, or IO on inspection scheduling.
- **Failed inspection / critical violation** → IO (Email when Inspection is Finalized + condition
  on result/score), possibly **Apply Hold**.
- **Status change to Issued** → IO Set Value + Email.

Each is a distinct IO/IAA to build. **A&D:** enumerate the client's required notifications and
whether each is event-driven (IO) or time-based (IAA), because time-based ones carry the
daily-service-task dependency.

## A&D takeaways

- Notifications aren't a single toggle — each is an IO or IAA with conditions + an email/action.
  Inventory them explicitly (#45).
- **Compute Fees IO must exist** or fees won't calculate (ships per module; custom fees may need
  a new IO).
- **Auto-invoice on renewal** and GeoRules both run through this engine.
- Watch the **Civic Access client-side limitation** and the **Windows Service task dependencies**
  (Post Process; IAA daily) — recurring themes tied to `../gotchas.md`.
