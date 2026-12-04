# Environmental Health Knowledge Pack

The Tyler/EPL product knowledge for **configuring Environmental Health** in EPL: how the software works, not what a health program legally requires. The `eh-domain-qa` skill grounds its answers in these files, because EPL specifics are not reliably in a model's training data. Cite a file as `[KB: <file>]`. It was ported from ECHO-CX (`docs/provenance.md`).

## Where EH knowledge lives

| Kind of fact | Lives in | Answers |
| --- | --- | --- |
| Tyler / EPL product: data model, build steps, screens, fees, workflow, gotchas | this pack | "How do I configure X in EPL?" |
| Real-world regulation: what a program legally requires (Food Code editions, violation taxonomy, RCRA and CUPA, MAHC, septic and well rules) | the `environmental-health-domain` skill | "What does a food program require?" |

They are not duplicates: the pack holds no regulatory text and the skill holds no Tyler configuration. They chain: use the domain skill to establish what a program requires, then this pack to map it to EPL configuration. If a fact seems to belong in both, split it.

## Files

| File or folder | Contents |
| --- | --- |
| `data-model.md` | The EH record types, vocabulary, and the tables and columns behind each object |
| `build-sequence.md` | Tier 0, 1 and 2 build order, renewing and non-renewing permits, sign-off checklist |
| `gotchas.md` | Risk-scheduling failure modes, irreversible decisions, known traps |
| `config/` | Workflow, fees, custom fields, global reference data, reports, bonds, security and roles |
| `reviews/` | Item reviews and eReviews: setup, day-to-day operation, and the Bluebeam and DigEplan markup engines. Read `review-setup.md` first for the standard-versus-electronic and operational-permit boundary |
| `runtime/` | How the software is used day to day: intake, management, renewal, mobile |
| `gis/` | GIS integration and GeoRules |
| `integrations/` | Integration settings, cashiering, CERS and Content Manager, notifications, Civic Access |

## Reading the live environment

Use the `epl-read` tools, never a shell. Run a reviewed query with `tyl_epl_db_named_query_get`:

| Named query | Returns |
| --- | --- |
| `eh-operational-permits` | Operational permits (business license types) with risk and online flags and work class counts |
| `eh-workclass-completeness` | Per permit: work classes with a workflow, a fee template and a license cycle |
| `eh-violation-libraries` | Violation libraries with scoring method, item and rating counts |
| `eh-inspection-types` | Risk-enabled or library-linked inspection types, with the plain recurrence and how many risk values have a recurrence |
| `eh-recurrences` | The recurrences available |
| `eh-fee-templates` | Fee templates with fee counts |
| `eh-risk-types` | The risk values on each permit, and the recurrence for each risk value on each risk-enabled inspection type |

A column is cited here as `` `TABLE.COLUMN` `` only once a query has proven it.
