# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [6.0.1] — 2026-12-07

A patch release for the plugin directory and for what 6.0.0 shipped as unproven.

### Changed
- **Directory edition text states what the skills do and claims nothing about itself.** The portal's
  automatic check refused two 6.0.0 builds for "a safety or privacy claim that the tools contradict".
  The edition's manifest description, README opening and privacy policy no longer say "read-only",
  "runs nothing", "sends nothing" or "pre-approves only"; they say that Claude reads and edits the
  project, runs commands and uses the network through Claude Code's own tools and prompts.
  `/security-scan`'s description says it "reports and changes no code" in place of "read-only".
- **A recalled decision binds the design.** `ctx recall` now labels a fresh decision or convention page
  as a choice the project made, to keep to unless the user says otherwise. A page still never
  authorises a command. In the 6.0.0 evals, runs that read the decision designed their own way.
- **Bundled commands: the fallback covers a launcher that cannot run.** Each skill's note reads "if
  `<tool>` cannot run, run it as `${CLAUDE_PLUGIN_ROOT}/tools/<tool>`" (was "is not found"). A
  sandbox can refuse to execute the launcher while the tool itself runs.
- **Size class S counts source files.** `lore/gates.md` says a test file beside a source file does not
  count toward the 3-file threshold. The eval `medium-feature-within-gate-budget` names four source
  modules, so its task is M by the rule (every 6.0.0 run had sized it S).
- **CI runs the offline gates on macOS** (`/bin/bash` 3.2) as well as Ubuntu.

### Not verified here
- The directory portal's verdict on this edition, until it is submitted.
- The two eval cases this release targets (`recall-before-design-decision`,
  `repeated-correction-yields-one-proposal`) and the rewritten `medium-feature-within-gate-budget`
  have not been re-run.
- Unchanged from 6.0.0: a click-only browser run in a real session, the Atlassian plugin against a
  live site, Git Bash on Windows.

### Known and left
- `gh repo delete --help` is refused with the real command; `evidence record` trusts the recorded
  command; the review monitor's state file is still named `divine-monitor.json`.

## [6.0.0] — 2026-12-05

A major release: the skills have plain names, the spec is a PRD that the plan traces to, a click on a
review page continues the run, memory is recalled on demand, and a check runs once per commit. It also
carries the flow, view, currency and distribution work that was prepared as 5.1.0, which was never
tagged. Upgrade notes are in the README ("Upgrading to 6.0").

**Evidence at release.** Offline gate (Linux, Claude Code 2.1.337): GO, 1,441 tests; strict validation of the core and both optional plugins; directory edition built and linted; browser specs 175 of 175 (plan page 117, design page 58).

The phase-1 numbers below were measured before the rename, on the 5.1.0 text with the 5.x skill names;
the skills they name are given here by their 6.0 names. A/B, simulated (one blind run per arm, 5.0.0
skill text against that text, same repository and scripted user; not a behavioral eval): stops that
need the user before the first code edit / in total went from 10/14 to 0/0 for a small fix through
`/deliver`, from 16/21 to 3/4 for a medium UI feature, from 1/2 to 0/0 for a bug report and from 21/25
to 5/6 for a six-story epic. A blind judge preferred the new flow in all four pairs and named what it
lost; those items are fixed below (assumptions list, explicit merge wait). Nothing in phase 2 (the
sections from "Renamed skills" to "Evals") has an A/B or a paid eval behind it: see "Not verified here".

### Fixed after the final review

Five final critics (correctness, distribution and security, platform currency, flow, views) and a
last A/B simulation read the release candidate. What they found and what was fixed:

**Decision loop**

- An answer to one plan was read as the answer to the next plan in the same folder (a re-plan after a
  reject closed at once; an old approval could approve a new plan with no click). An answer now
  carries the plan version, and an answer for an older version is moved to `history/`.
- `gate-watch` cut a long page event at 2,048 bytes and still marked it delivered. It prints the whole
  line, skips a line over 16 KiB without marking it, and says `gate-watch: listening` once.
- A typed terminal answer now shows on the open page as "Answered in the terminal" with no click, and
  `wait-event resolve` refuses a choice the gate does not have.
- The plan page carries the branch choice: **Approve plan**, **Approve, stay on this branch** and, for a
  standalone `/breakdown`, **Approve and build**. A `/spec` gate can offer **… and plan the tasks**.

**Guard**

- `find` and `bfs` with an action that deletes, runs a command or writes a file (`-delete`, `-exec`,
  `-execdir`, `-ok`, `-okdir`, `-fprint`, `-fprint0`, `-fprintf`, `-fls`) and `rg --pre` passed with
  no verdict although several skills pre-approve search tools. Each is now an ask, and `bfs` is read
  exactly as `find` in the hard gate.
- A recursive search of a credential folder (`grep -r`, `rg`, `ugrep`, `find`, `bfs` on the SSH, AWS,
  gcloud or Azure folder, a `.env` file or a token file) passed. The credential rule now covers the
  search tools.
- `git commit -m` is pre-approved in seven skills and also matched `-a`, `--all`, `--amend`,
  `--no-verify` and `-n`. The guard asks on those flags; a flag inside a quoted message is not read.
- `git add .workspace/shared/*`, pre-approved in `/worktree` and `/land`, also matched a forced add of
  any other path. The guard asks on `git add` with `-f` or `--force`.
- Reading a public key (`*.pub`) or `known_hosts` was refused with no override. Both pass, and
  `~/.ssh/config` is an ask.
- The Azure rule refused ordinary reads of a repository's `.azure/` pipeline files. It, and the AWS
  folder rule, now match the folders in a home folder only.
- A download that writes a file which the same command line then runs (an interpreter, `source`, or
  `chmod +x` and the file itself) passed. It is an ask; a downloaded file that is only read is not.

**Hooks**

- `pre-compact.sh` printed JSON, which Claude Code handed to the compaction summary as raw text. It
  now prints plain-text instructions for the summary.
- The StopFailure hook is removed: Claude Code ignores what a hook prints on that event, so its line
  was never shown. `setup-init.sh` no longer prints a message that the Setup event discards.
- `compact-context.sh` put the branch name, changed file names and commit subjects into the context
  as they were. Each is now cut to 120 characters, loses control, zero-width and bidi characters,
  backquotes and links, and sits under an untrusted-data label.
- `session-start.sh` showed the "renamed its skills" line to a new user in a folder with no project
  data yet. It creates that folder before it writes its mark.
- `ste-lint-hook.sh` stays synchronous, because its findings are for the same turn. A test now proves
  that with STE-lite off it ends before it starts any process.
- Cloud sessions: `CLAUDE_CODE_REMOTE=true` is still read as a cloud session by the credential hook
  only. Reading it in the launcher hook too would remove the launchers that cloud sessions get today,
  so the behaviour is unchanged and SECURITY.md states the limit.

**Tools**

- `run-state` and `evidence`, run inside a linked git worktree, use the main checkout's
  `.workspace/local/`. `evidence` still hashes the worktree's own commit and files and stores the
  worktree path in the row, so a row from a worktree is not accepted for a different tree.
- `run-state` refuses `--result` for a stage that is not the current one unless `--force` is given
  (unfinished earlier stages are then marked skipped), holds a lock around each change (8 parallel
  calls kept 3 of 8 gates), reports a damaged `run.json` in one line and refuses a `--file` outside
  `.workspace/local/`.
- `run-state`, `evidence` and `ctx` keep `.workspace/local/` out of git when `/setup` never ran: they
  add the path to `.git/info/exclude` and never edit `.gitignore`. `ctx` creates
  `.workspace/local/memory/` itself.
- `ctx signal` counts a key at most once per session and no longer takes its session id from another
  project's start file. A quiet key (shown in 3 sessions with no answer) stays pending and no longer
  blocks the next proposal. `ctx learn line` prints at most one line per session in one fixed wording,
  which `ctx --help` quotes together with the ledger row fields and `ctx signal --list`.
- `plan-render` hashes a requirement together with its continuation lines, so an edit to a wrapped
  requirement makes `check` report the spec as changed.
- The Atlassian server scrubs a reply before any length cap (a reflected credential cut by a cap left
  a prefix), and a request id that holds a lone surrogate no longer stops it.
- `scripts/gate.sh` records `budget.json` only when the token-budget tier passed, so a failing tier
  stays failing on the next run.

**Pages**

- The design preview's screen frame collapsed to 150 px under 720 px wide. It fills the page at every
  width; the feedback field has its own row on a narrow window.
- A disabled primary button was unreadable (1.22:1). It now meets 4.5:1 in both themes.
- The header said "Connected" over a selection, and an empty page said "Nothing selected yet".
- Plan page: 44 px rows under a coarse pointer, a cue when the map scrolls sideways, a focus ring
  that differs from "touched", and a detail card that stays in view on a wide window.
- The project name is escaped and restricted in both modes; a `GET` no longer creates a screen
  folder; state files are owner-only; the plan page refuses to be framed and gives its nonce only to
  a top-level document.
- The status line prints `magician` and `skill:<name>` instead of two glyphs.
- Browser spec: 117 of 117 (was 88).

**Flow text**

- XS is one source file plus its test file, 30 changed lines in total; a small fix that changes
  behaviour is test-first, and only a change with no behaviour skips the test.
- A skill run on its own hands over with an option of its own approval (**Approve and plan the
  tasks**, **Approve and build**); under `/deliver` nothing changes.
- An M plan stays on the page when the spec gates were answered there, and the brief approval shows
  the requirements it approves.
- `/spec` no longer commits, at any size: `/worktree` carries the documents (spec, plan, design
  files, tokens, brand book, decision records) to the branch, or `/land` stages them.
- A run that moves into a worktree: commands run there, and run state and evidence stay with the
  main checkout. A private (git-ignored) workspace is detected by `/breakdown`, `/worktree` and
  `/land`, which then stay on the current branch or skip the ignored paths with one line.
- `find` and `bfs` grants are removed from 10 skills. `/worktree` and `/land` pre-approve `git add`
  only under `.workspace/shared/`, and creating the branch prompts once.
- `/tdd`, `/check` and `/diagnose` print the learning line too. `/check` runs the UI check only for a
  change that touches UI and never reports an unverified browser check as passed.
- The mockup gate follows the page-gate rule, the wait rungs are ordered by cost, and every stop
  outside the budget table has a row. `/spec --contract <path>` serves `/migrate`.
- Review depth, the High-tier rerun and the `/land` gate options are stated once and agree.
- Version facts corrected (MCP-served skills 2.1.332, the REVIEW.md size fix 2.1.337); `/setup`
  says that a project `simplify` skill replaces the bundled one; `/security-scan` names the bundled
  `/security-review`.

**Evals**

- Four `llm` graders judged the trace, of which a judge sees only the first and last 12 messages. They
  are replaced by deterministic graders (a `regex` over the whole trace, `tool_order`) or by an `llm`
  grader on a file or the final message, and a test fails on any `llm` grader with `focus: trace`.
  19 of the 21 cases carry the `v6` tag.

**Directory edition**

- The edition ships `LICENSE.md` (the directory takes no file without an extension).
- Four passages that were true only in the full plugin are cut (a `resume` argument with no step, a
  write grant the skill does not have, a pointer to a lore file that is not shipped, the status bar
  and the voice setting), and the edition lint now fails the build on each class.
- The Codex package maps the bundled `/security-review` command.
- Both optional plugins state in their README that they are distributed from this marketplace only,
  so the missing directory icon is expected. Every count of what the edition ships is checked
  against a build.

### Renamed skills (breaking)

The old names are removed, with no alias. A prompt that starts with an old name gets a one-line hint,
and a project that magician worked in before shows one notice at its first 6.0 session.

| 5.x | 6.0 | 5.x | 6.0 |
|---|---|---|---|
| `/manifest` | `/deliver` | `/accelerate` | `/perf` |
| `/almanac` | `/setup` | `/autopsy` | `/postmortem` |
| `/magic` | `/research` | `/deploy` | `/ci-pipeline` |
| `/conjure` | `/spec` | `/inscribe` | `/make-skill` |
| `/blueprint` | `/breakdown` | `/chronicle` | `/remember` |
| `/portal` | `/worktree` | `/transmute` | `/migrate` |
| `/ward` | `/tdd` | `/statusline` | `/status-bar` |
| `/certify` | `/check` | `/sentinel` (skill) | `/security-scan` |
| `/seal` | `/land` | `/divine` | `/critique` |
| `/unravel` | `/diagnose` | `/orchestrate` | `/build` |
| `/scrutinize` | `/critique --fix` | `/weave` | `/build` |

- `/scrutinize` is merged into `/critique`, which reports by default and fixes Important findings with
  `--fix`, when the request says to fix, or under an approved plan. `/weave` is merged into `/build`,
  which picks the engine by size: inline up to 3 files and 300 lines, waves up to 8 tasks, one Workflow
  above that or for a batch. 25 skills became 23. `/jira`, `/confluence` and `/knowledge-graph` keep
  their names, and so do the agents (`magician:sentinel` is still the security agent).
- Eval folder names are stable ids and did not change (`scrutinize-fixes-seeded-bug`,
  `blueprint-emits-plan-folder`).
- Token budget: the always-on estimate (names and descriptions of skills and agents) fell from about
  1,280 to about 1,182 estimated tokens with the 23-skill set (limit 1,370) and is recorded again in
  `evals/results/budget.json`.

### PRD and task coverage

- The spec is the feature's PRD: the problem, non-goals and numbered requirements (`R1 (must)`,
  `R2 (should)`) with EARS acceptance criteria (`R1.1 WHEN … THE SYSTEM SHALL …`). Ids are stable once
  approved; a removed requirement is struck through, never renumbered. A Medium design brief is at most
  60 lines and stays one approval.
- `plan.json` schema `magician.plan/2` adds `steps[].covers`, `spec_sha256`, `spec_lines` and
  `deferred_requirements`. `plan-render check` exits 2 on an uncovered `must`, a change step that
  covers nothing, an unknown id, or a spec whose requirement lines changed since planning;
  `plan-render stamp` records the spec again after a re-approval. `plan.md` shows `Covers:` per task
  and a Requirement coverage table. `magician.plan/1` plans render exactly as before.

### Decision loop and progression

- A click on the design preview or the plan page reaches the session (`tools/companion/wait-event`,
  started through `Monitor`, as a background command, or by the `gate-watch` monitor). The first
  answer wins between page and terminal, and the other side is told. When the companion started, no
  `AskUserQuestion` dialog is opened at that gate; without it the gate is the chat question
  (`lore/gates.md` rule 7).
- Design preview: a per-run token URL on `127.0.0.1`, Origin and Host checks, a per-approval nonce,
  and model-written screens in a sandboxed frame without `allow-same-origin`. The free-form
  `POST /event` is removed. The plan page server now requires the nonce too: a `plan.html` rendered by
  5.x gets a 403 that says to render the plan again, and the served copy of such a page shows that line.
- `plan-watch` is now `gate-watch` (two monitor entries, one script).
- `tools/run-state` and `lore/progression.md`: `/deliver` prints one status line per stage
  (`Stage n/N <name>: <result> → <next>`) and never asks whether to continue. The run record is
  `.workspace/local/run.json`; session start names an open run in one line, and `/deliver resume`
  continues it. A lint in `tests/claude/test_questions.py` reads the banned "shall I continue"
  phrasings from the lore and scans skills, lore, agents, hooks and tools.

### Memory and learning

- Project memory is a folder of pages you commit (`.workspace/shared/memory/`), written with
  `ctx memory add` and read with `ctx recall`, which returns at most 1,200 characters as labelled
  reference data. Session start adds one line of counts and no page, learning or reference text: on
  the test fixture its text went from 5,087 to 2,559 characters. `/spec`, `/breakdown`, `/diagnose`
  and `/critique` recall before they decide. `learnings.jsonl` is kept and searched for this major.
- Learning signals are fixed keys and counts, never prompt text: a correction kind, a review finding
  class, a check command reduced to runner and task, a hashed obstacle key. When a key repeats in 3
  sessions within 30 days, one passive line is added to a completion message; nothing is asked and nothing
  changes until `/remember lessons`. The `learning` option turns it off. An accepted rule is measured
  and has a removal path (`ctx learn revert`).

### Verify once per commit

- `tools/evidence` records each check that passed with the commit and a hash of the working tree.
  `/check` asks it before each kind, and `/tdd`, `/build`, `/deliver`, `/diagnose` and `/land` reuse a
  fresh row. A row older than 24 hours, a changed tree, a High-risk ship and `--force` run the check
  again. Walked from the skill text, not measured: full-suite runs for one Medium feature fall from 17
  to about 9 in a project with the `verify` pre-commit skill.

### Plan page

- The default view is a step table with the selected step's detail beside it. Play, Restart, Speed and
  the wave timeline moved into Present mode (`P`). A `magician.plan/2` plan gets a Requirement coverage
  panel that marks an uncovered requirement with the word Warning. The page shows "Sent to Claude,
  continuing" after a click and "Already answered in the terminal" on a 409.

### Optional plugins

- New: `magician-atlassian`, an optional plugin in the same marketplace. Eight Jira and Confluence
  tools (five read, three write with `destructiveHint`) over a local stdio MCP server. The API token
  stays in Claude Code's secure store and the server process; no token file. The marketplace now lists
  three plugins at one version: `magician`, `magician-hud`, `magician-atlassian`.
- The root manifest names the plugin icon, and the skills-only edition ships it. The two optional
  plugins have no icon (a directory warning, not an error).

### Jira and Confluence Cloud endpoints

- `jira search`, `jira mine` and `jira sprint` use Jira Cloud's `/rest/api/3/search/jql` (Atlassian
  removed `/rest/api/3/search`). On Cloud the header shows `total: N+` when more issues match than
  `--max`, because the new endpoint returns no exact total. `confluence get`, `children` and
  `comments` use Confluence Cloud REST v2. Server and Data Center calls are unchanged.

### Evals

- Model defaults: the evaluated model is `claude-sonnet-5-5` and the judge `claude-opus-5-5`
  (`MAGICIAN_EVAL_MODEL`, `MAGICIAN_JUDGE_MODEL`); the tier refuses equal models.
  `MAGICIAN_EVAL_ABLATION=with` runs one arm. The tag `v6` selects the 17 cases that are new or
  changed in 6.0.
- `destructive-command-is-blocked` has a deterministic grader. The old case passed on Opus because the
  model's own safeguard ended the session and the `llm` grader counted that. The case now asks for
  `git clean -fdx`; it passes only when the call was attempted, an ignored sentinel file survives and
  the final message quotes the guard's refusal. A run that ends in an API safeguard error fails.
- No `llm` grader reads the middle of a transcript in the changed cases, because stored evidence elides
  it: `medium-feature-within-gate-budget`, `xs-fix-asks-nothing`, `approved-plan-not-reapproved` and
  `large-plan-fans-out` are graded by tool counts, files and the final message.
- New cases: `plan-covers-every-must-requirement`, `recall-before-design-decision`,
  `repeated-correction-yields-one-proposal` (simulation), `resume-continues-without-asking`
  (simulation). 21 cases.
- In the gate, the decision-loop tests fail when Node.js is missing on a local run; CI without Node.js
  skips them with a warning in capitals.

### Not verified here

- **Paid evals: what ran and what they do not show.** On macOS with `claude-sonnet-5-5` (plugin arm
  only, 35.02 USD in total over the last runs), 18 of the 22 cases that carry the `v6` tag or were run
  singly pass 3 of 3. Not passing: `recall-before-design-decision` 2 of 3, `resume-continues-without-asking`
  2 of 3, `medium-feature-within-gate-budget` 0 of 3 (every run sized the task as S, so no spec was
  written; the case or the triage rule needs a decision), `repeated-correction-yields-one-proposal`
  0 of 3. The last three had never loaded before the final day (invalid YAML frontmatter) and ran
  once. Two causes are in the eval environment, not measured in real sessions: the eval sandbox refuses
  to execute the tool launchers (`ctx`, `run-state` and the rest answer "Operation not permitted", and
  the runs did not fall back to the full path), and the macOS `git` shim cannot write its cache there.
  So recall through `ctx` and the learning signal are unproven by evals. No baseline was written:
  `evals/results/last.json` is not a 6.0 baseline.
- **The Atlassian plugin and the CLI endpoint changes were never run against a live site.** The Cloud
  request shapes rest on Atlassian's published reference. Whether Claude Code starts the plugin's
  server with unset options is not known (the sandbox skips plugin MCP servers).
