# Config: Fees, Fee Templates & GL

*Owned by the `permit-fees` specialist. Adapted from the ECHO-CX EH pack (`config/fees.md`,
distilled from the Tyler Fee Setup Guide — cite as `[GUIDE: Fee Setup]`) and verified against the
sandbox schema. Tables: `../data-model.md` §4. Read query (named query in the library): `permit-fees`; audit:
`audit-fees`.*

---

## Fee types (`CAFEE.CACOMPUTATIONTYPEID`)

| Type (id) | Charges | Re-fires? | Permitting use |
|---|---|---|---|
| **Fixed** (3) | Flat amount | no | application/issuance fees |
| **Percentage** (2) | % of an input (valuation, another fee) | **yes, if the input changes** | plan review = 65% of permit fee; pass-throughs at 100% |
| **Calculated** (1) | rate × input | per input | per fixture/unit/sq ft |
| **Adjustable** (4) | tiered bands of an input | **no, once invoiced** | valuation-tiered building permit fee |
| **Late** (5) | late penalty (Business Licensing) | — | rarely used in Permitting |

## Build order `[GUIDE: Fee Setup]`

Fee schedules → payment methods → GL/AR accounts → **fees** (`CAFEE` + `CAFEESETUP` amounts +
`CAFEEGLACCOUNTXREF`) → **fee templates** (`CAFEETEMPLATE`, entity *Permit*) → template fees
(`CAFEETEMPLATEFEE`) + inputs (`CAFEETEMPLATEFEEINPUT`) → attach to the type–work class
(`PMPERMITTYPEWORKCLASS.CAFEETEMPLATEID`, renewals `PMPERMITTYPEWORKCLASS.RENEWALFEETEMPLATEID`).

## Amounts and fee schedules

- `CAFEESETUP` holds the amount **or rate** in `CAFEESETUP.AMOUNT` for every fee type (a
  Percentage fee of 65% has AMOUNT 65). `CAFEESETUP.COMPUTATIONVALUE` is the "per N" divisor
  (usually 1; e.g. $15 per 10 units), labelled by `CAFEESETUP.COMPUTATIONVALUENAME`. Also
  min/max (`CAFEESETUP.MINIMUMAMOUNT`, `CAFEESETUP.MAXIMUMAMOUNT`), rounding and proration. A fee can have several setup rows, each tied to a **fee
  schedule** (`CAFEESETUP.CASCHEDULEID` → `CASCHEDULE.STARTDATE` / `CASCHEDULE.ENDDATE`). The row
  whose window covers the fee date applies; an unscheduled row is the fallback.
- Rate increases are done by ending the old schedule and starting a new one, not by editing the
  amount in place.

## Inputs (`CAFEETEMPLATEFEEINPUT.CAFEETEMPLATEINPUTTYPEID`)

1 **Property** (case field, e.g. `ValuationValue` → "Permit Value"), 2 **CustomField** (a field on
the case's Additional Info layout), 3 **Fee** (another fee's computed amount — how percentage
pass-throughs work), 4 **Total** (sum of fees with a lower fee order), 5 **FeeVariable**.
Only custom fields on the case's own layout can drive fees `[GUIDE: Custom Fields]`.

## Template-fee flags (`CAFEETEMPLATEFEE`)

`FEEORDER` (calculation order — inputs must come earlier), `FEEPRIORITY`, `ISMANUAL` (user adds
it), `ISHIDDEN` (computed but not shown — typical for intermediate calculations), `ISONLINE`
(shown/charged in CSS), `ISDISABLE`, `ISRECURRINGFEE`, `ISREINSPECTIONFEE`, plus an optional
expression (`CAFEETEMPLATEFEE.CAEXPRESSIONID`) and condition group
(`CAFEETEMPLATEFEE.CACONDITIONGROUPID`).

**Condition groups decide whether a fee fires.** On shared templates (e.g. *Pool*, used by both
Residential and Non-Residential) each fee carries a condition group that tests the case (e.g.
permit type) so only the right fees fire — see `../data-model.md` §4. Always read them before
saying what a case type is charged.

Sandbox pattern (*Building* template): a hidden Adjustable fee computes the valuation-tiered
amount, a visible Percentage fee at 100% passes it through, and a 65% Percentage fee derives plan
review from it `[DB]`.

## GL / AR

- Per payment method: `CAFEEGLACCOUNTXREF` (debit/credit `GLACCOUNT`, `CAFEEGLACCOUNTXREF.PERCENTAGE`
  — should total 100 per payment method).
- AR accounts on the fee itself: `CAFEE.ARDEBITACCOUNTID` / `CAFEE.ARCREDITACCOUNTID`.

## When fees fire

- **A workflow action is not needed.** EnerGov computes a case's fees from its work class fee
  template through built-in functionality in the interface `[NOTE: Nick 2026-11-02]`.
  - Confirmed on the sandbox: *Spa (Residential)* has no Assess Fees action and still assessed
    $247.50.
  - A Compute Fees IO must exist for the module `[GUIDE: Fee Setup]` ⚠ verify per instance.
- **Don't flag a missing Assess Fees action as a problem.**
- **Assess Fees actions (workflow type 20) are only for specific scenarios** (see `workflow.md`):
  - fees that must fire at a particular workflow point (*Compute Fees On*: Approve / Create /
    Fail / Redo / Skip);
  - fees that must re-fire for each version of an action, such as re-inspections and
    resubmittals, using a separate template attached to the action;
  - Auto Invoice or Require Full Payment when the action completes.

## Proration, discounts, CPI

`CAFEE.ISPRORATEFEE` + `CAFEESETUP.CAPRORATESCHEDULEID` / `CAFEESETUP.CAPRORATIONMODELID`;
discounts are added to fee templates; CPI escalation via `CAFEE.ISCPIFEE` +
`CAFEESETUP.CACPITYPEID` `[GUIDE: Fee Setup]`.
