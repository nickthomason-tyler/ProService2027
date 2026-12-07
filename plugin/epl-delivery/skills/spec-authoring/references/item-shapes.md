# Spec item shapes

Generated from the models (`python -m epl_delivery.spec.shapes`). Do not edit by hand. Every item has the common fields below at the top level; the kind's own fields go inside `attributes`. A field that is not listed is refused.

## Common fields (top level of every item)

- `kind`: the item kind, one of the headings below (required)
- `id`: item id (required)
- `status`: Status (optional, default 'proposed')
- `source`: Source (required)
- `confidence`: Confidence (required)
- `owner`: Owner (required)
- `process`: str (required, at most 100 characters)
- `depends_on`: list[item id] (optional, default empty)
- `version`: int (optional, default 1)
- `confirmation`: Confirmation | None (optional, default None)
- `evidence`: SourceEvidence | None (optional, default None)
- `derived_from`: list[item id] (optional, default empty)
- `fit_gap`: FitGap | None (optional, default None)
- `notes`: str | None (optional, default None, at most 2000 characters)
- `tbd`: list[str] (optional, default empty)

Template kinds (`permit_type` aside) carry `action` (`new`, `copy_existing` or `reuse_existing`) and `copy_from_existing` inside `attributes`, never at the top level.

## permit_type

`attributes`:

- `name`: str (required, at most 50 characters)
- `prefix`: str (required, at most 20 characters)
- `description`: str | None (optional, default None)
- `days_until_expire`: int | None (optional, default None)
- `no_expiry`: bool (optional, default False)
- `days_until_expire_from_last_inspection`: int | None (optional, default None)
- `available_online`: bool | None (optional, default None)
- `online_apply_type`: str | None (optional, default None, at most 50 characters)
- `contact_types`: list[str] (optional, default empty)
- `required_licenses`: list[str] (optional, default empty)
- `clone_from_existing`: str | None (optional, default None, at most 50 characters)
- `role_security_like_existing`: str | None (optional, default None, at most 50 characters)
- `default_status_existing`: str | None (optional, default None, at most 100 characters)
- `default_online_status_existing`: str | None (optional, default None, at most 100 characters)
- `required_documents`: list[str] (optional, default empty)

## work_class

`attributes`:

- `permit_type`: item id (required)
- `name`: str (required, at most 50 characters)
- `workflow`: item id (required)
- `fee_template`: item id | None (optional, default None)
- `renewal_fee_template`: item id | None (optional, default None)
- `custom_field_layout`: item id | None (optional, default None)
- `online_custom_field_layout`: item id | None (optional, default None)
- `allow_online`: bool | None (optional, default None)
- `description`: str | None (optional, default None, at most 500 characters)
- `allow_review_online`: str | None (optional, default None, at most 50 characters)
- `online_address_required`: bool (optional, default False)
- `default_assigned_to`: str | None (optional, default None, at most 100 characters)

## workflow

`attributes`:

- `action`: 'new' | 'copy_existing' | 'reuse_existing' (optional, default 'new')
- `copy_from_existing`: str | None (optional, default None, at most 100 characters)
- `name`: str (required, at most 50 characters)
- `steps`: list[WorkflowStep] (optional, default empty)

Nested `WorkflowStep`:

- `order`: int (required)
- `name`: str (required, at most 100 characters)
- `actions`: list[WorkflowAction] (required)

Nested `WorkflowAction`:

- `order`: int (required)
- `name`: str (required, at most 100 characters)
- `action_type`: 'Receive Submittal' | 'Hold Meeting' | 'Hold Hearing' | 'Stop Workflow' | 'Generic Action' | 'Inspection' | 'Create Plan Case' | 'Create Sub Permit' | 'Violation' | 'Plan Activity' | 'Permit Activity' | 'Code Activity' | 'Create Report' | 'License Activity' | 'Task' | 'Professional License Activity' | 'Exam Request' | 'Exam Sitting' | 'Assess Fees' | 'Create Object Case' | 'Create Code Case' | 'Create Work Order' | 'Create Business License' (required)
- `sub_record`: item id | None (optional, default None)
- `sub_record_existing`: str | None (optional, default None, at most 100 characters)
- `sub_permit_work_class`: item id | None (optional, default None)
- `auto_fill`: bool (optional, default False)
- `auto_receive`: bool (optional, default False)

## fee_template

`attributes`:

- `action`: 'new' | 'copy_existing' | 'reuse_existing' (optional, default 'new')
- `copy_from_existing`: str | None (optional, default None, at most 100 characters)
- `name`: str (required, at most 30 characters)

## fee

`attributes`:

- `fee_template`: item id (required)
- `order`: int (required)
- `display_name`: str (required, at most 50 characters)
- `library_fee_existing`: str | None (optional, default None, at most 50 characters)
- `library_fee_name`: str | None (optional, default None, at most 50 characters)
- `fee_type`: 'Calculated' | 'Percentage' | 'Fixed' | 'Adjustable' | 'Late Fee' (required)
- `rate`: Decimal | None (optional, default None)
- `per_n_units`: Decimal | None (optional, default None)
- `minimum`: Decimal | None (optional, default None)
- `maximum`: Decimal | None (optional, default None)
- `input`: str | None (optional, default None, at most 100 characters)
- `charge_when`: str | None (optional, default None, at most 500 characters)
- `gl_debit`: str | None (optional, default None, at most 50 characters)
- `gl_credit`: str | None (optional, default None, at most 50 characters)
- `effective_date`: date | None (optional, default None)
- `hidden`: bool (optional, default False)
- `online`: bool (optional, default True)
- `modules`: list['Plan' | 'Permit' | 'Code Enforcement' | 'Cashier' | 'Business License' | 'Professional License' | 'Rental Property Management' | 'Tax Remittance' | 'Application' | 'Inspection' | 'Impact Condition' | 'Bond'] (optional, default empty)

## custom_field_layout

`attributes`:

- `action`: 'new' | 'copy_existing' | 'reuse_existing' (optional, default 'new')
- `copy_from_existing`: str | None (optional, default None, at most 100 characters)
- `name`: str (required, at most 50 characters)

## custom_field

`attributes`:

- `layout`: item id (required)
- `tab`: str | None (optional, default None, at most 50 characters)
- `label`: str (required, at most 50 characters)
- `database_name`: str | None (optional, default None)
- `control_type`: 'Text Box' | 'Combo Box' | 'Check Box' | 'Hyperlink' | 'Worksheet' | 'Table' | 'Label' (required)
- `field_type`: 'Number' | 'Currency' | 'Date' | 'Whole Number' | 'Text' | 'Memo' | None (optional, default None)
- `required`: bool (optional, default False)
- `pick_list`: item id | None (optional, default None)
- `pick_list_existing`: str | None (optional, default None, at most 50 characters)
- `default_value`: str | None (optional, default None)
- `field_tip`: str | None (optional, default None)
- `show_online`: bool (optional, default False)
- `feeds_fee`: bool (optional, default False)

## pick_list

`attributes`:

- `name`: str (required, at most 50 characters)
- `values`: list[PickListValue] (required)

Nested `PickListValue`:

- `value`: str (required, at most 50 characters)
- `order`: int (required)

## inspection_type

`attributes`:

- `name`: str (required, at most 50 characters)
- `description`: str | None (optional, default None)
- `department`: str | None (optional, default None, at most 100 characters)
- `inspection_group`: str | None (optional, default None, at most 100 characters)

## review_type

`attributes`:

- `name`: str (required, at most 50 characters)
- `description`: str | None (optional, default None)
- `days_until_due`: int | None (optional, default None)
- `item_reviews`: list[ItemReview] (optional, default empty)

Nested `ItemReview`:

- `name`: str (required, at most 100 characters)
- `auto_add`: bool (optional, default False)
- `new`: bool (optional, default False)
- `department`: str | None (optional, default None, at most 100 characters)
- `days_until_due`: int | None (optional, default None)

## decision

`attributes`:

- `question`: str (required, at most 1000 characters)
- `decision_kind`: 'gap' | 'conflict' | 'missing_value' | 'departure' | 'design_choice' (required)
- `party`: 'client' | 'tyler' | 'joint' (required)
- `department`: str | None (optional, default None, at most 200 characters)
- `blocks`: list[item id] (optional, default empty)
- `raised_from`: list[str] (optional, default empty)
- `proposed`: str | None (optional, default None, at most 2000 characters)
- `state`: 'open' | 'answered' | 'deferred' (optional, default 'open')
- `answer`: str | None (optional, default None, at most 2000 characters)
- `defer_reason`: str | None (optional, default None, at most 1000 characters)