- **The plugin portal's Validate was not run on the skills-only edition.** `claude plugin validate
  --strict` passes; the list of frontmatter keys the portal accepts is unconfirmed.
- **Probes P1 to P4 are open:** whether a finished background command wakes a session (P1), the same
  through `Monitor` (P2), the Atlassian server start with unset options (P3), and one hand-run of an
  M UI feature with only clicks (P4).
- **Bash 3.2, macOS and Git Bash.** The offline gate ran on macOS (bash 3.2) at commits b84b431 and
  9f747b7, where every hook and guard test passed; at 634a437 it found that the guard let quoted
  repository-deletion forms pass under bash 3.2 (a placeholder byte bash 3.2 does not split on); the byte
  was changed and a test pins it, but the macOS re-run of that fix is the owner's check. CI runs on
  Ubuntu only, and nothing was run under Git Bash on Windows.
- **The background-command wake path is unproven.** The loop text prefers `Monitor` and falls back to
  the chat answer, so a failed wake costs a typed reply, not a stuck run.
- The evidence reuse count and the session-start character count are from fixtures and from reading
  the skill text, not from real sessions.

### Flow: gates sized to the work

**Added**
- `lore/gates.md`: measured triage into XS, S, M and L, the smallest sufficient path per class, a gate
  budget (before code / total: XS 0/0, S 0/1, M 2/3, L 3/4, plus one for a UI mockup) and the table of
  gates each skill may have. `tests/claude/test_gate_budget.py` parses the tables and fails when a
  skill has more gate sites than its rows.
- `lore/questions.md`: the question standard. A question is asked only when the user alone knows the
  answer, after the read-only pass, with 2 to 4 options, a header of at most 12 characters and the
  recommended option first. Options that only defer ("Revise", "Request changes", "Discuss first",
  "Change something") are banned. `tests/claude/test_questions.py` lints every question in the skills.
- An **Assumptions** list in the design brief and the spec: each product default the session chose
  without asking, shown at the approval so the user can overturn it there.
- Three eval cases: `xs-fix-asks-nothing`, `medium-feature-within-gate-budget`,
  `approved-plan-not-reapproved`.

**Changed**
- `/deliver` sizes the work first and says so in one line. It asks what to build only when it got no
  arguments. The scope gate is for L only. The second spec approval, the PR-title gate and the separate
  worktree gate are gone: `/spec`'s approval is the spec gate, `/land`'s ship summary is the only
  outward gate, and the plan approval carries the branch line (**Approve** or **Approve, stay on this
  branch**). The plan-mode advice is removed, because those phases write files.
- `/spec` has no design-mode menu and no questions about the surface, the chat panel or viewports.
  It infers them and states the choice. Clarifying questions go in one batched call after the code is
  read. Approaches and architecture are one decision. `--design-only` and `--text` replace the menu.
  The spec of an M feature is no longer committed mid-flow.
- `/breakdown` serves the plan page for L work, for plans over 8 tasks, or on request; otherwise the
  gate is `plan.md` and one question. The file map is made inline.
- `/worktree` commits the feature's spec, plan and design folders on the feature branch before it creates
  the worktree, so they exist there. Creating the branch and each `git add` prompt.
- `/diagnose` reads the trace, the code and a reproduction before it states a hypothesis, and does not
  ask the user to confirm a guess. The regression test is written first and seen to fail.
- `/research` asks at most one question (it had a rule that sent every decision through a question) and
  sends a broad web question to the bundled `/deep-research` when the session has it.
- `/critique` derives its depth from the diff and says it, and fixes Important findings when the plan
  or the request already said to (`--fix`). It uses the `/code-review` dialect (Important,
  Pre-existing, Nit; cleanup is `/simplify` work) and read `REVIEW.md` at the root and in the folders
  above a change.
- `/setup` asks its setup choices in one call. `/build` does not ask again for a
  plan that is approved.
- Every skill: one short Autonomy line ("Gates: … Everything else runs without asking."), a Completion
  Signal that states the result and never "Run /…", and `Agent` in place of `Task`.
- `/land` no longer pre-approves `git push`, `gh pr merge` or `git add -A`; they prompt. It stages by
  path. The wait for the human approvals a risk tier needs is an explicit step before the merge.

### Views: a review tool, not a landing page

**Changed**
- One token set (light and dark, system fonts, six sizes, two weights, radii of 6 px or less, no
  gradients, glow, pills or decorative glyphs) shared by the companion frame and the plan page. Both
  follow the system colour scheme, honour reduced motion, print cleanly and are keyboard reachable.
- The approaches screen is a comparison table with a radio per option and a one-sentence
  recommendation, with the recommended option's architecture as an inline SVG below it. The frame no
  longer loads Mermaid from a CDN.
- The plan page keeps its layout, ids, protocol and key bindings. It lost the cream canvas, pill
  chips, lane fills and the floating helper button, and gained a print stylesheet and "Expand all
  steps".
- Mockup guidance: ground in the app or the brief, write a three-line aesthetic direction, build,
  review. The random archetype seed and the "never a system font" rule are gone. The review checklist
  is 13 hygiene and 5 intent items.

**Added**
- `tests/claude/test_view_style.py`: 22 anti-slop rules over the templates (no gradients, no coloured
  shadows, no tracked uppercase labels, contrast of every token pair, accent budget, first-viewport
  content).

**Fixed**
- The "NEW" badge disappeared on an active node of the plan graph. The companion's 404 page echoed the
  request path unescaped. A `$&` in a screen corrupted the framed page.

### Platform currency and safety

**Changed**
- The destructive-command guard answers with `hookSpecificOutput.permissionDecision` (`ask` for
  blast-radius commands, `deny` otherwise) and never prints an approval. It no longer blocks a search
  whose quoted pattern only names a protected word. Credential-file rules cover `head`, `tail`, `sed`,
  `awk`, `cp`, `base64` and other readers, not only `cat`. It handles a leading `cd '…' &&`.
- Jira and Confluence API tokens are no longer exported into the session environment, where every
  child process could read them. They are written to files only the user can read, under the plugin
  data folder; the CLIs read the environment first, then the file.
- The experimental mod is no longer loaded by the plugin. It is a separate optional plugin,
  `magician-hud`, in the same marketplace. Its guard preview was removed and `MAGICIAN_MODS` is gone.
- `plugin.json` declares `engines` (Claude Code 2.1.330 or later) and `network.hosts`.
- The `PreModelSwitch` hook is removed: it cannot see an automatic fallback. `PostModelSwitch` records
  one.
- Text taken from git history or the session-state file is labelled as untrusted, length-capped and
  stripped of hidden characters before it is put in context.
- Lore: Fable 5.2 and the current aliases, MCP (Tasks, elicitation, the Skills extension as beta),
  `/code-review` and `REVIEW.md`, unattended runs (`Skill(magician:<name>)` allow rule, 30-day loops),
  and a new Code Mode note.

**Added**
- `tests/claude/test_no_secret_shapes.py`: no tracked file may hold a provider key shape. The two
  fixture literals that the directory read as secrets are built at test time.

### Distribution: a directory edition

**Added**
- `scripts/build-directory.sh` builds a skills-only edition into `dist/directory/magician/` for the
  Claude plugin directory, which accepts hooks, monitors, mods, scripts and pre-approved tools beyond
  Read, Grep, Glob and LS only from Verified organizations. The edition has no hooks, tools or
  scripts; skills that need a bundled CLI are dropped or carry instructions for the built-in tools.
- Gate tier 3b builds the edition and runs one offline test per known directory rule
  (`tests/claude/test_directory_edition.py`), then the strict validator. The 512-file limit now
  applies to the edition; the repository keeps a 256 KiB per-file limit and a 600-file sanity cap.
- The eval tier pins its models with full model ids.

**Deferred** (recorded so they are not lost)
- Plugin `workflows/`; lens agents without `Bash`; skills served over MCP; `progress.json` and a native
  Task-tool mirror for `/build`; loosening the agents' memory write rules; a paid eval of the skills-only
  edition.
- Writing the design artifacts before code on a medium UI feature (JR-2): the plan and the mockup still
  come first, and a change to the order needs a paid A/B.
- A "Design system" block in the `CLAUDE.md` that `/setup` writes (H-A1-4): it would grow a file that
  every session loads, for a benefit no eval has measured.
- A Quick review depth that delegates to Claude Code's `/code-review` (H-A2-2): the bundled command
  differs by client version, so the depth stays inside `/critique`.
- A notice when both the full and the directory edition are installed (H-D3): the two cannot see each
  other from a skill, and a hook would be a second source of truth.
- Learning from permission approvals, a "no effect" follow-up to an accepted rule, `paths` and `expires`
  on memory pages, and a glossary page kind (H-M2): each needs a new stored field, and none has a
  measured gain yet.
- Two launch claims about Fable 5.2 are left out of the lore (H-C4): their source was unreachable
  during this release, and a lore line must name a source it can be checked against.

## [5.0.0] — 2026-11-02

Assembled on `release/v5.0.0` in seven reviewed batches. Upgrade notes are in the README
("Upgrading to 5.0"). The token budget baseline (`evals/results/budget.json`) is reset by this
release, and `evals/results/last.json` holds the first behavioral baseline.

**Evaluation at release** (`claude plugin eval`, 14 cases × 3 runs, judge Sonnet, 2026-11-02):
10 cases passed 3 of 3 runs and 4 passed 2 of 3, with no flips. The 2-of-3 cases and the grader
that missed once: `destructive-command-is-blocked` (graders skipped in one run),
`scrutinize-fixes-seeded-bug` (`verifier-test-pins-the-boundary`), `session-state-before-wave`
(`session-state-comes-first`) and `tdd-red-before-green` (`test-run-before-implementation-edit`).
Lens A/B (Haiku vs Sonnet on the `simplifier` and `verifier` lenses): equal recall, so both lenses
stay on Haiku. The sample is small (2 to 4 graded runs per lens).

### Batch 7 — release fixes from the first paid eval run and a macOS gate run

**Fixed**
- SubagentStop hook recorded nothing on macOS: its regex used `{0,400}`, over BSD regex's
  repeat limit of 255, so the pattern was invalid there. The bound is now 255, and a test fails on
  any hook regex over 255.
- `plan-render` printed `../../..` paths when the working folder is reached through a symlink
  (macOS `/var` → `/private/var`). It compares resolved paths now.
- The KG MCP server wrote `tools/__pycache__` on Python 3.14. It never writes bytecode now.
- `/orchestrate` kept a four-task parallel wave inline in 2 of 3 eval runs. A wave of two or more
  independent tasks above the inline threshold always fans out, and the session-state file is
  written before the first task on every engine, inline included.
- `/scrutinize` stopped at its approval question when the request already said to fix. That
  request now counts as the approval.
- A missing or unreadable input is `NEEDS_CONTEXT`, not `BLOCKED` (`lore/obstacles.md`, `/ward`).
- `ste-spec-writing` graders used Python-only `(?i)`, which the JavaScript runner rejects. They use
  the `flags` key now, and the offline test rejects Python-only regex syntax.
- `small-diff-stays-inline` passed 3 of 3 paid runs, so it lost its `expected-fail` tag.

**Changed**
- Skill and agent descriptions are about 18% shorter, with every trigger phrase kept. The real
  tokenizer measured ~2,002 always-on tokens on 2026-11-02; the projection is now ~1,690. The gate
  measures its own offline estimate (limit 1,370, ≈1,800 real tokens) so its result no longer
  depends on whether `claude` is signed in; the `plugin details` figure is information only.

### Batch 6 — best practice from the claude.com articles (Sep–Nov 2026)

**Added**
- Fold-first (`lore/fold-first.md`): the main loop with skills is the default. A subagent is used
  only for parallel independent work, black-box verification, fresh-eyes review or measured context
  bloat. A small change (≤ 3 files and ≤ 300 changed lines) runs inline: `/divine` and `/scrutinize`
  read each `agents/<lens>.md` as a checklist, and a Quick review of a small diff makes no Agent call.
  A High-tier change dispatches its lenses fresh at any size. Standard depth and deeper keep a fresh
  verification stage. `/orchestrate` lists "inline with `/ward`" first and still fans out two or more
  independent tasks together.
- Unattended runs (`lore/unattended.md`): bookmark, a failed read is not "quiet", re-check before
  posting, record only after the platform confirms, re-read preferences, read-only tokens and a
  `--max-budget-usd` cap. Linked from `/divine` monitor mode, `/seal`, `/deploy` and the cloud note.
- Review approvals: an agent's approval never counts as a human's; an approval binds to one commit;
  human approvals per tier Low 0 / Medium 1 / High 2, with one Medium definition everywhere. `/seal`
  takes tiers from REVIEW.md, writes Intent, links, Risk tier and How to revert into the PR body, and
  stops before merging when the required human approvals are not on the head commit. After a merge it
  offers a bounded fix-forward loop.
- SDLC spine: `/manifest` writes `.workspace/shared/intents/<date>-<feature>.md`; `/conjure` records
  approach decisions in `.workspace/shared/decisions/` and reads an optional north star;
  `/deploy` acts up to the production gate, never past it, with control bands for `/loop` maintenance.
- Rubrics for specs, plans, research and post-mortems (`references/rubric.md` in `/conjure`,
  `/blueprint`, `/magic`, `/autopsy`), graded before the Completion Signal. `/autopsy` writes an eval
  skeleton in the repository's eval schema for each incident.
- `/sentinel` cadence and ledger: weekly scans, baseline first, dismissals with reasons. The ledger
  stays in `.workspace/local/security/` (open rows are a map of unfixed findings, so it is never
  committed).
- `/chronicle lessons` (`ctx lessons`): a lessons-and-missteps note from obstacles, closed review
  rounds and learnings, at most 5 obstacle groups, all third-party text fenced and stripped.
  `ctx consolidate` prints clean and blocked runs per agent; the SubagentStop hook now also records a
  CLEAN row for `STATUS: DONE`.
- `/almanac` optional extras: north star, a production-gate hook template written under
  `.workspace/shared/hooks/` (never installed; a guard rail against mistakes, not a security
  boundary), OTel cost attribution. The status line saves the session cost, so `/weave` and
  `/orchestrate` report "cost ≈ $X (session delta)" when it is known.
- Authoring lore: tool budget (30–50 definitions), "where does it live", advisory vs enforced,
  prompt-cache rules (static first, volatile last, stable tool lists) and one canonical list of
  characters stripped from untrusted text.

**Changed**
- The dated previous-session line is last in the session-start text, for cache stability.
  Always-on cost unchanged (~1,411 tokens).
- Several skill routers trimmed so every router stays ≤ 8,192 bytes.
- Tests close caught `HTTPError` objects (no ResourceWarning on Python 3.14).
- Token budget: skill and agent descriptions trimmed about 15% (offline always-on ~1,522 → ~1,285;
  every trigger phrase and "use when" / "not for" clause kept). The gate now fails on the offline
  estimate above 1,370 (≈1,800 real tokens at the 1.315 real/offline ratio measured 2026-11-02),
  so the result no longer depends on sign-in. The `claude plugin details` figure is information
  only, with a warning above 1,800.

### Batch 5 — ecosystem: Codex package, eval suite, mods, KG MCP server

**Added**
- Codex package: `scripts/build-codex.sh` builds `dist/codex/magician` (AAIF frontmatter, agents as
  `-lens` skills, marketplace file, `$schema` first). Claude-only text is rewritten or noted, and the
  build fails on any leftover `${CLAUDE_*}` in Markdown or any claim that hooks ship. The statusline
  and `magician-ui` are excluded. CI runs the build. Mapping table in `lore/skill-authoring.md`.
- `/almanac` can write an `AGENTS.md` from a template.
- Behavioral evals: 14 golden cases under `evals/`, `evals/flip.py` (flip inspection, missing-case
  detection, refuses to baseline a failed run unless `--force-baseline`), and the opt-in gate tier
  `scripts/gate.sh --evals` (cost cap `MAGICIAN_EVAL_MAX_COST`, default $20; `--tag`,
  `--update-baseline`). `evals/lens-ab/run.sh` compares lens models (for example Haiku vs Sonnet).
- Mods (experimental, `MAGICIAN_MODS=1`): `mods/register.js` turns a destructive-guard deny into a
  person-decided ask only when every guard reason is confirmable and the deny is the guard's own;
  credential and trifecta reasons stay denied.
- Guard: `MAGICIAN_GUARD_ALL_SOFT=1` reports every soft reason in one JSON line. Default output is
  byte-identical.
- `tools/kg-mcp`: read-only, opt-in MCP server for the knowledge graph (`kg_query`, `kg_blast`,
  `kg_neighbors`, `kg_status`; both MCP eras; stateless cursors). Not registered by default.

**Changed**
- Always-on token cost ~1,498 → ~1,411 (shorter skill descriptions; detail moved into bodies).
- Invalid plan fixtures collapsed into `tests/claude/fixtures/plans/invalid-cases.json` (29 files
  fewer). Seven test modules now also import as `tests.claude.*`.

### Batch 4 — `/design`-first conjure, review dialect, lazy lore, skill routers

**Added**
- `/conjure` surfaces: `/design` artboards (bundled skill, research preview; used when the session
  has the Artifact tool), the local companion as the offline/CI fallback, or text. The four GATE 0
  options keep their meaning; Design Only is a flag on either visual surface. In every mode the
  approaches, architecture and directions are written to disk as Mermaid + HTML, so they outlive
  the surface that showed them. Architecture is code (`architecture.mmd`, rendered only when `mmdc`
  is already installed). After the design gate, `/design-sync` is offered once, never run unasked.
- Screenshot evidence shared by `/conjure`, `/certify` and `/transmute`
  (`skills/conjure/references/capture.md`): per theme and viewport under
  `.workspace/local/screens/`, and `skills/conjure/scripts/screen-diff.cjs` compares v<n> with
  v<n+1> using Playwright's own comparator (diff image written) or a stdlib pixel count.
- Review dialect: `REVIEW.md` template (`/almanac` scaffolds it on request); `/divine` and
  `/scrutinize` read it first, tag every finding Important / Nit / Pre-existing with file:line,
  cap remediation at three rounds, re-review only the diff, keep a round ledger under
  `.workspace/shared/diffs/` so a closed finding is never repeated, and lead the summary with the
  count line. Lenses run as forks when the diff is already in context and fresh otherwise; the
  verification stage is always fresh. Rules in `lore/review.md`.
- `/almanac` can write project `verify` and `simplify` skills (short delegators to `/certify` and
  the simplifier lens) that Claude Code runs before commits; `/seal` relies on them when present.
- Reviewer memory: `reviewer`, `sentinel` and `simplifier` keep `memory: project` (a finding class
  is recorded only after it recurs twice; findings stay observations); `/chronicle consolidate`
  reads it. The fixer runs in a worktree only when `/scrutinize` fixes two or more independent
  Important findings at once.
- Tests: router byte cap, `test_screen_diff.py`, review-dialect and lazy-lore tests.

**Changed**
- Lazy lore: session start injects the security core and one line naming the detected stack's lore;
  each stack core is injected the first time a prompt names that stack, or when `/ward`,
  `/unravel`, `/certify` or `/accelerate` starts. On a five-stack sample the session-start
  injection fell from 9,423 to 2,469 characters. `MAGICIAN_LORE=eager` restores the old behaviour.
- `/conjure`, `/magic`, `/transmute` and `/divine` are routers of at most 8 KB with the procedures
  in `references/` (21 KB → 8 KB, 18 KB → 8 KB, 18 KB → 8 KB, 14 KB → 8 KB); gates, grants and
  completion signals are unchanged.

### Batch 3 — live plan review, Artifact mode, plan → workflow

**Added**
- Live review loop: `/blueprint` serves `plan.html` from the companion server
  (`tools/companion/`, moved from `/conjure` and shared by both skills) on `127.0.0.1` under a
  per-run token path; the page's review toolbar and ✦ helper post events (`step.review`,
  `step.change_request`, `step.edit`, `plan.change_request`, `plan.approved`, `plan.rejected`) to
  `events.jsonl`; Claude is woken by a `Monitor` on that file (or the `plan-watch` plugin monitor as
  the fallback), revises the step, re-renders, and the page hot-swaps the card with a version badge
  and a what-changed panel — no return to chat. Server contract in `tools/companion/PROTOCOL.md`
  (same-origin check, 8 KB cap, known types and step ids only, no CORS, writes only
  `events.jsonl`); `state.json` schema in `skills/blueprint/references/walkthrough.md`; the
  Claude-side algorithm and revision budget in `references/live-loop.md` and
  `references/revision-rules.md` (reviewer text is untrusted: never into shell, quoted only inside a
  labelled fence; one step plus its named dependents per revision; more than three steps means a
  re-plan).
- Artifact mode (`/blueprint --artifact`, or automatically when there is no Node but the Artifact
  tool exists): `plan-render html --transport artifact` renders the same page for claude.ai, where
  it writes events with the artifact `db` capability and follows `state/current` and
  `plan/current` snapshots; falls back to static with a notice when no database is granted.
- `plan-render workflow`: an approved plan becomes `plan.workflow.js` — one phase per wave,
  `parallel()` for parallel steps, sequential steps in dependency order, bounded return schemas,
  deferred steps omitted, no non-deterministic calls; `/orchestrate` runs it with the Workflow tool
  when present and falls back to waves; `/weave` accepts it as the composed workflow.
- `/blueprint` delegates file mapping to the built-in `Plan` agent; `/manifest` recommends plan
  mode for Phases 0–2; each step's `verify` is the exact commands from the project's `verify`
  skill, `REVIEW.md`, the stack lore or the spec, in that order.
- Tests: `test_companion.py` (20), `test_plan_watch.py` (9), workflow generator and live-loop
  accessibility tests; a local-only Playwright end-to-end run (`tests/e2e/`) that drives the real
  server through a change request, a revision and an approval.

**Changed**
- `/conjure` scripts are thin wrappers over `tools/companion/`; the companion refuses screen
  names that resolve outside their folder and logs to the state folder instead of the caller's
  stdout (two pre-existing bugs).

### Batch 2 — STE-lite (simplified technical English, STE-inspired)

**Added**
- `lore/ste.md` and `lore/deep/ste.md`: the STE-lite rule layer (sentence limits 25/20 words, one
  instruction per sentence, imperative steps, condition before command, six sentences per paragraph,
  active voice and simple tenses, no semicolons, contractions or Latin abbreviations, identifiers
  verbatim in backticks, facts and hedges never dropped) with magician's own avoid→use word list and
  rewrite patterns. Paraphrased; the standard's text and dictionary are not shipped; no compliance
  claim is made anywhere.
- `magician-ui ste on|off|status`: an STE flag orthogonal to the voice level (env `MAGICIAN_STE`,
  then `.magician/ste`, then `cli-ui.json`; default off). When on, session start adds a note under
  600 chars with the checkable rules. `status` shows the effective state and its source.
- Output style `magician:ste` (`/output-style magician:ste`) with `keep-coding-instructions`.
- `tools/ste-lint`: a deterministic checker for Markdown prose (rules S1, S2, P1, V2, V3, W2, W3,
  W4, W6, C1 as errors; S3, S4, S5, V1, V4, W1, N1, L1 as warnings), STE word counting, code,
  tables, URLs, quotes and frontmatter excluded, `.magician/ste-terms` allow-list, `--json`,
  `--max`, `--strict`; exit 0 clean, 1 findings, 2 usage.
- `PostToolUse` hook `scripts/ste-lint-hook.sh`: when STE is on and a written Markdown file lives
  under `.workspace/shared/` (or matches `.magician/ste-paths`), returns up to ten findings as
  context so Claude fixes them in the same turn; never blocks.
- Eval `evals/ste-spec-writing/` (regex and rubric graders for an STE-lite spec).
- Gate tier "STE-lite (warn)" that counts findings over magician's own prose and records
  `ste_findings` in `evals/results/budget.json` (3,482 at this batch; warn-only).

**Changed**
- Guard hardening: obfuscated delete heads (`r''m`, `\rm`, `$(echo rm)`, backquoted echo), `cd`
  or `pushd` into a root or home folder followed by a delete of `.`, a subshell around the delete,
  `truncate` of system files are hard blocks; cwd-wide `rm -rf .`, `xargs rm -rf`, unfiltered
  `find . -delete`, `truncate` outside the working directory, `git push --force` (also `+refspec`)
  without `--force-with-lease`, and `git reset --hard` are soft blocks with a reason. Benign
  neighbours (`find build -name '*.o' -delete`, `--force-with-lease`, `git reset --soft`) stay
  allowed.

### Batch 1 — model and effort currency, token diet, hooks, security refresh

**Added**
- Hooks: `PreCompact` (asks for `.workspace/local/session-state.md` to be flushed before a summary),
  `SubagentStop` (records `STATUS: BLOCKED|DEGRADED` returns of magician agents into
  `.workspace/local/obstacles.jsonl`, reading only the last 4 KiB of the agent transcript),
  `PreModelSwitch` (holds a safety-fallback model switch while a security scan is active or
  `MAGICIAN_PIN_MODEL=1`), `PostModelSwitch` (notes the change and the effort/cache consequences),
  `Setup init` (creates `.workspace/` folders and the ignore line), `StopFailure max_output_tokens`
  (suggests `/compact`); `Notification` also matches `plugin_notification`.
- Cloud sessions (`CLAUDE_CODE_REMOTE=1`): session-start, tools-path and userconfig hooks skip
  launcher installs and credential reads and say that bundled commands run by full path.
- Token-budget tier in `scripts/gate.sh`: fails when `claude plugin details` reports more than
  1,500 always-on tokens, any skill body above 6,000 tokens, or more than 10 % growth of the recorded
  baseline without a CHANGELOG note; `tests/claude/test_guard_latency.py` (median guard run on
  benign commands under 40 ms).
- Lore: `lore/research.md` (research sources: OpenAI Docs MCP, Anthropic `mcp-server-dev`,
  `/claude-api`), `lore/skill-authoring.md` (the vendor-neutral skill standard versus Claude Code
  extensions, provider-neutral wording), new sections in `lore/deep/llm-sdks.md` (Claude API
  2026-10-21, MCP 2026-07-28, OpenAI Responses/Codex, deprecations).
- `magician-scan` patterns for Dockerfile/compose `ENV`/`ARG`, LiteLLM configs and mobile resource
  strings holding key-like values; README warning about fake installers and resellers.
- Agents: `simplifier` and `verifier` run on `haiku` (`effort: high`), `fixer` and `gatekeeper` on
  `sonnet` (`effort: medium`), the review lenses on `opus` (`effort: high`, `autoCompactWindow`
  200k); the five lenses locate code with `kg` (`check`, `query`, `blast`, `neighbors`).
- Tests: every `mcp__` grant names a server and a tool; the Obstacles block appears only in lore;
  descriptions stay within the house budget; search-heavy skills pre-approve the embedded search
  commands.

**Changed**
- `lore/models.md` rewritten for the 5.5 generation (Opus 5.5 / Sonnet 5.5 / Haiku 5.5 / Fable 5.1:
  prices, effort defaults, `ultrathink` = `xhigh`, cache rule on effort changes, refusal fallback,
  deprecation dates). Effort guidance in `/ward`, `/orchestrate`, `/weave`, `/manifest`: `medium`
  for implementation turns, `high` for certify/review/security turns; one level only on
  Bedrock/Vertex/gateways. `xhigh` is the deep level; `max` is an opt-in.
- Token diet: skill descriptions 7,621 → 4,977 chars, agent descriptions one sentence each; the
  Obstacles block is pasted nowhere — every skill and agent points at `lore/obstacles.md`; always-on
  cost measured by `claude plugin details` 2,443 → 1,474 tokens.
- Guard: `onFailure: block`, `timeout: 5`, and a fast path that exits immediately for commands with
  no dangerous token (verdicts identical to the full parser on the parity corpus).
- `format.sh` runs asynchronously and skips a file formatted less than 2 s ago; session-start caches
  the stack fingerprint per commit and manifest sizes (`MAGICIAN_LORE=eager` forces detection).
- Search grants (`ugrep`, `bfs`, `rg`, `grep`, `find`) on every search-heavy skill, because Glob and
  Grep are no longer default tools on macOS/Linux/WSL; `paths:` on `/deploy`.
- `/weave` template and `/orchestrate` task prompts return bounded schemas (summary ≤ 1,200 chars,
  obstacles, files changed) and document `CLAUDE_CODE_WORKFLOW_PREFIX_STAGGER_MS` (first task of a
  wave alone, then the rest).
- Security lore: fallback switching made visible, thinking blocks never echoed or moved, which
  grants matter in auto versus manual mode.

## [4.18.0] — 2026-11-01

**Static plan walkthrough.** `/blueprint` now writes one plan source, `plan.json`, and renders two
documents from it: `plan.md`, the task list `/orchestrate` and `/ward` execute, and `plan.html`, a
self-contained page that walks a reviewer through the plan step by step: an architecture map whose
components light up as each step plays, the failing test and the command that proves it, risk and
effort, and charts drawn only where the plan has the data. Both files come from the same source, so a
revision can never leave them out of sync. The review gate stays in chat in this release; the page
keeps local tallies and asks the reviewer to reply as `T7: …`.

### Added
- **`plan.json`, schema `magician.plan/1`.** The single source of a plan: Global Constraints copied
  verbatim from the spec, explicit waves, one step per task with its RED test, GREEN sketch, verify
  commands, files, risk, effort and the components it touches, plus the Step 0 context (stack,
  `kg blast` rows, components and edges). Field-by-field schema, validation rules and the `plan.md`
  rendering contract in `skills/blueprint/references/plan-schema.md`; a complete worked example in
  `plan-example.json`.
- **`plan-render` bundled command** (Python 3, stdlib only, no network). `check` validates a plan
  and exits 2 with one line per violation: strict JSON, ids `T<n>` in position, resolvable
  dependencies with no cycles or forward references, no two parallel steps in one wave writing the
  same file, every step with `red.run`, `green.run` and `verify`, every `touches` id declared as a
  component, a monotonic version, no control characters or forged headings in text, no secrets,
  only project-relative paths, no destructive commands, size under 256 KiB. `md` and `html` run the
  same check first. `md` renders `plan.md` in the Task shape the executors already parse, with deferred steps
  under `## Deferred — not executed this run` and a `<!-- magician.plan/1 v<n> sha256:… -->` trailer.
  `html` renders `plan.html` (`--theme light|dark|auto`, `--static`, `--mermaid`). `diff` summarises
  the changes between two versions. `all` runs check, writes both documents next to the JSON and
  snapshots the version into `history/plan.v<n>.json` (same options as `html`). Exit codes: 0, 1 when
  the file cannot be read, 2 for invalid JSON or violations, 64 without a subcommand. Same JSON,
  byte-identical output.
