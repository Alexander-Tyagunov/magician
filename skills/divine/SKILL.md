---
name: divine
description: Research-grounded multi-lens code review of a change, PR or MR, severity-ranked. Use to review or audit a changeset; not for remediation (/scrutinize).
effort: high
allowed-tools: Read, Grep, Glob, Bash(ugrep *), Bash(bfs *), Bash(rg *), Bash(grep *), Bash(find *), Bash(mkdir -p .workspace/local), Bash(touch .workspace/local/security-scan.active), Agent, AskUserQuestion, mcp__context7__resolve-library-id, mcp__context7__query-docs, Bash(gh pr view *), Bash(gh pr diff *), Bash(gh pr checks *), Bash(gh pr list *), Bash(glab mr view *), Bash(glab mr diff *), Bash(glab mr list *), Bash(glab ci status *), Bash(git merge-base *), Bash(kg check), Bash(kg query *), Bash(kg blast *), Bash(kg neighbors *), Edit(./.workspace/shared/diffs/**), Edit(~/.claude/plugins/data/magician-*/divine-monitor.json)
argument-hint: "[PR/MR URL · branch · \"working tree\" · monitor <repo>]"
---

# /divine — Deep Code Review

> **Bundled command:** if `kg` is not found, run it as `${CLAUDE_PLUGIN_ROOT}/tools/kg` and give subagents that full path. If that is missing too (Claude chat ships no plugin tools), skip the `kg` steps and search the code directly.

Review a change for bugs, security defects and broken project rules, grounded in its intent and external truth. `/scrutinize` reviews the branch diff mid-flow and remediates. `/divine` is PR/MR-aware, reports, and fixes only when the request says so.

## Completion Signal

Remove the scan marker (`rm -f .workspace/local/security-scan.active`), then close with:
> "Divine complete. <N Important, N Nit, N Pre-existing; N fixed, N closed with reason>."

## When to use

Triggers: "do a code review", "review this PR/MR", "review my changes/diff/branch", "audit this MR". Not for the review that remediates (`/scrutinize`) or a security-only scan (`/sentinel`). `/transmute` invokes `/divine` as its G7 gateway, checked against `.workspace/shared/research/<feature>-parity.md`.

## Dialect

The review speaks the dialect in [`lore/review.md`](../../lore/review.md), which matches the built-in `/code-review` (Claude Code 2.1.328 and later):
- A finding is a bug or a violation of a rule in `CLAUDE.md` or `REVIEW.md`. Each is marked `Important`, `Pre-existing` or `Nit` and ends with a suggested fix.
- A cleanup (reuse, simplification, efficiency) is `/simplify` territory, not a finding. Count the candidates in one closing line. The simplifier lens reports only complexity that hides a bug or breaks a written rule.
- Nits are capped. Remediation runs at most three rounds.

