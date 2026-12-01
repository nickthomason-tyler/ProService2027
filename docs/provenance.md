# Provenance

One row per file ported from a source repo (D10). Add the row in the same change that adds the file. Source repos are listed in `docs/source-inventory.md`.

How to fill each column:

- **File**: path in this repo.
- **Source repo**: CSProServices, ECHO-CX, MiltonGA_DataExtract or AssessDefine2026.
- **Source path**: path inside the source repo.
- **Commit**: the source repo's commit at copy time, or "not a git repo" with the file mtime.
- **Uncommitted**: "yes" if the source file differed from that commit when copied.
- **sha256**: of the source file as copied, before any change.
- **Changes made**: what you changed while porting (scrubbed hostnames, renamed, rewired to `epl-read`, and so on), or "none".

| File | Source repo | Source path | Commit | Uncommitted | sha256 | Changes made |
| --- | --- | --- | --- | --- | --- | --- |
| `plugin/epl-delivery/src/epl_delivery/intake/crawler.py` | AssessDefine2026 | `plugins/epl-assess-define/skills/epl-assess-define/scripts/epl_assess_define/crawler.py` | not a git repo, mtime 2026-09-15 | n/a | b1594047b33846c705ff2d52b258162f62c3f0af879096ae49ecef8bce9d745d | Rebuilt around an injectable fetcher (network, replay, capture), with URL normalization, sign-in skip, guarded redirects, robots.txt per origin and ledger rows for skipped and unavailable pages. |
| `plugin/epl-delivery/src/epl_delivery/intake/ingest.py` | AssessDefine2026 | `plugins/epl-assess-define/skills/epl-assess-define/scripts/epl_assess_define/ingest.py` | not a git repo, mtime 2026-09-15 | n/a | cb35c9d07bc465884a3305e00f3cb76916723352ec24761bc885e8dcece4fb20 | Reads from an inbox folder, adds page, sheet and table markers and DOCX headings in document order, reads cell values not formulas, drops script and style text and CSV, and records unreadable files as unavailable. |
| `plugin/epl-delivery/src/epl_delivery/intake/ledger.py` | AssessDefine2026 | `plugins/epl-assess-define/skills/epl-assess-define/scripts/epl_assess_define/io_utils.py` | not a git repo, mtime 2026-09-15 | n/a | 0ce477bc6311a1fa28a90be937c34c0c73f57efb146c5d03165e26dd2bff2f41 | Keeps now_iso and sha256 only, and adds the pydantic ledger row model, atomic append-only writes and idempotency by uri and checksum. |
| `plugin/epl-delivery/data/module_catalog.json` | AssessDefine2026 | `plugins/epl-assess-define/skills/epl-assess-define/references/module_catalog.json` (identical copy in `scripts/epl_assess_define/resources/`) | not a git repo, mtime 2026-09-15 | n/a | a4727387b31926e943bc3d0a0070e2273acc57d05fbccb06bad15b7686173b05 | none |
| `plugin/epl-delivery/skills/epl-project-onboarding/SKILL.md` | inbox, supplied by Nick on 2026-12-01 | `inbox/existing-skills/epl-project-onboarding/SKILL.md` | not a git repo, mtime 2026-11-30 | n/a | 55aa3ead2903a236f9972016fafcd4fce1f8c671cefa7b8573cf3bf406fca734 | Step 1 reads documents from the source ledger (`document-ingest` first, cited by ledger id); Step 8 writes Markdown drafts under `clients/<client-id>/out/onboarding/` instead of `.docx` (Word in the Tyler template comes with the A&D documentation, D25); new Step 10 records the jurisdiction and scope items through `spec-store`; description extended to name the profile items. |
| `plugin/epl-delivery/skills/epl-project-onboarding/references/Project_Initiation.md` | inbox, supplied by Nick on 2026-12-01 | `inbox/existing-skills/epl-project-onboarding/references/Project_Initiation.md` | not a git repo, mtime 2026-11-30 | n/a | 8d76cb32c1cc8228d679278a0c4b5bc2bc8cfeac6b69370bf2e48b92fcc68ec4 | none |
