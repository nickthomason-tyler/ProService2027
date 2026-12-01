# Intake evals (Phase 8)

Thirteen cases, three or more per Intake skill: `epl-discovery`, `document-ingest`, `readiness-check` and
`epl-project-onboarding`. Run from the repository root, always with `--no-publish` (D26):

    claude plugin eval plugin/epl-delivery --no-publish --trust-plugin \
      --allow-tools Write "Read(/$PWD/plugin/epl-delivery/**)"

The MCP servers are mocked from `mocks/`. The Lake County mocks are real responses of the `intake`
server replaying `tests/fixtures/lake-county/pages/`; `_tools.json` holds each server's real tool
list. The Example County contract and SOW are synthetic test documents. Results go to `results/`,
which is gitignored.
