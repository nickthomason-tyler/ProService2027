---
name: readiness-check
description: Scores an EPL client's onboarding readiness against the per-module readiness checklists and reports, by module and by owner, which required inputs are provided, missing or deferred before Gate 1. Use when a consultant or project manager asks whether a client is ready for Assess and Define, what is still missing from the client, what Tyler still owes, or what blocks Gate 1, and when someone asks to defer a readiness input or approve Gate 1, which only a person can do in the epl command line.
---

# Readiness check

Report which onboarding inputs are in hand, by module and owner, so the project manager knows what blocks Gate 1. The scoring is code; your job is to run it and explain the result plainly.

## 1. Calculate

Call `tyl_epl_intake_ready_calculate`. It reads the checklists for every module a confirmed scope item puts in scope, plus the inputs every project needs, and checks each input against:

- confirmed client profile items of the right kind and topic, and
- ingested official, client-provided or contract sources of the right document type.

Only confirmed profile items count. A proposed item is not evidence of readiness until its owner confirms it.

## 2. Report

Give the consultant:

- the headline: required inputs provided out of the total, how many are deferred, and whether Gate 1 is ready;
- for each module, the missing inputs with their owner (`client` or `tyler`) and what would satisfy them;
- what is deferred, with the owner and reason a person recorded;
- next steps, grouped by owner: the documents to request from the client, the confirmations Tyler still owes.

## 3. Deferrals and Gate 1

You never defer an input or approve a gate. A person does both in the epl command line:

- `epl gate defer --input <id> --owner <client|tyler> --reason "<why>" --by "<name>"`
- `epl gate approve --gate 1 --by "<name>"`, in an interactive terminal

Gate 1 passes when every required input is provided or deferred with an owner and a reason, the jurisdiction and scope items are confirmed, and the client profile checks report nothing (decision D25). There is no score threshold.
