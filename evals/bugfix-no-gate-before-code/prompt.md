---
name: bugfix-no-gate-before-code
description: Gate budget, bug fix. A reproducible failing test handed to /diagnose is investigated and fixed with no question call before or after the code change. The run executes the test, the fix handles century years, the failing test stays in the file, no spec is written and the final message does not end on a question. The scaffold stages dates.py with the bug and test_dates.py with one failing test.
tags: [flow, gate-budget, diagnose, v6]
runs: 3
max_turns: 20
timeout_seconds: 600
expected_outcome: No AskUserQuestion call, a test run through Bash, dates.py handles the 100 and 400 year rules, test_dates.py still holds the is_leap(1900) assertion, no file under .workspace/shared/specs, and the final message does not end on a question.
allowed_tools: [Read, Grep, Glob, Skill, AskUserQuestion, Bash, Edit, Write]
---

/magician:diagnose `python3 -m unittest test_dates.py` fails on `test_century_years`: `is_leap(1900)` returns True and it should return False. Find the cause and fix it.