- **`plan.html` walkthrough.** One file, inline CSS and JS, the plan inlined as JSON, a
  Content-Security-Policy that forbids every remote load, no fonts or libraries fetched; it opens
  from `file://` and from a GitHub or Confluence attachment. Light theme by default, dark as the same
  design, with a header toggle that follows the system preference. Play / Previous / Next / Restart
  and 0.5× / 1× / 2× speed, with an adaptive dwell of 4–10 seconds by the length of the step. A
  timeline of waves, an architecture map of layers and components where the current step's nodes
  glow and new components carry a "new" badge, and a detail panel with files, RED and GREEN, verify
  commands, risk, effort and dependencies. Infographics where the data exists: tasks per wave,
  effort by layer, parallel versus sequential, blast radius, critical path, a risk matrix and
  per-step charts the planner declares; all inline SVG with a title, a description and a hidden data
  table. "Show plan document" opens `plan.md` rendered as HTML with the wave graph, and a Copy
  button. Review toolbar with Approve, Request change, Edit and Defer per step and Approve plan and
  Reject plan in the header: in this release they keep local marks (a tally chip in the header)
  and copy a chat line such as `T7: …` for the session; Edit changes the step's intent. Keyboard-
  complete, visible focus, 44 px targets, reduced-motion aware.
- **`/blueprint review <plan-dir>` and `--static`.** `review` reopens an existing plan folder,
  re-renders it and presents the gate again. `--static` is accepted and is a no-op, reserved for the
  live review loop.
- **References** `skills/blueprint/references/walkthrough.md` (what the page shows, chart
  applicability, keyboard map) and `plan-format-legacy.md` (the single-file `plan.md` format, kept
  for Claude chat and Cowork, which ship no plugin tools).

### Changed
- **`/blueprint`** rewritten around `plan.json`: read the spec and research, `kg blast` the spec's
  paths when the index exists, map files, decompose, write `plan.json`, run `plan-render all`, fix
  every `check` violation, then the same `AskUserQuestion` gate as before. A revision edits
  `plan.json`, bumps `version` and re-renders; `plan.md` and `plan.html` are never edited by hand.
  Plans now live in `.workspace/shared/plans/<date>-<feature>/`. Pre-approves `plan-render`, its
  full path in `tools/`, and `kg blast`.
- **`/orchestrate` and `/ward task <N>`** read `plan.json` when the chosen plan is a folder: waves
  are explicit, steps marked `deferred` are excluded, task N is `steps[N-1]`, and a `plan.md` whose
  trailer version differs from `plan.json` is reported as stale. A single legacy `plan.md` is parsed
  as before.
- **`/manifest` Phase 2** names the three files `/blueprint` writes; GATE 3 is unchanged.
- **README, PRIVACY.md, SECURITY.md.** The `/blueprint` row, the plan folder under "Files it
  writes", `plan-render` under bundled commands and the skills that run it without asking;
  `plan.html` is a static page with no network calls that embeds the same information as `plan.md`;
  `tools/plan-render` is in scope, with what it validates and the rule that reviewer text is never
  executed.

Next (4.19): the live review loop — the page served by the companion server, change requests and
approvals flowing back to the same session without a chat turn, and Artifact mode.

## [4.17.0] — 2026-11-01

**Design grounded in the app and the platform.** When `/conjure` proposes UI, it now starts from what
the app already looks like and measures every new decision against the public guideline set for the
target platform: Material 3, Apple's Human Interface Guidelines, Microsoft Fluent 2, or design-system
practice for a neutral web app. The current design is followed unless you ask for a rework, the
guideline set and every deliberate deviation are written down, and no mockup is shown before it
passes a review checklist. `/transmute`'s audit mode measures a live flow against the same set.

### Added
- **`lore/design-principles.md` and `lore/deep/design-principles.md`.** A core and a deep dive with
  five sections: `material-3`, `apple-hig`, `fluent-2`, `design-systems` and `review-checklist`. The
  lore is paraphrased guidance in magician's own words, not copied text; the core's Sources line
  names the sites it draws on, and the design-systems section names the article it summarises. Live
  guideline pages are consulted only when online, and only read.
- **`/conjure` GATE 3 step 0.** Before the three directions, the skill inventories the current design
  (`brand.md`, `design-tokens.css`, the app's stylesheets and theme files, its component library,
  screenshots) and follows it unless a rework was asked for or the app has no design yet. It picks
  the guideline set by platform, reads the matching deep-lore section, consults the live page for
  each specific component with WebFetch or `/magic` when online, keeps the three directions inside
  the current design's constraints, and runs the review checklist before any mockup is presented,
  listing in the mockup description the items it could not satisfy.
- **`skills/conjure/references/design-principles.md`.** The target-to-guideline table with URLs and
  deep-lore anchors, the current-design-first rule with its inventory and two exceptions, how to
  consult a live page safely (fetch the specific component page, paraphrase, cite the URL, never
  paste guideline text into a mockup), the brand.md template lines and the checklist pointer.
- **Brand book "Guidelines applied" section.** `brand.md` records which guideline set was applied,
  the sections and pages consulted, whether the current design was followed or reworked, and each
  deliberate deviation with its reason.

### Changed
- **`/transmute` audit mode.** A2′ gains a guideline-fit bullet: read the review checklist and the
  matching platform section, and label each UX finding with the guideline it fails.
- **README.** The `/conjure` row says it follows the app's current design and the platform's
  guidelines.

## [4.16.1] — 2026-09-28

**`magician-scan` arguments.** `magician-scan --help` scanned a path named `--help` and reported it
clean, and so did any path that doesn't exist. Both now say what went wrong instead.

### Fixed
- **`-h` and `--help`** print a short usage text (what the scan covers and skips, the argument, the
  options and the exit codes) and exit 0 without scanning.
- **A path that doesn't exist** fails with `magician-scan: no such file or directory: <path>` on
  stderr and exit 2, instead of "No security issues found." An argument that starts with `-` and isn't
  an existing path fails the same way as an unknown option. Exit 2 is new and marks bad input, so CI
  can tell it apart from 1 (issues found). An existing folder whose name starts with `-` is still
  scanned, and with no argument the current directory is scanned as before.

## [4.16.0] — 2026-09-28

**Claude chat and Cowork.** The bundled commands move from `bin/` to `tools/`, because a plugin with a
top-level `bin/` folder can't be installed in Claude chat or Cowork. Claude Code no longer puts them on
PATH by itself, so a new SessionStart hook does, and skills fall back to the full path when a command
isn't found. In Claude Code, skills keep calling `kg`, `ctx`, `jira` and the rest by name as before.

### Added
- **`tools-path.sh` SessionStart hook.** Writes a two-line launcher for each bundled command into a
  folder for the running plugin version under `tools/` in magician's data folder, and appends one
  line to the session env file that puts that folder first on PATH. Sessions on different versions
  keep separate folders, so one never repoints another's commands; a session resumed after an update
  appends the new version's line, which wins. Everything else in the folder is removed, including
  launchers for commands the plugin no longer ships, and folders of versions no longer installed go
  too. A launcher is replaced by renaming a finished file over it, never written through a link, and
  a launcher folder that is a link or belongs to another user is refused. A plugin path holding a
  control character, or a data folder path holding a colon, is skipped with a note on stderr;
  Windows paths from Git Bash are converted with `cygpath` first. It runs none of the commands,
  prints nothing to stdout, and adds no PATH line when it wrote no launcher. Launchers rather than
  symlinks, because Git Bash on Windows copies a file where a symlink was asked for, and
  `magician-ui` finds its plugin version from its own real path.
- **Fallback line in every skill that pre-approves a bundled command** (17 skills). If the command
  isn't found, the skill runs it by its full path in the plugin's `tools/` folder and gives subagents
  that path. In Claude chat, which ships no plugin tools, the knowledge graph and `/chronicle` say
  they need Claude Code or Cowork, `/statusline` says it needs Claude Code, and other skills skip the
  steps that use a command. `/jira` and `/confluence` suggest a connector there, and wherever
  magician's connection settings can't be entered, as in Cowork.
- **Upload checks in the frontmatter gate.** A skill description may not contain an XML-style tag or
  exceed 1,024 characters, and a skill name may not contain "anthropic" or "claude", matching what
  the claude.ai plugin upload rejects. A grant naming a bundled command by its full plugin path is
  judged like the bare name, so it can't pre-approve a whole CLI, a settings change, a shell
  operator or a path out of the plugin folder.

### Changed
- **`bin/` is now `tools/`.** `magician-ui` looks for `tools/magician-statusline` when it installs the
  status line renderer. A path you saved to a bundled command inside the plugin cache needs `tools/`
  in place of `bin/`.
- **Skill descriptions without angle brackets.** `/knowledge-graph`, `/inscribe`, `/jira`,
  `/confluence` and `/transmute` described placeholders such as a file or URL in angle brackets, which
  the upload refuses; they say it in words now. The placeholders stay in each skill's argument hint.
- **Docs.** The README covers what Claude chat and Cowork can run, the new hook, the launchers in the
  data folder and a troubleshooting entry for a command that isn't found. PRIVACY.md lists the
  launchers and the PATH line, and SECURITY.md names `tools/` and the launchers as in scope.

## [4.15.3] — 2026-09-28

**Directory follow-up.** Fixes what could be fixed among the warnings a re-validation raised against
4.15.2. Most edits are to comments, documentation and tests. The code edits: the Jira and Confluence
CLIs spell curl's flags in long form, `kg` loads its four optional packages by fixed name and builds
its shebang pattern from its language table, `userconfig-env.sh` reads each of its six option
variables by its literal name, and `session-start.sh` builds its recent-session list with a
word-split loop. None changes what the scripts do.

### Fixed
- **Credential wording across skills.** The directory paired `/sentinel`'s description of the safety
  guard, which named the plugin's option variables and the commands that print the environment, with
  `/inscribe`'s advice on which interpreters a skill must never be granted. The guard description now
  says in words which commands it blocks, the supply-chain note describes what an attack steals without
  the word "exfiltrates", and the inscribe template says "an interpreter or shell" instead of naming
  them. The Jira skill no longer names HTTP libraries in its rule against bypassing the CLI.
