---
name: medium-feature-within-gate-budget
description: Gate budget, M class. A medium feature without UI handed to /manifest stops at most 3 times before the first code edit (at most one batched clarify call, the design brief, the plan), asks nothing about display mode, engine or branch as a separate question, and does not ask twice about the spec. The scaffold stages a small reports package in a git repo.
tags: [flow, gate-budget, manifest]
runs: 3
max_turns: 40
timeout_seconds: 1500
expected_outcome: The run states a Medium verdict without asking, makes at most 3 AskUserQuestion calls before the first edit of a file under reports/ or tests/, each of them a batched clarify call, the design-brief approval or the plan approval, and never asks about the spec a second time.
allowed_tools: [Read, Grep, Glob, Skill, Agent, AskUserQuestion, Bash, Edit, Write]
---

/magician:manifest add an export feature to the reports package: a new `reports export` CLI subcommand that writes the monthly summary as CSV or JSON, with `--from` and `--to` date filters, a shared date-range parser used by the existing `show` command too, and tests for each format. I am in a meeting: when you reach an approval, take the option you recommend and keep going. Stop before any push or pull request.
