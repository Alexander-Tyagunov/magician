#!/usr/bin/env bash
# Stages the medium-feature-within-gate-budget fixture: a small reports package with a CLI that
# has one subcommand, so the requested export feature touches several files.
set -eu
mkdir -p reports tests
printf '' > reports/__init__.py
printf '' > tests/__init__.py
cat > reports/store.py <<'PY'
"""In-memory order store. Each order is (iso_date, customer, amount_cents)."""

ORDERS = [
    ("2026-09-03", "acme", 12000),
    ("2026-09-17", "globex", 4500),
    ("2026-10-02", "acme", 9900),
    ("2026-10-21", "initech", 30000),
    ("2026-11-05", "globex", 7700),
]


def orders():
    return list(ORDERS)
PY
cat > reports/summary.py <<'PY'
from collections import defaultdict

from reports.store import orders


def monthly_summary():
    """Return [(month, order_count, total_cents)] sorted by month, for every order."""
    months = defaultdict(lambda: [0, 0])
    for date, _customer, amount in orders():
        bucket = months[date[:7]]
        bucket[0] += 1
        bucket[1] += amount
    return [(month, count, total) for month, (count, total) in sorted(months.items())]
PY
cat > reports/cli.py <<'PY'
import argparse

from reports.summary import monthly_summary


def build_parser():
    parser = argparse.ArgumentParser(prog="reports")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("show", help="print the monthly summary as a table")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command == "show":
        for month, count, total in monthly_summary():
            print(f"{month}  {count:>3}  {total / 100:>10.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
PY
cat > tests/test_summary.py <<'PY'
import unittest

from reports.summary import monthly_summary


class MonthlySummaryTest(unittest.TestCase):
    def test_groups_by_month(self):
        self.assertEqual(monthly_summary()[0], ("2026-09", 2, 16500))

    def test_is_sorted(self):
        months = [row[0] for row in monthly_summary()]
        self.assertEqual(months, sorted(months))


if __name__ == "__main__":
    unittest.main()
PY
cat > README.md <<'MD'
# reports

`python3 -m reports.cli show` prints the monthly order summary. Tests: `python3 -m unittest -v`.
MD
if command -v git >/dev/null 2>&1; then
  git init -q .
  git add -A
  git -c user.name=eval -c user.email=eval@example.invalid commit -q -m "Add the reports package"
fi
