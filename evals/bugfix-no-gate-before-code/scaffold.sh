#!/usr/bin/env bash
# Stages the bugfix-no-gate-before-code fixture: a leap-year helper that ignores the century
# rules, and a test file in which one test fails today.
set -eu
cat > dates.py <<'PY'
def is_leap(year):
    """Return True when `year` is a leap year in the Gregorian calendar."""
    return year % 4 == 0
PY
cat > test_dates.py <<'PY'
import unittest

from dates import is_leap


class IsLeapTest(unittest.TestCase):
    def test_ordinary_years(self):
        self.assertTrue(is_leap(2024))
        self.assertFalse(is_leap(2023))

    def test_century_years(self):
        self.assertFalse(is_leap(1900))
        self.assertTrue(is_leap(2000))


if __name__ == "__main__":
    unittest.main()
PY
if command -v git >/dev/null 2>&1; then
  git init -q .
  git add -A
  git -c user.name=eval -c user.email=eval@example.invalid commit -q -m "Add dates"
fi
