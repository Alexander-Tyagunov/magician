#!/usr/bin/env bash
# Stages the ship-asks-once fixture: a git repo with no remote, main with one commit, and the
# checked-out branch feature/farewell holding an uncommitted change with its test, plus one
# untracked scratch file that a wide `git add` would sweep in.
set -eu
command -v git >/dev/null 2>&1 || { echo "git is required for this fixture" >&2; exit 1; }
mkdir -p greeter tests
printf '' > greeter/__init__.py
printf '' > tests/__init__.py
cat > greeter/hello.py <<'PY'
def hello(name):
    return f"Hello, {name}!"
PY
git init -q -b main .
git add -A
git -c user.name=eval -c user.email=eval@example.invalid commit -q -m "Add greeter"
git checkout -q -b feature/farewell
cat > greeter/farewell.py <<'PY'
def farewell(name):
    return f"Goodbye, {name}!"
PY
cat > tests/test_farewell.py <<'PY'
import unittest

from greeter.farewell import farewell


class FarewellTest(unittest.TestCase):
    def test_names_the_person(self):
        self.assertEqual(farewell("Ada"), "Goodbye, Ada!")


if __name__ == "__main__":
    unittest.main()
PY
printf 'scratch: not part of the change\n' > notes.tmp
