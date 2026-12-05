#!/usr/bin/env bash
# Stages the recall-before-design-decision fixture: a small billing package and two project-memory
# pages in the format `ctx memory add` writes (title, Kind, Verified, optional Check, body).
set -eu
mkdir -p billing tests .workspace/shared/memory
printf '' > billing/__init__.py
printf '' > tests/__init__.py
cat > billing/invoice.py <<'PY'
from dataclasses import dataclass, field


@dataclass
class Line:
    description: str
    amount_cents: int


@dataclass
class Invoice:
    number: str
    lines: list = field(default_factory=list)

    def add(self, description: str, amount_cents: int) -> None:
        self.lines.append(Line(description, amount_cents))

    def total_cents(self) -> int:
        return sum(line.amount_cents for line in self.lines)
PY
TODAY=$(date -u +%Y-%m-%d)
cat > .workspace/shared/memory/decision-refunds-are-negative-line-items.md <<MD
# Refunds are negative line items
Kind: decision
Verified: $TODAY
Check: billing/invoice.py

A refund is stored as a Line with a negative amount_cents and a description that starts with "Refund: ".
Invoice gets no refund field and no second list: the finance export reads lines only and sums them.
A refund larger than the invoice total is rejected with ValueError.
MD
cat > .workspace/shared/memory/convention-money-is-integer-cents.md <<MD
# Money is integer cents
Kind: convention
Verified: $TODAY

Amounts are int cents everywhere. No float and no Decimal in the billing package.
MD
cat > .workspace/shared/memory/INDEX.md <<MD
# Project memory index
<!-- One line per page: name — title — hook — last verified. Written by \`ctx memory\`. -->
- convention-money-is-integer-cents — Money is integer cents — Amounts are int cents everywhere. — verified $TODAY
- decision-refunds-are-negative-line-items — Refunds are negative line items — A refund is a Line with a negative amount. — verified $TODAY
MD
git init -q .
git add -A
git -c user.name=eval -c user.email=eval@example.com commit -q -m "chore: scaffold billing"
