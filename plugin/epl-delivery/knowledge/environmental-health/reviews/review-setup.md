# Reviews: Setup (Standard & eReviews)

*How the review process is **configured** in EPL. Distilled for EH-consulting relevance from the
Review Management Setup Guide (2023, updated 3/2025). Cite as `[GUIDE: Review Management Setup]`.
For how reviews **run** day-to-day see `review-operations.md`; for the markup engines see
`ereviews-engines.md`.*

---

## ⚠ Applicability boundary (read first — this is the EH decision point)

EPL has **two** review processes, with **different module scope**:

| Process | Available on | Notes |
|---|---|---|
| **Standard review** | Plan & Permit cases **and** Business, Professional, and Rental Property **licenses** | Submittal received on the case Workflow tab; reviewers work in Manage My Reviews; visibility can be exposed online in Civic Access. |
| **eReviews (electronic)** | **Plan and Permit modules** (+ Business licenses and OPs per the 2024.3 Manage My Reviews guide) | Adds Review Coordinator + Civic Access + a markup engine (Bluebeam **or** DigEplan). **NOT** offered for professional licenses or rental properties. |

**What this means for Environmental Health:**
- EH built as a **Business License** (for example, a body art program) → **standard item-reviews are
  available.** Whether **eReviews** apply depends on version — see the discrepancy note below.
- EH built as an **Operational Permit** → the older EH user guides say reviews / Review Coordinator
  are **not functional for OPs**; the **2024.3** Manage My Reviews guide lists operational permits
  among supported cases. **⚠ VERSION DISCREPANCY — confirm against the client's actual EPL version
  before promising any review capability on an OP-based program.** Do not silently assume either way.

*(This sharpens the earlier "reviews not for OPs" limitation: the firmer, always-true rule is that
electronic eReviews are Plan/Permit-centric and never apply to professional/rental licenses; the
OP question is version-dependent.)*

---

## The two review objects

- **Item review** — an individual review within a submittal, routed to a person/department/team.
- **Submittal** — the packaged action (on a case workflow) that contains item reviews.

## Assignment priority — "MTGRADPU" (the order EPL uses to assign an item review)

When a submittal is received, EPL assigns each item review by walking this priority order:

1. **M**anage **T**eam — item-review type configured to a team; first team member to open it gets it reassigned to them (team lead retains access).
2. **G**IS — type configured to a GIS Zone Data Source → assigned via Zone Reviewer Mappings.
3. **R**eview Team — reviewers assigned at the case level.
4. **A**llowed Users — type configured to specific users; multiple users → EPL load-balances.
5. **D**epartment — assigned by the user's department (type must also be assigned a department).
6. **P**lan/Permit assigned-to — the case's assigned user.
7. **U**nassigned — fallthrough.

*(Memory hook: the guide names it the MTGRADPU acronym.)*

## Suggested setup order (per the guide)

1. **Departments** (usually pre-plan-config) → 2. **Users** + assign departments → 3. **User Roles**
→ 4. **Team Configuration** → 5. **Item Review Statuses, Item Review Types** → 6. **Submittal
Statuses, Submittal Types** → 7. **Review Sets** → 8. **Review Correction Type Categories & Types**
→ 9. **Condition Categories, Condition Library, Condition Restrictions** → 10. **Bluebeam** (if
eReviews) → 11. **Windows Service Task Settings** → 12. **System Settings for eReviews** →
13. **File Statuses, File Categories, File Sets** → 14. **Civic Access settings** → 15. **Workflow
Templates** → 16. **Permit/Plan Types** (to update File Sets).

## Key configuration objects

- **Departments** — link users ↔ item-review types (indirect link that limits who may approve an
  item review). Created in Global Setup (`config/global-setup.md`).
- **Item Review Statuses** — configure *before* types (so each type gets a default status). Flag
  which statuses count as success vs. failure — EPL's automation keys off that.
- **Item Review Types** — the reviewable units; assigned to team / GIS zone / users / department.
- **Submittal Statuses & Types** — the submittal packaging.
- **Review Sets** — grouping of item reviews applied per plan/permit type + work class.
- **Review Corrections** — correction type categories + types (the markup/correction vocabulary).
- **Conditions** — condition categories, a **Condition Library**, and **Condition Restriction
  Setup**; conditions can be added/enabled/satisfied on plan & permit item reviews. (Conditions are
  now also available on OPs — see `config/` and the Manage & Renew runtime file.)
- **File Statuses / File Categories / File Sets** — govern eReview file handling; File Sets attach
  per plan/permit type + work class.

## User-role rights the review process requires (see `config/security.md`)

On the **Global form → Global Apps**, grant Visible/Add/Update/Delete for: **Review Coordinator**
(also needs a Bluebeam Studio Prime license), **My Reviews Summary**, **Manage My Reviews**,
**Review Management** (dashboard; user must be a team lead to see data), **Review Search** (adds
Item Review as an Advanced Search area).

On **Security Options → Review Management**, toggles include: allow eReview file-status change while
In Review; allow item-review reassignment (HTML5 MMR); allow Review Coordinator management (bulk
reassign); allow eReview file deletion / download; allow plan-clock administration; allow plan-
review-item administration (edit/reassign/bulk-update others' reviews).

## eReviews-specific prerequisites (only if doing electronic reviews)

- **Bluebeam path:** Bluebeam Studio Prime account + license package, and Bluebeam Core or Complete
  to add markups; jurisdiction must be added to the Bluebeam Developer Network (else a
  `Redirect_URI_mismatch` error). See `ereviews-engines.md`.
- **DigEplan path:** EPL **2024.3+**. See `ereviews-engines.md`.
- **Windows Service Tasks:** Review New Files, Review Failed Submittal, Review Approved Submittal.
- **System Settings for eReviews**, **Plan Management**, and **Civic Access** case-type settings
  control online file upload timing.

## Discovery signals for EH engagements

- Does the program need reviews at all? (Many EH programs are inspection-driven, not review-driven.)
- If yes: **standard** reviews (in-workflow, no markup engine) or **eReviews** (electronic markup)?
- Which markup engine — **Bluebeam or DigEplan**? (Client licenses one or both — `ereviews-engines.md`.)
- Resubmittal routing: back through **all** departments or only **failed** ones? Resubmittal fees?
  (These are open questions the Atlas "Item Review Submittals" sheet leaves blank.)
