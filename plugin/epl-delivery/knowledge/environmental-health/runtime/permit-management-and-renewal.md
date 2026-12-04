# Runtime: Operational Permit Management & Renewal

*How staff process, inspect, and renew operational permits. Distilled for A&D relevance from the
2025.1 EH "Manage and Renew Operational Permit" User Guide. Cite as `[GUIDE: Manage & Renew]`.
Contains several version-gated limitations a consultant must surface during scoping — see the
⚠ CAVEATS section, which is the highest-value part of this file.*

---

## Managing a permit (tabs)

Summary, Details, Location, Industry Classification, Additional Info, Workflow, Linked Records,
Holds, Contacts, Fees, Bonds, Activities, Time Tracker (if configured), Files, Print Documents,
Conditions, Hazardous Materials (if configured), Tasks, Internal Notes, Object Cases (if
configured), Inspection Cases, Communication, History.

- **Details:** Operational Permit **Type is locked**; **Classification** editable only *before
  the workflow starts* (and only if the role allows; may require undoing generic workflow
  actions first). Risk drives inspection frequency (see below). Hours of Operation captured here.
- **Workflow:** the business process (reviews, inspections, issuance). Health inspections are
  usually **scheduled as workflow steps**.
- **Fees:** adjust / delete (with notes) / bulk-delete / add / invoice / pay. Deleted fees remain
  visible (struck through) and stop counting.
- **Conditions:** now available on Operational Permits (also Business Licensing, Rental) — needs
  conditions + conditions-restriction setup.
- **Activities / Tasks / Time Tracker / Bonds / Holds** behave as common components.

## Inspections on operational permits

- Created via **workflow** or **inspection case** (recurring). One-off inspections can be linked.
- **Inspection-case scheduling rule:** EPL schedules the next inspection based on the **inspection
  type recurrence when its risk matches the operational permit's risk.** *(Same alignment
  requirement documented in `../gotchas.md` #1 support issue.)*
- On **renewal, inspection cases and inspections transfer** from the expired permit to the new
  one, and show on both permits' Summary tabs (history preserved).
- Operational-permit inspections show **Summary, Temperatures, Violations** tabs (plus
  Non-Compliance if configured) — and **do NOT have a Checklist Items tab** like non-EH
  inspections.
- Violations are marked **IN / OUT / N/O / N/A** per item, organized by Category Group → Category.
  Out-of-compliance items capture Severity (drives correct-by timing), Correct By Date, Repeat,
  Corrected On-site, Code References, predefined comments, corrective actions, attachments,
  and re-inspection history.

## Renewal — three methods

1. **Single** — from Manage Operational Permit (RENEW → CALCULATE FEES → **Renew & Pay** or
   **Skip Payment / Renew & Invoice**). Cash/check pushes to Cashiering; credit card uses a
   separate Cashiering page.
2. **Batch** — from the Renew Operational Permit app; groups renewals (e.g., for invoicing).
   Ineligible permits are flagged with a warning. Requires **Business License Batch Renewal**
   settings + role permissions.
3. **Bulk** — from Advanced Search → BULK RENEW → queued in **Scheduled Bulk Renewals**.
   Non-renewable cases are listed with reasons; others proceed.

**⚠ Renewals may run after business hours** (configurable), so results may not appear until the
next business day. Verify via a case's updated Details (dates/status) or the Scheduled Bulk
Renewals log.

## ⚠ CAVEATS — version-gated / non-functional (surface these in A&D)

These are stated in the guide and directly affect what you can promise a client:

- **Item reviews / eReviews for operational permits:** although item reviews appear in **Manage
  My Reviews**, the functionality is **not currently available**, and the **Review Coordinator
  app is not available** for operational permits — described as future functionality.
- **`BULK UPDATE` is not currently functional** for operational permits (bulk *renew* works).
- **Mobile:** operational-permit inspections **do not display in the current mobile inspections
  app** (they show on the Inspection Manager Dashboard). Tyler is developing a dedicated mobile
  app for operational-permit inspections. *(Cross-check `mobile-inspections.md`.)*
- **Hazardous Materials tab:** only **California** jurisdictions currently use it; slated for all
  EH jurisdictions in a future release.
- **Account / Linked Account Balance** fields are **not functional** for operational permits.
- **Print Documents:** EH inspection reports/documents (Food Inspection Report, Non-Scoring
  Health Inspection, Operational Permit, Operational Permit Renewal, Batch/Listing reports, etc.)
  are **NOT included with EPL installation** — the implementation consultant must upload them.
  *(A&D: this is a concrete deliverable to scope — plan report development.)*

## Non-renewing operational permits

Non-renewing permits **do not change status and do not expire**. Instead, administrators
configure **recurring fees** via Recurrence / License Cycle / License Cycle Recurrence; the
**Expiration Date marks when the billing cycle expires** (2023.3 enhancement). Once recurring
fees are paid, Application/Renewal Date, Expiration Date, and Operational Permit Year roll to the
new cycle. *(A&D: for "perpetual"/non-expiring permits, model the billing cycle, not renewal.
Confirm whether the client expects annual invoices without a renewal action.)*

## A&D takeaways

- Decide renewal method(s) the client needs (single vs. batch vs. bulk) — each has setup
  prerequisites (batch-renewal settings, role permissions).
- Explicitly set expectations on the **non-functional items above** so nothing is over-promised.
- **Report development is in-scope work** — EH inspection/permit documents ship empty.
- Non-renewing permits are a billing-cycle model, not a renewal model.
