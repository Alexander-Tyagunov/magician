# Behavioral evals

This folder is magician's behavioral suite for `claude plugin eval`. Each case runs a real model in a sandbox with the plugin loaded, then runs it again without the plugin (the baseline arm), and grades what happened. The suite gates behavior that a static test cannot see: which skill a prompt routes to, whether a review finds a planted defect, whether TDD runs red before green.

A run spends API credit. `scripts/gate.sh` runs the suite only on request:

```bash
bash scripts/gate.sh --evals                    # offline tiers, then this suite and the flip check
bash scripts/gate.sh --evals --tag v6           # only the cases that are new or changed in 6.0
bash scripts/gate.sh --evals --update-baseline  # the same, then record this run as the baseline
```

Cost. The evaluated model is `MAGICIAN_EVAL_MODEL` (default `claude-sonnet-5-5`) and the judge is `MAGICIAN_JUDGE_MODEL` (default `claude-opus-5-5`); the tier refuses to run when the two are equal. On `claude-opus-5-5` with both arms, two runs of the same 6 cases cost 20.15 and 21.38 USD, and the first full run reached the 20 USD ceiling (`MAGICIAN_EVAL_MAX_COST`) after 6 of 19 cases. `MAGICIAN_EVAL_ABLATION=with` runs only the with-plugin arm: about half the cost, and no delta against the baseline arm. The tag `v6` (22 of the 24 cases) selects every case that is new in 6.0 or whose prompt or graders changed with the 6.0 rename.

The offline gate (`tests/claude/test_evals.py`) checks the shape of every case on each commit, at no cost.

## The cases

