# Lake County, FL: captured public pages

The Phase 8 fixture jurisdiction (PLAN.md Phase 8 step 5). `pages/` is a replay folder written by
`epl_delivery.intake.crawler.capture` on 2026-12-01 from the public site, with GET requests only,
robots.txt obeyed and no sign-in. Tests and evals replay it with `ReplayFetcher` (or
`EPL_INTAKE_REPLAY=tests/fixtures/lake-county/pages` for the `intake` server), so nothing reaches
the network.

Capture settings: base URL `https://www.lakecountyfl.gov/`, official domain `lakecountyfl.gov`,
`max_depth` 0 (the seeds only), and these seeds, taken from the public-source AssessDefine2026
discovery report:

- `https://www.lakecountyfl.gov/`
- `https://lakecountyfl.gov/building-services`
- `https://lakecountyfl.gov/building-services/permitting-process`
- `https://lakecountyfl.gov/building-services/forms`
- `https://www.lakecountyfl.gov/building-services/contractors`
- `https://lakecountyfl.gov/board-of-county-commissioners/fee-schedules`
- `https://lakecountyfl.gov/planning-and-zoning/impact-fees`
- `https://cdn.lakecountyfl.gov/media/h5xfzksj/fy-2025-adopted-fee-schedule.pdf`
- `https://cdn.lakecountyfl.gov/media/zqsc1ek5/bf03-building-application-ada.pdf`

What the capture shows:

- `www.lakecountyfl.gov` sits behind a bot challenge. Its robots.txt answers HTTP 403, so the
  crawler treats the site as disallowed and fetches none of its pages (`skipped_robots`). Every
  page answers the same challenge, so this is a block, not a robots rule.
- The capture keeps only successful bodies. Error pages are never used, and the bot challenge page
  prints the requester's IP address, so it is not stored.
- `cdn.lakecountyfl.gov` has no robots.txt (HTTP 404), so its two PDFs were fetched: the FY 2025
  adopted fee schedule and the building permit application (a blank form).

The PDFs are public county documents and hold no personal details. Do not add pages that list
permits, cases, applicants or contractors.
