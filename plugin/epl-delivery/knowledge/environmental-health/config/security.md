# Config: Users, User Roles & Security

*How access, roles, and permissions are configured in EPL. Distilled for EH-consulting relevance
from the User and User Role Setup Guide (2024). Cite as `[GUIDE: User & User Role Setup]`. This
fills workbook §J (User roles / security), previously unsourced.*

---

## Model: roles carry the rights; users get a role

A **user role** establishes the security rights/privileges for a group of users (e.g., System
Administrator, Reviewer, Sanitarian, Cashier, Code Enforcement). Users are assigned a role, plus a
**department** and optionally **teams**. Search existing roles before creating new ones (avoid
duplicates).

- **Details tab:** Name + Description. *(Map URL, Use Enterprise License, and Can Override Geo Rules
  Block have **no current functionality** — don't rely on them.)*

## The EH-critical mapping

> **To configure access to Environmental Health-related apps, select the `Operational Permit
> Management` form.** `[GUIDE: User & User Role Setup]`

EH runs on the Operational Permit / Business License modules, so EH user-role rights live under
**Operational Permit Management** (and **Business License** for BL-based EH programs) — not a form
literally named "Environmental Health."

## Forms tab — module/app rights

The **Forms** tab grants rights to EPL modules ("forms") and their subforms. Per module → area →
subform, mark the four standard permissions:

| Permission | Grants |
|---|---|
| **Visible** | View + read-only print of reports |
| **Allow Add** | Create new records |
| **Allow Update** | Modify existing records |
| **Allow Delete** | Delete records |

- Mark **Visible** at the main heading (whole module), an area heading (e.g., Permit Setup), or an
  individual subform — cascading granularity.
- **Viewer / Search subform:** mark Visible + Allow Add on a module's **Search** subform to expose
  that module's card in **Advanced Search**. (Review Search works the same way — see
  `../reviews/review-setup.md`.)
- Not every feature needs all four toggles marked; some need only a subset.

## Common EH permission recipes

- **Batch renewal** (renew many BL/OP/rental records at once): mark Visible + Allow Add on the
  module's *Viewer → Search* subform **and** Visible + Allow Add + Allow Update on the *Viewer →
  Batch … Renewal* subform (Business License / Operational Permit / Rental Property). Works with
  **System Settings → System Wide → Business License Batch Renewal**. *Allow Delete does not apply.*
  (Ties to the renewal-method discovery item; see `../runtime/permit-management-and-renewal.md`.)
- **Review roles** (reviewer, coordinator, team lead): the specific Global-Apps rights and Review
  Management security toggles are detailed in `../reviews/review-setup.md` (Review Coordinator,
  Manage My Reviews, Review Management dashboard, Review Search; plus Security-Options toggles for
  reassignment, file status/deletion/download, plan-review-item admin).

## Security Options tab

Beyond form rights, the **Security Options** tab holds cross-cutting toggles grouped by area
(e.g., **Review Management** — see reviews files). These govern behaviors that aren't a simple
add/update/delete on one module.

## Assignments

- **Assigned Users** — which users hold this role.
- **Assigned Departments** — department drives item-review routing (the indirect user↔item-review
  link — see `../reviews/review-setup.md`, MTGRADPU step 5) and other department-filtered behavior.
- **Assigned Teams** — teams power the Inspection Dashboard, Review Management dashboard, and
  eReview task assignment (see `../reviews/review-operations.md`).

## Version note

- **EPL 2023.1+**: several subforms were removed (Code/Impact/Permit/Plan/Project Apps, Global
  Apps–Maps, Inspection Apps–Schedule & Assign, Manage Inspectors); and users with module
  **Visible-only** permission can view action details in case **Workflow** tabs.

## Discovery questions (workbook §J)

1. What roles exist operationally — sanitarian/inspector, front-counter/intake, plan reviewer,
   supervisor/team lead, cashier, system admin — and what can each do (view/add/update/delete) per
   EH module?
2. Do inspectors need mobile/offline rights? Reviewers need Review Management apps? (cross-ref
   reviews files)
3. Is **department** structure defined (it drives review routing and filtering)?
4. Are **teams** used (review/inspection assignment groups, multiple team leads)?
5. Who administers roles post-go-live (ties to the maintenance-owner open item, workbook #50)?
6. Any batch/bulk renewal operators needing the specific recipe above?
