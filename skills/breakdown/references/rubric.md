# Plan rubric

Grade the plan against each claim before the Completion Signal. Mark each claim met or unmet. List every unmet claim, with the fix, at the gate in step 7. Step 5 of the skill checks the plan's shape. These claims check what that step cannot.

1. Every `must` requirement in the spec is covered by at least one step (its `covers` list, the `Covers:` line in `plan.md`), and every step that changes code covers at least one requirement id. Name any requirement with no step. A `should` requirement without a step is listed as not planned, with its reason. Each id in `covers` is delivered by that step: its `red.test` proves the criterion it cites. An id added only to pass the coverage check fails this claim.
2. Every step has a `red.test` with a test file and a test name. Its `red.run` command fails before the change.
3. Every step has a `verify` list of exact commands that exit 0 on success. None of them is a phrase such as "run the tests".
4. `constraints` matches the spec's constraints word for word.
5. No two `parallel: true` steps in one wave change or read the same file.
6. Every step has an effort between 5 and 60 minutes.
7. Every step that touches a shared interface, shared data or a migration has `risk.level` `medium` or `high`.
8. Every `depends_on` entry names an earlier step.
9. The blast radius lists only files found with Grep. No row is estimated.
10. The last wave ends with a verification step that runs the project's full check (`/check` or its commands).
