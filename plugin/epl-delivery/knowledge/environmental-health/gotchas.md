# EH Gotchas — Failure Modes and Irreversible Decisions

*The things that silently break or cannot be undone. Cite this file (`gotchas.md`) when a
question touches risk scheduling, locks, or "why isn't this working."*

---

## Risk-based inspection scheduling (the #1 support issue)

Risk-based scheduling **silently fails** unless **all** of the following are true:

1. **Enable Risk** is on in the permit's *License Rules* tab, with risk types added.
2. **Enable Risk** is on in the *Inspection Type*, with a recurrence per risk value.
3. The permit's risk values **exactly match** the inspection type's recurrence risk values.
4. The **Process Operational Permit Recurrence Update** Windows Service Task is enabled.

When scheduling "doesn't work," check these four in order — it is almost always #3 (mismatch) or
#4 (task not enabled).

Standard risk-to-frequency mapping (from the setup guide):

| Risk Type | Inspection frequency |
|---|---|
| 1 | 1× / year |
| 2 | 2× / year |
| 3 | 3× / year |
| 4 | 4× / year |
| Low | 1× / 2 years |
| Medium | 1× / year |
| High | 2× / year |

---

## Two decisions you cannot undo

1. **Primary Business Process locks after the first save** — on both Business License Type
   (Operational Permit) and Business Company Type (Business/Site). Confirm before saving; a wrong
   choice means a rebuild.
2. **Risk value alignment** must be planned across permit + inspection type *together*, not
   independently. Decide the risk tiers and their frequencies once, then apply the same values on
   both sides.

---

## Other known traps

- **Scoring method is effectively permanent.** Choosing Code Reference / Demerit / No Scoring /
  Violation Item for a violation library shapes items, ratings, and inspector UX. Changing it
  later means rebuilding the library. Confirm the jurisdiction's scoring model in discovery.
- **Initial Workflow is required on every work class** (`WFTEMPLATEID` is NOT NULL). A work class
  cannot be saved without one, even for simple programs.
- **Receipts / Business Type Code settings on License Rules are non-functional** for operational
  permits — do not rely on them.
- **Invoice Deadline and Renewal Deadline recurrences store a date only** — they do not
  auto-populate or drive automation. Only the **Renewal Cycle** is functional for validity/
  expiration.
- **A risk-enabled inspection type with no recurrence per risk value** will not schedule, even if
  the permit side is correct. The recurrence lives on the inspection type per risk value.
