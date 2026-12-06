# Verification — evidence over claims (never say "done" without proof)

A completion claim without fresh evidence is a lie, not efficiency. The most expensive bug is the one
you reported as fixed. This is a HARD discipline for every skill that finishes work.

## The rule

**No "done / fixed / passing / ready" without a verification command run in _this turn_ whose output
you read.** If you haven't run it since the last change, you cannot claim it. Wording games don't
exempt it — "looks correct" is a claim. One exception, with limits: a recorded passing run on this
exact code, read back in this turn ([reuse](#reuse-one-run-per-commit)).

## The gate — before any success claim

1. **Name** the command that would prove the claim.
2. **Run** it fresh and complete — not a subset, not a remembered result.
3. **Read** the whole output: exit code, failure count, the actual assertion.
4. **State** the claim _with_ the evidence, or state the real status.

## Evidence table — what each claim actually requires

| Claim | Proof required (this run) | NOT enough |
|---|---|---|
| Tests pass | test command output: 0 failures | "should pass", a run on other code |
| Types / lint clean | tool output: 0 errors | a partial check, extrapolation |
| Build succeeds | build exits 0 | "lint passed", logs look fine |
| A check is reused, not rerun | `evidence check --kind <kind>` exits 0 for the current head and tree, and you read its row | a remembered pass; a row for other code; a row older than 24 hours; a High-tier ship |
| Bug fixed | the original failing case now passes | code changed, assumed fixed |
| Regression test works | watched it fail RED, then pass GREEN | it passed once |
| **A subagent's task is done** | **the VCS diff shows the change** | **the agent reported "success"** |
| Requirements met | checked line-by-line against the spec | tests are green |
| Feature works | drove the real flow ([verify]/[run]) | unit tests only |
| Spec complete | graded against [spec's rubric](../skills/spec/references/rubric.md), unmet items listed | "the user approved it" |
| Plan complete | graded against [breakdown's rubric](../skills/breakdown/references/rubric.md), unmet items listed | `plan-render check` passed |
| Research complete | graded against [research's rubric](../skills/research/references/rubric.md), unmet items listed | "enough sources" |
| Post-mortem complete | graded against [postmortem's rubric](../skills/postmortem/references/rubric.md), unmet items listed | the timeline is written |

## Reuse: one run per commit

The same suite on the same code proves nothing new and costs minutes. The bundled `evidence` command
keeps a local record (`.workspace/local/evidence.jsonl`, never committed), so one passing run serves
every later step on that code. `evidence help` says exactly what it hashes.

| Question | Rule |
|---|---|
| Who writes | Only `/check`, the TDD loop's final full-suite run, and the full-suite run of a `/critique` fix round. Right after the command: `evidence record --kind <kind> --cmd "<exact command>" --exit <code>`, with the real exit code. Record the full run, never a subset. |
| Who trusts | `/build`, `/land`, `/deliver` and `/diagnose` run `evidence check` before a suite run. Exit 0: skip the run and name the reused row. Exit 1: run it. |
| What counts | A passing row whose head and tree are the current ones, at most 24 hours old. A commit that holds exactly the checked content keeps the row. A failed run never counts. |
| When to distrust | The head or the tree changed (the command says which). The row is older than 24 hours. The ship is High-tier. A dependency, a tool version, a service or an ignored file such as `.env` changed: the command does not see those. The user says so. Then run the check again (`/check --force`). |

`evidence` never runs a check itself. The session runs the command under its own permission rules,
reads the output, then records the result. So a row is a claim by the session, not proof by a tool:
`evidence check` labels its output "recorded by this session", a Completion Signal marks a reused
check as reused, and a High-tier ship reruns every check whatever the record says. Without the
command, keep a short list in the reply of which checks ran on which commit, and rerun when the head
or the tree changed.

## Red flags — STOP and verify

"should", "probably", "seems to", "looks correct"; celebrating before running ("Great!", "Done!",
"Perfect!"); about to commit / push / open a PR without a fresh run or a fresh row; trusting a subagent's self-report;
"just this once"; tired and wanting it over.

## Rationalizations → reality

| Excuse | Reality |
|---|---|
| "should work now" | run it |
| "I'm confident" | confidence ≠ evidence |
| "the agent said success" | verify with the diff |
| "linter passed" | linter ≠ compiler ≠ tests |
| "partial check is enough" | partial proves nothing |
| "just this once" | no exceptions |

## Low/medium-effort turns — paste the paragraph, only then

At `low` or `medium` effort the 5.5 models sometimes skip verification before claiming done (Anthropic's
Sonnet 5.5 guidance recommends a system-prompt paragraph that requires a real test/build run). Spawn
prompts and skill steps that run at `low`/`medium` (implementation turns in [tdd](../skills/tdd/SKILL.md),
[build](../skills/build/SKILL.md)) include this paragraph
verbatim:

> Before you report any step as done, fixed or passing, run the real test, build or type-check command
> for it in this turn and read its output. Do not infer the result from the diff or from an earlier run.
> If the command cannot run, say so and report the step as unverified.

Do **not** add it on `high`/`xhigh` runs: there it is the self-verification reminder that
[model-behavior.md](model-behavior.md) forbids — the gates above already demand evidence, and the model
re-checks itself. The paragraph is a floor for cheap turns, not a second gate.

## Language-invariant rigor

The verification bar does not bend to the language of the conversation. Anthropic's research on how
Claude's *expressed* values vary across models & languages found the *same* request **tends to** draw
**more rigor in some languages and more warmth/accommodation in others** — challenging assumptions and
asking for evidence most in English & Russian, warmer and more deferential elsewhere — an unchosen drift
(a tendency, not a guarantee). For a
verification-first plugin that is a bug, not a feature: a review, a security pass, a "is this actually
done?" check, and the willingness to push back on a risky action must be **equally hard in every
language**. Match the user's language for **tone**; never for **standards** — same evidence gate, same
pushback, same honest flagging of uncertainty, whether the conversation is in English or not.
(Anthropic research: anthropic.com/research/claude-values-models-languages.)

## Where this applies

Skills that finish work apply this gate _before_ their completion signal:
[check](../skills/check/SKILL.md) is the runnable suite; [land](../skills/land/SKILL.md) never
ships on an unverified branch; [tdd](../skills/tdd/SKILL.md) proves RED→GREEN;
[diagnose](../skills/diagnose/SKILL.md) proves the original symptom is gone;
[build](../skills/build/SKILL.md) trusts the **diff**, not a subagent's report. This is the
discipline behind [check] — the command is the proof, the claim comes after.
