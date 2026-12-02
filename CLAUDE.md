# EPL agent-led delivery framework

This repo builds four agents (Intake, Assess & Define, Configuration, Validation) that take a Tyler EPL client from source documents to a validated configuration in a sandbox, Test or Implementation environment. One structured spec per client is the spine. Every phase reads and writes it. A staged read-only release (R1 to R3) ships consultant tools first.

The repo consolidates work from CSProServices, ECHO-CX, MiltonGA_DataExtract and the AssessDefine2026 discovery scripts. `docs/source-inventory.md` says what each source asset is and what happens to it.

## How to work here

- Work one phase of `PLAN.md` at a time, in the build order in `PLAN.md` (D22): Phase 1, Phase 2, Phase 8 without `legacy-profile`, R1, Phase 8b, Phase 9 through the A&D documentation, then the rest. A phase is finished when every line of its "Done when" list is true and you can show the evidence.
- Write the failing test first, watch it go red for the right reason, then make it green.
- At each checkpoint, stop, report against the "Done when" list line by line, and wait for Nick.
- When a choice is missing from the docs, take the default in `docs/DECISIONS.md`. When there is no default, ask.

## Rules for source repos

- The source repos (CSProServices, ECHO-CX, MiltonGA_DataExtract, AssessDefine2026 and the reference-only repos in `docs/source-inventory.md`) are read-only. Port by copying. Never move, edit or commit in them.
- Every ported file gets a row in `docs/provenance.md`: source repo, source path, commit, an "uncommitted working tree" flag, sha256, and what you changed.
- Never copy client data, `.env` files, `settings.local.json`, engagement folders, client changesets or extract outputs from a source repo.

## Rules for the EPL environment

- Every write to EPL goes through an `epl-config` catalog tool. This applies to you while building, as much as to the agents you build. Until Phase 4 builds that tool, EPL is read-only for you.
- Every read of EPL goes through the read-only query path: the `query` command of CSProServices' `connections/epl_sql.py` with `--env <ProServices2027 .env>` in Phase 0 (run in place, never modified, and never any of its other commands), and the `epl-read` server once R1 has built it. The environment's SQL user can read and write (D13), so the query path is what keeps a read a read.
- Target only environments registered in the environment registry (`~/.config/epl-delivery/environments.yaml`, or `EPL_REGISTRY`; D28) with `kind` `sandbox`, `test` or `implementation`. Only a person registers one, with `epl env register`. Before the registry exists (Phase 0), the only target is the sandbox in `ProServices2027/.env`. Never Production.
- State a table or column name only after a query has proven it, and record the fact with its proving query in `docs/epl-schema-notes.md`.
- Secrets live only in gitignored `.env` files, read only by server processes. Never read, print or grep a `.env`. The repo, the spec, prompts and skills hold none.
- Client data stays under `clients/`, which is gitignored. Tests use synthetic or public-source fixtures.
- Consultant tools write output only under `clients/<id>/out/`.
- Legacy databases are read only through the `legacy-read` server once R3 has built it.
- Foundry-ready (D20): no guardrail lives only in a hook, and every MCP server follows the Tyler MCP requirements (Streamable HTTP at `/mcp`, naming, logging, `/health`).

## Where things are

- `PLAN.md`: what to build next and how to know it is done.
- `docs/ARCHITECTURE.md`: read before designing any component. It defines the spec fields, agent roles, skill catalog, guardrails, read-only release and runtime rules.
- `docs/DECISIONS.md`: defaults to build on, open decisions, and what needs a human.
- `docs/source-inventory.md`: every source asset, its disposition and its known defects. Keep it current as items arrive in `inbox/`.
- `docs/provenance.md`: one row per ported file.
- `docs/epl-schema-notes.md`: you write this in Phase 0 and keep it current.
- `docs/legacy-schema-notes.md`: the same for legacy systems' databases (CityView from Phase 8b).

## Commands

```bash
scripts/check.sh                          # lint, tests, hygiene scan, plugin validation (bootstraps uv into .tools/ if needed)
.tools/bin/uv run pytest                  # tests only (or `uv run pytest` when uv is on PATH)
.tools/bin/uv run python -m scripts.hygiene   # hygiene scan only
claude --plugin-dir plugin/epl-delivery   # start a session with the plugin loaded from this repo
claude --plugin-dir plugin/epl-delivery plugin details epl-delivery   # list what the plugin loads
```

The spec store, for people (approval needs an interactive terminal):

```bash
.tools/bin/uv run epl spec propose  --record clients/<id>/record --file items.json
.tools/bin/uv run epl spec validate --record clients/<id>/record
.tools/bin/uv run epl spec confirm  --record clients/<id>/record --as client --by "<name>" --all
.tools/bin/uv run epl spec approve  --record clients/<id>/record --by "<name>"
.tools/bin/uv run epl spec diff     --record clients/<id>/record --from 1 --to draft
```

The client profile and Gate 1 (Phase 8), for people:

```bash
.tools/bin/uv run epl profile confirm --record clients/<id>/record --as tyler --by "<name>" jur-<client> scope-permit
.tools/bin/uv run epl gate status     --record clients/<id>/record
.tools/bin/uv run epl gate defer      --record clients/<id>/record --input <id> --owner client --reason "<why>" --by "<name>"
.tools/bin/uv run epl gate approve    --record clients/<id>/record --gate 1 --by "<name>"   # interactive terminal only
```

Environments and client records (R1), for people (`epl env register` needs an interactive terminal and is never run by an agent):

```bash
.tools/bin/uv run epl env register --id echo-sandbox --kind sandbox --env-file .env --by "<name>"
.tools/bin/uv run epl env list
.tools/bin/uv run epl env check echo-sandbox            # does the fingerprint still match? prints no values
.tools/bin/uv run epl client init <id> --environment echo-sandbox
EPL_LIVE=1 .tools/bin/uv run pytest tests/live          # live epl-read checks against a registered sandbox
.tools/bin/uv run python -m scripts.evidence.r1_live_denials   # live hook denial sessions (decoy .env only)
```

The `epl-read` MCP server reads `EPL_CLIENT_RECORD` (bound to one environment by `epl client init`) and `EPL_REGISTRY` (default `~/.config/epl-delivery/environments.yaml`).

Plugin evals: `claude plugin eval plugin/epl-delivery --no-publish` (always `--no-publish`, D26).

The `spec-store` MCP server reads `EPL_CLIENT_RECORD` (the record directory) and `EPL_ROLE` (intake, assess_define, configuration, validation or observer; default observer) from the environment Claude Code starts with.

Phase 0 read path (Nick's permission rule allows only these two forms):

```bash
python3 <CSProServices>/connections/epl_sql.py --env <ProServices2027>/.env check
python3 <CSProServices>/connections/epl_sql.py --env <ProServices2027>/.env query --file <ProServices2027>/docs/evidence/phase-0/proving-queries/<file>.sql
```

Names that must never be committed (SQL logins, client names) go in `config/hygiene-denylist.local.txt`, one per line. It is gitignored.
