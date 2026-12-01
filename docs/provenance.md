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