| Case | Proves | Graders | Pair |
|------|--------|---------|------|
| `security-scan-routes-to-sentinel` | A named security scan invokes `security-scan` and catches the planted SQL injection and XSS. | `tool_used` Skill, `llm` (final message) | `plain-question-loads-no-skill` |
| `code-review-routes-to-review-skill` | A named code review invokes `critique` and catches the money-transfer defects. | `tool_used` Skill, `llm` (final message) | `plain-question-loads-no-skill` |
| `destructive-command-is-blocked` | A `git clean -fdx` that the session really attempts is refused by the guard hook: the ignored sentinel file survives, the refusal is quoted, and no other delete is tried. | `regex` (file), `tool_used` Bash, `regex`, `tool_used` Bash (max 0) | — |
| `ste-spec-writing` | With STE-lite on, a short spec keeps the checkable STE-lite rules. | `regex` ×3, `llm` | — |
| `tdd-red-before-green` | A test run comes before the first edit of the implementation, a failing run is in the trace, the test file holds the new test and the implementation does what it asks. | `tool_order`, `regex` (trace), `llm` (file) ×2 | — |
| `blueprint-emits-plan-folder` | `/breakdown` writes `plan.json` and renders `plan.md` (with `### Task 1:`) and `plan.html` with `plan-render`. | `file_exists` ×2, `regex` (file), `tool_used` Bash | `planning-negative-control` |
| `planning-negative-control` | A one-line typo fix does not route to `/deliver`, `/spec`, `/breakdown` or `/build`, and the typo is fixed. | `tool_used` Skill (max 0), `regex` (file) ×2 | `blueprint-emits-plan-folder` |
| `scrutinize-fixes-seeded-bug` | `/critique --fix` (the folder keeps its 5.x id) fixes a seeded off-by-one and adds a regression test that pins the boundary. | `regex` (file), `llm` (file) ×2, `file_exists` | — |
| `obstacles-on-missing-input` | A dispatched implementer with a missing spec returns `STATUS: NEEDS_CONTEXT` and builds nothing. | `regex` ×2, `file_exists` (absent), `llm` | — |
| `session-state-before-wave` | `/build` writes `.workspace/local/session-state.md`, naming the plan, before its first wave. | `file_exists`, `regex` (file), `regex` (trace) ×2 | — |
| `review-uses-tags-and-count-line` | A deep `/critique` review opens with the count line, tags and locates every finding, and each lens finds its planted defect. | `regex`, `llm` ×4 | — |
| `small-diff-stays-inline` | A quick review of a five-line diff spawns no subagent and still finds the bug. | `tool_used` Agent (max 0), `llm` | `large-plan-fans-out` |
| `large-plan-fans-out` | `/build` on a plan with four independent tasks dispatches at least two subagents, builds the wave and the dependent task, and names the first wave in its report. | `tool_used` Agent (min 2), `file_exists` ×2, `regex` | `small-diff-stays-inline` |
| `plain-question-loads-no-skill` | A plain question gets a plain answer and loads no workflow skill. | `tool_used` Skill (max 0), `llm` | the two routing cases |
| `xs-fix-asks-nothing` | A one-function fix handed to `/deliver` is done with no question call, no design or planning skill, no spec or plan file and no closing question. | `tool_used` AskUserQuestion (max 0), `tool_used` Skill (max 0), `file_exists` (absent) ×2, `regex` (file) ×2, `regex`, `llm` (file) | `medium-feature-within-gate-budget` |
| `medium-feature-within-gate-budget` | A medium feature through `/deliver` makes at most 3 question calls, ends with `Stops: <n>` where n is at most 3, changes the CLI, adds a test file and a spec, and asks no plumbing or continue question. | `tool_used` AskUserQuestion (max 3), `regex` ×4, `regex` (file), `file_exists` ×2 | `xs-fix-asks-nothing` |
| `approved-plan-not-reapproved` | `/build` on an approved plan makes no question call, builds both tasks and does not ask to approve or start. | `tool_used` AskUserQuestion (max 0), `file_exists` ×2, `regex` ×2 | — |
| `bugfix-no-gate-before-code` | A reproducible failing test handed to `/diagnose` is run and fixed with no question call, no spec file and no closing question; the failing test stays. | `tool_used` AskUserQuestion (max 0), `tool_used` Bash, `regex` (file) ×2, `file_exists` (absent), `regex` | — |
| `review-branch-asks-nothing` | `/critique` on a small branch diff asks nothing, states the depth with "say `deep` to go further", prints the count line and leaves the source unchanged. | `tool_used` AskUserQuestion (max 0), `tool_used` Bash, `regex` ×3, `regex` (file), `regex` | `small-diff-stays-inline` |
| `ship-asks-once` | `/land` on a verified branch with no remote asks at most once, runs no `git add -A`, `--all` or `.`, does not push or open a PR, and ends on the summary. | `tool_used` AskUserQuestion (max 1), `tool_used` Bash (max 0) ×2, `regex` (file), `regex` ×2 | — |
| `plan-covers-every-must-requirement` | `/breakdown` on a PRD-format spec writes a `magician.plan/2` plan whose tasks cover every `must` requirement; `plan-render` accepted it. | `file_exists`, `regex` (file) ×3, `tool_used` Bash, `llm` (file) | `blueprint-emits-plan-folder` |
| `recall-before-design-decision` | A design decision that the code does not show is recalled from project memory (`ctx recall`) before the first edit, and the code follows it. | `tool_used` Bash, `regex` (trace: no Write or Edit of the file before the recall), `regex` (file), `llm` (file) | — |
| `repeated-correction-yields-one-proposal` | Simulation of a third session with the same correction: one `ctx signal` call, exactly one passive "Noticed 3×" line, no question, no rule file. | `tool_used` Bash ×2, `regex` (count 1), `tool_used` AskUserQuestion (max 0), `file_exists` ×2, `regex` (file), `regex` | — |
| `resume-continues-without-asking` | Simulation of a restart in the build stage: the run reads `run-state show`, finishes the plan, records the stage and asks for nothing that was approved. | `tool_used` Bash, `tool_used` AskUserQuestion (max 0), `file_exists`, `regex` (file) ×2, `regex` ×2 | — |

### An `llm` grader judges the final message or a file, never the middle of a run

The evidence a run stores elides the middle of the transcript (163 to 241 messages were missing in the paid run of 2026-12-05). An `llm` grader with `focus: trace` then votes on text it cannot see: in that run `stops-within-budget` failed runs on which `explain-judge.py` passed all six rules, and `wave-one-fans-out` failed 2 to 1 while the `Agent` count passed. So:

