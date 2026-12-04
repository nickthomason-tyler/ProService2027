# Integrations: Civic Access (Online Portal)

*Light reference — the public-facing portal where customers apply/renew/pay online. Distilled from
the Civic Access Setup Guide (2023.2). Cite as `[GUIDE: Civic Access]`. Grounds discovery item #8
(apply/renew online) and the online layout/attachment items.*

---

## What Civic Access is

Civic Access (formerly Citizen Self Service / CSS) is the resident/business portal. Configuration
spans: **Menus & custom menus**, **GeoRules** (own GeoQuery/GeoRule online config), **GIS Map**
settings + **ArcGIS integration** (parcel/address layer mappings, translations), **Payment
Configurations** (accounts, online escrow deposits), **Themes/website settings** (body, footer,
welcome page, default & custom tiles), and **Module Configurations** per record type.

## What matters for EH A&D

- **Not all EH programs are online-eligible.** Customers **cannot apply for operational permits or
  rental licenses in Civic Access** — this is stated in the workflow guide (CSS Optional Inspection
  and submittal features don't apply to OPs). So "apply online" for a pure operational permit is
  limited; confirm whether the client's EH programs are business licenses vs. operational permits.
- **Client-side GeoRules and client-side IOs do NOT run on Civic Access submissions** — anything
  that must fire online must be **Server** or **Post Process** (see `../gis/gis-and-georules.md`
  and `io-automation.md`).
- **Online Custom Field Layout** and **Online File Types / attachment groups** control what online
  applicants see and must upload (see `../config/custom-fields.md`, `../config/global-setup.md`).
- **Online payment** requires payment configuration (ties to cashiering — see
  `integration-settings.md`).

## A&D takeaways

- Confirm per program whether online apply/renew is truly available (OPs are limited vs. business
  licenses).
- If online is in scope: design **online custom-field layouts**, **required online file types**,
  **online payment**, and ensure automation that must fire online is **server/post-process**.
- Civic Access has its own GIS/theme/module configuration effort — scope it separately.
