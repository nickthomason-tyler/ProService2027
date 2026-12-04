# Phase 4: what the EnerGov Web API publishes for setup (2026-12-04)

Written for Nick. This answers decision O11 for now: the five setup API calls cannot be built on the Web API yet.

## What was read

Read-only calls to the sandbox's Web API (the `echo-sandbox` setup API file), with the Okta bearer token alone. No write, no application login.

- The server's Swagger UI page lists 23 groups: the 22 that responded plus `OTHER`. All 23 were fetched (`OTHER` needed a 240 second timeout). Together they hold 3,311 paths (2,069 in the 22 that responded first, 1,242 in `OTHER`).
- None of the paths starts with `globalsetup`.
- None creates a workflow step, a workflow action, a combo box (custom field) template, an inspection type or a fee. The only matches are reads and record endpoints, for example `GET /api/fees/setup`, `GET /api/businesses/setup`, and per-record `apply-changes` calls.
- `GET /swagger/docs/<group>` needs only the token.

## What the token alone does not do

| Call (token only) | Result |
| --- | --- |
| `GET /api/fees/setup` | HTTP 401 |
| `GET /api/identity/currentuser` | HTTP 401 |
| `GET /api/permittypes` | HTTP 405 (the path exists; it takes a different method) |
| `GET globalsetup/api/fees` | HTTP 404 (the path is not on the Web API) |

Data endpoints refuse the token alone, as ECHO-CX documents. They need the application login (`/api/login/eglogin`, an EPL application user), which the setup API files do not hold. When setup APIs are added to the Web API, they will most likely need that login too.

## What this means

- The proof of concept's five calls (`globalsetup/api/workflow-steps`, `custom-field-templates`, `workflow-actions`, `inspection-types`, `fees`) belong to the Admin UI application and ran from a signed-in browser session. They are not published on the Web API in this build.
- The direct SQL operations (fee template, workflow, permit type, custom field layout) do not depend on any of this.
- Until the Web API publishes setup endpoints and an application user is available, the library objects those five calls create (fees, workflow steps and actions, combo box templates, inspection types) must already exist. The Configuration agent reports any that do not (option (c) in `docs/design/epl-config.md`, 10.1).

## Not checked

- The `epl-baseline` Web API: only the sandbox was read. It is probably the same build, but that is not shown.
- The EnerGov build the sandbox runs. The setup APIs may ship in a later build.

## Second check: the site in `.env`

The Web API settings in `.env` point at the same host as the registered sandbox and returned the same 23 groups and the same path counts, with no `globalsetup` path. It is not a newer build than the sandbox. The application login in that file was also refused ("Wrong username/password").

