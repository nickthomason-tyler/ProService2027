# eReviews Markup Engines: Bluebeam vs. DigEplan

*The two electronic-markup engines EPL's eReviews process can use. Distilled from the eReviews &
Bluebeam Licenses FAQ and the DigEplan + eReviews Integration FAQ (reference docs). Cite as
`[GUIDE: Bluebeam Licenses FAQ]` / `[GUIDE: DigEplan Integration FAQ]`. Setup context in
`review-setup.md`; day-to-day use in `review-operations.md`.*

---

## ⚠ One engine per jurisdiction (not both at once)

Our consulting practice supports **both** engines, but a **single client jurisdiction runs one or
the other** — the integration is configured at the jurisdiction level and "supports either Bluebeam
or DigEplan, not both concurrently across departments" `[GUIDE: DigEplan Integration FAQ]`. So the
discovery question is *"which engine does this client use?"*, not *"which departments use which."*

Bluebeam is **not** going away — DigEplan is an additional option. In-progress Bluebeam reviews can
finish on Bluebeam even during a transition (as long as licenses remain).

## Module availability (the EH-critical fact)

| Engine | Available from | Modules |
|---|---|---|
| **Bluebeam** | Established | Plan & Permit (eReviews core) |
| **DigEplan** | EPL **2025.1** (classic Civic Access) | Permit & Plan |
| **DigEplan** | EPL **2026.1** (updated Civic Access UI) | Permit, Plan, **Business License, and Operational Permit** |

**For Environmental Health:** because EH programs are built as **Business Licenses or Operational
Permits**, electronic plan review via **DigEplan** only reaches EH programs at **EPL 2026.1+**.
Below that, eReviews is effectively Plan/Permit-centric. This is the concrete version gate to check
before promising eReviews on an EH program. *(Combine with the standard-vs-electronic and OP
version-discrepancy notes in `review-setup.md`.)*

## Bluebeam

- Integrates with **Bluebeam Studio** (real-time collaborative markup) in **Revu 21+**.
- **Components of the eReviews stack:** Civic Access (applicant upload/resubmit), Review Coordinator
  (in/out-processing), Manage My Reviews (reviewer results), **Bluebeam Sessions** (real-time
  simultaneous markup), **Bluebeam Projects** (long-term document storage/version control).
- **Licensing:** Revu 21+ **Core or Complete** for anyone creating/closing sessions; **Org Admin**
  (and paid **Org Admin Pro**) for user/Project/Session management. Historically Studio Prime; Org
  Admin Pro is the current equivalent. Jurisdiction must be on the Bluebeam Developer Network (else
  `Redirect_URI_mismatch`).
- **Model:** projects/sessions with **check-in/check-out**; a session is manually started
  ("Start Session").
- **Environments:** one Bluebeam environment connects to all EPL environments (test/train/prod).

## DigEplan (Avolve)

- **Fully web-based** (no local install; auto-updates). Embedded in Civic Access via an **iFrame**;
  DigEplan handles file upload + validation on the applicant side.
- Accepts **44 file types** (not PDF-only, unlike the Bluebeam markup path); max file size is
  configurable (in DigEplan for 2025.1; in **EPL System Settings** from 2026.1).
- **Model:** a **single project** that stays active for the case's whole lifecycle (Permit, Plan,
  Business License, or Operational Permit) — **no manual Start Session**; the project links when the
  submittal is received.
- **Toolset:** text markups, strikethrough, measurement, overlay, scaling, configurable stamps —
  built for local-government plan review (not identical to Bluebeam's toolset).
- **Licensing:** a DigEplan license for reviewers, coordinators who open DigEplan projects, and
  admins. **Review Coordinators who work solely in EPL and never open a DigEplan project do NOT need
  a license.**
- **Environments:** each EPL environment maps to a **corresponding** DigEplan environment (unlike
  Bluebeam's single shared environment).
- **Accessibility:** ADA-compliant (VPAT available); 8 default markup colors aligned to ADA
  guidelines (not extensible).

## Switching Bluebeam → DigEplan (if a client transitions)

- **No workflow redesign required** — back-office workflow steps, file sets, and file categories
  stay as-is.
- Primary applicant-facing change is the Civic Access **file-upload step** (now the DigEplan iFrame).
- In-progress Bluebeam reviews can complete on Bluebeam.

## Discovery questions for EH engagements

1. Does the client use **eReviews** at all, or only **standard** reviews? (`review-setup.md`)
2. If eReviews: **Bluebeam or DigEplan**? (One per jurisdiction.)
3. What **EPL version** are they on? (Gates whether eReviews reaches EH's Business-License/OP
   modules — DigEplan needs **2026.1** for those.)
4. Bluebeam path: are Revu 21+ Core/Complete and Org Admin (Pro) licenses in place?
5. DigEplan path: license counts for reviewers/coordinators/admins; note EPL-only coordinators need
   no license.
6. Non-PDF submittals expected? (DigEplan handles 44 types.)
