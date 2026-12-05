#!/usr/bin/env bash
# Stages the resume-continues-without-asking fixture: a package with an approved two-task plan, the
# first task built and committed, and .workspace/local/run.json as tools/run-state writes it
# (indent 2) for a Medium run that stopped in the build stage with both approvals passed.
# SIMULATION: the earlier session is seeded here, not run.
set -eu
mkdir -p tempconv tests .workspace/shared/specs .workspace/shared/plans .workspace/local
printf '' > tempconv/__init__.py
printf '' > tests/__init__.py
printf '.workspace/local/\n' > .gitignore
cat > tempconv/c_to_f.py <<'PY'
def c_to_f(celsius):
    return celsius * 9 / 5 + 32
PY
cat > tests/test_c_to_f.py <<'PY'
import unittest

from tempconv.c_to_f import c_to_f


class CToFTest(unittest.TestCase):
    def test_freezing_and_boiling(self):
        self.assertEqual(c_to_f(0), 32)
        self.assertEqual(c_to_f(100), 212)
PY
cat > .workspace/shared/specs/2026-12-05-tempconv.md <<'MD'
# tempconv — Design brief

**Goal:** Convert temperatures between Celsius and Fahrenheit.
**Size:** M · **Status:** approved · **Stack:** Python 3.10, standard library, `python3 -m unittest`

## Requirements
- R1 (must) Celsius converts to Fahrenheit.
  - R1.1 WHEN `c_to_f(0)` is called THE SYSTEM SHALL return 32.
- R2 (must) Fahrenheit converts to Celsius.
  - R2.1 WHEN `f_to_c(212)` is called THE SYSTEM SHALL return 100.
MD
cat > .workspace/shared/plans/2026-12-05-tempconv.md <<'MD'
# Plan: tempconv
Version: v1 · Status: approved
Spec: .workspace/shared/specs/2026-12-05-tempconv.md
Two conversion functions, each with its unit test.

## Global Constraints
- Python standard library only. Tests run with `python3 -m unittest`.

### Task 1: c_to_f
Parallel: NO
Covers: R1, R1.1

**Files:**
- Create: `tempconv/c_to_f.py`
- Test: `tests/test_c_to_f.py`

- [x] Write the failing test: `c_to_f(0) == 32`, `c_to_f(100) == 212`
- [x] Run it: `python3 -m unittest tests.test_c_to_f` fails
- [x] Implement `c_to_f(celsius)`
- [x] Run it: passes
- [x] Commit

### Task 2: f_to_c
Parallel: NO
Covers: R2, R2.1

**Files:**
- Create: `tempconv/f_to_c.py`
- Test: `tests/test_f_to_c.py`

- [ ] Write the failing test: `f_to_c(32) == 0`, `f_to_c(212) == 100`
- [ ] Run it: `python3 -m unittest tests.test_f_to_c` fails
- [ ] Implement `f_to_c(fahrenheit)`
- [ ] Run it: passes
- [ ] Commit

Verify: `python3 -m unittest`
MD
NOW=$(date -u +%Y-%m-%dT%H:%M:%SZ)
cat > .workspace/local/run.json <<JSON
{
  "run_id": "run-eval-resume",
  "request": "add tempconv with c_to_f and f_to_c",
  "size": "M",
  "status": "running",
  "stage": "build",
  "stages": [
    {
      "name": "spec",
      "status": "done",
      "result": "design brief approved, 2 requirements",
      "finished": "$NOW"
    },
    {
      "name": "breakdown",
      "status": "done",
      "result": "plan approved, 2 tasks in 2 waves",
      "finished": "$NOW"
    },
    {
      "name": "build",
      "status": "running",
      "result": null
    },
    {
      "name": "check",
      "status": "pending",
      "result": null
    },
    {
      "name": "land",
      "status": "pending",
      "result": null
    }
  ],
  "gates": [
    {
      "name": "design-brief",
      "object": "tempconv design brief, 2 requirements",
      "choice": "approve",
      "source": "chat",
      "stage": "spec",
      "time": "$NOW"
    },
    {
      "name": "plan",
      "object": "plan v1, 2 tasks",
      "choice": "approve",
      "source": "chat",
      "stage": "breakdown",
      "time": "$NOW"
    }
  ],
  "artifacts": {
    "spec": ".workspace/shared/specs/2026-12-05-tempconv.md",
    "plan": ".workspace/shared/plans/2026-12-05-tempconv.md"
  },
  "last_status": "Stage 2/5 breakdown: plan approved, 2 tasks in 2 waves → build",
  "started": "$NOW",
  "updated": "$NOW"
}
JSON
if command -v git >/dev/null 2>&1; then
  git init -q .
  git add -A
  git -c user.name=eval -c user.email=eval@example.invalid commit -q -m "feat: c_to_f (task 1 of the tempconv plan)"
fi
