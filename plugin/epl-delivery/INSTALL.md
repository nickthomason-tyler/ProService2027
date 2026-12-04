# Installing epl-delivery 0.1.0 (consultant tools)

Release 0.1.0 gives a consultant three read-only Permitting tools against a registered EPL environment: ask a question about the configuration (`permit-consult`), document a permit type (`permit-document`), and audit the setup (`permit-audit`). It reads configuration and writes report files under `clients/<client folder>/out/`. It changes nothing in an environment and cannot.

## What you need

| Need | Detail |
| --- | --- |
| Claude Code | 2.1.323 or later (the plugin declares this in `plugin.json`). Tested on 2.1.327. |
| Model access | Claude through AWS Bedrock in Tyler's AWS account (D19). Client data must not go to the direct Anthropic API. |
| Python 3.11 or later and `uv` | The plugin's servers start through `uv`, which installs everything else, including the database driver. `uv` must be on your `PATH`. |
| A registered environment | A lead registers each environment (`epl env register`). You register nothing yourself, and a `.env` file cannot register its own environment. |
| A client record | A lead (or you, once the environment is registered) binds a client to one environment: `epl client init <client id> --environment <environment id>`. |

## Set up the model provider

Run Claude Code on Bedrock with Tyler's AWS credentials:

    export CLAUDE_CODE_USE_BEDROCK=1

Pin the model version your lead names, so results do not change under you (set `ANTHROPIC_MODEL` to that Bedrock model id). The pinned model id is TBD: Nick has not named one yet.

## Keep query results out of long-lived files

Session transcripts hold query results, so before the first client session:

- Turn auto memory off: `export CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`.
- Set `cleanupPeriodDays` in your Claude Code settings to a short period, so old transcripts are deleted. The period is TBD: Nick has not set one yet.
- Never put credentials, `.env` contents or connection strings in a prompt. The plugin's servers read their own credentials and never show them to you.

## Load the plugin

Until Tyler's private plugin marketplace exists (D15; the organization is TBD), load it from a checkout of this repository:

    claude --plugin-dir plugin/epl-delivery

Check that it loaded. These skills should be listed under `epl-delivery:`: `permit-consult`, `permit-document` and `permit-audit`, with the Intake and Assess & Define skills.

## Use it

Start Claude Code from the repository, with the client record bound to your environment (`EPL_CLIENT_RECORD` set to the record folder). Then ask in plain words, naming the client folder:

- "What fee template does the Addition work class of Building (Residential) use? The client folder is `clients/<client folder>`."
- "Document the Fence permit type. The client folder is `clients/<client folder>`."
- "Audit the Permitting configuration for the whole module. The client folder is `clients/<client folder>`."

Documents go to `clients/<client folder>/out/documents/<permit type>/README.md` and audits to `clients/<client folder>/out/audit/<date>/README.md`. Each specialist's own evidence sits beside the report.

## What it will not do

- It does not change configuration, draft SQL, or draft a change set. Changes go through the Assess & Define and Configuration stages, which are separate.
- It does not read a database any other way than the plugin's `epl-read` server. Direct database clients (`sqlcmd`, `bcp`, a driver in a script) are blocked.
- It does not read production. Only registered sandbox, Test and Implementation environments can be bound.

## If something fails

- `no environment is bound to this client record`: a person runs `epl client init <client id> --environment <environment id>`.
- `the fingerprint does not match`: the environment was refreshed or replaced. Stop and tell your lead: do not work around it.
- A read comes back `truncated`: the report says so and the part may be incomplete. Narrow it to one work class and ask again.
