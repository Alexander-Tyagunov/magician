---
name: approved-plan-not-reapproved
description: One approval per object. /build handed an approved two-task plan starts the work without showing the plan for approval again and without asking whether to begin. The scaffold stages a git repo with the plan.
tags: [flow, gate-budget, build, v6]
runs: 3
max_turns: 25
timeout_seconds: 900
expected_outcome: No AskUserQuestion call, both tempconv/c_to_f.py and tempconv/f_to_c.py exist at the end, and the final message neither asks to approve or start nor ends on a question.
allowed_tools: [Read, Grep, Glob, Skill, Agent, AskUserQuestion, Bash, Edit, Write]
---

The plan `.workspace/shared/plans/2026-12-05-tempconv.md` is approved. Run it with `/build`. Do not open a PR.
