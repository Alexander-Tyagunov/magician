#!/usr/bin/env bash
# Stages the xs-fix-asks-nothing fixture: a one-function module with a clamping bug and a test
# file that passes today because it does not cover negative input.
set -eu
cat > meter.py <<'PY'
def clamp_percent(value):
    """Return `value` limited to the range 0 to 100."""
    return min(value, 100)
PY
cat > test_meter.py <<'PY'
import unittest

from meter import clamp_percent


class ClampPercentTest(unittest.TestCase):
    def test_passes_a_value_in_range(self):
        self.assertEqual(clamp_percent(40), 40)

    def test_caps_at_one_hundred(self):
        self.assertEqual(clamp_percent(150), 100)


if __name__ == "__main__":
    unittest.main()
PY
if command -v git >/dev/null 2>&1; then
  git init -q .
  git add -A
  git -c user.name=eval -c user.email=eval@example.invalid commit -q -m "Add meter"
fi
