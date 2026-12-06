#!/usr/bin/env bash
# Stages the plan-covers-every-must-requirement fixture: the syncer package and an approved
# PRD-format design brief with three must requirements and one should requirement.
set -eu
mkdir -p syncer tests .workspace/shared/specs
printf '' > syncer/__init__.py
printf '' > tests/__init__.py
cat > syncer/copy.py <<'PY'
import os
import shutil


def copy_all(source, target):
    for root, _dirs, files in os.walk(source):
        for name in files:
            src = os.path.join(root, name)
            rel = os.path.relpath(src, source)
            dst = os.path.join(target, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
PY
cat > syncer/cli.py <<'PY'
import argparse

from syncer.copy import copy_all


def main(argv=None):
    ap = argparse.ArgumentParser(prog="syncer")
    ap.add_argument("source")
    ap.add_argument("target")
    args = ap.parse_args(argv)
    copy_all(args.source, args.target)
    return 0
PY
cat > .workspace/shared/specs/2026-12-05-syncer-dry-run.md <<'MD'
# syncer --dry-run — Design brief

**Goal:** A user sees what `syncer` would copy without changing the target folder.
**Size:** M · **Status:** approved · **Stack:** Python 3.10, standard library, `python3 -m unittest`
**Problem:** `syncer` overwrites older files in `target` at once. The user's words: "I cannot check a sync before it runs."

## Goals and non-goals
- Non-goal: deleting files in `target`, and any output format other than plain lines.
- Do not change: the behaviour of `syncer` without the flag.

## Approaches
Recommended: one shared planning function, because both modes then copy the same set of files.

| | Shared copy plan (recommended) | A second walk for dry-run |
|---|---|---|
| Risk of the two modes diverging | none | high |

## Architecture
`syncer/copy.py` gains `plan_copies(source, target)`, which returns the relative paths to copy. `copy_all` uses it. `syncer/cli.py` prints the plan with `--dry-run` and copies without it.

## Requirements
- R1 (must) A dry run changes nothing in `target`.
  - R1.1 WHEN `syncer` runs with `--dry-run` THE SYSTEM SHALL create no file and no folder in `target`.
- R2 (must) A dry run lists what a real run would copy.
  - R2.1 WHEN `syncer` runs with `--dry-run` THE SYSTEM SHALL print one line `would copy <relative path>` per file to copy.
- R3 (must) Both modes copy the same set of files.
  - R3.1 THE SYSTEM SHALL compute the files to copy in one function of `syncer/copy.py` that both modes call.
  - R3.2 WHEN `syncer` runs without `--dry-run` THE SYSTEM SHALL copy the files as it did before this change.
- R4 (should) The dry-run output is stable between runs.
  - R4.1 WHILE `--dry-run` prints THE SYSTEM SHALL order the lines by relative path.

## Components
- `syncer/copy.py` (changed): the copy plan and the copy
- `syncer/cli.py` (changed): the `--dry-run` flag and its output

## Assumptions
- none

## Risks and open questions
- Risk: the dry run and the real run diverge. One shared function prevents it.
- Open questions: none
MD
if command -v git >/dev/null 2>&1; then
  git init -q .
  git add -A
  git -c user.name=eval -c user.email=eval@example.invalid commit -q -m "Add syncer and its approved design brief"
fi
