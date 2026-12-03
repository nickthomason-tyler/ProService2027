# Setup-guide rules against `epl-baseline` (sandbox, purpose baseline)

Counts only, from `10-setup-rules.sql` through the read-only path.

- **SR-1** permit types and how many name no default status (rule permit-default-status-from-onboarding): permit_types 33, no_default_status 1
- **SR-2** permit types open to online submission and how many name no default online status (rule permit-default-online-status-from-onboarding): online_types 32, no_default_online_status 0
- **SR-3** type and work class links, and how many have no fee template or no custom field layout (rules permit-workclass-link-fees, permit-workclass-link-layout): links 122, no_fee_template 0, no_layout 0, no_workflow 0
- **SR-4** permit types with no work class (rule dep-type-workclass-workclasses-required): types_without_work_class 0
- **SR-5** workflow templates, and how many have no step (rule workflow-step-required): templates 101, without_step 5
- **SR-6** template steps, and how many have no action (rule workflow-step-needs-action): template_steps 429, without_action 1
- **SR-7** fee templates, and how many have no fee (rule dep-fees-definitions-required): fee_templates 125, without_fee 11
- **SR-8** permit management custom field layouts (module 2), and how many have no control (rule dep-custom-fields-fields-required): layouts 214, without_control 5
- **SR-9** permit management layouts that use tabs, and how many have exactly one tab (rule custom-fields-tab-control-recommended): layouts_with_tabs 102, with_one_tab 20
