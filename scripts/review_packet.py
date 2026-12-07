"""Generate the catalog review packet for Development (PLAN.md Phase 4, step 7).

    python -m scripts.review_packet          # writes docs/review/catalog-v0.md

The packet is built from the shipped catalog, so every script, hash, parameter, write, DDL step and procedure call in
it is what the loader will run. A test fails when the committed packet differs from this output. The review notes
below are written by hand, one entry per operation, and an operation without one cannot be rendered.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import yaml
from epl_delivery.catalog import loader

PACKET_PATH = Path(__file__).resolve().parents[1] / "docs" / "review" / "catalog-v0.md"


class PacketError(Exception):
    pass


# What a reviewer should look at, and what we do not know, per operation. Facts only: each line is either true of the
# script as shipped or proven in the sandbox (docs/epl-schema-notes.md, docs/evidence/phase-4/).
NOTES: dict[str, dict[str, list[str]]] = {
    "inspection-type-create": {
        "answers": [
            "The role cache clear rows are needed: they are what lets a new configuration show in the UI "
            "(Nick, 2026-12-07). The tool writes them (in-bounds list version 3).",
        ],
        "flags": [
            "Direct SQL into `IMINSPECTIONTYPE` and `WFACTION` (the type 6 Inspection action). The type row's 42 "
            "columns not stated here equal the setup API's and the Admin UI's (checked live); the action's columns "
            "not set here equal the setup API's.",
            "Group, department, the default status and the schedule type are looked up by name and each must match "
            "exactly one row. The default status is Requested in the Permit Statuses set: the sandbox has nine "
            "statuses named Requested, one per set, and every permit inspection type uses this one.",
            "The group defaults to the department's name when the spec states none. The sandbox has one group whose "
            "name is not a department's.",
            "Role security comes from the application's own procedure with module record type 4, as the setup API's "
            "and the Admin UI's inspection types have (14 rows, one per role). The rollback deletes those rows itself.",
            "Not set: the checklist (`IMINSPECTIONTYPECHKLSTXREF`, one row per item the UI chose), the layouts, the "
            "fee template, the default report and the prefix. The spec has no field for them.",
            "The rollback refuses when a workflow template uses the action or an inspection uses the type.",
        ],
        "questions": [
            "When an inspection type is saved, the Admin UI adds one row per role (14 here) to a queue that tells the "
            "application to refresh each role's cached permissions. The tool adds the same rows after it creates an "
            "inspection type, and again after it deletes one (a void). Is that all a new inspection type needs, and "
            "is it right to queue them again on a void?",
            "Is the cache class list complete? The eight inspection classes and the global workflow action class are "
            "what was seen once a second while the UI saved one; it was not repeated at 0.2 seconds.",
        ],
    },
    "review-type-create": {
        "answers": [
            "`COPYFAILEDITEMREVIEW` defaults to true (Nick, 2026-12-07).",
            "Item review types are created with the review type when the spec says so (Nick, 2026-12-07).",
            "A new item review type gets 5 resubmittal days (Nick, 2026-12-07).",
        ],
        "flags": [
            "Direct SQL into `PLSUBMITTALTYPE`, `WFACTION` (the type 1 Receive Submittal action), "
            "`SYSTEMTASKTYPESUBMITTALTYPE`, `PLSUBMITTALTYPEITEMREVIEWTYPEX` and, for a new item review type, "
            "`PLITEMREVIEWTYPE`. The action's columns not set here equal the setup API's (checked live), and the "
            "system task rows are the same fixed pair (system task types 2 and 3, inactive) on the setup API's and the "
            "Admin UI's review type.",
            "A linked item review type must exist exactly once, or be listed as new. A new one needs its department "
            "(found by name, exactly one); its default status is In Review (the status every item review type in the "
            "sandbox but one has), days until due default to 0, resubmittal days are 5 (Nick, 2026-12-07), and every "
            "other setting is the Admin UI's default (no team, assigned to the object, nothing hidden).",
            "The item review types a void created are deleted with the review type; it refuses while a review or "
            "another review type uses one. No `PLITEMREVIEWTYPEUSERALLOW` rows are written (the UI wrote none).",
            "No review set is created. The UI made one for its review type; the setup API did not. The link rows keep "
            "no review set.",
            "Days until due goes to the review type and to its action, and is NULL when the spec does not state it.",
        ],
        "questions": [
            "Is the new item review type's default status In Review right for every client? Every item review type in "
            "the sandbox but one has it.",
        ],
    },
    "combo-box-template-create": {
        "answers": [
            "Cache classes were captured from a template saved in the Admin UI on 2026-12-07 (watched every 0.2 "
            "seconds): 43 classes, queued by the operation after each apply and void.",
        ],
        "flags": [
            "Direct SQL into `CUSTOMFIELDTEMPLATE` and `CUSTOMFIELDTEMPLATEITEM`. Every other column of the template "
            "row equals the one the setup API made (checked live). Blank text is an empty string, as the application "
            "saves it. The template is a combo box (control type 2), active, with multiple selection off.",
            "Values are stored in the stated order and are not retired. Two values that are the same, or two with the "
            "same order, are refused.",
            "The default value and the field tip are left empty. The spec has no field for them.",
            "The template name must be unique. A layout operation finds the template by this name.",
        ],
        "questions": [
            "Is the 43 class list complete? It is what one Admin UI save queued, and a class that queued and drained "
            "between two 0.2 second polls would be missing. A template made through the script has to show in the "
            "Custom Field Templates list and be usable on a layout straight away.",
        ],
    },
    "library-fee-create": {
        "answers": [
            "The six cache classes were seen on two fee saves in the Admin UI on 2026-12-07, read every 0.2 seconds "
            "(a Permit only fee and an Inspection plus Permit fee). The list was the same for both.",
        ],
        "flags": [
            "Direct SQL into tables the application normally owns (`CAFEE`, `CAFEESETUP`, `CAMODULEFEEXREF`, "
            "`CAFEEGLACCOUNTXREF`). The rows were derived from a fee the setup API made and a fee made in the Admin UI "
            "on 2026-12-07; every column the script does not set equals the setup API's (checked live). The "
            "application saves blank text as an empty string, so the blanks here are empty strings.",
            "A Fixed fee only. The UI wrote 6 module rows and 4 payment method rows for its fee; the setup API wrote 1 "
            "and 5. This script writes one module row for each module the spec names (Permit alone when it names none; "
            "an inspection fee names its parent record's module and Inspection, as Nick described on 2026-12-07) and "
            "one GL row for every payment method.",
            "GL accounts: a stated account number must match exactly one account; with none stated, both GL columns "
            "take the PENDING ASSIGNMENT placeholder (decision DC-01). A fee made in the UI leaves them NULL. Both "
            "are accepted by the application.",
            "The fee schedule is looked up from the effective date and must be exactly one. The sandbox has one "
            "schedule (2020, 2018 to 2371). The API-made fence fees have no schedule.",
            "The GL row ids come from `NEWID()` rather than the spec, so a void removes them by fee id.",
        ],
        "questions": [
            "Is the six class cache list complete for a fee? It did not change with the modules chosen, but a class "
            "that drained between two 0.2 second polls would be missing.",
        ],
    },
    "fee-template-create": {
        "answers": [
            "`FEEDESCRIPTION` null is acceptable and is the standard. Best practice is to use the field to name the "
            "processes the fee applies to (for example Building Permits, Trade Permits). The script writes null; the "
            "spec has no field for the processes yet.",
        ],
        "flags": [
            "Library fees are found by name (`CAFEE.NAME`); the script refuses a name that matches none or more than "
            "one. It creates no library fee (that is a setup API operation, not built).",
            "Fees always fire and have no inputs or conditions: each template fee gets one empty condition group. "
            "`FEEDESCRIPTION` and the template description are left empty.",
            "The DELETE triggers on the three tables write `HISTORYSYSTEMSETUP` from `CONTEXT_INFO`, which the tool "
            "sets to the author inside the transaction.",
        ],
        "questions": [],
    },
    "workflow-create": {
        "answers": [
            "`PRIORITYORDER` and `SORTORDER` are set as the application sets them: priority is enforced by the "
            "application, and sort is the visual order, with no business rule blocking progression to the next step "
            "or action.",
        ],
        "flags": [
            "Library steps are found by name and library actions by name and type. The sandbox has 2 duplicate step "
            "names and 10 duplicate (name, type) action pairs; the script refuses any name that is ambiguous.",
            "It creates no library step or action, and refuses a Create Sub Permit action (it points at a work class "
            "that does not exist yet).",
            "The rollback tests `WFTEMPLATEID` directly. The proof of concept's guard used `NOT IN (NULL)`, which is "
            "never true.",
            "The running application reads `WFTEMPLATE` continuously and can block a write; the tool's 8 second lock "
            "timeout rolls back and asks the caller to try again.",
        ],
        "questions": [],
    },
    "permit-type-create": {
        "answers": [
            "Default permit status: `Submitted`, and for online submission `Submitted - Online` (the existing name; "
            "39 permit types use it). Both apply when the spec names none.",
            "`PMPERMITCAPAPPLICATIONTYPEID` defaults to 2 when the spec does not define it. The tool uses 2 on an "
            "online work class link and 0 on an offline one, because every link holding 2 is online and every offline "
            "link holds 0.",
            "When the spec does not state them, `DAYSUNTILEXPIRE` is 180, and `ALLOWINTERNETSUBMISSION` and "
            "`INTERNETFLAG` are 1. A stated value is never replaced, including 0 days, false, and `no_expiry` (an "
            "unlimited permit type). The spec now keeps \"not stated\" apart from those values.",
            "`PMPERMITWORKCLASS.DESCRIPTION` holds a concise narrative of the work class in industry language, drafted "
            "by an agent and approved with the spec. It is written only when the operation creates the work class; "
            "an existing work class keeps its own description.",
            "Columns copied unchanged from the source permit type may carry the copied values. Settings that matter "
            "come from the documentation and the spec.",
            "The role cache clear rows are also needed for a permit type. Saving one in the Admin UI queued 14 "
            "`CACHECLEARQUEUE` rows (one per role, area 3, business object `Role`), and the tool now writes the "
            "same rows (2026-12-07).",
        ],
        "flags": [
            "Copies about forty `PMPERMITTYPE` settings from an existing permit type named by `CloneFrom` and "
            "overrides the few the spec holds. Review which copied columns should not be copied.",
            "Reuses a work class that exists (by name) and creates one that does not; the rollback removes only the "
            "work classes it created.",
            "Contact types are added with `ISREQUIRED` 0 and `ISDEFAULTONLINECONTACTTYPE` 0, because the spec has no "
            "flag for either.",
            "Role security comes from the application's own procedure (see the flagged section), which added 14 rows "
            "in the sandbox, one per role. The rollback script deletes those rows itself.",
            "The link rows set `PLREVIEWITEMCAPVISIBILITYID` 1, copied from the proof of concept.",
        ],
        "questions": [
            "None open for the permit type columns: see the answers above.",
            "Are the six cache classes the operation queues the whole of what a permit type save needs? They come "
            "from the earlier fence run. They were not watched on the 2026-12-07 Admin UI save, where only the role "
            "rows were read.",
        ],
    },
    "custom-field-layout-create": {
        "answers": [
            "The application chooses the `CUSTOMSAVERPERMITMANAGEMENT*` table by two metrics: the table's total "
            "number of columns and its data size. The thresholds, and which table wins when several qualify, are not "
            "yet known to us. Until they are, adding to the first table is not shown to be safe: it already holds "
            "419 columns, and table 7 holds 42.",
            "A layout created by direct inserts can be modified in the UI, so no other table or flag is needed for "
            "the designer to edit it.",
        ],
        "flags": [
            "Adds one storage column per field to `CUSTOMSAVERPERMITMANAGEMENT` (the first table) as typed DDL. How "
            "the application chooses among the seven tables is unproven: `PMPERMITTYPE.TABLENAME` is empty on every "
            "type, each column lives in exactly one table, and table 7 has 42 columns.",
            "Builds an internal layout only (`ISVERSION2` 0). Online layouts are not built.",
            "Two field kinds: a Whole Number text box (`int` column) and a combo box whose values are copied from an "
            "existing combo box template (`nvarchar(36)` column).",
            "The rollback drops the columns only while no row holds a value. That refusal is proven offline; no "
            "sandbox permit holds a value in a throwaway column.",
            "The layout was applied and voided in the sandbox but not opened in the Admin UI designer, and no permit "
            "was created from it.",
        ],
        "questions": [
            "What are the column count and data size limits, and the order the application prefers among the seven "
            "tables, so the tool can choose the same table? (A tool that adds to any table other than the first needs "
            "that table on the in-bounds list, which Nick approves.)",
        ],
    },
}

NOT_IN_PACKET = [
    "The five setup API calls from the fence prerequisites changeset (below). They need direct HTTP with two layers "
    "of credentials, which are not yet provided, and no delete endpoint has been decoded for any of them.",
    "`RESTORE DATABASE` (CSProServices `changes/2026-11-03-restore-epl-research`, never applied). Never a catalog "
    "operation.",
    "Online layouts, library steps and actions, and item review types: none of these has an operation yet.",
]


def _count(w: loader.Write) -> str:
    if w.minimum is not None:
        return f"at least {w.minimum}" + (f", added by `{w.procedure}`" if w.procedure else "")
    return f"{w.fixed} + one per `{w.per}` item" if w.per else f"{w.fixed}"


def _param(p: loader.Parameter) -> str:
    kind = p.type + (f"({p.max_length})" if p.max_length else "")
    if p.fields:
        kind += " of {" + ", ".join(f"{n}: {t}" for n, t in p.fields) + "}"
    return f"| `{p.name}` | {kind} | {p.description} |"


def _operation(op: loader.Operation) -> list[str]:
    notes = NOTES.get(op.id)
    if notes is None:
        raise PacketError(f"operation {op.id} has no review notes in scripts/review_packet.py")
    out = [f"## {op.id}", "", f"Version {op.version}, kind `{op.kind}`, status **{op.status}**.", "",
           op.description, "", "### Parameters", "", "| Name | Type | Meaning |", "| --- | --- | --- |",
           *[_param(p) for p in op.parameters], "", "### Tables it writes", "",
           "| Table | Operations | Key | Rows (apply) |", "| --- | --- | --- | --- |"]
    for w in op.writes:
        out.append(f"| `{w.table}` | {', '.join(w.operations)} | `{w.key_column}` from `{w.key_param}` | "
                   f"{_count(w)} |")
    out += ["", "Each count is compared to the database's own row count before and after, and the rows holding this "
            "call's key values must be exactly the ones the operation creates or removes. Any difference rolls the "
            "transaction back and writes no change log entry.", ""]
    if op.ddl:
        out += ["### DDL steps", ""]
        for step in op.ddl:
            if "per" in step:
                fields = [step["column_field"], *([step["type_field"]] if "type_field" in step else [])]
                what = f"over `{step['per']}` ({', '.join(f'`{f}`' for f in fields)})"
            else:
                what = f"`{step.get('column_param')}`"
            out.append(f"- `{step['kind']}` on `{step['table']}` {what}")
        out.append("")
    if op.procedures:
        out += ["### Procedure calls", ""]
        for call in op.procedures:
            args = ", ".join(f"`{k}` = {v if isinstance(v, int) else f'`{v}`'}"
                             for k, v in call.get("args", {}).items())
            out.append(f"- `{call['name']}` after the apply script ({args}). Not run on rollback.")
        out.append("")
    out += ["### Cache", "", f"{len(op.cache_classes)} cache class names are queued through "
            "`USP_OBJECTCACHESTAGING_INSERT_BULK` after each apply and each void.", ""]
    if op.role_cache_clear:
        out += [f"The tool also queues one role cache clear row per role of the record type (module record type "
                f"{op.role_cache_clear['module_record_type']}) in `CACHECLEARQUEUE`, as the Admin UI does: after the "
                "role procedure on apply, and from the roles read before the delete on a void.", ""]
    out += ["### Refuses to roll back when", ""]
    out += [f"- {r}" for r in op.rollback.refuses_when] or ["- (nothing listed)"]
    if notes.get("answers"):
        out += ["", "### Answers from Development", ""] + [f"- {a}" for a in notes["answers"]]
    out += ["", "### Review notes", ""] + [f"- {f}" for f in notes["flags"]]
    out += ["", "### Open questions", ""] + [f"- {q}" for q in notes["questions"] or ["(none)"]]
    for which, script in (("Apply", op.apply), ("Rollback", op.rollback)):
        out += ["", f"### {which} script", "", f"`{script.path.name}`, sha256 `{script.sha256}`", "", "```sql",
                script.path.read_text().strip(), "```"]
    return out + [""]


def _flagged(catalog: loader.Catalog) -> list[str]:
    out = ["## Flagged for specific review", "",
           "DDL and stored procedure calls are not covered by the row comparison alone, so each has its own check in "
           "the tool (`config/engine.py`) and is listed here for review.", ""]
    for op in catalog.operations.values():
        for step in op.ddl:
            out.append(f"- **DDL** `{step['kind']}` on `{step['table']}` in `{op.id}`. The tool builds the statement "
                       "from a checked name (letters and digits, 64 at most) and a type (`int` or `nvarchar(n)`), "
                       "checks every step before running any, reads the column back for its type, checks the table "
                       "gained or lost exactly those columns, and never drops a column while a row holds a value.")
        for call in op.procedures:
            out.append(f"- **Procedure** `{call['name']}` in `{op.id}`. The tool runs it with whole-number constants "
                       "or declared parameters, and proves every row it added is one of the call's key rows.")
    for op in catalog.operations.values():
        if op.role_cache_clear:
            out.append(f"- **Tool-written rows** in `CACHECLEARQUEUE` for `{op.id}`: one per role of the record type, "
                       "area 3, business object `Role`, stamped with the server's local time as the application does, "
                       "written by the tool and not by a script. The "
                       "tool reads the roles after the role procedure (apply) or before the delete (void) and rolls "
                       "back unless exactly one row per role was added.")
    out += ["- **Every write** runs with `SET XACT_ABORT ON`, `SET LOCK_TIMEOUT 8000` and the author's `CONTEXT_INFO`, "
            "because the application's history triggers read the acting user from it.", ""]
    return out


def render(catalog: loader.Catalog, in_bounds: Path | None = None) -> str:
    data: dict[str, Any] = yaml.safe_load(Path(in_bounds or loader.DEFAULT_IN_BOUNDS).read_text())
    ops = list(catalog.operations.values())
    out = ["# Catalog v0: review packet for Development", "",
           f"Catalog version {catalog.version}, in-bounds list version {catalog.in_bounds_version}. Generated by "
           "`python -m scripts.review_packet` from the shipped catalog; do not edit it by hand.", "",
           "Every operation below is a **draft**. A draft runs only in an environment the registry marks "
           "`allow_draft_scripts` (the sandbox). An operation becomes `reviewed` only when Nick confirms, after "
           "Development has reviewed it here. Each script is printed in full with the sha256 the loader checks; a "
           "changed file is refused until it has a new review and a new pin.", "",
           "| Operation | Kind | Tables written | DDL | Procedure |", "| --- | --- | --- | --- | --- |"]
    for op in ops:
        out.append(f"| `{op.id}` | `{op.kind}` | {', '.join(f'`{w.table}`' for w in op.writes)} | "
                   f"{'yes' if op.ddl else 'no'} | {'yes' if op.procedures else 'no'} |")
    out += ["", "## Open questions for Development", ""]
    for op in ops:
        out += [f"- `{op.id}`: {q}" for q in (NOTES.get(op.id) or {}).get("questions", [])]
    out.append("")
    for op in ops:
        out += _operation(op)
    out += _flagged(catalog)
    out += ["## Not in this packet", ""] + [f"- {n}" for n in NOT_IN_PACKET]
    out += ["", "Setup API calls on the in-bounds list (no operation built, no delete endpoint decoded):", ""]
    out += [f"- `{e['call']}`: {e['why']}" for e in data.get("endpoints") or []]
    for item in data.get("not_proposed") or []:
        out.append(f"- `{item['object']}`: not proposed. {item['reason']}")
    return "\n".join(out).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    PACKET_PATH.parent.mkdir(parents=True, exist_ok=True)
    PACKET_PATH.write_text(render(loader.load()))
    print(f"wrote {PACKET_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