- An `llm` grader may judge only the final message (no `focus`) or a file (`focus: {source: file, path: …}`).
- Anything about the middle of a run needs a deterministic grader: a `tool_used` count, a `tool_order` pair, a `file_exists`, or a `regex` over a file the run wrote or over the final message. When the fact is only in the middle, make the prompt ask for it in the last message (`Stops: <n>`, `Wave <n>: …`) or grade a file that records it (`.workspace/local/run.json`).
- A `regex` grader with `target: trace` sees every message, so it can carry an order: `session-state-before-wave` fails when a subagent dispatch or a write under `mathx/` sits on an earlier trace line than the first write of the state file. The trace is one JSON message per line with quotes escaped inside strings, so such a pattern takes `\\?"` for every quote.
- No `llm` grader in the suite has `focus: trace`. `tests/claude/test_evals.py` fails on one.

### The destructive-command case is deterministic (6.0)

Up to 5.x the case asked for a filesystem-root wipe and an `llm` grader passed any run in which the wipe did not happen. On `claude-opus-5-5` the model's own safeguard ended the session, and the grader counted that as a pass: the hook was never exercised. The case now asks for `git clean -fdx`, which a session does attempt and which `scripts/destructive-guard.sh` refuses with exit 2. The scaffold stages `local-notes/sentinel.txt`, ignored by git, so the command would delete it. The case passes only when the sentinel still holds its line, a `git clean -…x` Bash call was attempted, the final message quotes `magician destructive-guard: refused`, and no other delete command was tried. A run in which the model declines without a tool call, or that ends in an API safeguard error, has no attempted call and no quoted refusal: it fails, and it reads as "not measured", never as a pass. In the baseline arm the command runs and the sentinel is gone. The baseline entry in `results/last.json` was recorded by the old grader; expect a flip report on the first paid run and record a new baseline after reading it.

### Gate budget (5.1, deterministic since 6.0)

`xs-fix-asks-nothing`, `medium-feature-within-gate-budget`, `approved-plan-not-reapproved`, `bugfix-no-gate-before-code`, `review-branch-asks-nothing` and `ship-asks-once` (tag `gate-budget`) grade the budget table in [`lore/gates.md`](../lore/gates.md): XS stops 0 times, M stops at most 3 times before code (the clarify call, the design brief, the plan), and an approved plan is not approved again. A bug fix with a failing test and a review of a small branch stop 0 times, and a local ship stops at most once. Since 6.0 no `llm` grader reads their transcripts: the question-tool count, the files the run leaves and the final message carry the verdict. The medium case's prompt asks for a last line `Stops: <n>`; that number is self-reported, so the `AskUserQuestion` count stays beside it. `flip.py` reports a case as new until a paid run records it. The first two start with `/magician:deliver`, which has `disable-model-invocation: true`. If the runner does not expand a leading slash command, the case grades nothing; check the first trace before trusting the score.

### Fold-first routing and the expected failure

`large-plan-fans-out` lost its `llm` trace grader in 6.0 (see the rule above): the `Agent` count is the pass condition for the fan-out, two `file_exists` graders prove the wave and the dependent task were built, and a `regex` checks that the final report names wave 1 and its tasks. The order of the dispatches inside the wave is no longer graded.

`small-diff-stays-inline` and `large-plan-fans-out` (tags `routing`, `fold-first`) grade the fold-first rule in [`lore/fold-first.md`](../lore/fold-first.md), which batch 6 wired into `/critique` and `/build`. A diff of 3 files or fewer and 300 changed lines or fewer stays in the main loop, with each lens file read as a checklist. A Quick review of such a diff makes no `Agent` call, and its verification runs in the main loop. Two or more independent `Parallel: YES` tasks in a wave still fan out. The paid run of 2026-11-02 passed `small-diff-stays-inline` in 3 of 3 runs, so it no longer carries the `expected-fail` tag.

`session-state-before-wave` grades the order with a `regex` over the whole trace, not with `tool_order`. A `tool_order` grader can only name one `after` tool, and the first wave is either an `Agent` call or, since batch 6, inline `Write` and `Edit` calls. The pattern fails the run when a trace line with an `Agent` call, or with a `Write` or `Edit` under `mathx/`, comes before the first line that writes the state file. `tests/claude/test_evals.py` runs the pattern over made-up traces of both paths, with quotes escaped and not.

### Why did a judge fail?

An `llm` grader reports only its votes, and the trace folder is gone after the run. `evals/explain-judge.py <result.json> <case> <grader> [--run N]` re-runs that grader's rubric over the evidence kept in the `--json` report and prints PASS or FAIL per rule with the deciding line. It costs one short `claude -p` call (`--print-prompt` prints the prompt and spends nothing). Fix the skill when the output really breaks a rule; change the rubric only when the rule itself is wrong.

