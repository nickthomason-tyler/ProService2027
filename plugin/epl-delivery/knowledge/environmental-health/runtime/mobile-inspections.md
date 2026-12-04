# Runtime: EH Mobile Inspections

*How inspectors run inspections in the EH Mobile app. Distilled for A&D relevance from the 2025.1
EH Mobile User Guide. Cite as `[GUIDE: EH Mobile]`.*

---

## What EH Mobile does

Runs on iOS / Android / Windows. Inspectors: view assigned incomplete inspections, view the
parent record, search the full violation library and add violations, add internal notes /
predefined comments / corrective actions / code references, view violation history, add
attachments (incl. camera photos), and **digitally sign** and distribute the report by email/
print.

**Offline-capable:** inspectors can work with no service; the app **synchronizes with EPL when a
connection returns.** *(A&D: confirm field connectivity needs — offline is a selling point for
rural/large jurisdictions.)*

## ⚠ Scope boundary — what EH Mobile does NOT cover today

- **Operational-permit inspections do NOT appear in the current EH Mobile app.** The mobile app
  serves EH inspections; operational-permit inspections show on the **Inspection Manager
  Dashboard**, and a dedicated OP mobile app is in development. *(This matches the caveat in
  `permit-management-and-renewal.md` — reconcile client expectations here: if inspections are
  attached to operational permits, they won't be on mobile yet.)*
- **Components** are not available in EH Mobile 20243.1 (future release).
- **Predefined comments are not available** in 20243.1 for the *attachment* Notes field (violation
  item attachments and overall inspection attachments).

## The inspection flow

1. **Home** — list of assigned inspections ordered by scheduled start; bubbles show Past Due /
   Due Today / Upcoming.
2. **Parent record** — read-only from EPL: business/site name, DBA, description, OP type &
   classification, OP number, **risk level**, address, issue/expiration dates, last inspection,
   hours of operation. Tabs: Parent Record, Contacts, Previous Inspections, Attachments.
3. **Perform inspection (Task List):** Violations, Temperatures (if configured), Attachments,
   Summary, Finalize. Inspection clock can pause if configured.
4. **Violations** — populated from the violation library tied to the inspection type; items
   grouped by Category Group → Category. Mark IN/OUT/N/O/N/A (buttons configurable). OUT items
   open **Violation Item Details**: point value, severity, correct-by/correction-completed dates,
   corrected-on-site, repeat, code references, inspector notes, predefined comments, corrective
   actions (corrective actions only on code-reference notes), attachments, violation history.
5. **Temperatures** — food item, location, temperature, notes (config-gated task).
6. **Summary** — read-only score (with configured color) and out-of-compliance list; Preview
   Report.
7. **Finalize** — inspector + responsible-party **signatures** (encrypted), final status,
   comments, start/end dates/times → Finish → syncs to EPL → generate/email/print report.

## Scoring context

Scoring methods referenced: **Code Reference, Demerit, No Scoring, Violation Item** (matches
`../data-model.md`). Score, severities, and observation button labels are **all configurable and
vary by jurisdiction** — the guide's examples (100-point Violation Item, letter colors) are
illustrative only.

## A&D takeaways

- Confirm whether the client's inspections are attached to **operational permits** (not on mobile
  today) vs. EH inspections (on mobile) — this is a frequent expectation mismatch.
- Capture configurable choices mobile surfaces: observation button labels, severities, scoring
  method, whether Temperatures and the inspection clock are enabled.
- Offline sync and digital signatures are concrete capabilities to demo/scope.