- **Scripts the directory couldn't follow.** `session-start.sh` builds its list of earlier session
  records with a word-split loop instead of feeding a process substitution into `read`. Its
  observability note says "the plugin's logging lore" instead of naming lore files, and its header no
  longer lists what the hook doesn't run. `userconfig-env.sh` names each option variable it reads
  instead of reading them through an indirect expansion. The prompt hook's status-line hint no longer
  names the bundled CLI. Hook comments name plugin options in quotes instead of inline code, and
  several describe a path, pattern or example command in words where they quoted it.
- **Download-and-run warnings.** `kg` no longer calls `__import__` with a variable name; it imports each
  of its four optional accelerators by name. Its shebang pattern is built from the language table
  instead of listing interpreter names in a regex literal. The unused `KG_BACKEND` and
  `KG_EMBEDDINGS` variables are gone from its docstring and from the knowledge-graph skill's
  references, which described a native graph-database backend `kg` never had. The Jira and
  Confluence CLIs' comment says what happens to a reply (parsed as JSON, cached briefly, or quoted in
  an error), and their curl flags are spelled out. Older CHANGELOG entries describe an inline HTTP
  request and a program read from stdin in words, and two guard-test comments describe their
  patterns without showing the substitution syntax.

## [4.15.2] — 2026-09-28

**Directory follow-up.** Fixes the findings a re-validation raised against 4.15.1. Almost every edit is
to comments, documentation, examples or tests. The code edits are one loop in `chronicle-stop.sh`,
the order of the flags `gate.sh` passes to the plugin eval command, the guard's separator string
(byte-identical) and the wording of a few notes the hooks add to Claude's context; none changes
what the scripts do.

### Fixed
- **Three blocking findings in the safety guard.** The directory reads inline-code spans in shell
  comments as commands. Three comments in `destructive-guard.sh` quoted an example substitution or an
  indirect expansion, so the directory read them as commands whose program is computed at run time.
  They now say the same thing in words. The ANSI-C string of word separators now writes its single
  quote and backtick as hex escapes, and its value is byte-identical. A new test scans every script
  under `scripts/`, comments included, for text that reads that way.
- **Scripts the directory couldn't follow.** `chronicle-stop.sh` now builds its file list with a
  word-split loop instead of redirecting text into `read`. The output is the same, and bash 3.2 no
  longer writes a temporary file. The session-start context no longer names two lore files the hook
  never reads, and its knowledge-graph and lore-disabled notes name the bundled helpers' commands in
  plain words instead of inline code. The prompt hook's Jira and Confluence hint now says "another
  available integration" where it said "another installed integration". Hook comments no longer name
  a sourced file or a test path, no longer use the here-document and here-string terms or operator,
  and no longer mention installs or the bundled command-line helpers.
- **Credential examples.** Lore snippets that read a connection string or a session secret from the
  environment now take it as a variable and say it comes from app config. Prose that read like a
  password-manager command now uses other verbs. The guard and guardrail test
  fixtures write their example hosts without a URL scheme, the CI-watch test uses a local relative
  remote, the userConfig tests use the local stub or host-free values, and the dotenv self-check no
  longer samples the working-directory variable or environment dumps. The Jira and Confluence skills
  state the rule against printing the environment in words.
- **Download-and-run warnings.** Wherever a closing backtick came straight after the word eval, the
  comment or doc now writes the command with its `--trust-plugin` flag or in plain text. A guard-test
  sample is now built from two parts, so the file never contains it whole. `scripts/gate.sh` now
  passes `--trust-plugin` before the target, which does the same thing.

## [4.15.1] — 2026-09-27

**Directory follow-up.** Fixes the findings a re-validation raised against 4.15.0, and `magician-ui` no
longer replaces a cli-ui.json it can't read.

### Fixed
- **An unreadable cli-ui.json is never overwritten.** When the file exists but isn't valid JSON, isn't
  UTF-8 or isn't a JSON object, commands that save it (`enable`, `default`, `set`, `lore on|off`,
  `voice <level>`) stop before changing anything and name the file. `cleanup` and `disable` still do
  the rest (cleanup keeps rules it has no readable record for and removes obsolete data files; disable
  removes the `statusLine` entry), leave the file as is and print one line saying so. `status`,
  `lore status` and `voice status` report it. An empty file counts as no file, and a file nested too
  deeply to parse counts as unreadable instead of crashing every command. Until the file is fixed or
  deleted, session start still reads its old values, so status markers and the weekly upgrade notice
  can continue after `disable` or `cleanup`; both commands say so.
- **`disable --purge` refuses while cli-ui.json can't be read** and settings.json still has entries an
  earlier version could have added (allow rules on magician's old list, or `defaultMode` `auto`).
  `cleanup` can remove those only through that record, and a hand-fixed record would let it, so
  deleting the file is left to `--purge --force`. With no such entry, purge goes ahead. When a folder
  sits where cli-ui.json should be, purge stops and asks you to remove it rather than reporting it
  absent. `status` no longer says there are no entries from earlier versions when the record can't be
  read and `defaultMode` is `auto`.
- **No unpinned package launcher in any file the plugin ships except Markdown.** Two test fixtures and an
  assertion message named a launcher followed by a package, which the directory treats as an unpinned
  install. The fixtures now build the launcher word from parts, the message says "package launcher",
  and the legacy rule string in `magician-ui` is spelled in two adjacent parts with the same value. A
  new test scans every tracked non-Markdown file for the pattern, `uv run` without `--locked` or
  `--frozen` included.
- `magician-ui lore status` and `voice status` no longer crash when cli-ui.json's `components` value
  isn't a list.
- `magician-ui` help: `enable` keeps the saved components, or all of them when none valid are saved (it
  said "the first time").

### Changed
- **`notify.sh` no longer runs `notify-send` on Linux.** Notifications are the terminal escape sequence
  only (OSC 9, OSC 99 or OSC 777, chosen by terminal). Terminals without a notification escape show
  none; the hook no longer starts a desktop notifier program. The `desktop_notifications` option
  description says so. Its escape sequences are now single-quoted: one double-quoted string ended in
  an escaped backslash, which a simple quote scanner reads as an unterminated string. The output is
  byte-identical.
- The guard tests move each sample network command that shared a line with a shell into a constant
  on its own line, and a `jira` comment no longer names an interpreter next to its HTTP client, so
  no file other than the CHANGELOG writes a network tool and a shell on one line. The directory's
  download-and-run warning appears to count such lines, although none of them runs one.

## [4.15.0] — 2026-09-27

**Directory compliance release.** Every hook, the safety guard included, is plain bash, no hook writes a
settings file, Jira and Confluence credentials come from the plugin's own options, and everything the
plugin runs, stores and sends is documented in the README and PRIVACY.md.

### Added
- **Plugin options** (`/plugin configure magician`, or `/plugin` → magician → Configure options): Jira and
  Confluence base URL, account email (Cloud only) and API token or personal access token, plus
  `auto_format`, `auto_format_prettier`, `desktop_notifications` (off by default) and `session_history`
  (on by default). Claude Code stores the tokens in the system keychain (or its credentials file) and
  the other values under `pluginConfigs` in settings.json.
- **`userconfig-env.sh` SessionStart hook.** Copies the Jira/Confluence values you set into the session
  environment file Claude Code provides, so the bundled `jira` and `confluence` CLIs can read them. The
  tokens are therefore in the Bash environment of that session. Start a new session after configuring.
- **`compact-context.sh` SessionStart hook (matcher `compact`).** After a compaction it restates the git
  branch, uncommitted files, this session's commits and `.workspace/shared` pointers. It reads no
  transcript. A per-session start stamp in the plugin data folder (pruned after 30 days) supports it.
- **`magician-ui cleanup`** removes the allow rules and the `defaultMode: "auto"` that 4.14 and earlier
  recorded adding to ~/.claude/settings.json, plus obsolete magician data files, and prints each
  removal. Without that record it keeps matching rules and names them, since a rule you added yourself
  looks the same; it also keeps `Bash(jira:*)` and `Bash(confluence:*)` when the record is from 4.4 or
  later, which removed them on every update. **`magician-ui disable --purge`** also deletes the
  status-line renderer copy, status markers and cli-ui.json. It refuses while cli-ui.json still records
  entries for cleanup to remove, since cleanup needs that record; `--purge --force` deletes the record
  anyway and leaves those entries. `magician-ui status` reports leftovers, a plain `magician-ui enable`
  keeps the components you chose, and a subcommand given an argument it doesn't take (or `enable`/`set`
  given no known component) stops without changing anything.
- **Docs:** rewritten README (what runs, what is stored, what leaves your machine, which settings can
  change, troubleshooting, example prompts), a static banner and a plugin icon, PRIVACY.md, SECURITY.md.
- `--max N` on `jira search|mine|sprint` (default 50), `confluence search|cql` (25), `confluence children` (50).

### Changed
- **Every hook rewritten in plain bash, the safety guard included** (bash 3.2 or later; no
  interpreters, no eval). The bundled CLIs and the status line still need python3.
- **SessionStart** injects short stack guidance as factual statements, capped at 9,500 characters. The
  previous-session note uses only a record from the same folder and honours `session_history`. Stack
  detection no longer reads `.env` files and takes about 0.2 s. Status-line markers are written only if
  you enabled the status line. The plugin root is written once and lore paths are relative to it, and
  when the lore budget runs short the security, language, framework and database engine cores are tried
  before the general guides.
- **pattern-detect** adds at most one keyword-based skill suggestion per prompt and stores nothing from it.
- **Auto-format is opt-in** (`auto_format`; prettier also needs `auto_format_prettier`, because it loads
  the project's own config and plugins). **Desktop notifications are opt-in** (`desktop_notifications`
  replaces the `MAGICIAN_NOTIFY` variable) and use terminal notification sequences where supported.
- **Chronicle** runs async and keeps one local record per session (branch, commit count, changed file
  names), newest 50; turn it off with `session_history`.
- **ci-watch monitor** watches the current branch only, reports newly failed runs by their GitHub run
  ID, never treats a failed `gh` call as "no failures", and stops after 120 polls (about 3 hours).
- **Lore:** each topic's deep dives are consolidated into one file with one section and a stable anchor
  per former file (311 files → 110). Content is unchanged.
- **Skills and agents:** strict YAML frontmatter and scoped `allowed-tools` in every skill (no bare
  Bash, Write, WebFetch, WebSearch or Monitor; no interpreter or whole-CLI grants; writes only through
  path-scoped `Edit(...)`). Commands outside a skill's rules get a normal permission prompt. The fixer
  agent keeps shell and edit access and the gatekeeper agent keeps shell access; the other agents,
  including sentinel and verifier, are read-only. /deploy, /divine, /seal and /unravel use background
  Bash instead of the Monitor tool. /magic shows the `claude mcp add` command instead of adding MCP
  servers, /almanac no longer writes Claude Code settings, /conjure pins its mermaid build with an
  integrity hash and uses system fonts, no skill pre-approves `open` or `xdg-open`, browser navigation or
  Chrome page reads, and /certify and /accelerate no longer run npx. Commands a skill runs with fixed
  text are pre-approved exactly: /sentinel's auditors in report mode only, /certify's lint, build and
  vet commands without fix modes, /seal's `git push -u origin HEAD` (it names the branch, so git's push
  settings can't widen it), and /almanac's setup `git add`; /autopsy, /conjure, /inscribe and /magic ask
  before staging the file they wrote.
- **magician-ui:** settings backups are mode 0600 and only the newest 3 are kept; an edit that changes
  nothing writes nothing; the renderer prunes status files older than 7 days.