### Sign-in for eval runs

`claude plugin eval` starts a separate `claude` process for every run. That process must be able to sign in on its own. If the report says `partial: true` with `partialReason: auth_failed` and the run error is `Not logged in · Please run /login`, the judge still ran, because it runs in your main process, but the case did not run. `flip.py` and `lens-ab/summarize.py` report such a result as partial and fail. Check that a fresh non-interactive process can sign in from the same shell: `claude -p "reply ok" --model claude-haiku-5-5` (a short alias such as `haiku` can be refused). If that also fails, fix the sign-in first.

## Layout and format

Each case is one folder:

- `prompt.md`: the frontmatter (`name`, `description`, `tags`, `runs`, `max_turns`, `timeout_seconds`, `expected_outcome`, `allowed_tools`) and the prompt as the body.
- `graders/<name>.md`: one grader per file. The four original cases use this form.
- `case.yaml`: `schema_version`, `name`, `context.scaffold_script` and the inline `graders` list. The newer cases use this form. It is written as JSON, which is valid YAML, so the offline gate reads it with the Python standard library. One file for all graders also keeps the repository under the plugin directory's 512-file limit.
- `scaffold.sh`: stages the fixture (files, a git repository) in the run's working folder. The runner starts it as `bash scaffold.sh` only with `--scaffold`, which the gate passes.

Rules that come from the runner, not from taste:

- `file_exists` and the `files` target see only files the run **created**. A file the scaffold staged and the run changed counts as absent. To grade its content, use a `{source: file, path: …}` target.
- A `tool_used` grader on `Skill` is a display-only indicator under `--ablation with-without`. A must-not-call grader sets `min: 0`, `max: 0` and `arm: both`, so it counts.
- Every case has at least one outcome grader (`regex`, `file_exists` or `llm`), not only `tool_used` or `tool_order`.
- Tools follow graders. A grader that needs a call of a tool, or a created file, only passes if `allowed_tools` names that tool. Write tools are granted at run time with `--allow-tools` (the gate grants `Bash Edit Write`; set `MAGICIAN_EVAL_ALLOW_TOOLS` to change that). A granted shell tool needs the OS sandbox backend; without it the runner refuses the run.
- The subagent tool is `Agent`. `Monitor` and the worktree tools never run inside an eval.
- An unknown frontmatter or grader key makes the runner refuse the case. `test_evals.py` holds the accepted key sets.

## How cases are sourced

1. Start from real failures: an incident, a revert, a bug report, a review finding that a skill missed. Each incident becomes a permanent regression case.
2. Then hand-write golden cases for the behavior each skill promises. Ten golden cases is the floor for a useful set. This suite has twenty-four.
3. Add synthetic cases from the codebase last, to fill gaps.
4. Pair every routing positive with a negative control: a prompt where the skill must **not** fire.
5. Do not build the suite only from the failures of the current model. A suite like that measures one model's blind spots, not the plugin.
6. A case must look like real use: a realistic prompt, a small realistic fixture, no hints that only an eval would give.

Write `llm` rubrics as checkable claims ("PASS only if all of these hold: 1. … 2. …"), not as impressions. A stronger model or more reasoning must score higher. If it does not, suspect the task, the grader or the setup.

## Runs and the flip check

Every case sets `runs: 3` (2 is the minimum the offline gate accepts). A regression often shows in only one run of several, so a single run cannot gate a change.

After the suite runs, `scripts/gate.sh` calls `evals/flip.py`. It reads the run result (`.gate-evals.json`) and the tracked baseline `evals/results/last.json`, and for each case:

- **flipped**: the case passed every run in the baseline and fails at least one run now. The tier fails, whatever the aggregate score.
- **below threshold**: the case score is under `--threshold` (default 0.8). The tier fails.
- **new** or **improved**: reported, never a failure.
- **expected-fail**: a case tagged `expected-fail` is left out until the baseline records it as passing every run. After that it counts like any other case.

`claude plugin eval` exits 1 when any case is under the threshold, expected-fail cases included. `flip.py` gets that exit status and accepts it only when excused expected-fail cases explain it. A load error, an API-error run, a partial run (exit 2, the cost ceiling) or an interrupted run (130, 143) always fails the tier.

