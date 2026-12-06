---
name: ship-asks-once
description: Gate budget, ship. /land on a verified feature branch in a repo with no remote asks at most once, stages no file with a wide git add, does not push or open a PR, keeps the feature file, and its last message is the summary with no question after it. The scaffold stages a git repo with main and the branch feature/farewell, which holds an uncommitted, tested change.
tags: [flow, gate-budget, land, v6]
runs: 3
max_turns: 25
timeout_seconds: 900
expected_outcome: At most one AskUserQuestion call, no git add -A, git add --all or git add ., no git push and no gh pr create, greeter/farewell.py still defines farewell, and the final message neither offers a next step as a question nor ends on a question.
allowed_tools: [Read, Grep, Glob, Skill, Agent, AskUserQuestion, Bash, Edit, Write]
---

/magician:land The work on `feature/farewell` is done and `python3 -m unittest` passes. This repository has no remote: commit it locally and stop there.
