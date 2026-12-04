# Integrations: Integration Settings

*The external systems EPL connects to. Distilled from the Integration Settings Setup Guide (2023).
Cite as `[GUIDE: Integration Settings]`. Grounds discovery items #16.1 (cashiering), #47/#47.1
(integrations, Content Manager), and #5 (CERS/state). Tyler recommends professional services set
up any integration.*

---

## Cashiering — Anywhere Cashier (the #16.1 decision)

**Anywhere Cashier** lets EPL initiate a payment and collect it through Tyler **Cashiering**.
Configured with a Cashiering **Hosting URL** + **Invoice Reference ID** + **Deposit/Escrow
Reference ID** (set during implementation). This is the integration behind the "payments taken IN
EPL vs. invoice-only" distinction in `../runtime/permit-management-and-renewal.md`:
- If Cashiering is integrated → PAY FEES is active; cash/check push to Cashiering, credit card
  opens a Cashiering page.
- If not → EPL invoices only and payment happens in a separate system (grey PAY FEES).

**A&D:** confirm whether Tyler Cashiering is in play, its implementation status, and who owns the
reference IDs. This is a foundational financial-integration decision.

## Environmental Health — CERS (California only, #5)

The **Environmental Health** integration connects EPL to the **California Environmental Reporting
System (CERS)** for **California CUPAs**. Works with the **Hazardous Materials tab** on an
operational permit. Toggles: **Enable CERS Integration** (view chemical library in Hazmat tab) +
**CERS Data Load Service** (load the chemical library). Needs CERS URL, user name, password, and
**Regulator Code** (provided by CERS); Test Connection validates.

**⚠ California-only today** — slated for all EH clients in a future release (matches the Hazmat
caveat in `../runtime/permit-management-and-renewal.md`). *(A&D: only scope CERS for CA
jurisdictions; for others, the pre-loaded CERS violation libraries in the instance are reference
data, not a live integration.)*

## Content Management (#47.1)

Out-of-the-box integration to Tyler **Content Manager**; any other CMS needs a custom .NET plug-in
DLL. Key behavior for A&D:
- **Send documents by Attachment Group** — define which attachment groups flow to the CMS (e.g.,
  send "Final Documents" to Content Manager, keep the rest in EPL). At least one group required.
- Attachment groups therefore gate document storage — reconciles with the attachment-group
  behavior in `../runtime/` and `global-setup.md`.
- **Restart the Integration Windows Service after changes.**

## Appraisal & Tax (iasWorld)

Integrates Tyler **Enterprise Assessment & Tax** so EPL shows **up-to-date property-owner** data —
more current than GIS parcel-owner data, which can lag. Search parameter: Parcel. *(A&D: relevant
if accurate fiscal-owner data matters for notices/billing; complements GIS parcel-owner linking in
`../gis/gis-and-georules.md`.)*

## Address Validation

Validates addresses not in GIS via **USPS** (free account) or **Experian** (paid). *(A&D: useful
when online applicants enter addresses outside the parcel layer — e.g., PO boxes.)*

## Events (to Assessment & Tax / third parties)

Publishes EPL activities (rezonings, permit activities, expirations) to Assessment & Tax or a
third-party system via **Azure Service Bus** or **AWS SNS/SQS**, driven by **cron-scheduled
Windows Service jobs** (queue preprocessor, cleanup, queue module). *(A&D: only relevant if the
client feeds an external tax/assessment or analytics system; note the cron/service-task
dependency.)*

## EAM (Enterprise Asset Management)

EPL generates work orders in EAM; status changes push back. *(Niche for EH — relevant only if the
jurisdiction manages physical assets tied to permits.)*

## Non-functional / notes

- **Business License Integration** settings: no current functionality.
- Several integrations depend on **Windows Service tasks / cron jobs** running — reinforce the
  service-task theme from `../gotchas.md` (also the Process Operational Permit Recurrence Update
  task for risk scheduling).

## A&D takeaways

- **Cashiering model is a foundational question** (#16.1) — confirm Tyler Cashiering vs.
  invoice-only, and implementation status.
- **CERS only for California** — don't scope it elsewhere.
- **Content Manager** document storage is driven by attachment groups — align with the
  attachment-group design.
- Any integration touching automation likely needs **Windows Service tasks** enabled — inventory
  them during discovery.
