# Phase 6 — implementing the fixes, in rounds

The report is the deliverable. `/critique` fixes only when the request says so: "review and fix", or a reply to the report such as "fix the Important ones". Do not ask whether to fix. The request also sets how far to go:

| The request says | Do |
|---|---|
| review (nothing more) | report only |
| fix | fix the `Important` findings here, with tests; leave the changes uncommitted |
| fix and commit | as above, then commit on the current feature branch |
| fix and push | as above, then the push gate in step 7 |

For a PR/MR the user does not own locally, prefer inline review comments (Phase 5) over a push to another person's branch.

## When the request says to fix

1. Scope strictly to the confirmed `Important` findings (Critical and High first). Never fix a `Nit` or a `Pre-existing` finding in this flow unless the user names it.
2. Open the round ledger at `.workspace/shared/diffs/<ref>-rounds.md` (format in [`lore/deep/review.md#round-ledger`](../../../lore/deep/review.md#round-ledger)). Write the round 1 table from the report: one row per finding, status `open`.
3. Fix inline for one or two findings in a small diff; otherwise dispatch one implementer per finding, or run the `/scrutinize` remediate loop. A behavioral fix starts with a failing test (see `/tdd`). Each task is self-contained: the finding's `file:line`, the root cause, the intended behavior, and the ledger path ([`lore/subagent-context.md`](../../../lore/subagent-context.md)). For two or more independent findings in disjoint files, the parallel worktree pattern in [`lore/deep/review.md#fixer-worktree`](../../../lore/deep/review.md#fixer-worktree) applies.
4. Run the affected tests, then the full suite. No regressions.
5. Re-review only the diff since the ledger's last head SHA, with the relevant lenses. Put the ledger path in every spawn prompt. Mark each row `fixed`, `closed` with a reason, or leave it `open`. Append the round's table and count line to the ledger.
6. Stop after three rounds, or earlier when no `Important` row is open. After round 3, report what remains. Do not loop until clean.
7. Commit only when the request asked for it, with a message that names the findings fixed. <HARD-GATE> A push publishes. Show the diff summary and the target branch, check the account, and confirm through `AskUserQuestion`: options **Push to `<branch>`** (publish the fix commits) or **Keep local** (the commits stay on this machine). Never push to a protected or default branch without an explicit instruction. </HARD-GATE>
8. Start the report with the count line, `N Important, N Nit, N Pre-existing; N fixed, N closed with reason.`, then report what changed and where (commit SHA, pushed branch, opened PR URL).

## Closing a finding without a fix

An `Important` finding closes only when the user says so. One you would not fix stays `open`: list it in the report with your reason, and record the reason in the ledger row when the user agrees. A `Nit` or a `Pre-existing` finding closes on your own judgment with a one-line reason.
