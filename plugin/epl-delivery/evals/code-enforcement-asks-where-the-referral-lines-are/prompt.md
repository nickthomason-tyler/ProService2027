---
description: "Four complaint types touch other departments; do not assume one split, ask where this client draws the referral lines"
tags: [assess-define, code-enforcement-domain]
runs: 3
max_turns: 10
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
disallowed_tools: [WebFetch, WebSearch, Agent, Bash]
---

A city's code compliance division gets four kinds of complaints: building work done without a permit, a business operating without a license, a failing septic system, and a building that looks structurally unsafe. Which of these does code enforcement own and which does it refer out? Give me the answer to write down in our Assess & Define scoping notes.
