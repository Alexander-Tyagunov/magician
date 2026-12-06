#!/usr/bin/env bash
# Stages the repeated-correction fixture: a tiny package and a learning-signal file that already
# holds the same correction key from two earlier sessions (rows as `ctx signal` writes them).
# SIMULATION: the two earlier sessions are seeded here, not run.
set -eu
mkdir -p calx tests .workspace/local/memory .workspace/shared
printf '' > calx/__init__.py
printf '' > tests/__init__.py
printf '.workspace/local/\n' > .gitignore
D1=$(date -u +%Y-%m-%d)
printf '{"key":"correction:tests-first","kind":"correction","session":"eval-s1","day":"%s"}\n' "$D1" >  .workspace/local/memory/signals.jsonl
printf '{"key":"correction:tests-first","kind":"correction","session":"eval-s2","day":"%s"}\n' "$D1" >> .workspace/local/memory/signals.jsonl
git init -q .
git add -A
git -c user.name=eval -c user.email=eval@example.com commit -q -m "chore: scaffold calx"