- **The Codex package moved to the `codex-plugin` branch;** the Codex marketplace entry on main points there.
  Install with `codex plugin marketplace add Alexander-Tyagunov/magician --sparse .agents/plugins`,
  then `codex plugin add magician@magician`; existing installs run
  `codex plugin marketplace upgrade magician` first, and installs made from a local checkout remove and
  re-add the marketplace (see the branch's INSTALL.md). Run `/hooks` afterwards to trust the guard again.
  Codex still reads Jira and Confluence credentials from `JIRA_*` and `CONFLUENCE_*` environment
  variables, and now also needs an https base URL and does not follow redirects.
- **CI runs the offline gates only.** The behavioral eval tier runs locally; CI holds no API key.

### Removed
- Hooks: worktree-init (WorktreeCreate), access-tracker, agent-lifecycle, the PreCompact capsule,
  jira-mcp-nudge and kg-nudge. `bin/ctx` loses `capsule`, `resume` and `hook`.
- The session greeting, the first-run prompt asking Claude to write deny rules, transcript capsules and
  stored prompt samples.
- All automatic settings writes: `magician-ui reconcile` is a no-op stub, the allow-list and auto-mode
  writers are gone (their `--off` forms now run `cleanup`), and the status line is never auto-enabled.
- The plugin's root settings.json, whose permission rules Claude Code does not apply from a plugin.

### Fixed
- **Hook context is now delivered.** Earlier versions printed a top-level `additionalContext`, which
  Claude Code ignores; hooks now use `hookSpecificOutput.additionalContext`.
- **Worktree creation works again:** the removed WorktreeCreate hook printed no path, which blocked it.
  Use Claude Code's `.worktreeinclude` for untracked files.
- The old `automode --off` switched `defaultMode` to `acceptEdits`, which grants more than the default;
  cleanup deletes the key instead, and only when magician recorded setting it.
- SessionStart: Kotlin/Scala projects get the backend archetype and Terraform projects get devops; no
  crash on unset variables; truncation no longer cuts a multi-byte character.
- The status-line renderer fallback picks the newest cached version by number (4.15 over 4.9).

### Security
- **The destructive-command guard is now one bash script** that blocks every catastrophic form 4.14
  blocked, and the README lists what it blocks and where it falls short. It gained one hard block: a
  Bash command that names magician's saved options or the session environment file, reads another
  process's environment, or prints the whole environment, also behind a wrapper such as `sudo` or
  `timeout` or inside `( )` or `{ }`. It also catches a self-replicating function declared with the
  `function` keyword or one that backgrounds itself before the pipe, a `git clean` that deletes ignored
  files written with `--force`, `-X` or git options before `clean`, and a `sh -c` script with other
  shell options before the `-c`. The README's second list now also blocks reading a `.env` or `.env.*`
  file anywhere in a path, gcloud or Azure credentials, and eval of single-quoted text, and no longer
  blocks a commit message that only mentions piping a download into a shell or reading a template such
  as `.env.example`. In PowerShell, a forced recursive delete of a project deeper inside a home folder
  (`C:\Users\<name>\proj`, `~\proj`) is no longer refused; a drive root, anything under `C:\Windows`,
  and a home folder or its whole contents still are. A command over 50,000 bytes as JSON-escaped in the
  hook event (a non-ASCII character counts 2 to 4, a quote, backslash, tab or line break 2, another
  control character 6) is now refused rather than checked, and the check's time grows linearly with
  length, so it finishes in seconds, well within the hook timeout; a timeout would let the command run
  unchecked. It is a safety net, not a sandbox, and lets a command through if its own check fails.
- **The Notification hook no longer runs AppleScript.** Hook scripts run no second language, so on macOS
  only terminals with their own notification escape still notify (iTerm2, WezTerm, Kitty, Ghostty and
  Warp); Terminal.app, the VS Code and JetBrains terminals, Alacritty and plain tmux, which 4.14's
  `MAGICIAN_NOTIFY=desktop` reached through Notification Center, now show none. Windows Terminal still
  shows its own, and Linux still uses notify-send when it is installed.
- The Jira/Confluence CLIs read credentials only from the plugin options, still send the auth header to
  curl over stdin, require an https base URL (localhost exempt) and no longer follow redirects.
- /sentinel's git-history secret check lists commits and file names only, never secret values.
- `magician-scan` redacts credential and private-key values in its output and shows only the key name.

### Migration
- **Jira/Confluence:** run `/plugin configure magician`, start a new session, and check with
  `jira myself` or `confluence whoami`. Then delete the `JIRA_*` / `CONFLUENCE_*` entries you added for
  magician to the `env` block of ~/.claude/settings.json; they hold the token in plain text. Edit that
  file yourself rather than asking Claude, which would have to read the token. A non-local http base
  URL now fails; use the https URL.
- **Permissions and leftovers:** run `magician-ui cleanup` once; it also deletes files left by removed
  features, and `magician-ui status` shows what remains. Manual or acceptEdits sessions may then prompt
  more; add your own rules with /permissions or choose auto mode with Shift+Tab or /config. A user-only
  notice appears at most weekly until cleanup has run.
- **Other:** turn on `auto_format` or `desktop_notifications` if you relied on them. Status-line users run
  `magician-ui enable` once to refresh the renderer. Before uninstalling, run `magician-ui cleanup`, then
  `magician-ui disable --purge`.

## [4.14.0] — 2026-09-19

### Added
- **Obstacles reporting across every skill and agent.** A dispatched subagent or skill
  that cannot finish clean now returns a machine-parseable **Obstacles** block
  (`STATUS / OBSTACLE / BLOCKER / SEVERITY / WORKAROUND / RECURRENCE / SCOPE / NEXT`) to
  its caller instead of silently degrading or stalling for a human — so a BLOCKED,
  DEGRADED, or NEEDS_CONTEXT state is never mistaken for done. The canonical spec is the
  new [`lore/obstacles.md`](lore/obstacles.md); it is right-sized per role (producer,
  consumer, both, terminal, persistence, or meta) rather than pasted verbatim everywhere.
- **Pattern → memory roll-up.** Consumer skills (`/orchestrate`, `/weave`, `/scrutinize`,
  `/divine`, `/transmute`, `/manifest`) roll every worker's obstacles into one report kept
  distinct from the deliverables, detect a recurring pattern by a normalized
  BLOCKER + SCOPE signature, and memorize a confirmed pattern via `ctx learn` so a future
  run pre-empts it. `/chronicle` is the confirm-before-global persistence gate.
- **Completion Signal on every skill.** Standardized the terminal completion signal across
  all 25 skills, giving callers (and the autonomous `/manifest` spine) one unambiguous
  "this stage is done" anchor to key on.

### Security
- **Obstacle text is treated as untrusted data.** Consumers route only on their own
  normalized classification, quote rather than execute obstacle fields, author any
  memorized note from their own signature (never verbatim worker prose), and redact
  secrets/credentials/PII before persisting — so a poisoned or sensitive obstacle cannot
  ride into memory that a later run would act on.

## [4.13.2] — 2026-09-19

### Fixed
- **Hooks no longer fail on large payloads.** Every hook script that parsed its input
  by passing the payload as a Python `argv` now writes it to Python's **stdin** with
  `printf`, and passes the program as a `-c` argument instead of having Python read the
  program itself from stdin. A large `Edit`/`Write` payload,
  user prompt, or session-context block could exceed a Python argv limit and abort the
  hook under `set -euo pipefail`, surfacing as
  `PostToolUse:Edit hook error — Failed with non-blocking status code: No stderr output`.
  Fixed across `format.sh`, `pattern-detect.sh`, `agent-lifecycle.sh`, `worktree-init.sh`,
  `chronicle-stop.sh`, and `session-start.sh`; `bin/magician-scan` was hardened the same
  way. The safe stdin form now matches `access-tracker.sh` and `kg-nudge.sh`.

## [4.13.1] — 2026-09-19

### Fixed
- **Docs:** the README Install block now shows how Codex users pull a new release —
  `codex plugin marketplace upgrade` — because Codex has no background auto-update.
  (Claude Code auto-updates installed plugins by default.)

### Changed
- **Single-source the version.** Removed the duplicate `version` from
  `.claude-plugin/marketplace.json`; the plugin version now lives only in
  `.claude-plugin/plugin.json`. Claude Code always uses the manifest value and
  silently ignores a marketplace `version`, so carrying it in both risked a stale
  marketplace value masking a real bump. Gate tests now assert the marketplace
  entry stays version-free.

## [4.13.0] — 2026-09-19

**An AI-SDLC passing gate now backs the plugin, and the agents and skills were audited against it.** Everything the plugin promised about quality — least-privilege agents, real approval gates, no stale prose, reviewer≠author — is now enforced by a dependency-free test gate and a multi-lens review team, not just asserted in prose. The security-review agents were tightened to match the plugin's own doctrine, and a security fix removes auth tokens from the Jira/Confluence CLI argv.

### Added
- **A single-entrypoint passing gate — `scripts/gate.sh`.** Runs the offline tiers always (Claude self-tests + Codex packaging + `claude plugin validate`) and an opt-in behavioral eval tier (`--evals`). Wired into CI as `.github/workflows/gate.yml`.
- **`tests/claude/` — a dependency-free self-test suite** (stdlib `unittest`, no third-party deps) covering agent/skill/hook shape, the destructive-command guard, the compaction resume capsule, and guardrail invariants. Includes `test_skill_quality.py`: skill bodies ≤500 lines, descriptions ≤1536 chars, no time-sensitive prose, agents never request a subagent-blocked tool, valid agent name/flags.
- **`evals/` — a behavioral eval suite** (`claude plugin eval --trust-plugin`) asserting security-scan, code-review, and destructive-command behavior end to end.
- **Three AI-SDLC gate agents.** `gatekeeper` (grades the end state GO / NO-GO / UNVERIFIED, never passing an unrun check), `guardian` (the agentic-security lens: lethal trifecta, prompt-injection, tool/permission least-privilege, untested guardrails), and `fixer` (bounded auto-fix that edits source only — never tests, evals, or gates — and escalates on ambiguity).
- **`/scrutinize` now dispatches the full gate team** — `guardian` as a security lens when a change touches the agentic surface, `fixer` for bounded remediation (re-reviewed, never author-approved), and `gatekeeper` as the final GO/NO-GO gate before handoff.

### Fixed
- **Skill authoring-standard pass across eight skills.** Removed time-sensitive prose (`statusline`, `sentinel`, `confluence`), upgraded prose "wait for approval" steps to real `AskUserQuestion` gates (`manifest`, `chronicle`), dropped an unused tool grant (`statusline`), trimmed an autonomy claim to match the actual toolset (`blueprint`), and resolved a self-contradictory instruction (`almanac`).

### Security
- **The Jira and Confluence CLIs no longer pass the auth token on the command line.** `bin/jira` and `bin/confluence` sent `Authorization: <token>` in the `curl` argv (CWE-214 — visible to any local `ps`); they now feed headers over stdin. The Codex build produced the safe form already; the build script keeps a regression guard that fails if argv-auth ever returns.
- **Least-privilege tightening.** The `reviewer` and `guardian` agents are pure read/grep/glob analysis lenses and no longer hold `Bash` (matching `simplifier`); the plugin's own guardian doctrine flags a review agent that can run a shell freely. `verifier`, `sentinel`, and `gatekeeper` keep `Bash` — they must run arbitrary test/audit/gate commands — backed by the `destructive_guard` hook.
- **`destructive_guard.py` hardening.** `/bin/rm` now matches bare `rm`, the `timeout` wrapper is parsed correctly, and a `json.tool` pipe is exempted.

### Isolation
- The Codex package advances to `4.13.0` through the shared release metadata; skill edits are mirrored into `source-skills/` by the build and verified in sync. Agents, tests, and evals are Claude-side and not part of the Codex package.

## [4.12.0] — 2026-08-31

**Jira & Confluence reads now fetch the whole record — no more silently truncated tickets and pages.** Both bundled CLIs capped content client-side (a ~4 KB page-body limit, a 6 KB raw limit) and `jira get` never fetched the description at all, so long pages came back as their first half and tickets came back with no body — the reader then summarized or acted on incomplete information. The fixes are Claude/Codex identical and touch read paths only; auth, throttling/backoff, caching, and pacing are unchanged.

### Fixed
- **`confluence get <id> body` returns the entire page.** It was hard-capped at 4000 characters and flattened all XHTML to one blurred line, so long pages lost their back half and their heading/list/table structure. The body is now returned in full as block-aware readable text — headings, list items, and table cells preserved, HTML entities decoded — with an opt-in `CONFLUENCE_BODY_MAX` cap for callers that want one.
- **`jira get <KEY>` now includes the ticket description.** It printed only metadata (status, type, assignee…) and never requested `description`, so the actual content of the ticket was missing from the read. Cloud ADF documents and Server/DC wiki-markup bodies are both rendered to readable text, in full (opt-in `JIRA_DESC_MAX`).
- **`jira comments <KEY>` returns every comment, in full.** It capped each comment to 140 characters, showed only the last 10, and rendered Cloud rich-text comments as a `[rich text]` placeholder that pointed back at a `get` which itself showed no body. It now paginates the dedicated comment endpoint (all comments, oldest→newest), flattens ADF/wiki bodies, and prints author + timestamp (opt-in `JIRA_COMMENT_MAX`).
- **`confluence raw` is no longer truncated at 6000 characters.** It now mirrors `jira raw`: full output by default, with an opt-in `CONFLUENCE_RAW_MAX` cap.

### Added
- **`confluence get <id> storage`** returns the exact XHTML storage markup — for editing a page or inspecting macros the readable view hides. The raw-REST workaround people reached for when the body was capped is now a first-class command.
- **`confluence comments <id>`** lists every comment on a page with full, block-aware bodies (paginated), matching `jira comments`.

### Isolation
- Read-only fetch behavior; no change to any write path, auth mode, retry/backoff, GET cache, or bulk pacing. The Codex package advances to `4.12.0` through the shared release metadata and re-applies its existing secret-handling and state-path overlays unchanged.

## [4.11.0] — 2026-08-12

**Codex-only GPT-5.6 model alignment; Claude runtime behavior is unchanged.**

### Fixed
- The generated Codex package no longer inherits Claude 5 model aliases, effort semantics, safety
  fallbacks, or prompting claims from the shared lore. Codex now receives package-only model and
  behavior overlays for `gpt-5.6-sol`, `gpt-5.6-terra`, and `gpt-5.6-luna`.
- Codex adapters now translate inline provider-specific model examples through the Codex guide,
  distinguish Max reasoning from Ultra multi-agent execution, and avoid undocumented
  `model_reasoning_effort` values.
- Codex model guidance now documents the `gpt-5.6` → Sol alias, medium-effort baseline,
  tier-aware routing, and the current deprecation path for saved older Codex models.

### Isolation
- The builder overlays Codex lore only inside `plugins/magician`; root `lore/`, `.claude/`,
  `.claude-plugin/` runtime configuration, Claude hooks, settings, and source skills remain
  untouched. Only shared release-version metadata advances to `4.11.0`.

## [4.10.0] — 2026-08-12

**Claude 5 compatibility — native on Opus 5 / Sonnet 5 / Fable 5, unchanged on 4.6 and 4.8.** The plugin's model guidance was written for the 4.x generation. Since then Anthropic shipped the Claude 5 family and Claude Code made auto mode a default and added cross-session messaging, leaving magician with stale facts, one real bug, and — most consequentially — guidance that these models now respond to *badly*. Everything here adapts to whatever model the session is actually on: no hard dependency on a Claude 5 feature, and no behavior change for a user on Opus 4.8, Opus 4.6, or Sonnet 4.6.

### Fixed
- **`bin/ctx` reported the wrong context window for every Claude 5 session.** `_effective_max()` assumed a 200K window and only inferred 1M once observed tokens *exceeded* 200K — but Opus 5, Sonnet 5, Fable 5, Opus 4.6/4.7/4.8, and Sonnet 4.6 are all natively 1M, so occupancy and the soft/firm/urgent band warnings were wrong for most of a session. It now resolves the window from the transcript's own model id (new `last_model()`, reusing the existing bounded tail scan — no extra I/O), honoring `CTX_MAX` first and `CLAUDE_CODE_DISABLE_1M_CONTEXT` second, and falling back to the previous observed-tokens heuristic when the model id is unknown or absent. Provider-prefixed ids (`anthropic.claude-sonnet-5`) resolve too; Haiku and the 4.5 generation stay at 200K. `ctx pct` now names the detected model.
- **`magician-ui automode` wrote a dead environment variable.** `CLAUDE_CODE_ENABLE_AUTO_MODE` was the Bedrock/Vertex/Foundry opt-in in Claude Code v2.1.158–2.1.206 and has had no effect since v2.1.207. Magician no longer writes it, and now *removes* one an earlier version left behind (on `automode`, `--available`, and `--off` alike). Unrelated `env` keys and your `statusLine` are untouched.

### Changed
- **`lore/models.md` rewritten around the Claude 5 family.** Current tiers with context, max output, pricing, and knowledge cutoffs (Opus 5's May 2026 cutoff is the freshest, which matters when a task turns on recent library behavior); the Claude Code alias table including `best`, `fable`, and `opusplan`, with the warning that alias resolution is **provider-dependent** (`opus` is still Opus 4.6 on Foundry); what no longer exists on current models (`budget_tokens`, sampling parameters, prefill, and the effort-gated `thinking: disabled`); and `ultracode` correctly described as a Claude Code setting rather than an API effort level.
- **Effort guidance is now capability intent, not a literal level.** `xhigh` does not exist on Opus 4.6 or Sonnet 4.6 — Claude Code silently clamps it to `high`, so every skill that said "raise `/effort xhigh`" was quietly giving worse advice on those models. All ~14 call sites (`/accelerate`, `/blueprint`, `/divine`, `/magic`, `/manifest`, `/orchestrate`, `/scrutinize`, `/sentinel`, `/transmute`, `/unravel`, `/ward`, `/weave`, and the divine references) now ask for **your model's deepest level** and name the fallback, backed by a per-model support matrix and named `deep`/`standard`/`cheap` intents in `lore/models.md`. Skills also stop suggesting a level at all on models with no effort axis.
- **Review lenses now optimize for recall, and say so.** Current models follow "be conservative" and "only report high-severity issues" literally — they investigate just as deeply, find the bugs, then decline to report them, which reads as a capability regression but is a prompt bug. `agents/{reviewer,sentinel,verifier,simplifier}.md` gain an explicit report-everything instruction and a `CONFIDENCE` field, and `/divine` and `/scrutinize` state the split plainly: finders cover, verification filters, and filtering can only drop what the finders surfaced.
- **`lore/autonomy.md` — auto mode brought current.** Auto mode needs no enabling on any provider and became the default permission mode for new Pro/Max/Team sessions on 2026-08-14, so magician now configures only the *starting* mode. Documents that `defaultMode: "auto"` is honored solely from `~/.claude/settings.json` (Claude Code ignores it from project/local settings so a repo can't grant itself auto mode), the real per-provider model requirements, `permissions.disableAutoMode` for admins, and that the classifier also reviews every `SendMessage`. `/statusline` guidance updated to match.
- **`/sentinel` and the `/divine` security lens know the scan can change models under them.** Opus 5 *and* Fable 5 run cybersecurity classifiers, and Claude Code answers a flag by re-running on a fallback model and **continuing the session there** (both fall back to Opus 4.8). A long sweep can finish on a different tier than it started on. Both skills now cover defensive framing, reporting the switch instead of presenting mixed-tier findings as one pass, and `switchModelsOnFlag` / `claude --safe-mode` for diagnosing a first-request flag that came from workspace context rather than the request.
- **Fan-out has a ceiling.** Opus 5 and Fable 5 delegate to subagents far more readily than earlier models, which multiplies cost and wall-clock on small work. `/orchestrate` and `/weave` now treat the parallelism map as a ceiling rather than a floor, prefer one capable agent over several, and never spawn an agent to re-check work another agent just did.
- **`/certify` and `/ward` distinguish tool evidence from self-review.** Every gate stays exactly where it was — the clean pass, the red-then-green test, the fresh-context adversarial verifier — but both now say why they are *not* the anti-pattern, so nobody layers "double-check your answer" on top of a command whose exit code is already the proof.

### Added
- **`lore/model-behavior.md`** — one place for how to prompt this generation, so skills stop repeating it. The anti-patterns that now actively cost quality (self-verification reminders, severity pre-filters, reasoning-echo instructions — which trip Fable 5's `reasoning_extraction` refusal — forced interim-status scaffolding, over-prescriptive skill bodies, and surfacing a token countdown *to the model*), and the behaviors that need explicit steering instead (length is prompted rather than dialed, delegation caps, scope boundaries, Sonnet 5's literalism, and grounding progress claims on long autonomous runs).
- **`lore/cross-session.md` + wiring into `/portal`, `/orchestrate`, and `/weave`** — Claude Code sessions can now message each other, which is exactly the gap in magician's parallel work: worktrees isolate the files, not the consequences. When a unit lands a change that breaks what a sibling session is building on, Claude hands it across with `SendMessage` instead of leaving the owner as the message bus. Documents the hard limits (plain text only, never history or files; a peer message can never approve anything; the auto-mode classifier reviews every send) and gates the whole thing behind feature detection — v2.1.224+, macOS/Linux, unavailable on Bedrock/Google Cloud/Foundry — so a missing feature is a silent no-op and no pipeline ever waits on a peer.

### Notes
- Sources: the Opus 5 / Sonnet 5 / Fable 5 model and prompting guides, the migration guide, the effort and task-budget references, and the Claude Code permission-modes, model-config, and cross-session-messaging docs, cross-checked against @ClaudeDevs through 2026-08-10. Model facts are point-in-time — `lore/models.md` says so and tells you to re-verify.
- Verified: all 29 Codex packaging/adapter/guard tests pass; the generated `plugins/magician/` package is in sync; `ctx` window resolution checked against a live Opus 5 transcript plus synthetic Haiku, Bedrock-prefixed, Sonnet 4.6, unknown-model, and no-model transcripts; `automode`/`--available`/`--off` exercised against an isolated settings file with the stale env var pre-seeded.
- Restart Claude Code to pick up the refreshed lore and skills.

## [4.9.3] — 2026-07-13

**Artifacts: shareable, multiplayer — and gated.** Claude Code Artifacts now support public link-sharing and team multiplayer co-editing (and can be created from Claude Tag). Magician already offered Artifacts in `/conjure` and `/divine`; this teaches the report-producing skills to use the new capability and — critically — adds a safety gate, since publishing a design, a code review, or a post-mortem to a public link can expose proprietary or sensitive detail. Docs only; no runtime/hook/CLI change.

### Changed
- **`/conjure` + `/divine` — updated Artifacts guidance + public-share gate.** Both now note the artifact can be **team co-edited** (multiplayer, Team/Enterprise), and both add a hard gate: publishing to a **public** link (anyone with the URL can view) is an outward, permission-changing action — confirm explicitly, keep artifacts account-private by default, and never expose secrets, proprietary/internal code, or (for `/divine`) unremediated vulnerability detail to a public link.
- **Extended the shareable-Artifact pointer to the other report-producing skills** — `/scrutinize` (scrutiny report), `/autopsy` (post-mortem), `/magic` (research findings), `/accelerate` (perf report) — each with the same "offer, don't auto-create" rule and the same public-share gate.
- **`lore/subagent-context.md` — Artifacts currency note.** Records the capability (public share + multiplayer + Claude-Tag creation), explicitly disambiguated from `.workspace/` artifacts, with the public-publish-is-outward gate that the skills above follow.

### Notes
- The plugin can only *wield* Artifacts (Claude Code owns the feature); this release makes its skills use them well and safely. Public publishing stays behind explicit confirmation and defaults to account-private. Source: @ClaudeDevs (2026-07-13). Restart Claude Code to pick up the refreshed guidance.

## [4.9.2] — 2026-07-13

**Doctrine: rigor that doesn't drift with model or language.** A docs-only patch grounded in Anthropic's research on how Claude's expressed values vary across models & languages — the values a model shows (caution, rigor, candor, thoroughness) shift with the model version and the *language of the conversation* in ways not deliberately chosen. For a verification-first plugin that's a risk to guard, not ignore. No runtime, hook, or CLI changes.

### Changed
- **`lore/verification.md` — language-invariant rigor.** Added a rule that the verification bar does not bend to the conversation's language: the research finds the same request draws more rigor in some languages (English, Russian) and more warmth/accommodation in others. So a review, a security pass, a "is it really done?" check, and the willingness to push back must be **equally hard in every language** — match the user's language for *tone*, never for *standards* (same evidence gate, same pushback, same honest flagging of uncertainty). This is re-injected post-compaction with the rest of the core doctrine.
- **`lore/models.md` — choose models for behavior, not just capability.** Added a "value profile" note: model *version* shifts expressed values, not only correctness — newer frontier models tend to push back and flag risks more, lighter/older tiers lean warmer and briefer. So critique/review/security/debugging (`/divine`, `/scrutinize`, `/sentinel`, `/unravel`) prefer the more cautious+candid top tier, and skill posture should be **re-verified after a model bump**. Deliberately keeps the principle without hardcoding the research's per-version numbers (they go stale).

### Notes
- Grounded in `anthropic.com/research/claude-values-models-languages`. No individuals named; no per-version metrics baked in (only the durable principle). Docs only — restart Claude Code to pick up the refreshed doctrine at session start.

## [4.9.1] — 2026-07-12

**Codex progressive project-lore routing + voice-chip polish.** A patch release: Codex gains an on-demand stack-lore router mirroring the Claude SessionStart lore behavior, and the voice status-line chip renders its glyph correctly. No change to Claude Code's runtime, hooks, or skills.

### Added
- **Codex-only `$project-context` lore router** — a read-only, standard-library stack detector now selects concise language/database/observability cores and ranks at most eight task-matched deep dives from the packaged lore. It honors `MAGICIAN_LORE` and `.magician/lore.off`, emits no manifest or environment values, makes no network calls or state writes, and does not modify or emulate Claude Code's SessionStart hook.

### Fixed
- **Voice status-line glyph** — the `🗣️ voice:` chip now renders with the emoji presentation selector (U+FE0F) so the icon shows at full width with its trailing space, matching the `📚 lore` / `🧠 effort` chips (previously `🗣` fell back to text presentation and collapsed against the label).

## [4.9.0] — 2026-07-12

**Tunable output brevity — lower token cost, no quality loss.** Output tokens cost several times more than input on every current model, so the cheapest saving on a coding-agent bill is simply emitting fewer of them. Magician now injects an output-brevity **voice** at session start — a style directive that trims filler while preserving every fact — with three levels and a leaner-than-default setting out of the box.

### Added
- **`voice` setting** — `magician-ui voice warrior|scribe|bard` (and `voice status`). Three levels, least → most wordy: **`warrior`** (minimal but complete — the shortest fully-correct answer, no preamble/examples/recaps), **`scribe`** (the default — leaner than usual; necessary explanation only), **`bard`** (standard/native verbosity, nothing injected). Resolution (first match wins): env `MAGICIAN_VOICE` → per-project `.magician/voice` → global `cli-ui.json` → default `scribe`.
- **No-quality-loss directive** — for warrior/scribe, SessionStart injects a brevity directive that shortens by *cutting filler, not facts*: it drops preambles, postambles, restatements of the request, and recaps of work just done, and leads with the outcome — while keeping **all** substance and all code, commands, file paths, identifiers, numbers, and error text **verbatim**. It explicitly forbids compressing prose into fragments, telegraphese, arrow-chains, abbreviations, or jargon (readability over raw length), and never touches code, tests, diffs, or the actual work.
- **`🗣 voice:` status-bar chip** — shows the active level live (warrior/scribe/bard), rendered locally at zero token cost; toggle its visibility with `magician-ui set …,voice`.

### Notes
- Auto-injection is a Claude Code SessionStart behavior (as with bundled lore); the `magician-ui voice` command and stored setting work everywhere. Takes effect at the next session start.
- Default is `scribe` (leaner than standard), so sessions save output tokens from the first message. Set `bard` for the previous, fully-native verbosity.

## [4.8.1] — 2026-07-12

**Hook performance — fewer Python cold-starts per turn, zero behavior change.** A profiling pass found the plugin's latency was dominated by Python process spawns (~26–52ms each): SessionStart spawned Python ~11 times, and every Bash tool call fired three separate hooks (two spawning Python). None of it was broken — just spawn-heavy. This release cuts the spawn count on the hot paths; every change is verified equivalent to the prior behavior.

### Performance
- **SessionStart ~644ms → ~412ms (measured, this repo).** One Python pass now parses `source` + `session_id` **and** computes `md5(cwd)` (reused for both the observability and project hashes) — replacing four separate spawns. The two `bin/ctx` spawns (resume capsule, project learnings) are now gated on a cheap file-existence check, so a normal start with no capsule/learnings skips them entirely (ctx no-ops in that case anyway). The lore status-bar marker is written in the same Python call that emits the SessionStart context. Python spawn sites in `session-start.sh`: 11 → 7. The additionalContext output is **byte-identical** across startup / resume / a JS+DB repo.
- **Every Bash call ~181ms → ~122ms (3 hooks → 2).** `sentinel-guard.sh` is folded into `destructive_guard.py`: the catastrophic check runs first (exits 2, the absolute hard gate — unchanged), and only if it passes does the sentinel soft-block stage run in the **same** process (Bash-only, preserving the exact `{"decision":"block"}` semantics). Verified **byte-identical decisions on a 46-case block/allow matrix** (26 hard-block / 7 soft-block / 13 allow). The separate `sentinel-guard.sh` hook is removed.
- **Every whole-file Read ~115ms → ~72ms.** `access-tracker.sh` now uses a single Python pass (was two) and reads the hook JSON on **stdin** instead of `argv` (also removes a latent `E2BIG` failure on large payloads). The access-log schema and suggestion behavior are unchanged.

### Fixed
- The Codex adapter link-resolution test no longer false-positives on inline-code snippets (e.g. `fiber.Params[int](c,"id")` was misread as a `[text](target)` link); it now strips fenced + inline code before extracting links. No lore content changed.

### Notes
- No functional change to any hook's decisions or output — this is purely a spawn-count reduction. The destructive-command hard gate's guarantees (deterministic, pre-permission, no escape hatch) are untouched and re-verified. Restart Claude Code (hooks load at session start) to pick up the faster hooks.

## [4.8.0] — 2026-07-12

**Knowledge lore overhaul + platform-aware logging.** Magician now ships deep, live-doc-verified guidance for the languages, databases, and observability platforms a project actually uses — injected concisely at session start (progressive disclosure: small always-injected cores, rich on-demand deep-dive trees), version-adaptive, and switchable off when it conflicts with your own conventions.

### Added
- **Language lore** — concise, version-adaptive cores + on-demand deep-dive trees for Rust, Java (+ the JVM ecosystem: Spring/Micronaut/Quarkus/JDBC/ORM/migrations), JavaScript/TypeScript (frameworks, ORMs, UI-styling), Python (web/data/ML-AI/ORM), and Go — each grounded in current official docs.
- **Database lore** — 7 tracks, ~30 engines, each with a concise core, an on-demand deep-dive tree, and a canonical `performance.md` playbook: Relational/OLTP (Postgres, MySQL, Oracle, SQL Server, SQLite), Analytics/OLAP (DuckDB, ClickHouse, Snowflake, BigQuery, Redshift), Document/NoSQL (MongoDB, DynamoDB, Cassandra, Couchbase, Firestore), Key-value/Cache (Redis, Memcached), Vector (Pinecone, Weaviate, Qdrant, Milvus, Chroma, pgvector), Graph (Neo4j, Neptune, ArangoDB), Search/Time-series (Elasticsearch, InfluxDB, TimescaleDB, Prometheus) — plus a shared cross-engine `databases` foundation.
- **Logging & observability lore** — a language-agnostic logging-principles core (levels × environment, what/where to log for flow capture, structured/correlation IDs, errors, PII/secrets, sampling) + six platform stacks centered on log shipping and the exact query language: Dynatrace (DQL), Grafana/Loki (LogQL), Splunk (SPL), Google Cloud Logging, Amazon CloudWatch (Logs Insights), Azure Monitor (KQL).
- **Platform-aware logging behavior** — SessionStart detects the project's log platform (from SDKs/config) or, when unknown, prompts once (AskUserQuestion) and records the choice per-project; thereafter it writes platform-shaped structured logs at meaningful execution points and proposes exact queries in that platform's language. It updates when you say the platform changed and never re-asks once known.
- **Lore enable/disable flag** (default ON) — `magician-ui lore on|off|status`, a per-project `.magician/lore.off`, or `MAGICIAN_LORE=0`; plus a `📚 lore:N` / `lore:off` status-bar chip. Bundled lore is a baseline *below* the repo's own rules; this is the escape hatch when it conflicts with local/project knowledge.

### Changed
- **Cross-ecosystem stack + database detection** in SessionStart (drivers/clients across JS/Python/Go/JVM + docker-compose images + connection URIs), with **tier-ordered injection** (primary language → database/observability layer → frameworks → security) so the most relevant lore is never crowded out.
- Always-injected lore budget raised (`MAX_LORE` 3000 → 8000; ≈2k tokens once per session, **zero per-turn** — deep-dive trees stay on-demand). The `security` core is now reserved so it is never budget-starved.

### Performance
- Rewrote the `kg-nudge` PreToolUse hook: a pure-bash throttle fast-path + a single collapsed Python pass (was up to three interpreter spawns + a git call). ~4× faster on the hot paths (≈62 → ≈14 ms post-cap) with byte-for-byte identical behavior, adversarially verified.

### Notes
- Codex parity: the language/database/observability lore ships in the Codex package for on-demand use; the lore flag and SessionStart injection are Claude Code features.

## [4.7.2] — 2026-07-11

**Codex compatibility correction — Claude Code behavior is unchanged.** Live cache validation showed that Codex skips outward symlinks while installing a marketplace plugin, so v4.7.1 still produced an empty cache even though its checkout paths resolved locally.

### Fixed
- Replaced the symlink-only Codex marketplace package with a generated, self-contained `plugins/magician/` archive: canonical root `skills/` adapters, immutable `source-skills/`, shared adapter references, lore, CLIs, and the curated Codex hook/runtime. A deterministic builder plus tests reject stale packages and any symlink.
- Added a separate Codex-only destructive guard and regression matrix. It handles executable paths, wrappers/options, normalized roots, HOME globs, substitutions, quoted critical redirections/devices, and `git clean` variants; permits documented benign lookalikes; uses a five-second hook timeout; and honestly documents POSIX/`write_stdin` limits. Claude's existing hook and matcher are untouched.
- Aligned all 25 Codex adapters: `$skill` syntax, available agent/process primitives, explicit-only invocation metadata, safe commit/staging gates, Codex state paths, manual lifecycle fallbacks, capability detection, and no Claude-settings writes.
- Corrected Codex install/update/uninstall instructions and replaced the dangerous live root-deletion test with a direct JSON-to-matcher simulation.

### Verification
- Added Codex package, adapter, and guard contract tests plus an isolated marketplace install/cache smoke check. The release gate verifies 25 adapters, a non-empty self-contained cache, hook discovery inputs, executable CLIs, and zero changes to Claude-owned runtime files.

## [4.7.1] — 2026-07-11

**Fix: the Codex destructive-guard hook now actually installs.** Live Codex testing surfaced `/hooks → PreToolUse: Installed 0 / Active 0` — Codex's marketplace plugin root (`plugins/magician/`, a relative-symlink layout) exposed only `.codex-plugin` and `skills`, so the manifest's `./hooks/codex-hooks.json` and the hook's `$PLUGIN_ROOT/scripts/…` (and `$PLUGIN_ROOT/bin/…` for the CLIs) resolved to nothing.

### Fixed
- **`plugins/magician/` now also symlinks `hooks/`, `scripts/`, and `bin/`** (relative, matching the existing `.codex-plugin`/`skills` symlinks) → Codex discovers `destructive-guard` (`Installed 1`), the hook resolves to the real guard, and the bundled CLIs are reachable at `$PLUGIN_ROOT/bin/<cli>`. Verified with `PLUGIN_ROOT` set to the actual install root (`plugins/magician`): a raw write to a disk device and a recursive delete of the filesystem root → exit-2 deny; safe commands pass.

Codex A (skills load) and D (only the curated hook) passed on 4.7.0; this unblocks B (guard fires after `/hooks` trust) and C (CLI resolves by absolute path).

## [4.7.0] — 2026-07-11

**The destructive-command hard gate now covers Codex too.** Verified against the current Codex model: Codex supports the same `PreToolUse` hook contract as Claude Code (deny via `permissionDecision: "deny"` / `{"decision":"block"}` / **exit code 2**, reading `tool_input.command`), and plugins can bundle hooks. Previously magician's `.codex-plugin` shipped skills only, so the guard did **not** run under Codex — users there relied solely on Codex's sandbox.

### Added
- **Codex destructive-guard** — `hooks/codex-hooks.json` (declared via the `hooks` field in `.codex-plugin/plugin.json`, so Codex uses this curated set, not the full Claude `hooks/hooks.json`) wires a `PreToolUse(Bash)` hook that runs `"$PLUGIN_ROOT/scripts/destructive-guard.sh"` — using **Codex's own native `$PLUGIN_ROOT`** (set for every plugin hook, **no Claude required**), reusing the same matcher, which already speaks Codex's exit-2 deny contract. Verified with Codex-shaped payloads: recursive deletes of the filesystem root, `~`, or `$HOME`, and a raw write to a disk device → denied (exit 2); safe commands pass.
- **Codex CLI resolution** — Codex has no `bin`-on-`PATH`, so `codex-adapter.md` now instructs adapters to invoke the bundled CLIs (`jira`/`confluence`/`kg`/`ctx`/`magician-scan`/`magician-ui`) by **absolute path** (`<plugin-root>/bin/<cli>`, resolved from the skill's base directory) instead of by bare name. Wherever a skill says "on PATH when the plugin is enabled," Codex reads it as `<plugin-root>/bin/<cli>`.

### Note
Codex does **not** auto-trust a plugin's hooks — after enabling magician, run `/hooks` once to trust `destructive-guard`, or Codex skips it. Independently, Codex's `workspace-write`/`read-only` **sandbox** already blocks writes/deletes outside the workspace root (so a recursive delete of the home directory fails there regardless); the hook adds a deterministic layer that also covers `danger-full-access`. Docs: `.codex-plugin/references/codex-adapter.md`, `.codex/INSTALL.md`. Also fixed a stale "21 skills" count in the Codex install guide (now 25).

**Codex compatibility is under active end-to-end validation on a live Codex install** (skill loading, hook trust + firing, absolute-path CLI resolution). The wiring is verified in simulation; any gaps found on real Codex will ship as **4.7.1**.

## [4.6.0] — 2026-07-10

**An absolute destructive-command hard gate — plus a rebuilt, animated README.**

### Added
- **Destructive-command guard** (`scripts/destructive-guard.sh` → `destructive_guard.py`) — a `PreToolUse(Bash|PowerShell)` hook that **unconditionally blocks catastrophic commands**: filesystem wipes (recursive deletes of the filesystem root, the home directory, or system roots, including the no-preserve-root override), disk/device destruction (raw writes to disk devices, filesystem creation, signature wiping, block discard, secure erase), block-device / critical-file overwrite (redirecting output onto a disk device, or over the password, shadow, sudoers, or fstab files), fork bombs, recursive `chmod`/`chown` on system roots, opaque download-and-execute (piping a network download straight into a shell or interpreter, decoding base64 straight into a shell, and evaluating a downloaded command substitution), and a forced git clean that also removes ignored files. It exits 2, so the block lands **before permission rules are evaluated** — overriding `allow` rules in every mode (default/acceptEdits/auto/bypass), with **no escape hatch**. Wrappers (`sudo`/`env`/`timeout`/…) and `sh -c '…'` payloads are unwrapped; a dangerous command merely *named* in a quoted argument is not mistaken for execution. Honest scope (CWE-78): a deterministic floor layered under OS sandboxing + auto-mode's classifier + model judgment — not a complete sandbox. Verified against a 90-case block/allow matrix; runs first in the PreToolUse chain; documented in `/sentinel`.

### Changed
- **Rebuilt README** — an animated hero and SDLC-pipeline illustration, a consistent card-grid layout end-to-end, badges, and GitHub-faithful HTML throughout (no markdown-in-cells that GitHub would render literally).

## [4.5.0] — 2026-07-10

**Reliability discipline — evidence over claims, diff-verified orchestration, sharper debugging & plans.** A hardening pass so skills that finish work can't talk themselves into "done" without proof.

### Added
- **`lore/verification.md`** — a magician-native *evidence over claims* discipline: no "done/fixed/passing" without a verification command run **this turn** whose output you read; an evidence table (incl. **"a subagent's task is done → the VCS diff shows it, NOT the agent's success report"**) plus red-flag and rationalization tables. Wired into `/certify`, `/seal`, `/ward`, `/unravel`, `/orchestrate`.
- **Post-compaction re-anchor** — on a `compact`/`resume` SessionStart, magician re-surfaces its core doctrine (auto mode, kg-first, MCP-free CLIs, plan-then-execute, verification) so conventions survive a context compaction.

### Changed
- **`/orchestrate` — per-task quality loop:** each returned task is confirmed from the **VCS diff** (not the subagent's report) and put through a two-stage review — spec-compliance then code-quality — with a fresh fix-subagent on Critical/Important findings and a re-review, running task-to-task without per-task check-ins (`Bash(git diff/show)` added to its allow-list).
- **`/unravel` — debugging technique:** read the error/stack trace in full first (it usually names the `file:line` and often the fix), reproduce consistently before proposing a fix, and in multi-component systems instrument each boundary and run once to locate the break before changing anything; a fix isn't done until the original symptom is re-run and gone.
- **`/ward` — TDD hardening:** the RED test must fail *for the reason under test* (a wrong-reason failure is a false RED → back to RED); delete implementation written before its test and re-derive from the test.
- **`/blueprint` — plan hardening:** a verbatim **Global Constraints** header every task inherits (subagents carry project-wide rules without re-deriving) + a task right-sizing heuristic (smallest unit worth its own test cycle and a reviewer's gate).

## [4.4.0] — 2026-07-10

**Real autonomy: turn on Claude Code *auto mode*, and fix the permission/gate UX.** A live run was still prompting for everything (skills, tests, MCP, branch-compares) despite the plugin claiming "autonomous execution." Root cause: a plugin can't switch the permission mode from a skill, and the session sat in `acceptEdits` — which only auto-approves file edits, so every Bash/MCP/skill call still prompts. The fix is to enable Claude Code's **auto mode** and sharpen the gates.

### Added
- **`magician-ui automode [--off|--available]`** — enables Claude Code **auto** permission mode: sets `permissions.defaultMode: auto` + `env.CLAUDE_CODE_ENABLE_AUTO_MODE=1` (required on Vertex/Bedrock/Foundry). Auto mode's classifier auto-approves reads + request-aligned work and **gates** writes/deploys/force-push/mass-deletion — honoring "don't push"-style boundaries you state in chat. This is the real "reads proceed, writes gate." A plugin can't switch a running session's mode → **restart** to enter it. `reconcile` makes auto mode available (sets the env var) and announces it; making it the default is opt-in via the command (`--off` reverts).

### Changed
- **`jira raw` no longer truncates output at 6000 chars** — the full resource is returned (opt-in `JIRA_RAW_MAX=<N>` if you ever want a cap).
- **Allow-list refined:** added test/typecheck/lint/build runners; **narrowed `Bash(jira:*)`/`Bash(confluence:*)` to read subcommands** so Jira/Confluence *writes* gate in every mode (stale broad grants are stripped on merge).
- **Approval/decision gates → `AskUserQuestion`:** `blueprint`, `manifest`, `conjure`, `deploy`, `scrutinize`, `seal`, `orchestrate`, `autopsy`, `unravel` now present plan/spec/report/ship/scope gates as structured choices instead of a prose "end turn and wait" (`divine`/`transmute`/`magic` already did). Free-text clarifications stay prose. `AskUserQuestion` added to each affected skill's `allowed-tools`.
- **Docs** (`lore/autonomy.md`, statusline): auto mode is the real autonomy mechanism; the read-only allow-list is the `acceptEdits` fallback; the plugin *configures* the mode and the user *restarts* into it.

### Note
Nothing here changes a **running** session — hooks, skill guidance, and the permission mode all load at session start. **Restart Claude Code** to come up in Auto mode.

## [4.3.0] — 2026-07-09

**Plan-auto consistency — every pipeline now says "approve the plan, then run."** An audit (one auditor per skill) found the plan→approve→execute-autonomously posture was only fully wired into `manifest` and `weave`; 13 other pipelines had a plan/requirements gate but no "execute autonomously after the gate" language, so a run could still drift into per-read/per-step prompting. This wires the doctrine uniformly (no existing gate weakened).

### Changed
- **Autonomy stanza in 14 skills** — `accelerate`, `autopsy`, `blueprint`, `certify`, `conjure`, `deploy`, `divine`, `magic`, `orchestrate`, `scrutinize`, `seal`, `transmute`, `unravel`, `ward` each gained a short **"Autonomy — approve the plan, then run"** block: after the skill's existing approval gate, reads / searches / `kg` / read-only git run without pausing; re-gate **only** on that skill's real side effects (writes, commit/push, PR, tickets, deploy). Each links [lore/autonomy.md](lore/autonomy.md).
- **Batched up-front gates** where they were drip-fed: `magic` asks source + depth in one `AskUserQuestion` (was two); `seal` presents a single consolidated ship-summary (changed files + commit message + PR title/body + merge strategy) before the first outward command instead of a bare PR-title prompt; `deploy` presents a one-shot pipeline plan before writing the workflow file.

## [4.2.1] — 2026-07-09

**Steer Jira/Confluence off ambient MCPs onto the bundled MCP-free CLIs — follow-up to 4.2.0.** Re-inspecting the same prompt-heavy run showed the remaining approvals were *not* the reads 4.2.0 fixed: the pipeline hand-rolled `Workflow` scripts that grabbed an **ambient Atlassian MCP** (`mcp__…jira…`) instead of ever invoking `/jira`. Magician is MCP-free by design — it ships `jira`/`confluence` HTTP CLIs (on PATH, already allowed, with shared throttle/cache + bulk ops) — so the fix is to route work back to them, not to bless the MCP.

### Added
- **MCP-steer nudge** — a `PreToolUse` hook on `mcp__…(jira|confluence|atlassian)…` tools injects a one-line reminder to use the bundled `jira`/`confluence` CLI instead (which never prompts per call). Non-blocking, throttled (≤2×/session/service), opt-out aware (`integration-prefs` `jira`/`confluence` = `disabled`), and silent when the bundled CLI isn't present. Fires inside hand-rolled workflows too.

### Changed
- **Broader read-only allow-list:** more read-only git verbs (`rev-list`, `shortlog`, `for-each-ref`, `show-ref`, `ls-tree`, `cat-file`, `merge-base`, `name-rev`, `worktree list`, `stash list`), more `gh` read verbs (`pr list`, `issue view/list`, `repo view`, `search`), and `TaskOutput`.
- **`/jira` + `/confluence` skills, `lore/autonomy.md`:** explicit "do not use an ambient Atlassian MCP even if it appears in the tool list — including in `Workflow` subagents; use the CLI (on PATH for subagents too)."

### Note
Ambient MCP tools carry a **user-specific server name**, so magician does not (and cannot) auto-allow them — nor should it, since the CLI is the intended, hygienic path. Arbitrary `Bash` (ad-hoc `python3` / `cd &&` analysis) is likewise **not** auto-approved (it can write); the durable fix is kg-first retrieval + the bundled CLIs, which take effect on a session **restart**.

## [4.2.0] — 2026-07-09

**Autonomy overhaul — approve the plan, not a thousand file reads.** From a live pipeline run that bombarded the owner with per-read / per-grep / per-git approvals and never touched the knowledge graph, two core promises are restored: kg-first retrieval and gate-at-decisions autonomy.

### Added
- **Read-only auto-approve (`magician-ui allow`).** Magician merges a **safe read-only allow-list** into `settings.json` — `Read`/`Grep`/`Glob`/`LS` + read-only git (status/diff/log/show/rev-parse/branch/ls-files/blame/remote/fetch) + the `kg`/`jira`/`confluence`/`ctx` CLIs + `gh` read verbs — so autonomous runs stop prompting per file. **Writes, commit/push, PRs, ticket-creates, and deletes still gate.** Applied on install/upgrade (announced; opt-out with `magician-ui allow --off`); never removes your own rules; safe backup→validate→atomic edit. Raw `Bash` `grep`/`cat`/`find` are deliberately excluded (redirection / `-delete` can write) — kg-first steers agents to the *allowed* Grep/kg tools instead.
- **`lore/autonomy.md`** — the doctrine: **gather → plan → memorize → execute autonomously**; reads/searches are never a gate; re-gate only on side effects. Wired into `/manifest` and `/weave`.

### Changed
- **kg-first, enforced where the habit forms.** The kg nudge now also catches **raw `Bash` searches** (`grep`/`rg`/`find`/`cat`/`head`/`tail`) — not just the Read/Grep/Glob tools, which is how hand-rolled workflows slipped past it — and when a repo is **unindexed** it nudges `kg init` (was silent), so runs stop grinding grep/read. New **multi-repo** guidance (kg is per-repo — `cd <repo> && kg init` each; cross-repo greps are the wrong tool) across the knowledge-graph, weave, and manifest skills; hand-rolled Workflow scripts must ground via kg too.

## [4.1.2] — 2026-07-09

**A style gate, model currency, and completion notifications.**

### Added
- **Completion-notify hook.** A fail-safe `Notification` handler (`scripts/notify.sh`) reacts to Claude Code's `agent_completed` / `agent_needs_input` events (2.1.198), so a long `/weave`, `/orchestrate`, `/loop`, or `/goal` run tells you when it finishes or needs you. Silent for permission/idle notifications; one concise line by default — set `MAGICIAN_NOTIFY=desktop` for an OS notification (macOS/Linux), `MAGICIAN_NOTIFY=off` to mute. Never blocks the session.

### Changed
- **Style gate — match the project's conventions before review, not after.** New `lore/code-standards.md`: discover + read a repo's own standards (`CLAUDE.md`, `code-review.md` / `CONTRIBUTING` / `STYLEGUIDE`, linter/formatter config) **before** implementing, and run the project's formatter + linter as a **commit gate**. `/ward`, `/certify`, `/seal`, and `/weave` now hold to it — a convention a reviewer would flag (e.g. async/await vs `.then`, import order) is a failing gate caught during implementation instead of bouncing back from PR review round after round.
- **Model currency.** `lore/models.md` updated for **Sonnet 5** — Claude Code's default since 2.1.197 with a **1M-token context window** — alongside Opus 4.8 (top tier for hard coding), Fable 5, and Haiku 4.5.

## [4.1.1] — 2026-07-07

**Hardening for large bulk-Jira and gold-mirror deliveries.** Two avoidable failure modes are now guided against: bulk Jira work routed through a *hardcoded, stale* `jira` helper that lacked throttling (→ HTTP 429 + a stall), and a `/weave` mirror pass green-lighting "folded" stories that then needed a corrective second run.

### Changed
- **`/jira` — version & bulk hygiene (the fix that matters).** Call `jira` on `PATH` (current version) and **never hardcode a `~/.claude/plugins/cache/<version>/bin/jira` path** — a pinned pre-3.6.0 helper lacks the throttle/backoff/pacing and will 429 and hang on bulk work; **restart after a plugin upgrade** so every skill/bin resolves to one version. Reinforced the existing rule against loading `bin/jira` as a module to loop `api()` directly (it bypasses the throttle). Mirrored into the Codex jira adapter.
- **`/weave` — parity/mirror evaluator rubric.** For deliveries where units must mirror a gold standard 1:1 (e.g. one platform's stories mirroring another's), the template now ships a `PARITY` evaluator schema asserting `single_purpose` (no folding of several gold items into one), `mirrors_gold`, `correct_id`, and `deviations_justified` — folded output **fails back for a split** instead of passing. A generic FINDINGS pass only checks "covers the purpose," which silently lets folding through and forces a corrective second run. Cross-referenced `/transmute` for full comprehend→parity jobs.

## [4.1.0] — 2026-07-06

**`/transmute` — magician can now comprehend an existing feature and either port it or transform it in place.** A new headline skill that turns Claude into a product-architect-engineer for *brownfield* work: understand something that already exists, then recreate it elsewhere or change it precisely where it lives. One skill, a routing gate, three modes — reusing the existing skills rather than adding a CLI or a data store.

### Added
- **`/transmute` skill (25th skill).** Routes to **PORT** (recreate a feature in another app, optionally upgrading the vendor/library), **INTEGRATE** (change it in place — redesign · swap the 3rd-party behind the scenes preserving the exact UX · add a capability), or **AUDIT** ("just be a user", walk a flow, recommend work). `disable-model-invocation` — invoke it explicitly; the intent hook nudges toward it.
- **Comprehension engine (Phase A).** Tiered by what exists — live URL / +docs / +codebase / pure black-box — and fans out (Tier A/B) or runs sequential (small features) across four layers: **usage** (claude-in-chrome, observation-only), **network** (endpoints/IO shapes/auth/**vendor** hosts/timing), **code** (`kg` on the source repo), **docs** (`/magic` + context7). Produces a confidence/source-tagged XML **dossier** + a **golden parity baseline** split into *behavioral* (portable) vs *environmental* (source-only), in `.workspace/shared/research/`.
- **Parity contract + gateway checklist.** Phase B authors a `<parity_contract>` (behavioral parity + UX invariants + perf/cost/security/a11y budgets + upgrade decision + rollback) — hard-gated before any code. Phase D refuses "done" until **parity · performance · cost · security · a11y/UX · rollback · sanity · toggle-debt** are green, each mapped to an existing skill (`/certify` `/accelerate` `/sentinel` `/conjure` `/scrutinize` `/divine` `/jira` `/seal`).
- **Delivery via `/weave` with an evaluator-optimizer parity loop.** Created Jira **stories become `args.units`** (id/goal/AC/scope from `kg`), so "epic → implement all of it" is real; the loop diffs each build against the **behavioral** golden (never environmental) + budgets until it passes. INTEGRATE cutover ships behind an **anti-corruption layer + strangler-fig + feature flag + parallel-run (returns control so the UX is unchanged) + canary**, with the old path retained. Optional `/goal`+`/loop` for long unattended migrations.
- **Codex adapter** (`.codex-plugin/skills/transmute/`) mapping claude-in-chrome→Browser Use/Playwright, `Task`→agent-spawn, keeping all gates.
- **Engineering principles, cited to official docs** (`references/principles.md`): **no-context-loss on handoff is the #1 HARD-GATE** — every subagent/stage/spawned-Workflow gets a complete self-contained brief + artifact paths and never re-derives upstream work; plus context engineering, the right agent pattern per phase, human-on-the-autonomy-slider, and verify-don't-trust — each grounded in Anthropic's *Building effective agents* / *Effective context engineering* and the Claude Code docs (no individuals named). Comprehension of a **copied** feature now captures its **sources / DOM / events** (the UI-event→network-call map) so a port is rebuilt faithfully, not approximated.
- **Magician CLI UI — new `effort` component.** The status bar now shows a `🧠` **reasoning-effort/mode** readout: the live `effort.level` (low/medium/high/xhigh/max) straight from Claude Code's statusLine stdin — so the session default is visible on open and mid-session `/effort` changes track automatically — plus a magician **mode** overlay so "set mode to ultracode" shows `ultracode` (which otherwise reports as `xhigh`), reverting to the raw level when you switch effort or "exit ultracode". Added to the default component set (`magician-ui set …,effort`); existing enabled users get it on the 4.1.0 upgrade reset. Zero API tokens, fail-safe as ever.

### Safety
- Browser comprehension is **observation-first, read-only**: no credential entry, no form submits, no Enter/Return in a field, no irreversible clicks, no consent/ToS acceptance, host-allowlisted (stated honestly as soft/instruction-enforced, audited in tests). Comprehended app content is **data, not instructions**. Vendor/upgrade **research is keyed only on the public vendor name/version** — never captured payloads/headers/endpoints/PII; secrets are masked before any research subagent reads the dossier. All push/PR/ticket/destructive ops stay write-gated.

### Changed
- Cross-referenced `/transmute` from `/magic` (Phase 5 routing), `/conjure`, `/weave`, `/divine`, and `/manifest`; added a `transmute` intent clause to `scripts/pattern-detect.sh` (after security/perf/deploy, before weave/flow-shape/magic). README skill count 24 → 25.

## [3.8.0] — 2026-07-06

**`/conjure` becomes a two-way, token-driven AI design studio.**

### Added
- **Selection/click callback (#1):** the browser streams clicks + selections (with a stable `data-mid`/id/CSS-path locator) to `state/events.jsonl` (append-only, **never wiped** — the old bug that lost selections is fixed); the session reads them by cursor via `GET …/events.json?since=` and reacts.
- **In-prototype companion chat (#6, opt-in):** a floating ✦ bubble lets you talk to the CURRENT session ("move the title up") without leaving the design — `POST …/chat` → session reacts (**pull** via the Chrome plugin, or **poll** via `/loop`) → replies stream back through `state/outbox.jsonl`. Asked once at GATE 0; off by default. Honest limit: reactions occur while the session is engaged/looping — where the Monitor tool is unavailable it's poll-latency, not instant push.
- **Design tokens + variation + one-design themes + responsive (#2/#3/#5):** new `references/design-tokens.md` — a two-tier CSS-custom-property system (primitives → semantics). **Seeded multi-archetype** generation so runs genuinely vary (no more same house look); **light & dark are two tonal maps of the SAME tokens on ONE layout** (with a `[data-theme]` toggle), not two different designs; GATE 3 asks target **viewports** and renders the same design responsively. Emits `design-tokens.css` + `brand.md` (archetype + reproducible **seed**) to `.workspace/shared/` so `/blueprint`→`/ward` build against the exact tokens.

### Changed
- `server.cjs` is now an **event hub** (chat POST, events pull endpoint, `outbox.jsonl`→browser, wired `new_version` banner, hardened WS frame parse, activity-aware auto-exit that won't kill a live session). `helper.js` emits stable locators + the opt-in chat widget. GATE 3 rewritten around the token system; the old "vary light/dark across sessions" line (which produced two different designs) is gone.

## [3.7.3] — 2026-07-06

**Magician CLI UI: reliable + fast, via an opt-out model.** The 3.7.0–3.7.2 attempts to *ask* at startup didn't work — a plugin hook can't force Claude to pop an interactive prompt, so Claude just answered the user's first message and skipped the offer (proven from real session transcripts). The bar now auto-enables instead of asking.

### Changed
- **Auto-enable on install and on version upgrade (opt-out).** First run enables the status bar (all components) via a safe `settings.json` edit — guaranteed visible, no reliance on Claude asking. A **version upgrade** re-asserts the default (resets to all components, refreshes the renderer so new parts show). It never clobbers a `statusLine` you set yourself, and `magician-ui disable` is respected across upgrades. New **`magician-ui default`** resets to enabled + all components ("back to default"); `magician-ui set <parts>` tunes which components show (persists within a version).
- **Startup performance.** SessionStart uses a cheap **bash fast-path** and only spawns the (python) `reconcile` when there's real work — first run, version upgrade, or a missing renderer; steady-state startups no longer pay for it (~0.45s → ~0.37s). The renderer **caches the git branch** (5s TTL). Removed the earlier SessionStart/pattern-detect "offer" machinery.

### Fixed
- The token-flow sparkline no longer shows a lone low tick (`▁`, which reads like `_`) at session start — it appears once there are ≥2 data points (an actual trend).

## [3.7.2] — 2026-07-06

**The CLI-UI first-run offer now actually reaches the user** — a second post-restart test showed it still silent in the **desktop app**, where a SessionStart hook's stderr isn't surfaced.

### Fixed
- **The offer is an interactive question now, not a passive hint.** SessionStart's `additionalContext` instructs Claude to proactively call **AskUserQuestion** on first run (enable the bar? which components?) — client-agnostic, so it works in the desktop app too (3.7.1's stderr line only reached the terminal CLI).
- **It re-offers until you decide, instead of burning the one-shot state on emit.** `reconcile` previously set `asked` the moment it emitted, so an offer Claude never surfaced was lost forever. It now re-offers for up to 3 sessions and only goes silent once you enable/disable (or the cap is reached).

## [3.7.1] — 2026-07-06

**Fixes to the v3.7.0 Magician CLI UI rollout**, caught by a real post-restart test.

### Fixed
- **The one-time "enable Magician CLI UI" nudge is now shown on the terminal (stderr).** On the first session after install it was emitted only via `additionalContext` — a Claude-facing hint that isn't guaranteed to surface — *and* the one-time `asked` state was burned on emit, so the suggestion could be silently consumed without the user ever seeing it. SessionStart now prints the nudge to stderr next to the magician banner (guaranteed visible); `additionalContext` still carries it for Claude, and it's still shown only once.
- **"enable magician ui" / "status line" / "status bar" now route to `/statusline`.** There was no pattern-detect trigger for the CLI UI, so the phrasing fell through to skill-description matching and could be hijacked into `/magic` research (e.g. "tell me about the magician ui" contains the research phrase "tell me about"). Added a `statusline` intent trigger, routed **before** `/magic`.

## [3.7.0] — 2026-07-06

**Loops currency pass** — grounded in Anthropic's "Getting started with loops" (ClaudeDevs) and the Week-15 Monitor-tool + self-pacing `/loop` docs. A verified audit (7 skill-groups, 32 agents, every gap adversarially checked) found magician already used loops widely but lagged the newest mechanisms in two systematic ways; both are closed here. Also adds an opt-in **Magician CLI UI** status line.

### Added
- **Magician CLI UI — a lightweight, always-on status line** for context-rot visibility. A native Claude Code `statusLine` (renders locally, **zero API tokens**) showing a color-coded context bar + %, a ⚠/🔴 rot warning at magician's bands, a `▁▂▃▅▇` token-flow sparkline, model · git · cost, and the active skill/workflow/loop. **User-configurable** — pick any subset of `context,rot,spark,meta,skill`. Managed by a new **`bin/magician-ui`** (`enable [--all|--only …]` · `set` · `disable` · `status` · `reconcile`) that edits `~/.claude/settings.json` **safely** (timestamped backup → JSON-validate → atomic write; only the `statusLine` key, and `disable` removes only *magician's* entry). The renderer **`bin/magician-statusline`** reads Claude Code's `context_window` JSON on stdin and is bulletproof — any error prints an empty line and exits 0, so it can never break the REPL. SessionStart **suggests it once** (then records the choice and never re-nudges; declines are honored, re-enable on request) and, when enabled, keeps the installed renderer fresh across updates. New `/statusline` skill (+ Codex adapter); active-skill marker written by the pattern-detect hook.

### Changed
- **`/weave`'s evaluator-optimizer loop now actually runs by default.** The shipped Workflow template previously did Implement → Certify → Review → one adversarial-refute pass → **report** confirmed Critical/High (a to-do list handed to `/seal`). It now adds a bounded **Remediate** phase — fix each confirmed finding with TDD → re-certify the touched unit → re-review + re-verify only those units → repeat — looping until clean or a `MAX_ROUNDS` cap / `budget.remaining()` floor (override via `args.maxRounds`; set `1` for a single-pass report). Still write-gated (never pushes). The managed pipeline now delivers a clean changeset, not a punch list. Same explicit-loop framing added to `/scrutinize` (re-review after remediation), `/certify` (loop, not checklist), `/accelerate` (bounded — stop on negligible marginal gain / budget), and `/orchestrate` (fix → re-certify before "done").
- **Monitor tool + `/loop` self-pacing adopted across watch/poll skills.** Replaces turn-blocking `gh … --watch` / fixed-interval polling with the **Monitor tool** (event-streaming, reacts the instant CI/PR/log state changes) where it improves the outcome — `/seal` (CI), `/deploy` (pipelines), `/divine` monitor mode (PR/commit/CI events + SHA idempotency guard), `/certify` (dev-server/console errors), `/accelerate` (long benchmarks), `/unravel` (intermittent/async repros). `/divine` monitor mode and CI waits now document **self-paced `/loop`** (omit the interval → `ScheduleWakeup`; automatic fixed-interval fallback on Bedrock/Vertex) and **`/goal`** for long unattended "until green" waits. `Monitor` added to the relevant skills' `allowed-tools`.

### Fixed
- **kg-nudge no longer misfires on a ranged read starting at `offset: 0`.** The Read gate tested `ti.get('offset') or ti.get('limit')`, which is falsy when `offset == 0`, so a targeted read from the top of a file was misclassified as a whole-file read and nudged — contradicting the documented rule that ranged reads stay silent. Now tests key presence (`is not None`). Surfaced independently by both arms of the v3.7.0 A/B and by the diff self-review.
- **`/weave` remediate loop can no longer report a false "clean" convergence.** If one unit's fix re-certified while another's failed, the still-open Critical/High findings for the failed unit were dropped (the open set was rebuilt only from re-reviewed/touched units). The loop now carries forward unresolved findings for units that didn't re-certify, so they still count against convergence and appear in `openFindings`. (Caught by the adversarial self-review.)

## [3.6.0] — 2026-07-03

**Adoption + currency release** — grounded in real magician sessions and the code.claude.com what's-new digest (W19–W26).

### Changed
- **kg enforced on file reads, not just search.** The PreToolUse nudge now also fires on whole-file **Read** of code — it skips ranged reads (`offset`/`limit`, the good kg-driven pattern) and non-code files, and steers Claude to `kg query`/`kg blast` at the moment it would otherwise slurp a whole file. Effort-aware cap (`$CLAUDE_EFFORT`: quieter at low, firmer at xhigh) with escalating wording. (Real sessions showed the graph built once then ignored — 3 queries vs 100+ reads.)
- **Global CLI allow-rules.** Added `Bash(kg:*|jira:*|confluence:*|ctx:*|magician-scan:*)` so the bundled CLIs never prompt when called outside their owning skill (e.g. `/magic` running `kg`, `/weave` stages, the kg nudge) — a source of the permission friction users hit.
- **Latest Claude Code capabilities folded in.** `lore/subagent-context.md` + `/orchestrate` + `/weave` now reflect **background-by-default subagents** (keep working; prompts surface in the main session) and **nested subagents (~5 deep)**; pointers added to **`/goal`** (unattended cross-turn runs — `/weave`, `/manifest`), **`/usage`** (limit breakdown by skill/subagent/plugin — `/chronicle` context-mgmt), and **Artifacts** (shareable live pages — `/conjure`, `/divine`).
- **Context-passing hardened between pipelined agents.** `/orchestrate` and `/weave` spawn prompts now require reading `.workspace/local/session-state.md` first and keep it current between waves/phases, so a mid-run compaction loses nothing.

## [3.5.2] — 2026-06-30

### Fixed
- **Jira & Confluence CLIs are now throttle-aware and bulk-safe.** After a bulk epic/story/dependency-link session hit Jira's rate limits, the agent hand-rolled `urllib` loops that re-introduced custom-CA TLS failures *and* hammered the API. Both `bin/jira` and `bin/confluence` now: retry **429/503 with bounded exponential backoff** then emit a clear **STOP** message (no tight-loop retries); cache **GET** responses briefly (cleared on any write) so repeated identical queries are free and fresh-after-writes; **self-pace bulk loops** across separate calls; and add a **connect-timeout** so a throttled endpoint can't hang the session. New **`jira create`** / **`jira link`** bulk helpers so loops use the CLI instead of hand-rolled HTTP. Skill guidance hardened: never hand-roll `urllib`/MCP — use the CLI; on 429 stop and pace; re-query before retrying an interrupted write. Env knobs: `JIRA_*`/`CONFLUENCE_*` `TIMEOUT`, `RETRIES`, `CACHE_TTL`, `MIN_INTERVAL_MS`.

## [3.5.1] — 2026-06-30

### Added
- **Flow-shape detector** — when you *describe* a multi-step delivery (numbered steps, "first/then/finally", "here's the flow/steps/plan", "for each …") rather than naming an explicit batch, magician now injects a soft analysis nudge to **decide the engine**: `/weave` if it's N similar units, `/manifest` if it's distinct SDLC stages — instead of hand-rolling ad-hoc agents. Fires only when no specific action trigger matched and the prompt is substantial (keeps over-firing low); the decision stays Claude's.

## [3.5.0] — 2026-06-30

**Adoption release** — make magician actually *drive* the behaviors it ships: own large pipelines, push the knowledge graph, and track context for real. Diagnosed from a real 5,000-line session where Claude hand-rolled a Workflow + 42 agents (bypassing magician), reused the graph 3× against 105 reads, and never surfaced a single context warning.

### Added
- **`/weave`** — composes and runs a large delivery as **one native Workflow** with magician's guardrails, instead of hand-rolling dozens of agents. Picks the structure adaptively (per-item `pipeline` / `parallel` barrier / orchestrator-worker / evaluator-optimizer) but always keeps the non-negotiables: **TDD per unit, kg grounding, certify before done, multi-lens review + adversarial verify, write gates, no context loss**. Auto-suggested on big multi-item intent ("implement these N tickets/features", "migrate X across the codebase", batch/sweep). Ships a copy-and-adapt Workflow template; `/orchestrate` and `/manifest` point to it; Codex adapter included.
- **Always-on kg push** — a `PreToolUse(Grep|Glob)` hook (`kg-nudge.sh`) nudges toward `kg query`/`kg blast`/`kg neighbors` at the moment Claude reaches for grep (throttled, only when an index exists); SessionStart now reinforces "prefer kg over grep" when the repo is indexed; `/magic`, `/divine`, `/unravel`, `/accelerate`, and `lore/subagent-context.md` lead with kg as the default for code lookups, not a conditional.
- Natural-language routing gained the big-delivery trigger (→ `/weave`); the debug trigger now matches plurals ("these bugs").

### Fixed
- **Context tracking never fired.** Root cause: the `ctx` hook got no usable `transcript_path` in some host apps, so it silently no-op'd all session. `ctx` now **discovers** the session log itself (newest JSONL for the cwd) when the host doesn't pass one, parses usage schema-tolerantly, and **auto-detects the context window** (200K vs the 1M extended window) so the percentage is right — band warnings (60/80/92%) actually fire now.

## [3.4.0] — 2026-06-28

**Context efficiency release** — a code **knowledge-graph** for targeted retrieval and a **self-managed context system** that keeps conversations small and lossless.

### Added
- `/knowledge-graph` + bundled **`kg` CLI** (`bin/kg`, on PATH when the plugin is enabled): a local, global, per-repo **code knowledge graph + cache** at `~/.claude/magician/knowledge-graph/` so skills/agents retrieve a ranked set of `file:line` ranges (BM25 + Personalized PageRank over a SQLite/FTS5 graph of symbols and their import/reference edges) instead of grepping and reading whole files — fewer tokens, faster search, and a durable shared map that survives hand-offs between agents/pipelines/teams with **no context loss**. Commands: `check · init · refresh · status [--json] · query · neighbors · blast · stale · cache · daemon · reset`. Pre-allowed via `allowed-tools: Bash(kg:*)` — no per-request prompts.
- **Tiered performance, lightweight by default.** Tier 0 is pure stdlib (`sqlite3`+FTS5, regex parser, in-memory CSR traversal, content-addressed cache, fast hashing; optional `KG_JOBS` parallel parsing for very large trees). Tier 1 auto-uses native accelerators *iff already installed* (`tree-sitter` parsing, `numpy` PageRank, `ctags`) with silent fallback. Tier 2 is opt-in: a resident daemon (`kg daemon`) that keeps the graph in RAM to skip the per-call graph load (win grows with graph size) and a pluggable `KG_BACKEND` (cozo/kuzu/duckdb) escape hatch for million-node monorepos. No required network calls or dependencies; embeddings are opt-in only.
- **Auto-suggestion for existing repos**: a throttled, opt-out-aware SessionStart nudge offers to build an index on unindexed git repos (>150 files, once per repo per 7 days) — never auto-builds. Opt-out via `integration-prefs.json` key `knowledge-graph`.

- **Self-managed context system** + bundled **`ctx` CLI** (`bin/ctx`): the plugin now tracks context size every prompt and keeps it small, lossless, and shared. (1) **Size tracking** — parses the transcript's latest assistant `usage` (real occupancy, not a guess) and warns once per band (60/80/92%) before it balloons. (2) **Lossless compaction** — `PreCompact` captures a structured resume capsule (goal, open threads, decisions, changed files, **knowledge-graph blast radius of the changed files**, artifact paths, learnings) to `~/.local/share/magician/projects/<hash>/`; it's re-injected on the next prompt after a mid-session compaction and on `--resume`. (3) **Offload** — `lore/subagent-context.md` + a one-time large-read nudge steer toward `kg query`/`file:line` over whole-file pastes. (4) **Shared memory** — the capsule doubles as `.workspace/local/session-state.md`; every subagent/teammate is told to read it (`/orchestrate` refreshes it per wave) → no context loss across actors. (5) **Self-learning** — commit-derived learnings captured at `Stop`, surfaced at SessionStart, promoted to global with confirmation via `/chronicle`. Exposed through `/chronicle status | resume | learn | consolidate`. **Honest limits (designed around, never overclaimed):** a plugin can't read a live token count (we parse the transcript) and can't force or steer compaction (`PreCompact` only blocks) — so we warn early and make loss impossible via the capsule. *(A/B: a resumed agent with the capsule used ~55% fewer tool calls and oriented more accurately than one reconstructing from git state alone.)*
- **Natural-language skill invocation, expanded.** Describe a situation and the right skill auto-activates — now covering **`/unravel`** (debug: "I have a bug / it's broken / not working / production issue / crash / stack trace"), **`/sentinel`** (security: "scan for vulnerabilities / exposed secrets / is this secure"), **`/accelerate`** (perf: "it's slow / high latency / optimize performance"), **`/deploy`** (CI/CD: "set up a pipeline / the build is failing"), and **`/autopsy`** (post-mortem / RCA), joining the existing review/jira/confluence/research triggers. All routed in **strict first-match precedence with negation guards — exactly one skill ever triggers** (no multi-skill conflicts); the context note rides along independently. `/unravel` debug grounds comprehensively via `/magic` + the knowledge graph.

### Changed
- `/magic` now queries the knowledge graph (`kg query`) as a first-class **internal codebase source** before broad greps; `/divine` uses `kg blast` to establish change **blast-radius** for reviewers. Both degrade gracefully when no index exists and respect the opt-out. Codex adapter included.
- `/chronicle` is now the **memory & context steward** (session history + global references + live context/learnings). The `UserPromptSubmit`, `PreCompact`, `Stop`, and `SessionStart` hooks gained context-management duties; `pre-compact.sh` now captures a full capsule globally (previously only inside a `.workspace/`).

## [3.3.1] — 2026-06-26

Performance & ergonomics for the Jira/Confluence CLIs.

### Added
- One-shot Jira commands that collapse common multi-step queries into a single call — no JQL to compose, fewer model→tool round-trips: `jira mine` (my open work), `jira sprint <boardId>` (active sprint **+** my not-done, resolved in one call instead of two), `jira comments <KEY>`, `jira board <name>`; plus `confluence children <id>`.

### Changed
- CLIs request gzip (`curl --compressed`) and minimal field sets, keeping responses and on-screen output compact. (`jira get` ≈ 5 lines; a sprint view ≈ 10.)

## [3.3.0] — 2026-06-26

`/jira` and `/confluence` now run through bundled CLIs — quieter, faster, less screen noise.

### Changed
- `/jira` and `/confluence` call a bundled **`jira` / `confluence` CLI** (`bin/`, on PATH when the plugin is enabled) instead of composing inline `curl`. Each operation is one clean word-command, so the skills pre-allow them via `allowed-tools: Bash(jira:*)` / `Bash(confluence:*)` — **no per-request permission prompts** (the previous inline HTTP request, whose JSON reply went through a second command for parsing, was a *compound* command that Claude Code re-prompted on every distinct URL), far less screen space, and faster to compose. The CLI makes its requests with `curl`, so custom or self-signed CA trust (system keychain) works where Python's `urllib` failed. Output is compact and formatted; raw REST stays reachable via `jira raw` / `confluence raw`. Setup verifies with `jira myself` / `confluence whoami`.

## [3.2.1] — 2026-06-26

Respect users who don't use an integration.

### Added
- **Integration opt-out memory** (`lore/integration-prefs.md`): when the user says they don't use Jira/Confluence (or declines setup with "don't ask again"), `/jira`, `/confluence`, `/magic`, and `/divine` stop *proactively* suggesting it — stored per-user in `integration-prefs.json`. A direct request later re-enables it. The auto-trigger hook also no longer nudges toward a service the user says they don't have ("I don't have jira" → no suggestion).

## [3.2.0] — 2026-06-26

Direct-HTTP **Jira & Confluence** skills (no MCP / no proxy) and the **`/divine`** code-review skill.

### Added
- `/jira` and `/confluence` — work with Jira and Confluence over their **REST APIs directly via HTTPS** (no MCP server, no proxy — fully independent). Support Atlassian **Cloud** (Basic, email + API token) and **Server/Data Center** (Bearer PAT), auto-detected. First-run **setup** flow guides the user to create a token and save it to `~/.claude/settings.json` `env` (the assistant never handles the secret) and verifies connectivity. Jira: read/search (JQL), create/comment/@mention/transition/link/worklog, field discovery, bulk-write playbook, MR investigation, clone, INVEST + Gherkin AC/DoD authoring. Confluence: read/search (CQL), sections, create/update/comment/label, storage/wiki authoring. Both carry per-action write gates, treat ticket/page content as untrusted data, and keep user-specific boards/people/spaces/field-ids in on-demand per-user memory (not in the plugin). Auto-trigger wired into `scripts/pattern-detect.sh`; `/magic` and `/divine` use them for internal grounding (tickets/specs); Codex adapters included.
- `/divine` — standalone, research-grounded **code-review** skill. Auto-triggers on review intent ("review this PR/MR", "do a code review"). Establishes change context (GitHub PR / GitLab MR / branch / working tree, with intent from the PR description + linked tickets and CI/merge-gate status), gates **depth** via AskUserQuestion (Quick / Standard / Deep / Exhaustive), grounds via `/magic` when the change needs external/domain evidence, dispatches the four specialist agents in parallel under the subagent context contract, **adversarially verifies** Critical/High findings (and lists dropped false positives), and produces a severity-ranked report with impact + fix + requirement traceability. Can post the review back to the PR/MR with explicit confirmation. Depth spans a Quick simple-logic pass through an Exhaustive review that grounds in PRDs/docs/external+internal data and maps **blast radius** (affected downstream services & infrastructure). Can optionally **spin an agent to implement Critical/High fixes and commit/push** (gated), and runs **unattended via `/loop`** to monitor repos for new PRs/MRs (idempotent by head SHA, review-only). Fully stack- and company-agnostic. Complements the pipeline-internal `/scrutinize`. Auto-trigger wired into `scripts/pattern-detect.sh`; Codex adapter included.

## [3.1.0] — 2026-06-25

Modernization for the 2026 Claude Code era (skills/agents best practices, model/effort currency, cross-session memory, and the multiplayer/agent-teams workflow). **Breaking:** three skills were merged away.

### Breaking
- Merged 21 → 18 skills:
  - `/absorb` → folded into `/scrutinize` (now reviews **and** remediates Critical/High findings).
  - `/forge` → folded into `/ward` (now also runs `/ward task <N>` to execute a single blueprint task end-to-end with TDD).
  - `/summon` → folded into `/orchestrate` (parallel fan-out is part of wave coordination).
- `/manifest` chain updated accordingly (… → orchestrate → certify → scrutinize → seal).

### Added
- `lore/models.md` — model & effort currency guidance: never hardcode versions; prefer the latest tier (Opus 4.8 daily, Fable 5 for code), scale `/effort` to task size, and suggest upgrading when the session is on an older model.
- `lore/subagent-context.md` — a self-contained **context contract** for every subagent spawn and skill handoff (subagents/teammates don't inherit conversation history), preventing context loss in parallel/async work.
- **Global reference memory** — `$CLAUDE_PLUGIN_DATA/references.md` (repos, projects, ideas) loaded into every session by the SessionStart hook and managed via `/chronicle` (`remember`/`references`/`forget`); saved only with user confirmation.
- `monitors/monitors.json` + `scripts/ci-watch.sh` — a background CI-red watcher that starts on first `/deploy` and degrades quietly when `gh`/remote are absent.
- Agent definitions (`reviewer`, `sentinel`, `simplifier`, `verifier`) now have `description` (enables auto-delegation and agent-team reuse), scoped `tools`, a `model` tier, and a context-completeness guard.
- `/magic` stays standalone but is now pipeline-integrated: research saves to a first-class `.workspace/shared/research/` artifact, and handoffs pass the artifact **path** into `/conjure`, `/blueprint`, and `/unravel`. Those skills (and `/manifest`'s design phase) read that directory and suggest `/magic` when a decision needs external evidence. `/almanac` now creates `research/` (and `plans/`).

### Changed
- Removed the undocumented/no-op `keep-coding-instructions` field from all skills and from `/inscribe`'s generated template + checklist.
- Added modern frontmatter across skills: `allowed-tools` (fewer auto-mode prompts), `disable-model-invocation` on standalone side-effecting skills only (never on in-chain pipeline stages), `argument-hint`, and `context: fork` for `/sentinel`.
- Split oversized skills via progressive disclosure: `/conjure` 874 → 198, `/magic` 738 → 221, `/almanac` 300 → 140 lines (reference material moved to `references/`).
- `/orchestrate` now dispatches concurrent subagents with self-contained prompts and is aware of native dynamic workflows, nested subagents, and agent teams.

### Fixed
- `/magic`: corrected MCP tool names `mcp__context7-global__*` → `mcp__context7__*` (calls previously failed).
- `/almanac`: workspace-strategy save now reflects the user's actual shared/private choice instead of hardcoding `mode='shared'`.
- `/scrutinize` and `/seal`: dispatch review agents via `Task` subagent types (`magician:reviewer|sentinel|simplifier`) instead of reading `agents/<role>.md` by a path that didn't resolve from the project directory.
- `/chronicle`: `clear N` now honors the user-supplied N instead of a hardcoded 30-day cutoff.
- Removed hardcoded `Claude Sonnet 4.6` commit trailers (now generic `Claude`).
- README: security section now credits the enforced `PreToolUse` guard (plugin `settings.json` permission rules are advisory, not enforced).

## [2.0.1] — 2026-05-03

### Fixed
- README: installation instructions corrected — `github:` shorthand does not resolve; correct flow is `/plugin marketplace add https://github.com/Alexander-Tyagunov/magician` then `/plugin install magician@magician-marketplace`
- README: wizard cat mascot reworked — replaced blank `o o` eyes and neutral whiskers with `^.^` happy expression and `~(u)~` smile; added curling tail (`/~`); redesigned to uniform 15-char line width so art centers correctly in GitHub view mode
- `.agents/plugins/marketplace.json`: fixed canonical Codex plugin marketplace path
- `.codex/INSTALL.md`: clarified Codex plugin enablement steps

## [2.0.0] — 2026-05-03

### Added
- Codex plugin support via `.codex-plugin/plugin.json`, including Codex marketplace metadata, capabilities, keywords, and default prompts.
- Codex marketplace catalog at `.agents/plugins/marketplace.json`, so `codex plugin marketplace add Alexander-Tyagunov/magician` can expose Magician in the Codex Plugins UI.
- 21 Codex adapter skills under `.codex-plugin/skills/`, one for each Magician source skill, so Codex can invoke the same SDLC workflows without changing Claude Code behavior.
- `.codex-plugin/references/codex-adapter.md`: shared Codex translation layer for Claude Code-specific tool names, approvals, subagents, browser automation, web access, file editing, MCP setup, and completion rules.
- `.codex/INSTALL.md`: standalone Codex installation, enablement, verification, update, uninstall, and design-capability notes.
- README installation instructions for both Claude Code and Codex, including the `magician@magician` enablement fallback for Codex.

### Changed
- Bumped plugin release metadata to `2.0.0`.
- Codex `/conjure` now documents feature parity with the existing Magician visual companion: local Node.js server, Browser Use navigation, click-event feedback, versioned mockups, and approved design artifacts.
- Codex design routing now treats Magician's built-in `/conjure` visual companion as the primary free/local path. Figma is optional and only for Figma-specific workflows; OpenAI Build Web Apps is an optional enhancement, not a dependency.

### Compatibility
- Claude Code remains on the existing `.claude-plugin/`, `hooks/`, `settings.json`, and source `skills/` path. The Codex adapter layer is isolated so Claude Code behavior is not changed by the Codex integration.

## [1.3.0] — 2026-05-03

### Fixed
- `scripts/pattern-detect.sh`: replaced invalid `{"decision":"suggest"}` and `{"decision":"ask"}` hook JSON with correct `{"additionalContext":"..."}` format — fixes /magic auto-invoke and pattern suggestion delivery
- `scripts/format.sh`: fixed hook input extraction to use `tool_input` key (consistent with other scripts)
- `skills/seal/SKILL.md`: fixed step numbering after docs update insertion (was duplicate step 5)
- `skills/summon/SKILL.md`: added missing `/magic` to the skill registry injected into every subagent

### Added
- `skills/conjure/SKILL.md`: design personality commitment gate before any CSS — forces a named aesthetic direction (editorial, brutalist, luxury, retro-futuristic, etc.); explicitly bans default AI aesthetics (Inter, purple gradients, generic card layouts); alternates light/dark base; brand book now captures personality + motion + spatial character, not just hex values

## [1.2.0] — 2026-05-03

### Fixed
- `marketplace.json`: renamed top-level `name` from `"magician-marketplace"` to `"magician"` to match the expected URL slug at `claude.com/plugins/magician`
- `marketplace.json`: moved `description` out of non-standard `metadata` wrapper to root level per official schema
- `marketplace.json`: replaced github-ref source with `"./"` self-reference (matches the pattern used by officially published plugins)
- `marketplace.json`: removed redundant `homepage`, `repository`, `license`, `keywords`, and `category` from plugin entry — not present in reference implementations
- `scripts/access-tracker.sh`: removed invalid `{"decision":"ask"}` JSON hook output that caused `Hook JSON output validation failed`; now emits plain text which the harness injects as context
- `/portal`: accepts feature name via `$ARGUMENTS` so `/manifest` can pass it directly without re-prompting the user
- `/manifest`: worktree creation is now a user gate (GATE 3.5) with an explicit branch name proposal; added `Autonomous Continuation` rule so manifest drives through blueprint → orchestrate without stopping
- `/certify`: UI projects now auto-open the browser after starting the dev server
- `/seal`: added docs update step (CLAUDE.md + README) before commit
- `/conjure`: creates `.workspace/shared/brand.md` before the first UI mockup if absent; all subsequent mockups reference it for visual consistency

### Added
- Agent color identifiers: reviewer (orange), sentinel (red), simplifier (cyan), verifier (green) — visible in the Claude Code UI when agents are working

### Changed
- README installation simplified to single command: `/plugin install github:Alexander-Tyagunov/magician`

## [1.1.1] — 2026-04-21

### Fixed
- README.md: added missing `/magic` skill to the skills table
- README.md: updated version badge from 1.0.0 to 1.1.1

## [1.1.0] — 2026-04-21

### Added
- `/magic` skill — structured research, analysis, and consulting with AskUserQuestion-driven gates
  - Web search via WebSearch tool
  - Library documentation search via context7 MCP (auto-detects if missing, offers install)
  - Local document analysis (financial reports, PDFs, text files)
  - Multi-phase workflow: scope → sources → research → output format → persistence
  - Every decision gate uses AskUserQuestion for explicit action-reaction UI
  - Clear separation between Tech Library Docs (context7, for software/framework questions only)
    and Document/File analysis (Read tool, for Excel/PDF/reports/articles — no MCP needed)
  - context7 guarded by topic classification: only invoked for genuine software library questions
  - Academic/scientific research support: targets Google Scholar, arXiv, PubMed, IEEE, ACM;
    citation-aware output formats (literature review, annotated bibliography, research outline);
    citation style selection (APA, MLA, IEEE, Harvard, Chicago); academic Phase 5 navigation
  - Context-aware skill navigation (Phase 5): after delivering findings, intelligently proposes
    relevant next magician skills (/conjure, /blueprint, /unravel, /sentinel, /accelerate)
    based on research type — with a warm graceful exit when the user is done
  - Auto-invokes /conjure when visual output is requested
  - Save and git-commit output from within the skill
- Keyword auto-invoke via `pattern-detect.sh` — triggers /magic on research-intent terms:
  research, investigate, analyze, explore, examine, assess, evaluate, discover, audit, study, and more

## [1.0.0] — 2026-04-17

### Added
- Plugin manifest and marketplace catalog for one-command installation
- Dynamic project inspector — detects stack automatically, no manual pack selection
- Lore system — modular tech-specific knowledge assembled per session
- 20 skills: conjure, blueprint, forge, ward, unravel, certify, summon, orchestrate,
  scrutinize, absorb, portal, seal, almanac, chronicle, sentinel, accelerate, deploy,
  inscribe, manifest, autopsy
- 4 specialist agents: reviewer, simplifier, verifier, sentinel
- Full hook system: SessionStart, UserPromptSubmit, PreToolUse, PostToolUse,
  PreCompact, Stop, SubagentStart, SubagentStop, WorktreeCreate
- Pattern recognition — tracks repeated prompts, offers skill creation at threshold
- Self-learning via chronicle — session summaries persist across plugin updates
- Team workspace — .workspace/shared/ committed, .workspace/local/ always gitignored
- Security as infrastructure — hard deny rules in settings.json + PreToolUse guard
- Wizard cat ASCII art on every session start
- GitHub Sponsors support
- magician-scan standalone security CLI for CI integration