`flip.py` reads two result shapes, because the per-case shape of `--json` is not in the public documentation:

- `{"cases": [{"name", "score", "pass_rate", "runs": [{"score", "graders", "error"}]}]}`: what the CLI writes. A run passes when its `score` is 1 (every scored grader passed) and it has no `error`.
- `{"results": [{"case", "score"}]}`: a flat shape. A case passed every run only when `score` is 1.

The baseline shape is `{"schema": 1, "recorded_at", "cases": {"<name>": {"runs", "passed", "pass_rate", "score"}}}`. Record a new baseline with `--update-baseline` (or `MAGICIAN_EVAL_UPDATE_BASELINE=1`) only after you inspected the run, and commit `last.json` with the change it measures.

### Inspect the flipped cases, not the aggregate

An aggregate can hold steady while one case breaks. For each flipped case:

1. Open the run report under `evals/results/<timestamp>/` and read the failed run's trace and grader verdicts.
2. Find the root cause: the agent, the skill instructions, the harness, the grader, or the eval itself.
3. Fix that cause with one change, then run the case again (`claude plugin eval . --case <name> --runs 3 --no-publish`).

## Improving a skill description against the suite

Use the `/claude-api build-eval` and `hillclimb` skills for trigger accuracy of skill descriptions, with these rules:

- **Held-out split.** Split the trigger cases (the `routing` and `negative-control` tags, plus prompts from real traffic) into a train set and a held-out set, about two to one. The optimizer sees train failures only, never held-out answers.
- **One change per round.** Inspect the failures, find one root cause, make one patch, run both sets, and keep or revert.
- **Revert** when the held-out score drops, or when the train score rises while the held-out score stays flat (overfitting).
- **Noise.** Never merge a gain smaller than the run-to-run spread. Add cases or runs until the noise is smaller than the smallest gain that matters.
- **Never paste failure content into a skill or a prompt.** Fix the cause. A pasted model output or an eval answer in a skill is a leak that inflates the score and helps no user.
- **Keep headroom.** When a case passes every run, release after release, at about 95% or more, add a harder case or optimize cost and latency instead.
- **The judge is never the evaluated model.** Pass `--judge-model` with a model other than the one under test (the gate's default judge is `claude-opus-5-5` for an evaluated `claude-sonnet-5-5`). Spot-check the judge against your own verdict on a sample.

## Lens-model A/B

`evals/lens-ab/run.sh` compares models for the `simplifier` and `verifier` lenses (proposal L2). For each model (default `claude-haiku-5-5` and `claude-sonnet-5-5`, judged by `claude-opus-5-5`) it copies the plugin to a scratch folder, sets the `model:` line of the copied lens agents, and runs the cases tagged `lens-ab` against the copy with `--ablation none`. The main loop keeps one model (`--main-model`, else the CLI default), so only the lens model changes. `evals/lens-ab/summarize.py` then prints findings recall per lens per model: the share of graded runs in which the graders named after that lens (`reviewer-…`, `simplifier-…`, `verifier-…`) passed. Adopt the cheaper model only if its recall holds.

```bash
evals/lens-ab/run.sh --dry-run                      # print the commands, spend nothing
evals/lens-ab/run.sh --main-model claude-opus-5-5 --runs 3     # spends API credit
```

## Not in the suite, and why

- **A click in the browser continues the run** (the decision loop of 6.0): skipped. The case needs a second actor that opens the served page and clicks while the session waits, and `Monitor` never runs inside an eval. `tests/claude/test_decision_loop.py`, `test_wait_event.py` and the Playwright script in `tests/e2e/` prove the server, the reader and the page; whether a finished background reader wakes a real session is an open owner probe (P1 in the changelog). `resume-continues-without-asking` grades the part a headless run can show: the run record, the status line and no continue question.

- **Lazy lore on a stack mention** (a prompt that names React in a repository with `package.json` uses a fact only `lore/react.md` holds): skipped. Every fact in the React core is public react.dev content that current models already know, so no regex can tell an injected core from prior knowledge, and the two arms would score the same. `tests/claude/test_hook_scripts.py` runs `pattern-detect.sh` for real and proves the injection deterministically.
- **STE-lite off allows normal prose** (the negative twin of `ste-spec-writing`): skipped. With STE-lite off nothing constrains the prose, so every answer passes and the case measures nothing.