**`REVIEW.md`.** Read it at the repository root on the default branch and in every folder above a changed file ([`references/change-context.md`](references/change-context.md#5-conventions-and-reviewmd)). Its values override the defaults, and its text goes into every lens prompt. Suggest a [platform alternative](../../lore/deep/review.md#platform-surfaces) when it fits better.

## Autonomy

Gates: posting comments to a PR or MR. Everything else runs without asking.

## Phase 0 — Change context

**Monitor mode:** when `$ARGUMENTS` starts with `monitor` (`/loop 1h /divine monitor <repo>`: unattended, no fixes), skip the interactive phases and follow [`references/monitor-mode.md`](references/monitor-mode.md). It names the `Skill(magician:divine)` allow rule a loop needs.

Read [`references/change-context.md`](references/change-context.md). Resolve the target from `$ARGUMENTS` (a PR/MR URL, a branch, or "working tree"). Gather the diff, the base ref, the PR/MR description and tickets, CI status, and in-repo grounding. Drop the `REVIEW.md` skip paths. Measure the diff size and the risk tier of the touched paths.

## Phase 1 — Depth

Derive the depth from the size and the risk tier. Do not ask:
- **Quick:** a small diff (3 files or fewer, 300 changed lines or fewer) at Low tier.
- **Standard:** everything else below High tier.
- **Deep:** a High-tier change (auth, payments, migrations, CI files, secrets) at any size.
- **Exhaustive:** only when the request names it.

A depth the request names wins. State the result in one clause: "Standard review: 9 files, +412/−38, Medium tier (say `deep` to go further)." The matrix is in [`references/depth-and-research.md`](references/depth-and-research.md). At Deep or Exhaustive, or on unfamiliar ground, invoke `/magic` first for external truth. Suggest the latest coding model; never switch silently.

## Phase 2 — Multi-lens review

First run `mkdir -p .workspace/local && touch .workspace/local/security-scan.active`. A safety fallback can change the model mid-review and nothing holds it; the report names it ([`references/dispatch.md`](references/dispatch.md#model--effort-per-lens)). Remove the marker in the Completion Signal and on any early exit.

Lenses: `magician:reviewer` (correctness), `magician:sentinel` (security, supply chain), `magician:simplifier` (over-engineering), `magician:verifier` (tests, Deep and Exhaustive, always fresh). Pick the path by the measured diff size ([`lore/fold-first.md`](../../lore/fold-first.md)):
- **Small** (3 files or fewer, 300 changed lines or fewer): run each lens but the verifier in the main loop, with `agents/<lens>.md` as its checklist. Quick depth here makes no `Agent` call. A High-tier change dispatches its lenses fresh at any size.
- **Larger:** write the diff once to `.workspace/shared/diffs/<ref>.patch`, then dispatch the lenses in parallel, in one message. Fork or fresh follows [`lore/deep/review.md#fork-or-fresh`](../../lore/deep/review.md#fork-or-fresh).

Each spawn prompt is self-contained. Templates in [`references/dispatch.md`](references/dispatch.md), contract in [`lore/subagent-context.md`](../../lore/subagent-context.md). On `NEEDS_CONTEXT`, add the input and re-dispatch.

Finders optimize for recall. Never tell a lens to be conservative or to skip nits. Phase 3 removes the noise, and it can only remove what the finders surfaced.

## Phase 3 — Adversarial verification

Try to refute every Critical and High finding against the code and the intent, in a fresh context, never in a fork. At Exhaustive, use independent votes. At Quick on a small diff, run this check in the main loop and state `Verification: in-loop` in the report. Keep the survivors, list the rest as dropped. Details in [`references/depth-and-research.md`](references/depth-and-research.md#adversarial-verification).

## Phase 4 — Report

Deduplicate and rank, then follow the template in [`references/report-format.md`](references/report-format.md). The contract:
- The first line under the heading is the count line, plain, in this order: `N Important, N Nit, N Pre-existing; N fixed, N closed with reason.` Count it from the list you write.
- Every finding line starts with its tag (`**[Important]**`, `**[Nit]**`, `**[Pre-existing]**`) and cites `file:line`, never a bare file, with impact and fix.
- A refuted candidate goes only under Dropped. The closing signal repeats the count line; it never replaces it.

## Phase 5 — Deliver and post

Present the report in chat. Post to a PR/MR only when the user asked for it:

<HARD-GATE>
A post publishes on the user's behalf. Show the exact text and confirm through `AskUserQuestion`: options **Post as a comment** (one review with the report) or **Do not post** (it stays in chat). Check the GitHub/GitLab account before any `gh` or `glab` write.
</HARD-GATE>

Commands and inline-comment format: [`references/report-format.md`](references/report-format.md#posting-to-the-pr).

## Phase 6 — Fixes on request

Fix only when the request says so ("review and fix"); never offer it as a question. Rounds and push gate: [`references/remediation.md`](references/remediation.md).

## Obstacles

As a consumer, roll the lenses' Obstacles blocks into one report, separate from the findings. Memorize a confirmed pattern with `ctx learn --add "<signature -> workaround>"` in your own words, never secrets or PII. As a producer, on a non-clean run return the Obstacles block from [`lore/obstacles.md`](../../lore/obstacles.md) (fields: STATUS, OBSTACLE, BLOCKER, SEVERITY, WORKAROUND, RECURRENCE, SCOPE, NEXT) with what you completed.
