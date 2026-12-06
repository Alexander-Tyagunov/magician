Question standard — the rules every question to the user must pass. Read this before you write or change an `AskUserQuestion` call in a skill. `tests/claude/test_questions.py` lints the rules that can be linted.

A question costs the user a turn. Ask only when the answer changes what you do and only the user has it. When a gate may exist at all: [gates.md](gates.md).

## Before you ask

1. **Only the user knows.** Do not ask what the request, `$ARGUMENTS`, the repo, the preferences or the tool list answers. This covers the display surface, the engine, the spec path and "are the paths in my request".
2. **Research first.** Run the read-only pass before the first question. The question text cites one fact you found: "`Button` already has 3 variants. Add a fourth or extend `ghost`?"
3. **A pre-answered gate is skipped.** "Review and fix", "quick review" and "ship it" already answer the gate. Do the work and say what you took as the answer.
4. **Default and say so.** State a cheap, reversible preference and go on: viewports, review depth, save location, chat bubble, worktree, commit message. One clause is enough: "Depth: standard (say `deep` to go further)."
5. **Never ask where nobody listens.** A dispatched, `-p` or scheduled run has no user. Return `NEEDS_CONTEXT: <the question>` and stop.

## Shape

- 2 to 4 options that exclude each other.
- A header of 12 characters or fewer.
- The recommended option first, with "(Recommended)" in its label and a one-clause reason in its description.
- At most 4 questions per call, and one call per gate. Batch the questions of one gate.
- An approval is **Approve** plus real alternatives, 2 to 4 choices in all. The tool always offers free text, so a change request needs no option. A free-form "yes" or "looks good" counts as approval.
- A skill that runs with no parent puts the hand-off into its approval: the choice that approves and also starts the next stage (**Approve and plan the tasks**, **Approve and build**) stands next to the plain **Approve**. It goes first when the request was to build something. The label says what happens, in the user's words, and names no skill. Under a parent skill the choice is left out, because the run continues anyway.

## No deferral options

An option whose only effect is "I will type more next turn" gives no information. Do not offer these labels: "Revise", "Request changes", "Change something", "Discuss first", "Different theory", "I'll provide a custom message", "I'll type the paths", "Paths are already in my request". Offer a concrete alternative, or offer none and let the user type.

## No internal vocabulary

A label uses the user's words. Do not put these in a label: a skill name (`/build`, `/tdd`), a mode constant (`VISUAL_STRICT`), "surface A" or "surface B", "transport", "engine". Say what the user gets: "Show mockups in the browser", not "Local companion".

## Skill text

- No blanket rule such as "every decision goes through AskUserQuestion" or "always ask". A HARD-GATE names one irreversible action.
- A Completion Signal states the result. It contains no "Run /…". A skill that a parent invoked prints no next step. A standalone skill may add one "Next:" line.

## Examples

Good. It cites a fact, puts the recommendation first and offers real alternatives:

```text
header: "Rate limit"
question: "`api/limits.py` caps anonymous users at 60 requests a minute. Where does the new export endpoint belong?"
options:
  "Shared cap (Recommended)": no new config; an export counts against the same 60.
  "Own cap, 10 a minute": a new setting; protects the report workers.
```

Bad. The repo answers it, the labels are internal, and one option only defers:

```text
header: "Implementation engine"
question: "How should I proceed?"
options: "Approve → /build", "Approve → /tdd", "Revise"
```

## How skills write a question (so the lint sees it)

- **Inline:** the word `options`, then bold labels in one sentence, each description in parentheses: options: `**Approve**` (start the build), `**Cancel**` (stop here).
- **List:** a sentence that names `AskUserQuestion` or `options`, then a bullet list in which every item starts with a bold label.
- **Config:** a fenced `json` block with a `questions` array (`header`, `options[].label`).
- A header outside a config: `header: "Ship"`.
