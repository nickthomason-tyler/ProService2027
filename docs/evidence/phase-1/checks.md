# Phase 1 evidence

Collected on 2026-12-01 at commit `df09f90`.

| Done-when line | Evidence |
| --- | --- |
| The single check command passes from a clean clone | `git clone` of the repo into a scratch folder, then `scripts/check.sh`: ruff "All checks passed!", pytest 19 passed, hygiene 0 findings, `claude plugin validate` "Validation passed". With no `uv` on PATH, the script bootstrapped it into `.tools/` |
| A session started with `claude --plugin-dir plugin/epl-delivery` lists the plugin and the placeholder skill under the `epl-delivery:` namespace | `claude plugin validate` reports "Provides: skills: epl-delivery:about". `claude --plugin-dir plugin/epl-delivery plugin details epl-delivery` reports "EPL Delivery (epl-delivery) 0.0.1", Skills (1) about, no agents, hooks or MCP servers, about 68 always-on tokens |
| `git status` shows nothing from `clients/`, `inbox/` or `.env` after files are created there | A probe file in `clients/phase1-check/out/`, the existing `inbox/` contents, `.env` and `.env.cityview`: none appear in `git status --porcelain --untracked-files=all` |
| The hygiene test fails on a planted hostname and passes once it is removed | A scratch `docs/planted-hostname.md` holding a sandbox-style host name: `test_repository_is_clean` failed with a `hostname` finding. After removal it passed |

Validator notes that do not apply: `claude plugin validate` lists README, LICENSE and icon checks for Anthropic's public plugin directory. The plugin is distributed privately (D15). A README was added; the license is Tyler's decision and is left open.
