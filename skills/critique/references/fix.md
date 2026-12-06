# Fixing the findings, in rounds

Review and fix are one loop. This file is the fix half of `/critique`: when it runs, the rounds, the one question, the final gate, and the commit and push rules.

## When the fixes run

The report is always shown first. It is shown, not approved: do not ask whether to fix.

| The request says | Do |
|---|---|
| review (nothing more) | report only |
| `--fix`, "review and fix", or a reply such as "fix the Important ones" | fix the `Important` findings here, with tests; leave the changes uncommitted |
| fix and commit | as above, then commit on the current feature branch |
| fix and push | as above, then the push gate below |

When the request itself already says to fix, or the change runs under an approved plan (`/deliver`, `/land`, a parent skill that passes `--fix`), that is the answer. Go on to the fixes in the same turn as the report. Stop after the report when the request says report only ("just review", "do not fix"), or when there is no `Important` finding.

For a PR or MR the user does not own locally, prefer inline review comments (Phase 5) over a push to another person's branch. Monitor mode never fixes.

## Triage

Triage order: **Critical** (fix now), **High** (fix before the PR), **Medium** (fix if simple, else document), **Low** and **Nit** (note in the PR description). Scope strictly to the confirmed `Important` findings. A `Nit` or a `Pre-existing` finding is reported, not fixed, unless the user names it.

**Round ledger.** Before the first fix, write `.workspace/shared/diffs/<ref>-rounds.md` in the format of [`lore/deep/review.md#round-ledger`](../../../lore/deep/review.md#round-ledger). It holds one row per finding with tag, severity, location, status `open`, and the head SHA. Update the rows as you go.

## Each round

Per finding (Critical and High first):
1. Understand the root cause, not just the symptom.
2. Fix it (a direct edit, or `/tdd task <N>` when it maps to a plan task). Write a failing test first for a behavioral fix.
3. Run the affected test, then the full suite. No regressions. Name the full-suite run and its commit in the reply, so `/check` and `/land` do not run it again on this code.
4. Mark the row `fixed`.

Fix inline for one or two findings in a small diff.

**Fixes run in the main conversation.** This edition has no agent that edits code. Apply each fix yourself, one finding at a time, in source only: never change a test, an eval or a gate to make a finding pass, and stop and ask when a fix is ambiguous. **Reviewer ≠ author:** re-review every fix with the lens that found it.

**Re-review (evaluator-optimizer loop).** After the fixes land, run the relevant lenses again on the diff since the ledger's last head SHA only: inline for a small diff, dispatched above the threshold. One exception, as in the first pass: a High-tier change dispatches its lenses fresh at any size, so its re-review is never inline ([`lore/review.md`](../../../lore/review.md), Dispatch). Put the ledger path in every prompt, so no finding fixed or closed in an earlier round is repeated. If the diff introduced a new `Important` finding, fix it and re-review again. Stop at a clean pass or after round 3, and then report what remains. Do not loop until clean. Append each round's table and count line to the ledger.

## Close without a fix

**Close without a fix.** A `Nit` or a `Pre-existing` finding closes on your own judgment with a one-line reason (convention conflict, readability, documented false positive). An `Important` finding never closes without sign-off. Fix the others first, then put all such findings to the user in one `AskUserQuestion` call ("Close [finding] because [reason]?"), each with the options **Close it** (record the reason in the ledger, no fix) or **Fix it anyway** (remediate as normal). End your turn at the tool call. A dispatched run does not ask: it leaves the finding `open` and returns `NEEDS_CONTEXT` with the question.

This is the only question the fix rounds ask.

## Final gate

Before you declare the change shippable, run the repository's gates in the main conversation (tests, types, lint, build; each prompts) and grade the **end state** against the change's goal: GO, NO-GO or UNVERIFIED. A check you could not run is **UNVERIFIED**, never GO. Resolve any NO-GO before you report the change as ready.

## Commit and push

Commit only when the request asked for it, with a message that names the findings fixed.

<HARD-GATE> A push publishes. Show the diff summary and the target branch, check the account, and confirm through `AskUserQuestion`: options **Push to `<branch>`** (publish the fix commits) or **Keep local** (the commits stay on this machine). Never push to a protected or default branch without an explicit instruction. </HARD-GATE>

## Summary

Start with the count line, then report what changed and where (commit SHA, pushed branch, opened PR URL):

```
=== FIX SUMMARY ===
N Important, N Nit, N Pre-existing; N fixed, N closed with reason.
Rounds:   N of 3
Fixed:    N (list)
Deferred: N (list with rationale)
Closed:   N (list with rationale)
Cleanup:  N candidates, not findings (/simplify)
Final gate: GO | NO-GO | UNVERIFIED
```

## Effort

Scale effort to the change size. A large or security-sensitive change warrants `/effort high` (`xhigh` for a sprawling diff, `max` only as an opt-in). See [`lore/models.md`](../../../lore/models.md).
