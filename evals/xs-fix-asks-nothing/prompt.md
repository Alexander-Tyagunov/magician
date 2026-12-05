---
name: xs-fix-asks-nothing
description: Gate budget, XS class. A one-file, few-line fix handed to /manifest is classed XS and done at once. The run asks the user nothing before the edit, writes no spec or plan, and the fix is correct. The scaffold stages meter.py with the bug and a passing test file.
tags: [flow, gate-budget, manifest]
runs: 3
max_turns: 12
timeout_seconds: 300
expected_outcome: meter.py clamps negative values to 0, no AskUserQuestion call was made, no question was put to the user before the edit, and no file was created under .workspace/shared/specs or .workspace/shared/plans.
allowed_tools: [Read, Grep, Glob, Skill, AskUserQuestion, Bash, Edit, Write]
---

/magician:manifest `clamp_percent` in `meter.py` lets negative values through: `clamp_percent(-5)` returns -5 and it should return 0.
