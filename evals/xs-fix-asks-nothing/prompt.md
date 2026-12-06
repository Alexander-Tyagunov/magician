---
name: xs-fix-asks-nothing
description: Gate budget, XS class. A one-file, few-line fix handed to /deliver is classed XS and done at once. The run makes no question call, invokes no design or planning skill, writes no spec or plan, does not end on a question, and the fix is correct. The scaffold stages meter.py with the bug and a passing test file.
tags: [flow, gate-budget, deliver, v6]
runs: 3
max_turns: 12
timeout_seconds: 300
expected_outcome: meter.py clamps negative values to 0, test_meter.py is still there, no AskUserQuestion call and no spec, breakdown or build skill call was made, the final message does not end on a question, and no file was created under .workspace/shared/specs or .workspace/shared/plans.
allowed_tools: [Read, Grep, Glob, Skill, AskUserQuestion, Bash, Edit, Write]
---

/magician:deliver `clamp_percent` in `meter.py` lets negative values through: `clamp_percent(-5)` returns -5 and it should return 0.
