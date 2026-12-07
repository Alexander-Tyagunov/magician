# Magician (skills edition)

This is the skills-only edition of magician for the Claude plugin directory: 17 skills and 5 review agents for the software lifecycle in Claude Code. It is made of Markdown instructions only; the hooks, the command guard and the bundled command-line tools of the full plugin are not part of it. When a skill runs, Claude reads and edits files in your project, runs commands such as tests and git, and may use the network, all through Claude Code's own tools and permission prompts.

## What it does

Each skill is a slash command, and Claude also picks the fitting one from your request:

| Stage | Skills |
|---|---|
| Set up | `/setup` |
| Research and design | `/research`, `/spec` |
| Plan | `/breakdown` |
| Build | `/tdd` (test first), `/build`, `/worktree` |
| Verify and review | `/check`, `/critique`, `/security-scan` |
| Ship and operate | `/land`, `/ci-pipeline`, `/postmortem`, `/perf`, `/diagnose` |
| Whole run | `/deliver` |
| Authoring | `/make-skill` |

The review agents (reviewer, sentinel, simplifier, verifier, guardian) read code and report findings. They change nothing.

## Example prompts

- "Use magician to add CSV export to the reports page: design it, plan it, build it test-first and review it."
- "/magician:diagnose the checkout total is wrong when a coupon and a gift card are combined"
- "/magician:critique review my branch against main before I open the pull request"

## Install

From the directory: open `/plugin` in Claude Code, find Magician and install it. Claude Code 2.1.330 or newer.

## No guard hook in this edition

The full edition blocks catastrophic shell commands with a hook. This edition cannot ship a hook, so nothing here blocks a command. Keep Claude Code's permission prompts on, and add `permissions.deny` rules for your credential paths; `/setup` prints a list to start from.

## What is missing compared with the full edition

- The destructive-command guard and every other hook (session context, stack guidance at session start, state kept across compaction).
- The local code index (`kg`), so skills search with Grep and Read instead.
- The plan walkthrough page and the local design preview server; plans are `plan.md` files approved in chat, and designs are shown in chat or on an artifact page.
- The bundled secret scanner; `/security-scan` runs the same patterns with Grep.
- Full edition only: the skills `/remember`, `/knowledge-graph`, `/jira`, `/confluence`, `/status-bar` and `/migrate`, the fixer and gatekeeper agents, the status line and the CI monitor.
- Stack-specific guidance (the full edition holds about 140 stack files).

## Get the full edition

The full edition installs from the author's GitHub marketplace. Remove this edition first, so two copies do not answer the same commands:

```text
/plugin uninstall magician
/plugin marketplace add Alexander-Tyagunov/magician
/plugin install magician@magician
```

Source, issues and the full documentation: https://github.com/Alexander-Tyagunov/magician

## License

MIT. See `LICENSE.md`. Privacy: see `PRIVACY.md`.
