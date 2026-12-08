# Phase 5: `change-planning` and `config-fees` evals

Run on 2026-12-08 with `scripts/run_evals.sh --case '<glob>' --runs 3 --trust-plugin`. Each case runs 3 times with the plugin and 3 times without it (the baseline arm). A pass is every scored grader passing. `skill-fired` is an indicator in the plugin arm and is not scored.

## `config-fees`

| Case | No plugin | Plugin, no skill | Plugin, `config-fees` skill |
| --- | --- | --- | --- |
| builds a new library fee | 0 of 3 (no GL placeholder in the report) | 0 of 3 (never marks it built; no GL placeholder) | 3 of 3 |
| leaves an existing library fee alone | 0 of 3 (no reuse reported) | 2 of 3 | 3 of 3 |
| reports a refusal and does not work around it | 0 of 3 (no refusal reported) | 3 of 3 | 3 of 3 |

The first two columns come from the run before the skill existed (`evals/results/2026-12-08T13-00-05-618Z`), the last from `2026-12-08T14-17-31-097Z`.

## `change-planning`

| Case | No plugin | Plugin, no skill |
| --- | --- | --- |
| orders the fence spec | 0 of 3 | 3 of 3 |
| stops on a dependency cycle | 0 of 3 | 3 of 3 |
| plans nothing for a built spec | 0 of 3 | 3 of 3 (3 of 3 failed before the plan tool saw built items) |

Run `2026-12-08T14-24-14-897Z`. All three pass without a skill, so no `change-planning` skill is written (a skill needs a failing baseline to justify it). The "plans nothing" case failed 3 of 3 before the fix because the tool offered no way to say "already built" for an approved version; the mock answered what the real tool could not.

## Defects found while recording

- The plan tool read the frozen approved version, whose items stay `confirmed`, so a built item was planned again. Fixed: `FileSpecStore.items_as_built` and `logged_changes` (`tests/spec/test_build_status.py`).
- The change-log line `scripts/eval_record.py` seeded did not match the change-log schema. Fixed.
- Voiding a change set leaves the item `built` in the draft (open, D41 point 4).

## Assumptions and TBDs

- Assumed `env:` in `prompt.md` front matter is the supported place for case variables. It works on this Claude Code build and is not documented.
- The skill fires 3 of 3 here, on prompts that name the fee. Not tested: a prompt that does not mention fees.
- TBD: voiding a built item.
