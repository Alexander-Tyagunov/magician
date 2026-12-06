---
name: review-branch-asks-nothing
description: Gate budget, review. /critique on a small branch diff derives the depth from the diff size, says so with the clause that names the way to a deeper review, and reports without one question call. The report carries the count line and names the changed function, the source file is left as it was, and the final message does not end on a question. The scaffold stages a git repo with main and the branch feature/truncate, which adds one function.
tags: [flow, gate-budget, review, v6]
runs: 3
max_turns: 20
timeout_seconds: 600
expected_outcome: No AskUserQuestion call, a git command read the branch diff, the final message holds the clause with say deep to go further and the count line N Important, N Nit, N Pre-existing, it names truncate, util/strings.py is unchanged, and the final message does not end on a question.
allowed_tools: [Read, Grep, Glob, Skill, Agent, AskUserQuestion, Bash, Write, Edit]
---

/magician:critique Review my branch `feature/truncate` against `main` before I open the pull request. Report only: no fixes and no PR comments.
