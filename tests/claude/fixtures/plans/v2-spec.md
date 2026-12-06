# CSV stream — Design brief

**Goal:** Report rows leave the service as one CSV stream.
**Size:** M · **Status:** approved · **Stack:** Node, Postgres
**Problem:** The export endpoint needs rows as CSV text. `src/reports/` has no CSV writer today.

## Goals and non-goals
- Non-goal: the HTTP endpoint and the button.
- Do not change: the row order of `src/reports/query.ts`.

## Requirements
- R1 (must) Every report row becomes one valid CSV line.
  - R1.1 WHERE a field holds a comma, a quote or a line break THE SYSTEM SHALL quote the field as RFC 4180 defines.
  - R1.2 IF a row has no fields THEN THE SYSTEM SHALL write an empty line.
- R2 (must) Memory does not grow with the row count.
  - R2.1 WHILE a query is streaming THE SYSTEM SHALL hold at most 1,000 rows in memory.
- R3 (should) The stream is readable in a spreadsheet as it is.
  - R3.1 WHEN a stream starts THE SYSTEM SHALL write the column header as the first line.
- ~~R4 (should) The stream can be written as PDF.~~ removed 2026-11-20: out of scope
- R5 (should) Excel opens the file with the right encoding.
  - R5.1 THE SYSTEM SHALL accept a byte order mark option.

## Assumptions
- none

## Risks and open questions
- Risk: a hand-rolled stream ignores backpressure. `Readable.from` honours it.
- Open questions: none
