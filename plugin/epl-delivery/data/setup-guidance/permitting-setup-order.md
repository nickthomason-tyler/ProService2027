# Permitting setup order, prerequisites and constraints

A reference for `spec-authoring` and `change-planning` (D18). It lists, in our own words, the order the Tyler setup guides give for the Permitting objects the spec holds, what must exist first, and the constraints worth knowing when drafting. It is not the guides' text. Each point cites the guide file and its year, as recorded in the AssessDefine2026 setup rules (`docs/provenance.md`); that source gives no page numbers, so none are cited. The rules that check these points are in `data/rules/setup-rules.yaml`.

Guides cited: PermitManagementSetupGuide-2025.docx, WorkflowSetupGuide-2023.docx, FeeSetupGuide-2023.docx, CustomFieldsSetupGuide-2021.docx, InspectionSetupGuide-2023.docx. A newer guide year may change a point: check the current guide before telling a client.

## Permit types and work classes (PermitManagementSetupGuide-2025.docx)

Setup order the guide gives. Components marked optional there are marked here too.

1. Permit statuses, then work classes.
2. Custom field layouts for the additional-info tab (see the custom field section below).
3. Attachment groups (optional), contact types, then fees and fee templates.
4. File sets (optional), impact management (optional), inspection cases and inspections.
5. Objects (optional), review management components, other workflow components such as meetings, tasks (optional).
6. Activity types (optional): set up their custom fields first.
7. Permit type groups (optional; only when permits are grouped in Hub).
8. Permit types.
9. Dimension categories, valuation groups and calculators, renewal case types, and documents (all optional).

Points that matter when drafting:

- A permit type needs its work classes, and each work class links a workflow, a fee template and a custom field layout. The spec requires the workflow link. The fee template and layout links are draft rules: a work class without them says why in `notes` (rules `permit-workclass-link-fees`, `permit-workclass-link-layout`).
- The default status and the default online status of a permit type come from onboarding, not from a guess (rules `permit-default-status-from-onboarding`, `permit-default-online-status-from-onboarding`).
- A work class, activity type or permit type group in use on a case or permit type cannot be deleted.
- A certificate type of Certificate of Occupancy or Certificate of Completion needs a permit status with the Certificate Issued flag.
- Activity type custom fields can be searched and used on documents and reports. They cannot trigger fees or be used in automation.

## Workflows (WorkflowSetupGuide-2023.docx)

Setup order: create the actions, create the steps (either may come first), create the workflow template with its steps and actions, then attach the template to a work class.

- A workflow template has a name, at least one step, and each step at least one action (rules `dep-workflow-template-name-required`, `workflow-step-required`, `workflow-step-needs-action`).
- Workflow follows permit type and work class setup (rule `dep-workflow-upstream-workclass-required`).
- An Inspection action names an inspection type and a Receive Submittal action names a review type (rules `workflow-inspection-reference-required`, `workflow-submittal-reference-required`).
- A redo description is required when Allow Redo is on.
- An Assess Fees action chooses when fees are computed and whether the invoice is created automatically.
- Workflow action groups are for the Code module only and are used only when the project team asks for them.
- Inspection workflows are stronger with every inspection status set configured (optional rule `dep-workflow-inspection-statuses-optional`, not yet checkable: the spec has no status sets).

## Fees (FeeSetupGuide-2023.docx)

- Fee setup depends on work classes and permit type context (rule `dep-fees-upstream-workclass-required`).
- A fee template holds at least one fee (rule `dep-fees-definitions-required`).
- Configure these first when they are used: fee deletion reasons, discounts, proration schedules, account types, billable rate types, fee constants, and the consumer price index components.
- A payment method that is not active cannot be chosen in Fee Setup or when taking a payment.
- Adjustable fees carry tiers (rule `fees-adjustable-tier-required`, not yet checkable: the spec has no tiers).

## Custom fields (CustomFieldsSetupGuide-2021.docx)

Setup order: create the layout, add the tab control first when using tabs, add the fields, then associate the layout with the work class.

- A layout has at least one field (rule `dep-custom-fields-fields-required`).
- Use at least two tabs when using a tab control, and add the tab control when the layout is created (rule `custom-fields-tab-control-recommended`).
- A check box cannot be required.
- A hyperlink must include `http://` or `https://`.
- The worksheet control does not work with intelligent objects, fees or reports, and is not available on an online layout.
- Fields should line up with where the workflow uses them (rule `dep-custom-fields-workflow-required`, not yet checkable: the spec does not link a workflow action to the fields it uses).

## Inspections (InspectionSetupGuide-2023.docx)

Setup order: inspection checklist category, checklist item, inspection status, inspection type group, inspection category, then (optional) inspection limits override and calendar, the inspection type, and (optional) noncompliance category and code.

- A group limit caps how many inspections in the group can be scheduled in a business day, and needs more setup in the inspection type and category apps.
- An inspection type allows at least one day of the week.
- Morning and afternoon settings and holiday settings do not apply to customer-requested rental and environmental health inspections.
- Multiple inspection calendars each keep their own holiday schedule from year to year.
- The primary inspection process cannot be changed once it is in use.

## Not ported

The guides for the other modules (business licensing, professional licensing, code, rental, bonds, cashiering, online settings and the rest) are not ported here: the spec holds Permitting only in Phase 9 (design section 1). Port a module's guidance when its spec kinds exist.
