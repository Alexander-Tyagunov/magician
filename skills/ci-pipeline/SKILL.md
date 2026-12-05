---
name: ci-pipeline
description: Creates, updates and monitors CI/CD pipelines (GitHub Actions, GitLab CI, CircleCI). Use to set up or fix CI/CD.
allowed-tools: Read, Glob, AskUserQuestion, Edit(./.github/workflows/**), Edit(./.gitlab-ci.yml), Edit(./.circleci/**), Bash(gh run list *), Bash(gh run view *), Bash(gh run watch *)
disable-model-invocation: true
paths:
  - ".github/**"
  - ".gitlab-ci.yml"
  - ".circleci/**"
argument-hint: "[create|monitor|fix] [provider]"
---

# /ci-pipeline — CI/CD Management

Create and manage CI/CD pipelines.

## Autonomy

Gates: one batched requirements call when something is open; the write of the pipeline files. Everything else runs without asking.

Git writes and `gh pr create` are not pre-approved and show Claude Code's normal permission prompt ([lore/autonomy.md](../../lore/autonomy.md)).

## Detect Existing Pipeline

```bash
ls .github/workflows/ 2>/dev/null
ls .gitlab-ci.yml 2>/dev/null
ls .circleci/config.yml 2>/dev/null
```

## Process

### Creating a New Pipeline

1. **Work out what the repository and the request already say.** Do not ask about these.
   - **Provider:** from `$ARGUMENTS`, else an existing pipeline file, else the host of the `origin` remote (GitHub: GitHub Actions; GitLab: GitLab CI). Say which and why in one clause.
   - **Stages:** one stage per script the project has (lint, test, build), plus the security scan. Say which you found.
2. **Requirements: one call, only for what is still open.** Whether the pipeline deploys, and where, is the user's decision. If the request leaves it open, call **AskUserQuestion** with header: "Deploy" and options: **CI only (Recommended)** (lint, test, build and scan; no deploy job, the safe start), **Staging** (adds a deploy job for staging), **Staging and prod** (adds a production job that waits for a human approval). Put a provider question in the same call only when step 1 found none. End your turn at the call.
3. **Write gate.** Show the plan: provider, stages, environments, and the exact file or files (for example `.github/workflows/ci.yml`). Then call **AskUserQuestion** with header: "Pipeline" and options: **Write it** (write the files as planned), **Print only** (show the full YAML in chat and write no file). End your turn at the call. A free-form "yes" or "looks good" is **Write it**. A change request arrives as free text: apply it and show the plan again. Write a workflow file only after **Write it**.

### GitHub Actions Template

```yaml
# .github/workflows/ci.yml
name: CI

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main]

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Setup runtime
        uses: actions/setup-node@v4
        with:
          node-version: '20'
          cache: 'npm'
      - run: npm ci
      - run: npm run lint
      - run: npm test
      - run: npm run build

  security:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Security scan
        # magician-scan is provided by the magician plugin (on PATH when the
        # plugin is enabled). Make it optional so the job degrades gracefully
        # in repos where the binary is not installed.
        run: command -v magician-scan >/dev/null 2>&1 && magician-scan . || echo "magician-scan not present, skipping"
```

### GitLab CI Template

```yaml
# .gitlab-ci.yml
stages: [lint, test, build, security]

lint:
  stage: lint
  script: [npm run lint]

test:
  stage: test
  script: [npm test]

build:
  stage: build
  script: [npm run build]
  artifacts:
    paths: [dist/]

security:
  stage: security
  # magician-scan is provided by the magician plugin (on PATH when the plugin
  # is enabled). Optional — degrades gracefully if the binary is not present.
  script:
    - command -v magician-scan >/dev/null 2>&1 && magician-scan . || echo "magician-scan not present, skipping"
```

### Monitoring a Pipeline

Run `gh run watch` with the Bash tool's background option so it does not hold the turn; you are notified when it exits, and its exit status tells you whether the run passed.
```bash
# GitHub Actions
gh run list --limit 5
gh run view <run-id>
gh run watch <run-id> --exit-status   # Bash background option; non-zero exit = the run failed
```
For an unattended "until green" wait, pair with **`/goal`**, or schedule with **`/loop`** (self-paces when the interval is omitted).

**Background CI watcher.** Running `/ci-pipeline` also starts magician's `ci-watch` monitor for the session. Every 90 s it asks `gh` for the newest failed GitHub Actions run on the current branch; the first check only records a baseline, and each later new failure is reported as a single line with the run ID only (the number in the run's Actions URL). It prints nothing without `gh`, a git repository, an `origin` remote or a branch, and stops after about 3 hours or when the session ends. The watcher keeps its own baseline as its bookmark. A `/loop` or `/goal` you start on top of it follows [lore/unattended.md](../../lore/unattended.md): a bookmark of the last run ID, a "could not read" line for a failed `gh` call, and a live re-check before any push.

**Scheduled maintenance.** For a `/loop` that watches a pipeline or service metric, use the 1σ/2σ/3σ bands in [references/control-bands.md](references/control-bands.md): 1σ logs only, 2σ investigates read-only, 3σ opens a PR or a runbook. No band acts in production.

### Fixing a Failed Pipeline (loop until green)

1. Read the failure: `gh run view <id> --log-failed`
2. Fix the underlying issue
3. Commit and push the fix. A change to a pipeline file goes through the write gate above. The push is not pre-approved: Claude Code prompts for it.
4. Watch the new run: `gh run watch <id> --exit-status` with the Bash tool's background option — on failure, repeat from step 1 until the run is green.

### Tiered autonomy by environment

Act up to the production gate. Never act past it.

| Environment | What this skill does | Gate |
|---|---|---|
| dev | Write, run and re-run pipelines freely. | none beyond the write gate above |
| staging | Trigger deploys, run smoke checks, and rehearse the rollback. | the write gate above |
| production | Prepare only: the workflow change, the release notes, the rollback command. A human runs the deploy. | never trigger a production deploy, promote or approval step |

- Rehearse the rollback in staging before you prepare a production change. Record the rollback command and its result in the plan.
- A workflow job that targets production must keep a required human approval (`environment:` with protection rules on GitHub Actions, `when: manual` on GitLab CI). Never remove one.
- When you cannot tell which environment a job targets, treat it as production.

## Obstacles

If this skill runs as a dispatched unit and hits something that blocks or degrades the work, do not wait for a human who is not there and do not silently ship a degraded result — return the Obstacles block from [lore/obstacles.md](../../lore/obstacles.md) (fields: STATUS, OBSTACLE, BLOCKER, SEVERITY, WORKAROUND, RECURRENCE, SCOPE, NEXT) to the caller alongside whatever you completed; interactively, say the same in prose.

## Completion Signal

"CI pipeline: <pipeline written to <files> | run <id> green | run <id> failed at <job>>. <CI URL>."
