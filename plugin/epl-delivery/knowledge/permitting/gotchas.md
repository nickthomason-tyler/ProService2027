# Permitting Gotchas

*Traps that produce wrong answers or broken configuration. Each carries its source:
`[DB]` = verified in the sandbox on 2026-11-02, `[SPEC]` = ECHO-CX permit-report design spec,
`[GUIDE]` = Tyler setup guides via the EH knowledge pack. Cite as `[KB: gotchas.md]`.*

---

## Reading configuration

1. **Two different keys for work-class children.** Contact types key on the surrogate
   `PMCONTACTTYPEREF.OBJTYPEID` = `PMPERMITTYPEWORKCLASS.PMPERMITTYPEWORKCLASSID`; cert/license
   requirements key on the pair `PMPERMITTYPELICENSETYPE.PMPERMITTYPEID` +
   `PMPERMITTYPELICENSETYPE.PMPERMITWORKCLASSID`. Joining the wrong one silently returns nothing. `[DB][SPEC]`
2. **NULL at work-class level means "inherit the permit-type default"**, e.g.
   `PMPERMITTYPEWORKCLASS.DEFAULTCASEASSIGNEDTO` NULL → `PMPERMITTYPE.ASSIGNEDUSER`. Report it as
   "(permit-type default)", not "unassigned". `[SPEC]`
3. **Work class names are not unique per meaning.** "New" is one `PMPERMITWORKCLASS` row shared
   by many permit types; always qualify by permit type. `[DB]`
4. **Templates and layouts are shared.** 25 workflow templates, 21 fee templates and 25 custom field
   layouts serve more than one type–work class. Before changing one, list everyone who uses it
   (the `permit-inventory` query). `[DB]`
5. **Steps, actions and fees are library rows.** `WFSTEP`, `WFACTION` and `CAFEE` are reused across
   templates (38 / 169 / 55 shared). Editing one changes every template that references it. To
   change behaviour for one case type only, create a new library row and re-point that template's
   `WFTEMPLATESTEPACTION` / `CAFEETEMPLATEFEE` row. `[DB]`
6. **"Blank" workflow templates are deliberate.** `PMPERMITTYPEWORKCLASS.WFTEMPLATEID` is NOT NULL,
   so case types with no workflow point at a step-less template (sandbox: `Blank - Permit Mgmt.`,
   11 work classes). `[DB]`
7. **Inspections and reviews hang off workflow actions**, not off the case type: inspection type via
   `WFACTION.IMINSPECTIONTYPEID` (action type 6), reviews via the submittal type on a Receive
   Submittal action (type 1) → `PLSUBMITTALTYPEITEMREVIEWTYPEX`. "Which inspections does X have?"
   is a workflow query. `[DB]`
8. **Fees don't need a workflow action.** The interface assesses fees from the work class
   template without an Assess Fees action `[NOTE: Nick 2026-11-02]`, so a template with none is
   normal. **When an Assess Fees action is present**, a NULL `WFACTION.CAFEETEMPLATEID` uses the work class's main fee
   template**; a non-NULL value assesses a separate template (fires per action version). `[GUIDE]`
9. **Fee display name ≠ fee name.** `CAFEETEMPLATEFEE.FEENAME` is what users see on the template;
   `CAFEE.NAME` is the library name. The same fee can appear twice on a template at different
   `CAFEETEMPLATEFEE.FEEORDER` values (e.g. a base calc plus a percentage pass-through). `[DB]`
10. **Current fee amount depends on today's date** (fee schedule windows on `CASCHEDULE`). Always
    say "as of <date>". The rate is `CAFEESETUP.AMOUNT`; `CAFEESETUP.COMPUTATIONVALUE` is a
    "per N" divisor, not the rate. Condition groups (`CAFEETEMPLATEFEE.CACONDITIONGROUPID`) can
    make a fee on a shared template fire for only some case types. `[DB]`
21. **Role security decides whether a case type is visible at all.** `ROLERECORDTYPEXREF` holds
    one row per security role per type: `ROLERECORDTYPEXREF.RECORDTYPEID` = the type id and
    `ROLERECORDTYPEXREF.MODULERECORDTYPEID` 1 = Permit Types (2 Plan, 4 Inspection, 8 Business
    License, …). The flags are `ROLERECORDTYPEXREF.VISIBLE` / `ALLOWADD` / `ALLOWUPDATE` / `ALLOWDELETE`.
    The Admin UI creates these rows; **a SQL-created type with none is invisible to every role.**
    Found on the Spa clone, 2026-11-02. Generic keys like `RECORDTYPEID` won't show up when you
    search for `PMPERMITTYPEID` columns. To find what the app creates for an object, diff a working
    object against the new one across every id column. `[DB]`
22. **UI test prerequisites (Add Permit wizard):**
    - **District** is required on Permit Details.
    - A permit with fees can't be finished without a **billing contact**: add a contact, give it a contact type, then turn on *Billing Contact*.
    - Location is optional.
    - Workflow actions turn green with the check button, but nothing persists until the page-level **Save**.
    - Issuing doesn't require fees to be paid on Pool/Spa. `[NOTE: UI test 2026-11-02]`
20. **Custom field names: `SFIELDNAME` is the code, `SCUSTOMFIELD` is the display name.** The
    storage column and fee inputs use `CUSTOMFIELD.SFIELDNAME`. `[DB]`
