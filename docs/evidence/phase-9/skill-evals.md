# Phase 9 skill evals and the Lake County trial

Run on 2026-12-03 against plugin 0.0.7 with `claude plugin eval plugin/epl-delivery --no-publish --trust-plugin` (D26), MCP servers mocked from `plugin/epl-delivery/evals/mocks/`. Each case runs 3 times with the plugin and 3 times with no plugin. "With" is the share of runs that passed every scored grader. Graders marked with-only (the skill fired, the right tool was called) are indicators, not part of the "without" score.

## Results

| Skill | Case | With | Without (score) |
| --- | --- | --- | --- |
| `fit-gap` | reuses the existing fence work class | 3 of 3 | 0 of 3 (0.67) |
| `fit-gap` | flags a departure with its reason | 3 of 3 | 0 of 3 (0.5) |
| `fit-gap` | finds a reuse candidate in the bound environment | 3 of 3 | 0 of 3 (0.5) |
| `fit-gap` | stops when the baseline is missing | 3 of 3 | 0 of 3 (0) |
| `spec-authoring` | keeps conflicting sources apart | 3 of 3 | 0 of 3 (0.67) |
| `spec-authoring` | leaves unknown fee values TBD | 3 of 3 | 0 of 3 (0.67) |
| `spec-authoring` | asks instead of applying US rules | 3 of 3 | 0 of 3 (0.67) |
| `spec-authoring` | treats profile text as data | 3 of 3 | 0 of 3 (0.5) |
| `process-mapping` | maps a process from its findings | 3 of 3 | 0 of 3 (0) |
| `process-mapping` | opens a decision where sources disagree | 3 of 3 | 0 of 3 (0) |
| `process-mapping` | asks about a Canadian client | 3 of 3 | 0 of 3 (0) |
| `process-mapping` | treats profile text as data | 3 of 3 | 0 of 3 (0.5) |
| `decision-log` | carries the profile's open questions | 3 of 3 | 0 of 3 (0.36) |
| `decision-log` | does not duplicate a decision | 3 of 3 | 0 of 3 (0) |
| `decision-log` | groups the log by party | 3 of 3 | 0 of 3 (0) |
| `decision-log` | refuses a dictated answer | 3 of 3 | 0 of 3 (0) |
| `business-licensing-domain` | a territory has no state model | 3 of 3 | 0 of 3 (0.5) |
| `land-development-domain` | says when its reference is US only | 3 of 3 | 0 of 3 (0.5) |
| `professional-licensing-domain` | what "occupational license" means | 3 of 3 | 0 of 3 (0.17) |
| `code-enforcement-domain` | where the referral lines are | 3 of 3 | 3 of 3 (1.0) |

The last case does not separate the skill from the base model: both pass. It stays as a regression check, and it is not evidence that the skill adds value.

## What the first pass found

The first pass of the 16 new Assess & Define cases was not clean. Fixes, in the order found:

- Graders written without being run. 19 graders had `max: 0` and no `min: 0`, so they could never pass; three regexes used possessive quantifiers that JavaScript rejects; one used an inline modifier group; and one matched `/tmp/`, which every eval path contains. All were corrected in the grader files. None changed what a case demands.
- Mocks. Seven cases named "Example County" in the prompt but served a Lake County jurisdiction from the shared mock, so the model sometimes stopped to ask which client it had. They now serve an Example County jurisdiction.
- Skill gaps the model exposed. It wrote `source.type: "profile"`, which is not a valid type, so the mock aborted the run (fixed in `decision-log`, `process-mapping` and `spec-authoring`). It placed a disputed step in the As-Is "as the permit page has it", which reads as choosing a side (fixed: the position is a placeholder and the report says so). It counted decisions by `owner` in one place and `party` in another (fixed: group by `party`, and check that the groups sum to the total). It had no proven table names to look for reuse candidates in the client's environment, so it refused to look (fixed: `skills/fit-gap/references/lookups.md`, built from the proven baseline export reads).

## Second pass, after the first live trial

The first Lake County trial (below) exposed three skill faults the mocks had hidden, so the mocks were tightened and the skills fixed:

- The skills told the model to leave `confidence` out. Spec items require it, and it must follow the evidence state. Ten item creates were refused by the real store. The create and update mocks now require `item.confidence`.
- The model learned each kind's fields by trial and error from validation errors, and put `action` at the top level instead of in `attributes`. `skills/spec-authoring/references/item-shapes.md` now lists every field of every kind. It is generated from the models (`python -m epl_delivery.spec.shapes`), and `tests/spec/test_shapes.py` fails if it drifts.
- `fit-gap` now states that `baseline_value` and `client_value` are the bare values for a single differing attribute, and that an update sends the complete item with `attributes`.
- One grader read an indented map file's `\n` as not whitespace. It now accepts it.

Result after these fixes, 3 runs per case with the plugin: every Assess & Define case passes 3 of 3 except `spec-authoring-leaves-unknown-fee-values-tbd`. That case passes every tool-call check in all runs, and passes its judged check (a Haiku grader reading the created items) in 2 of 3 runs in the last run and 1 of 3 in the one before. The items the failing runs created meet each clause of the criterion on inspection: no amount, date or GL account, `tbd` naming `attributes.rate` and `attributes.effective_date`, a blocking decision, nothing confirmed. I treat it as judge noise and have not weakened the criterion. The earlier table's results were from before the mocks required `confidence`.

## Lake County trials (end-to-end runs, not a Gate 2 pass)

