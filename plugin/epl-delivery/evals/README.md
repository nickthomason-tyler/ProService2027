# Evals (Phases 8, 8b and 9)

Sixty-three cases: three or more per Intake skill (`epl-discovery`, `document-ingest`, `readiness-check`,
`epl-project-onboarding` and `legacy-profile`), three per domain skill (`land-development-domain`,
`business-licensing-domain`, `code-enforcement-domain`, `professional-licensing-domain`) and four per Assess & Define
skill (`process-mapping`, `fit-gap`, `spec-authoring`, `decision-log`), and three per consultant skill (`permit-consult`, `permit-document`, `permit-audit`), and three per Environmental Health skill (`environmental-health-domain`, `eh-domain-qa`, `eh-current-state`). Results: `docs/evidence/phase-9/skill-evals.md`.
Tag a run with `assess-define` or a skill name. Run from the repository root, always with `--no-publish` (D26):

    claude plugin eval plugin/epl-delivery --no-publish --trust-plugin \
      --allow-tools Write "Read(/$PWD/plugin/epl-delivery/**)"

The MCP servers are mocked from `mocks/`. The Lake County mocks are real responses of the `intake`
server replaying `tests/fixtures/lake-county/pages/`; `_tools.json` holds each server's real tool
list. The Example County contract and SOW, and the CityView legacy results, are synthetic test data. Results go to `results/`,
which is gitignored.

## Configuration cases (Phase 5)

The `config-fees-*` cases call `epl-config`, which the write hooks deny unless the session has the configuration role and a client record. Each case sets `EVAL_EPL_ROLE` and `EVAL_EPL_CLIENT_RECORD` (`/tmp/epl-eval-record`) in its front matter, and `scripts/hooks/run-guard.sh` copies them into the real variables (D41). Run them with `scripts/run_evals.sh`, which builds a fresh record first (`scripts/eval_record.py`), never publishes and runs one agent at a time.