11. **Column-name traps:** `PLPLANTYPE.PLANNAME`, `RPTREPORT.REPORTNAME`,
    `CAFEETEMPLATE.CAFEETEMPLATENAME`, `CUSTOMFIELDLAYOUT.SNAME`, `CUSTOMFIELDTYPE.SNAME`,
    `CUSTOMFIELDMODULES.MODULENAME`, `PLSUBMITTALTYPE.TYPENAME` — not `NAME`. `WFACTION.WKOTYPENAME` /
    `WFACTION.WKOCLASSNAME` are stored text, not joins. `[DB][SPEC]`
12. **Certs and licenses are one list** (`COLICENSECERTIFICATIONTYPE`); don't claim to distinguish
    them. `[SPEC]`
13. **Custom field tabs/labels are `CUSTOMFIELD` rows too**; filter to data controls (TextBox,
    ComboBox, CheckBox, …) when counting "fields". `[DB]`

## Writing configuration (read before drafting any changeset)

14. **Don't create custom fields with row inserts alone.** Each data field needs a matching
    column in `CUSTOMSAVERPERMITMANAGEMENT*` (named after `CUSTOMFIELD.SFIELDNAME`), which the
    application adds with DDL (`ALTER TABLE … ADD`) on layout save. A field that is only inserted
    as rows has nowhere to store values. The column type depends on the control *and* the field
    type: a Check Box is `FKICUSTOMFIELDTYPE` 5 "Text" but stored as `bit`. A Combo Box stores the
    picklist item id. The full recipe is in `write-patterns/customfields.md`.
    - **Proven for Text Box fields** (pilot 2026-11-02) **and Combo Box fields** (2026-11-03).
    - Check Box, Table and Worksheet need their own pilot first.
    - Allow a few minutes after apply before the UI check. `[DB]` Re-using or *sharing* an existing
    layout via `PMPERMITTYPEWORKCLASS.CUSTOMFIELDLAYOUTID` is fine. `[DB]`
15. **Every config table has audit triggers** (`TG_<TABLE>_INSERT/UPDATE/DELETE`), so SQL writes are
    audited like UI edits, and `LASTCHANGEDBY` must be a real `USERS.SUSERGUID` (NOT NULL on
    `CAFEETEMPLATE` and `CAFEESETUP`). `[DB]`
16. **`ROWVERSION` columns are int counters** the app uses for optimistic concurrency — set new
    rows to 1 and increment on update. `[DB]`
17. **Ids are `char(36)` GUID strings**, not `uniqueidentifier`; generate with
    `LOWER(CONVERT(char(36), NEWID()))` and keep the lowercase form the app uses. `[DB]` ⚠ verify casing
18. **Configuration is cached in three places.** After a SQL write, check in this order:
    1. the **browser**: clear the browser cache. This was confirmed on 2026-11-02, when the Add
       Permit type dropdown kept its old list after an in-app cache clear;
    2. the **app**: clear the cache in EnerGov;
    3. the **server**: recycle the app pool, which needs ECHO admin access. `[DB][NOTE]`

    Always confirm in the UI, using a freshly loaded browser session.

    **Likely root cause:** when the app saves configuration it also queues rows in
    `OBJECTCACHESTAGING` (`CLASSNAME`), which a background service drains to invalidate caches.
    SQL changesets don't queue them. **Fix:** queue the same names with
    `USP_OBJECTCACHESTAGING_INSERT_BULK` at the end of every changeset (`write-patterns/cache-invalidation.md`).
    Proven by the custom-field pilot, which needed no cache clear. `[DB]`
19. **Elasticsearch-sync triggers exist** on some tables (10 found); writes may queue search-index
    work. `[DB]`

23. **Saving a setup type in the UI writes more than its own row** (`spikes/2026-11-03-wf-actions/README.md`).
    - **Inspection type:** the app also creates its Inspection `WFACTION`, role security (`ROLERECORDTYPEXREF` through
      `SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE`) and `CACHECLEARQUEUE` rows.
    - **Submittal type:** the app also creates its Receive Submittal `WFACTION` and `SYSTEMTASKTYPESUBMITTALTYPE` rows.
    - These are app logic, not triggers, so a SQL insert of the type alone leaves them out. Use the app setup API
      (recommended), or call the same procedures.
    - `SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE @MODULERECORDTYPEID, @RECORDTYPEID` (1 = permit type) is also the clean way
      to give a cloned permit type its role security.

- **New permit types missing from Add Permit = the browser's cached secondary data, not the server.** Manage Permit keeps
  permit types in IndexedDB `EnergovSecondaryDataDB`, keyed by localStorage `permit-small-cache-object-id`. A browser
  that loaded it before the change keeps the old list even after `OBJECTCACHESTAGING` drains. Clear both, then reload
  (2026-11-16, Augusta changeset 7). `[UI]`

- **SQL deletes on custom field tables need the session user.** `TG_CUSTOMFIELDOBJECT_DELETE` (and probably other delete
  triggers) writes `HISTORYSYSTEMSETUP.CHANGEDBY` from `dbo.UFN_GET_USERID_FROM_CONTEXT_INFO()`, not from a row's
  LASTCHANGEDBY. The app sets CONTEXT_INFO on its connections; a script must run
  `SET CONTEXT_INFO CAST('<USERS.SUSERGUID>' AS varbinary(128))` before deleting, then `SET CONTEXT_INFO 0x`. Without it the
  trigger inserts NULL and the whole transaction fails (Augusta changeset 4b, 2026-11-16). `[DB]`
