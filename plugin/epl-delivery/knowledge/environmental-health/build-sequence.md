# EH Build Sequence — Configure in This Order

*Each tier depends on the tiers above it. Do not configure an object before its prerequisites
exist. Cite this file (`build-sequence.md`) when answering "what order" / "what first" questions.*

> **Core principle:** ~80% of a clean EH implementation is *discovery of reference data* (fees,
> workflows, recurrences, violation libraries, risk tiers). The build itself is fast once that
> data is confirmed. Spend the effort in discovery — that is what the Assess & Define phase is
> for.

---

## Tier 0 — Foundational reference data
1. **System Settings** (License module, batch renewal, mobile)
2. **Integration Settings** & **Windows Service Tasks** *(incl. Process Operational Permit
   Recurrence Update — required for risk scheduling)*
3. **User Roles, Forms, Record Types**
4. **Custom Field Layouts** (internal + online)
5. **Fees** → **Fee Templates** (with discounts, prorate dates, fee inputs)
6. **Recurrences / Cycles**
7. **Attachment Groups, Hold Types**
8. **Risk Types**
9. **Contact Types, Activity Types, Professional License Types**

## Tier 1 — Inspection & violation framework
10. **Violation Libraries** → categories → items → ratings → enforcement/corrective actions
11. **Inspection Types** (link violation library, recurrence, risk, checklist, scoring)

## Tier 2 — The permit
12. **Workflow Templates** (Template Module = Business License)
13. **Business Company Types** (business/site containers)
14. **Business License Types** = Operational Permits, all tabs
15. **Intelligent Objects / Queries / Actions**
16. **Reports**

---

## Renewing vs. non-renewing permits

| | Renewing | Non-renewing |
|---|---|---|
| Is Renewable | ON | OFF |
| Renewal Workflow | Required | Not needed |
| Cycle | Renewal Cycle | Minimal |
| Use case | Annual food permit, pool permit | One-time / event permits |

## Sign-off checklist before build begins
- [ ] Program scope confirmed (which EH programs, renewing vs. not)
- [ ] Fee schedule confirmed with amounts, calc methods, GL accounts
- [ ] Cycles / renewal periods confirmed per program
- [ ] Risk tiers and frequencies confirmed and aligned permit↔inspection
- [ ] Violation libraries sourced (items, points, critical flags, scoring method, rating bands)
- [ ] Workflow steps and reviewers confirmed
- [ ] Required contacts, custom fields, and documents confirmed
- [ ] Windows Service Tasks identified (incl. recurrence update)
- [ ] Integrations scoped (GIS, cashiering, state/CERS, IVR)
- [ ] User roles and security mapped