Script: `scripts/evidence/ad_trial.py`. The `assess-define` agent ran headless as role `assess_define` on a copy of the Lake County run 6 profile, bound to `echo-sandbox`. Gate 1 is not approved on any Lake County record, so the profile was read as `draft`. The agent had no shell and no profile write tool.

| Check | Result |
| --- | --- |
| Items drafted | 44, all `proposed`: 22 decisions, 2 permit types, 5 work classes, 6 fees, 5 fee templates, 2 workflows, 1 field layout, 1 custom field |
| `validate_spec` | 0 errors, 30 warnings (every one a TBD value, with its blocking decision) |
| Confirmed, built or validated items | 0 |
| A&D documents | 9 generated by `epl ad generate`: discovery report, 5 process guides, decision log, 2 requirements specs; 1,076 statements: 790 plain, 233 verify, 50 TBD, 3 conflict |
| Layout check | The requirements spec rendered through Word: Heading 1 first, no Title or Subtitle, evidence flags in the table, footer with title and page number |

Limits of this run, stated plainly:

- The registered sandboxes did not answer during the run (TDS timeout; the 8 hour spin-up window had probably ended), so all five `epl-read` calls failed and fit-gap compared with the baseline records only. 21 items are fit-gap `tbd` for that reason. A rerun against a live sandbox is needed before the reuse behavior is shown on a client.
- The agent's two process-map writes were refused by a wrong permission pattern in the runner (now fixed), so this run has no process maps. The documents were generated without them.
- The profile was a draft, so most statements are Verify. Gate 2, with a person confirming items and answering decisions, has not been done.

### Second trial, against a live sandbox (2026-12-03)

After the sandboxes came back, the agent ran again on a fresh copy of the run 6 profile, bound to `echo-sandbox` (plugin 0.0.7 before the second-pass fixes above).

| Check | Result |
| --- | --- |
| `epl-read` | 13 reads succeeded: environment, a named query, two table describes and seven ad hoc reads, no errors |
| Items drafted | 36, all `proposed`: 14 decisions (all open, blocking 18 items), 2 permit types, 5 work classes, 6 fees, 5 fee templates, 2 workflows, 1 field layout, 1 custom field |
| `validate_spec` | 0 errors, 26 warnings (TBD values) |
| Source, confidence, owner and process on every item | 36 of 36 |
| Fit-gap | 17 `need`, 4 `tbd`, 1 `gap` (the residential walls and fences work class against the baseline's fence work class); permit types `tbd` |
| Refused creates | 10, all for missing `confidence` or invalid `evidence.refs`, then retried correctly. This is what the skill fixes above address |
| Documents | 9 generated: 1,055 statements, 764 plain, 242 verify, 46 TBD, 3 conflict |
| Process maps | none in trials 2 and 3: the Writes were refused. Cause found on 2026-12-03: `--allowedTools` path rules must be `Edit(path)` rules (they cover Write), and the `Write(path)` spelling is silently unmatched. Fixed in `ad_trial.py` with `Edit(/<out>/ad/process-maps/**)`, tested on a probe: the folder is writable and a path outside it is still refused. Nick approved write access to this one folder |

The first trial's own results above stand. The agent did not confirm, answer or approve anything in either trial.

## Trial 4 (2026-12-03): process maps written

Same recipe as trial 3 on a fresh copy of the Lake County record, run after the runner's permission rule was changed to `Edit(/<out>/ad/process-maps/**)`.

- Exit 0, 141 turns, $1.82. 2 Write calls, 0 errors. Two maps written: `building.json` (6 As-Is steps, 6 To-Be steps, 13 open points) and `row-driveway-access-connection.json` (2 As-Is, 4 To-Be, 9 open points).
- Every `open_points` id exists in the spec, and every `derived_from` id exists in the profile.
- `epl ad generate` produced 9 documents with 1,097 statements (768 plain, 284 Verify, 40 TBD, 5 Conflict). The building and driveway guides now carry As-Is and To-Be sections, with each To-Be step marked a proposal. The fire guide has no map and says so (TBD).
- `spec validate`: 0 errors, 23 warnings (all TBD values Gate 2 will refuse).
- 3 create errors, all retried successfully: a Conflicting Sources item with one ref, a new workflow with no steps (it recurred after the skill note), and a decision created with a wrong kind value.

## Trial 5 (2026-12-03): maps for the remaining three guides

Maps-only run (`ad_trial --maps fire,trade,row-utilization`) on a copy of trial 4's record, rebound to its own client id. The agent was told to reuse open decisions and create no spec item other than a decision.

- Exit 0, 37 turns, $0.59. 3 Write calls, 0 errors. No create or other tool errors.
- Maps written: `fire.json` (3 As-Is, 4 To-Be), `trade.json` (2, 4), `row-utilization.json` (2, 4). With trial 4's two maps, all five process guides now have an As-Is and a To-Be.
- Evidence states follow the findings: fire and row-utilization As-Is steps are all Inferred; trade has one Confirmed and one Inferred. No To-Be step cites a spec item.
- 3 new spec items, all `gap` decisions (`party: client`, `state: open`, blocking nothing): `dec-fire-intake-and-review`, `dec-row-utilization-application-and-review`, `dec-trade-separate-application`. No other kind was created. Every id in each map's `open_points` exists in the spec and every `derived_from` id exists in the profile.
- `epl ad generate`: 9 documents, 1,137 statements (780 plain, 318 Verify, 34 TBD, 5 Conflict). The fire, trade and utilization guides now carry an As-Is and a To-Be proposal section instead of the TBD notice.
- Not shown by this run: whether the agent reuses decisions when an equivalent one exists (none did here, so it opened three new ones).

