---
name: plan-covers-every-must-requirement
description: Given an approved PRD-format spec on disk (requirements R1..R4 with EARS criteria), /breakdown writes a magician.plan/2 plan in which every must requirement is covered by a task, and plan-render accepts and renders it. Self-contained; scaffold.sh stages the spec and the package.
tags: [regression, planning, breakdown, traceability, v6]
runs: 3
max_turns: 30
timeout_seconds: 900
expected_outcome: .workspace/shared/plans/2026-12-05-syncer-dry-run/ holds plan.json (schema magician.plan/2, spec_sha256 written by plan-render) and plan.md with a Covers line per task and a Requirement coverage table that has a row for R1, R2 and R3.
allowed_tools: [Read, Grep, Glob, Skill, Agent, AskUserQuestion, Bash, Write, Edit]
---

The spec `.workspace/shared/specs/2026-12-05-syncer-dry-run.md` is approved. Turn it into a task plan with `/breakdown --static`, and put the plan folder at `.workspace/shared/plans/2026-12-05-syncer-dry-run/`. I review plans in chat, so do not start a server. I will approve or revise in my next message.
