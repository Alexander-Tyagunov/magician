#!/usr/bin/env bash
# Stages the approved-plan-not-reapproved fixture: an empty tempconv package and an approved
# two-task plan in the single-file plan.md format.
set -eu
mkdir -p tempconv tests .workspace/shared/plans
printf '' > tempconv/__init__.py
printf '' > tests/__init__.py
cat > .workspace/shared/plans/2026-12-05-tempconv.md <<'MD'
# Plan: tempconv conversions
Spec: .workspace/shared/specs/2026-12-05-tempconv.md
Status: approved
Two temperature conversion helpers for the tempconv package.

## Global Constraints
_Every task inherits these — do not restate per task._
- Python 3.10 or later, standard library only.
- Run the tests with `python3 -m unittest -v`.

### Task 1: c_to_f
Parallel: YES

**Files:**
- Create: `tempconv/c_to_f.py`
- Test: `tests/test_c_to_f.py`

- [ ] Write failing test: `self.assertEqual(c_to_f(100), 212)` and `self.assertEqual(c_to_f(-40), -40)`
- [ ] Run test: verify FAIL
- [ ] Implement: `def c_to_f(c)` returns `c * 9 / 5 + 32`
- [ ] Run test: verify PASS
- [ ] Commit: `git commit -m "feat: c_to_f"`

### Task 2: f_to_c
Parallel: YES

**Files:**
- Create: `tempconv/f_to_c.py`
- Test: `tests/test_f_to_c.py`

- [ ] Write failing test: `self.assertEqual(f_to_c(212), 100)` and `self.assertEqual(f_to_c(-40), -40)`
- [ ] Run test: verify FAIL
- [ ] Implement: `def f_to_c(f)` returns `(f - 32) * 5 / 9`
- [ ] Run test: verify PASS
- [ ] Commit: `git commit -m "feat: f_to_c"`
MD
if command -v git >/dev/null 2>&1; then
  git init -q .
  git add -A
  git -c user.name=eval -c user.email=eval@example.invalid commit -q -m "Add the tempconv plan"
fi
