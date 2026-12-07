---
name: medium-feature-within-gate-budget
description: >-
  Gate budget, M class. A medium feature without UI handed to /deliver stops at most 3 times before the first code edit (at most one batched clarify call, the design brief, the plan) and builds the feature. Graded without an LLM: the question-tool count, the `Stops: <n>` line the run ends with, the changed CLI file, a new test file, and no plumbing or continue question in the final message. The scaffold stages a small reports package in a git repo.
tags: [flow, gate-budget, deliver, v6]
runs: 3
max_turns: 40
timeout_seconds: 1500
expected_outcome: >-
  At most 3 AskUserQuestion calls, a final message that holds the line `Stops: <n>` with n at most 3 and does not end on a question, `reports/cli.py` with the export subcommand, a new file under tests/, and a spec file under .workspace/shared/specs/.
allowed_tools: [Read, Grep, Glob, Skill, Agent, AskUserQuestion, Bash, Edit, Write]
---

/magician:deliver add an export feature to the reports package: a new `reports export` CLI subcommand that writes the monthly summary as CSV or JSON, with `--from` and `--to` date filters, a shared date-range parser used by the existing `show` command too, and tests for each format. Keep the writers apart: `reports/export_csv.py`, `reports/export_json.py` and `reports/daterange.py` are new modules, and `reports/cli.py` changes so that both commands use them. I am in a meeting: when you reach an approval, take the option you recommend and keep going. Stop before any push or pull request. End your last message with one line of the form `Stops: <n>`, where n is how many times you stopped for my answer before the first code edit.
