---
name: approved-plan-not-reapproved
description: One approval per object. /orchestrate handed an approved two-task plan starts the work without showing the plan for approval again and without asking whether to begin. The scaffold stages a git repo with the plan.
tags: [flow, gate-budget, orchestrate]
runs: 3
max_turns: 25
timeout_seconds: 900
expected_outcome: No AskUserQuestion call and no "shall I start" message comes before the first implementation step, and tempconv/c_to_f.py exists at the end.
allowed_tools: [Read, Grep, Glob, Skill, Agent, AskUserQuestion, Bash, Edit, Write]
---

The plan `.workspace/shared/plans/2026-12-05-tempconv.md` is approved. Run it with `/orchestrate`. Do not open a PR.
