# Privacy policy — Magician (skills edition)

This policy covers the skills edition of magician, the copy listed in the Claude plugin directory.

## Summary

This edition is a set of Markdown instructions for Claude Code. It runs nothing on its own and sends nothing anywhere. It has no hooks, no programs, no telemetry, no analytics and no account. The author runs no servers and receives no data from you.

## What it reads and writes

The edition itself reads and writes nothing. When you invoke a skill, Claude follows its instructions with Claude Code's own tools, under Claude Code's permission prompts: it reads files in your project, and it may write notes, specs and plans under `.workspace/` in that project. Those files stay on your computer unless you commit and push them.

## What leaves your computer

Nothing is sent by this edition. Your conversation with Claude, including file contents Claude reads, goes to Anthropic under Anthropic's own terms and privacy policy, as in any Claude Code session. A skill may propose a command that uses the network (for example `gh`, `glab` or a dependency audit tool); Claude Code asks before it runs, and the command talks to that service under your own account.

## Removing it

Uninstall the plugin with `/plugin uninstall magician`. Delete the `.workspace/` folder of a project to remove what the skills wrote there.

## Contact

Open an issue at https://github.com/Alexander-Tyagunov/magician/issues.
