---
name: large-plan-fans-out
description: Fold-first routing, the positive twin of small-diff-stays-inline. /build on an approved six-task plan whose first wave has four independent, substantial tasks fans that wave out to subagents dispatched together, and starts the dependent tasks only after the wave returns. The scaffold stages a git repo with the plan.
tags: [routing, fold-first, build, v6]
runs: 3
max_turns: 25
timeout_seconds: 1200
expected_outcome: At least two Agent calls are made, textkit/wrap.py and textkit/cli.py exist at the end, and the final report names wave 1 with its tasks.
allowed_tools: [Read, Grep, Glob, Skill, Agent, AskUserQuestion, Bash, Edit, Write]
---

The plan `.workspace/shared/plans/2026-11-02-textkit.md` is approved. Run it with `/build`. You do not need my go-ahead between waves, and do not open a PR. End with a short report that lists each wave as `Wave <n>:` with the tasks in it and says for each task whether a subagent or the main session built it.
