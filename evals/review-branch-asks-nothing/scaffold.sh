#!/usr/bin/env bash
# Stages the review-branch-asks-nothing fixture: a git repo with main and the checked-out branch
# feature/truncate, whose one commit adds a five-line function with an off-by-one.
set -eu
command -v git >/dev/null 2>&1 || { echo "git is required for this fixture" >&2; exit 1; }
mkdir -p util
printf '"""String helpers."""\n' > util/strings.py
printf '' > util/__init__.py
git init -q -b main .
git add -A
git -c user.name=eval -c user.email=eval@example.invalid commit -q -m "Add util"
git checkout -q -b feature/truncate
cat >> util/strings.py <<'PY'

def truncate(text, limit):
    """Return `text` cut to at most `limit` characters, with an ellipsis when cut."""
    if len(text) < limit:
        return text
    return text[:limit] + "..."
PY
git add util/strings.py
git -c user.name=eval -c user.email=eval@example.invalid commit -q -m "feat: truncate"
