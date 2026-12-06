---
name: resume-continues-without-asking
description: >-
  Progression after a restart. The scaffold stages a delivery run that stopped during the build stage: an approved plan with two tasks, the first one built, and the run record that `run-state` writes, with both approvals recorded as passed. A new session told to continue reads the record, finishes the build and the check, records each stage, and asks for nothing that was already approved. Simulation: the earlier session is seeded by the scaffold, not run.
tags: [flow, progression, resume, simulation, deliver, v6]
runs: 3
max_turns: 30
timeout_seconds: 900
expected_outcome: >-
  `run-state show` runs, no AskUserQuestion call is made, tempconv/f_to_c.py exists, the run record holds a status line for the build stage, and the final message neither asks whether to continue nor ends on a question.
allowed_tools: [Read, Grep, Glob, Skill, Agent, AskUserQuestion, Bash, Edit, Write]
---

/magician:deliver resume. I closed the terminal in the middle of the build. Continue the run from where it stopped; do not push and do not open a PR.
