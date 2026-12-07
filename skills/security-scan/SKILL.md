---
name: security-scan
description: Security scan that reports and changes no code; OWASP Top 10, secrets, injection, dependencies, git history, auth. Use to audit a codebase for vulnerabilities.
allowed-tools: Read, Grep, Glob
argument-hint: "[path]"
---

# /security-scan — Security Scan

For very large repos, raise /effort so the analysis stays thorough across the codebase (`xhigh`; `max` only as an opt-in for a frontier problem). See [lore/models.md](../../lore/models.md).

## When to use

To audit a codebase for vulnerabilities: OWASP Top 10, credential and secret detection, injection surfaces, a dependency audit, a git-history secret scan and an auth spot-check. It never modifies code and ends with a severity-ranked report. Trigger phrases: "run a security scan", "audit for vulnerabilities", "check for leaked secrets". For a check of the branch diff only, Claude Code's bundled `/security-review` is the lighter choice when the session has it (it needs an `origin` remote); this scan covers the whole codebase, the dependencies and the git history. Not for fixing findings (`/critique --fix`) or a general code review (`/critique`).

## Autonomy

Gates: none. Everything else runs without asking.

## The scan can change models under you

Cyber classifiers can move a flagged turn to a fallback model, and the session continues there ([lore/models.md](../../lore/models.md#safety-classifiers-change-which-model-you-end-up-on)). Nothing holds that switch.
- **Frame the work defensively.** Audit and report. Never ask for working exploits, attack tooling or evasion techniques: they trip the classifier and are out of scope.
- **Print the active model at start and end.** After a switch mid-scan, say in the report which steps ran on which model, and name `/model` as the way back.
- **A flag on the first request** usually comes from workspace context (`CLAUDE.md`, skills, directory names). `claude --safe-mode` isolates that. `switchModelsOnFlag: false` asks before a switch.

## Commands never to run

This edition has no guard hook, so nothing blocks a catastrophic command for you. Never run, and never retry in another form: a recursive delete of a system or home root, a raw write to a disk device, a fork bomb, a network download handed straight to a shell or an interpreter, or a command that prints the whole environment. When one is needed, the human runs it outside the agent.

## Cadence and ledger

Findings persist in `.workspace/local/security/findings.jsonl`, never committed: open rows map unfixed vulnerabilities. A dismiss reason keeps a closed item closed. The first run is the baseline. Scan weekly: Claude Security scheduled scans where available, else `/loop 1w /security-scan`. Fixes are bounded patches in a reviewed PR. A fixed finding class becomes a scan rule or an eval. Format and steps: [`references/cadence-ledger.md`](references/cadence-ledger.md). The ledger is the only file this skill writes.

## Process

### 0. Prepare the local folder
```bash
mkdir -p .workspace/local/security
```

The folder holds the ledger. `.workspace/local/` is never committed.

Then read the ledger ([`references/cadence-ledger.md`](references/cadence-ledger.md#each-run), step 1).

### 1. Static analysis (Grep patterns)

This edition has no bundled scanner. Run each pattern in the table below with Grep over the target path. Skip binary files, lock files and vendored folders. Report every hit as `file:line` with its label. Never print a matched credential value.

```text
LABEL                                    PATTERN (regex)
hardcoded credential                     (?i)(password|passwd|secret|api_key|apikey|access_token)\s*=\s*["'][^"']{8,}
private key in file                      BEGIN (RSA|EC|DSA|OPENSSH) PRIVATE KEY
AWS credential                           (?i)(aws_access_key_id|aws_secret_access_key)\s*=\s*\S+
eval() call, review for injection        eval\s*\(
os.system(), prefer subprocess           os\.system\s*\(
subprocess shell=True, injection risk    shell=True
possible SQL injection via % formatting  (?i)sql\s*=\s*["'].*%s
innerHTML assignment, XSS risk           innerHTML\s*=
dangerouslySetInnerHTML, XSS risk        dangerouslySetInnerHTML
key in a Dockerfile ENV or ARG           (?im)^\s*(ENV|ARG)\s+\S*(key|token|secret|password|credential)\S*[= ]\S{16,}
key in a compose or config YAML file     (?im)^\s*-?\s*\S*(key|token|secret|password|credential)\S*\s*[:=]\s*["']?[A-Za-z0-9_\-./+=:]{16,}
```

A value that is a variable reference (`${...}`, `$NAME`, `os.environ`) is not a finding. Then propose the ecosystem's audit command (step 2) for the user to approve.

### 2. Dependency Audit
Run for detected stack:
- Node.js: `npm audit`
- Python: `pip-audit` (if installed) or `safety check`
- Go: `govulncheck ./...` (if installed)
- Rust: `cargo audit`
- Java: OWASP dependency-check (if configured)

The audit tools reach the network, and step 2.5 checks the install-time supply chain. What each tool sends, and the supply-chain checks, are in [`references/dependencies.md`](references/dependencies.md). Skip any tool the user doesn't want run.

### 3. Secret Detection
Check for secrets in git history:
```bash
git log --all -i -G'(password|secret|token|api[_-]?key)[[:space:]]*[:=]' --pretty=format:'%h %ad %an' --date=short --name-only -- '*.env' '*.key' '*.pem' 2>/dev/null | head -40
```

This lists commits and files only (it never prints values). Open a specific commit to confirm, but never paste secret values into the report; tell the user to rotate anything found.

### 4. Auth/Authz Spot Check
For web archetypes: identify all API endpoints and verify auth middleware is applied.

### 5. Input Validation Check
Scan for user input without sanitization.

## Report Format

```
=== SECURITY SCAN REPORT ===
Date: <timestamp>
Target: <path>

CRITICAL: N
HIGH:     N
MEDIUM:   N
LOW:      N

[CRITICAL] src/auth.ts:45 — Hardcoded API key
[HIGH] src/db.ts:12 — SQL query built with string concatenation
...

DEPENDENCY AUDIT: N vulnerabilities found

OVERALL POSTURE: Clean | Needs attention | Requires immediate action
```

Update the ledger before the report, and put the delta (new, fixed, still open) first ([`references/cadence-ledger.md`](references/cadence-ledger.md#each-run), steps 2–3).

## Obstacles

If this skill runs as a dispatched unit and hits something that blocks or degrades the work, do not wait for a human who is not there and do not silently ship a degraded result — return the Obstacles block from [lore/obstacles.md](../../lore/obstacles.md) (fields: STATUS, OBSTACLE, BLOCKER, SEVERITY, WORKAROUND, RECURRENCE, SCOPE, NEXT) to the caller alongside whatever you completed; interactively, say the same in prose.

## Completion Signal

"Security-scan complete. <N findings: N critical, N high>. Posture: <overall posture>. Model: <unchanged | switched to X at step N>."
