# Config: Global / Foundational Reference Data

*Cross-module reference data configured before permits. Distilled from the Global Setup Guide
(2023). Cite as `[GUIDE: Global Setup]`. These are Tier-0 items in `../build-sequence.md` and
ground discovery items #39 (attachments), #40 (hold types), and #49 (roles/departments/districts).*

---

## Attachment Groups (#39)

Control which files are **visible/editable** by specific users and by online customers in Civic
Access. Behaviors that matter downstream:
- The **Available Online** group exposes files to customers in Civic Access.
- Groups can **hide** sensitive documents from back-office users.
- Groups gate **Content Manager** storage (which groups flow to the CMS — see
  `../integrations/integration-settings.md`).
- The **File Category** is part of the eReviews process and has **no functionality** for business/
  site/OP records (recurring note from `../runtime/`).

*(A&D: define attachment groups per required document, and which are online-visible.)*

## Hold Types (#40)

Place **alerts or holds** on cases; holds **control functions** within the module (e.g., block
scheduling an inspection, block payment). A held record shows an ACTIVE HOLDS alert; a warning
replaces the normal control (e.g., a red triangle instead of the inspection calendar). Depending
on configuration, status may need **manual reset** after a hold is removed (see
`../runtime/business-site-management.md`).

*(A&D: define holds for unpaid fees, unresolved violations, expired permits; decide what each
hold blocks. Holds can be applied automatically via an Apply Hold IO — see
`../integrations/io-automation.md`.)*

## Districts

Named geographic/administrative divisions populated on cases — often auto-filled by a **District
Mapping GeoRule** (`../gis/gis-and-georules.md`). Used in reporting and assignment.

## Departments

Identify **item-review disciplines**; attached to item review types and used to filter review
assignments (Review Management). **Department is required on an Item Review Type.** *(Mostly a
Plan/Permit-review concept — limited EH-OP relevance given reviews aren't functional for OPs, but
departments also feed user assignment/security.)*

## Other Global Setup items

Hearings & Hearing Statuses/Types, Meetings, Default/User Attendees, Tasks, Activities, and Civic
Access application labels (New Business, New Permit, Renew License, etc.). Tasks and Activities are
prerequisites for the corresponding **workflow action types** (`workflow.md`).

## A&D takeaways

- Define **attachment groups** (online-visible? Content-Manager-bound?) and **hold types** (what
  each blocks) as Tier-0 reference data.
- Districts/departments feed GeoRules, assignment, and security — confirm the client's list.
- Tasks/Activities must exist before workflow actions that create them.
