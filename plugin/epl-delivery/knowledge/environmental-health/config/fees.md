# Config: Fees, Fee Templates & Proration

*How fees are configured in EPL. Distilled from the Fee Setup Guide (2023). Cite as
`[GUIDE: Fee Setup]`. Deepens `../data-model.md §4.5` and grounds discovery items #12–16 (fees,
proration, discounts/penalties, GL, charge timing) and #21 (auto-invoice). Fees are Tier-0
reference data (`../build-sequence.md`).*

---

## The five fee types

| Fee Type | Charges | Re-fires? |
|---|---|---|
| **Fixed** | Flat rate (e.g., $385 permit fee) | no |
| **Percentage** | % of an amount (e.g., 10% of valuation) | **yes — re-fires if the value changes** |
| **Calculated** | Set rate × a field input (e.g., $50 per seat/unit) | per input |
| **Adjustable** | Tiered rate by input band (e.g., $10/unit for 0–5, $20/unit for 6–10) | **no — once invoiced/paid, does not re-fire** |
| **Late** | Business Licensing late fee off a reference date; flat, %, or both | per late evaluation |

*(A&D: map each client fee to a type. Risk/seat/sq-ft/unit fees are usually Calculated or
Adjustable; valuation fees are Percentage.)*

## Build order (`[Fee Setup]`)

Fee Schedules → Payment Methods → GL/AR Accounts → **Fees** → **Fee Templates** → attach template
to Case Type/work class. Optional pre-reqs (configure first if used): Fee Deletion Reasons,
Discounts, Fee Proration Schedules, Account Types, Billable Rate Types, Fee Constants, CPI
components.

## Fee Schedules — time-based fee amounts

A **Fee Schedule** sets effective date ranges for a fee amount, so an increase (e.g., new rates
Jan 1) is configured by expiring the old amount and starting the new one. The **fee date** (see
workflow Assess Fees action) determines which schedule applies. *(A&D: capture whether fees
change annually and on what effective date — drives fee schedules.)*

## GL / AR Accounts (#15)

Fees post to **GL accounts** (and AR accounts). Required for cashiering/financial posting. *(A&D:
get the GL/revenue account per fee — a hard requirement for go-live financials.)*

## Fee Inputs & Expressions

- **Fee Inputs** — values the fee calculation reads (custom fields, quantities). A fee can be
  driven by a **Fee Input Expression** (formula) and inputs can be hidden or user-entered.
- **Fee Constants** — reusable named values added to a template.
- Inputs often come from the **Additional Info** custom fields (see `custom-fields.md`) — which
  is why those tabs feed fees (noted in `../runtime/operational-permit-intake.md`).

## Proration (#13)

- **Subject to Fee Proration** flag + **Fee Proration Schedules** control prorating (e.g., a
  permit issued mid-cycle charged a partial fee).
- **Prorate Input** governs the basis. *(A&D: confirm whether fees prorate and on what date basis
  — common for annual permits issued mid-year.)*

## Discounts, Penalties, CPI (#14)

- **Discounts** are configured then **added to a fee template**.
- **Late fees** (BL module) handle penalties off a reference date.
- **CPI (Consumer Price Index)** components allow automatic annual fee increases by a CPI type/
  schedule with a reference date. *(A&D: if the client escalates fees by CPI, that's built-in — no
  manual re-keying.)*

## Fee Templates & charge timing (#16, #21)

- **Fee Templates** bundle fees and attach to a permit type/work class.
- **When fees fire** is controlled by the **workflow Assess Fees action** and its *Compute Fees On*
  option (Approve/Create/Fail/Redo/Skip) — see `workflow.md`. Auto Invoice + Require Full Payment
  live there too.
- **A Compute Fees IO must exist** for fees to calculate — ships preconfigured per module (see
  `../integrations/io-automation.md`).
- **Use Main Fee Template** vs. action-attached template determines whether a fee fires once or
  per action version.
- **Edit Invoice Options** controls invoice-level behavior.

## A&D takeaways

- Classify each fee (Fixed/Percentage/Calculated/Adjustable/Late) — determines re-fire behavior.
- Capture **GL accounts**, **proration basis**, **discounts/penalties**, and any **CPI
  escalation**.
- Fee **timing** is a workflow decision (Assess Fees action), not just a template setting.
- Confirm the **Compute Fees IO** exists for the module and any net-new fees are wired to it.
