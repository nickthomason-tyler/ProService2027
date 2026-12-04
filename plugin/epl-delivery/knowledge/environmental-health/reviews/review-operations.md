# Reviews: Operations (Coordinator · Manage My Reviews · Dashboard · Teams)

*How reviews **run** day-to-day, once configured. Distilled from the Review Coordinator (2023),
Manage My Reviews (2024 Bluebeam & 2024.3 DigEplan), Review Management Dashboard (2024), and Manage
Teams (2024) user guides. Cite as `[GUIDE: Review Coordinator]`, `[GUIDE: Manage My Reviews]`,
`[GUIDE: Review Management Dashboard]`, `[GUIDE: Manage Teams]`. Setup is in `review-setup.md`;
markup engines in `ereviews-engines.md`.*

---

## The three review apps and who uses them

| App | User | Purpose |
|---|---|---|
| **Review Coordinator** | Intake staff / lead reviewers / planners | Manage intake and end-of-review processing for **electronic** plans/permits. Requires a Bluebeam Studio Prime license to access. |
| **Manage My Reviews (MMR)** | Individual reviewers | View and complete assigned item reviews; reassign (if allowed), update status, bulk-update, complete. Works for **both** standard and electronic reviews. |
| **Review Management (Dashboard)** | Team leads | Oversight — status/counts of reviews for self + team members on any team the user leads; reassign individually or in bulk. Team-lead role required to see data. |
| **My Reviews Summary** | Reviewers | Visual view of assigned work. |

## Review Coordinator — three tasks

The Coordinator app advances the electronic review via three workflow tasks:
- **Review New Files** — the primary intake task (the guide covers this in most depth).
- **Review Failed Submittal** — handle a submittal that failed review.
- **Review Approved Submittal** — process an approved submittal at the end of review.

Coordinator tasks can be assigned to a **team** (everyone sees it; first to complete removes it) or
picked up manually. Team leads with *Allow Review Coordinator Management* can bulk-reassign tasks
and cases to themselves or their team.

## Manage My Reviews — the reviewer's workspace

- Supports parent cases: **permits, plans, business & professional licenses, rental properties,
  and operational permits** (per the 2024.3 guide — note the OP inclusion vs. older EH guides;
  see the version-discrepancy caveat in `review-setup.md`).
- Two processes surface here: **standard** (submittal received on the case Workflow tab) and
  **electronic/eReviews** (leverages Review Coordinator + Civic Access + a markup engine).
- Reviewer actions: reassign own reviews (if configured), update status, bulk-update, complete.
- **eReviews is NOT offered for professional licenses or rental properties** — those use standard
  reviews only. (`[GUIDE: Manage My Reviews]`)
- The markup step differs by engine (Bluebeam Studio Session vs. DigEplan) — see
  `ereviews-engines.md`.

## Review Management Dashboard — team-lead oversight

- Shows the logged-in user's reviews **plus** those of team members on any team they lead
  (EPL 2024.1+).
- Five review tiles + two charts; team leads reassign individually or bulk-reassign in the Review
  Management app.
- Access configured in User Role Setup; **data only appears for team leads**.

## Teams (Manage Teams)

- Teams drive **three** things: the **Inspection Dashboard**, the **Review Management dashboard**
  (team leads see team members' reviews), and **eReview task assignment** (the Bluebeam/DigEplan
  integration uses teams).
- **EPL 2023.1+**: a team can have **more than one team lead**; additional leads have the same MMR
  and Coordinator functionality. A user can lead multiple teams and also be a member of their own.
- Item-review types assigned to a team → the review reassigns to whoever opens it.

## EH relevance

- Reviews are most relevant to EH programs with a **plan-review** component (facility construction/
  remodel — food, pools, septic, body-art facilities). Inspection-only programs typically don't
  need this machinery.
- Team-based assignment is useful when a jurisdiction has multiple sanitarians sharing a review
  queue.
- **Before designing any review flow, resolve the applicability boundary in `review-setup.md`** —
  standard vs. electronic, and the OP version-discrepancy.
