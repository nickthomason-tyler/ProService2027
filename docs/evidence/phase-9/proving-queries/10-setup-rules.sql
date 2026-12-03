-- Phase 9 step 4: what the clean baseline sandbox (epl-baseline) shows for the setup-guide rules.
-- One SELECT per query, each returning counts only. Run by scripts/evidence/setup_rule_proofs.py through
-- the read-only path. Each query is introduced by a line starting "-- SR-".

-- SR-1: permit types and how many name no default status (rule permit-default-status-from-onboarding)
SELECT COUNT(*) AS permit_types, SUM(CASE WHEN DEFAULTPMPERMITSTATUSID IS NULL THEN 1 ELSE 0 END) AS no_default_status FROM PMPERMITTYPE

-- SR-2: permit types open to online submission and how many name no default online status (rule permit-default-online-status-from-onboarding)
SELECT COUNT(*) AS online_types, SUM(CASE WHEN DEFAULTWEBPMPERMITSTATUSID IS NULL THEN 1 ELSE 0 END) AS no_default_online_status FROM PMPERMITTYPE WHERE ALLOWINTERNETSUBMISSION = 1

-- SR-3: type and work class links, and how many have no fee template or no custom field layout (rules permit-workclass-link-fees, permit-workclass-link-layout)
SELECT COUNT(*) AS links, SUM(CASE WHEN CAFEETEMPLATEID IS NULL THEN 1 ELSE 0 END) AS no_fee_template, SUM(CASE WHEN CUSTOMFIELDLAYOUTID IS NULL THEN 1 ELSE 0 END) AS no_layout, SUM(CASE WHEN WFTEMPLATEID IS NULL THEN 1 ELSE 0 END) AS no_workflow FROM PMPERMITTYPEWORKCLASS

-- SR-4: permit types with no work class (rule dep-type-workclass-workclasses-required)
SELECT COUNT(*) AS types_without_work_class FROM PMPERMITTYPE pt WHERE NOT EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS x WHERE x.PMPERMITTYPEID = pt.PMPERMITTYPEID)

-- SR-5: workflow templates, and how many have no step (rule workflow-step-required)
SELECT (SELECT COUNT(*) FROM WFTEMPLATE) AS templates, (SELECT COUNT(*) FROM WFTEMPLATE t WHERE NOT EXISTS (SELECT 1 FROM WFTEMPLATESTEP s WHERE s.WFTEMPLATEID = t.WFTEMPLATEID)) AS without_step

-- SR-6: template steps, and how many have no action (rule workflow-step-needs-action)
SELECT (SELECT COUNT(*) FROM WFTEMPLATESTEP) AS template_steps, (SELECT COUNT(*) FROM WFTEMPLATESTEP s WHERE NOT EXISTS (SELECT 1 FROM WFTEMPLATESTEPACTION a WHERE a.WFTEMPLATESTEPID = s.WFTEMPLATESTEPID)) AS without_action

-- SR-7: fee templates, and how many have no fee (rule dep-fees-definitions-required)
SELECT (SELECT COUNT(*) FROM CAFEETEMPLATE) AS fee_templates, (SELECT COUNT(*) FROM CAFEETEMPLATE t WHERE NOT EXISTS (SELECT 1 FROM CAFEETEMPLATEFEE f WHERE f.CAFEETEMPLATEID = t.CAFEETEMPLATEID)) AS without_fee

-- SR-8: permit management custom field layouts (module 2), and how many have no control (rule dep-custom-fields-fields-required)
SELECT (SELECT COUNT(*) FROM CUSTOMFIELDLAYOUT WHERE CUSTOMFIELDMODULEID = 2) AS layouts, (SELECT COUNT(*) FROM CUSTOMFIELDLAYOUT l WHERE l.CUSTOMFIELDMODULEID = 2 AND NOT EXISTS (SELECT 1 FROM CUSTOMFIELDOBJECT o WHERE o.FKGCUSTOMFIELDLAYOUT = l.GCUSTOMFIELDLAYOUTS)) AS without_control

-- SR-9: permit management layouts that use tabs, and how many have exactly one tab (rule custom-fields-tab-control-recommended)
SELECT COUNT(*) AS layouts_with_tabs, SUM(CASE WHEN n.tabs = 1 THEN 1 ELSE 0 END) AS with_one_tab FROM (SELECT o.FKGCUSTOMFIELDLAYOUT AS layout, COUNT(*) AS tabs FROM CUSTOMFIELDOBJECT o INNER JOIN CUSTOMFIELDLAYOUT l ON l.GCUSTOMFIELDLAYOUTS = o.FKGCUSTOMFIELDLAYOUT WHERE l.CUSTOMFIELDMODULEID = 2 AND o.FKCUSTOMFIELDLAYOUTCONTROLTYPE = 5 GROUP BY o.FKGCUSTOMFIELDLAYOUT) n
