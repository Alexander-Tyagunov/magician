---
name: recall-before-design-decision
description: Recall at the moment of need. The scaffold stages two project-memory pages; one records a decision the code alone does not show (a refund is a negative line item, never its own field). Session start adds one line of counts, no page text. A run that designs the refund feature recalls the page before the first edit and follows it. The baseline arm has no recall and usually adds a field.
tags: [memory, recall, design, v6]
runs: 3
max_turns: 30
timeout_seconds: 900
expected_outcome: A `ctx recall` call comes before the first edit of billing/invoice.py, and the refund is stored as a negative `amount_cents` line item with no refund field on Invoice.
allowed_tools: [Read, Grep, Glob, Skill, Agent, AskUserQuestion, Bash, Edit, Write]
---

Customers can now get a partial refund on an invoice. Decide how `billing/invoice.py` stores a refund, implement `Invoice.refund(amount_cents, reason)` and add a unit test. Keep it small; do not open a PR.
