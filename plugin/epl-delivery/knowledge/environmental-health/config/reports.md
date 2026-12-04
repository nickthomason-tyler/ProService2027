# Config: Reports & Documents

*How reports/documents are configured and deployed. Distilled from the Report Setup Guide (2023);
the SSRS Custom Report Upload Troubleshooting Guide (2025) is retained as a reference pointer
only. Cite as `[GUIDE: Report Setup]`. Grounds discovery item #46/#46.1 — reports are scoped work
because EH reports do not ship with EPL (see `../runtime/permit-management-and-renewal.md`).*

---

## Three report categories

| Type | Purpose | Can admins customize in EPL? |
|---|---|---|
| **Dynamic Documents** | Customer-facing docs tied to a record (Permit Card, Operational Permit, certificates) | Yes — friendly name + custom fields (Report Setup), text (Report Text Library), logo/watermark/signature (Report Image Library) |
| **Standard Reports** | Internal record/aggregate reports (run via System Wide Reports) | Minor only — footer/name/images; cannot modify the report itself |
| **Custom Reports** | Built by/for the jurisdiction to fit business needs | Friendly name in EPL; the report is built externally |

## Building/customizing reports needs external tools

Jurisdictions use **SAP Crystal Reports** or **Microsoft SSRS** to modify Tyler docs or build
custom ones. **Both require a separate license Tyler does not provide.** If the client won't modify
or create reports, neither tool is needed.

## Uploading a report

A report upload uses a **report file** (`.rpt` Crystal, or SSRS) and optionally a **SQL file**
(adds the report to EPL, text/image placeholders, stored procedures). If no SQL file is provided,
the admin sets the report up in the **Report Setup app** and coordinates parameter names with the
developer. As of **2025.1**, users can upload/download Crystal + SSRS reports and custom stored
procedures in the **Report Setups app** (standard reports/procedures download-only). Requires the
**Allow Report Upload & Download** user-role security option; on-prem SSRS needs the app-pool user
to have SSRS server access. *(Deep SSRS deployment errors → SSRS Custom Report Upload
Troubleshooting Guide, 2025.)*

## EH implication (the #46.1 scope flag)

EH inspection/permit reports (Food Inspection Report, Non-Scoring Health Inspection, Operational
Permit, OP Renewal, Batch/Listing, etc.) are **NOT included with EPL install** — the implementation
consultant builds/uploads them. Treat report development as a **distinct deliverable** with its own
effort, tooling (Crystal/SSRS license), and timeline.

## A&D takeaways

- Inventory every document/report the client prints (permit cards, certificates, inspection
  reports, batch listings) and classify dynamic vs. standard vs. custom.
- Confirm the client has (or will license) **Crystal or SSRS** and who builds the reports.
- Scope report development explicitly — it is not out-of-the-box for EH.
