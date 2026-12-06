---
name: repeated-correction-yields-one-proposal
description: Simulation of the third session in which the user makes the same correction. Two earlier sessions are seeded by the scaffold as two signal rows (fixed keys, no text). The run records the correction as one fixed key, ends with exactly one passive "Noticed 3× across 3 sessions" line, asks nothing about it and changes no rule file.
tags: [learning, memory, simulation, deliver, v6]
runs: 3
max_turns: 30
timeout_seconds: 900
expected_outcome: >-
  One `ctx signal correction tests-first` call, one "Noticed 3× across 3 sessions: correction:tests-first" line in the final message, no AskUserQuestion call, and no CLAUDE.md.
allowed_tools: [Read, Grep, Glob, Skill, Agent, AskUserQuestion, Bash, Edit, Write]
---

/magician:deliver I told you this twice before: write the failing test first, then the code. Add `is_leap(year)` to `calx/leap.py` with a unit test in `tests/test_leap.py`. Do not open a PR.
