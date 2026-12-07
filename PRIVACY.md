# Privacy policy — Magician (skills edition)

This policy covers the skills edition of magician, the copy listed in the Claude plugin directory.

## What this edition is

A set of Markdown instructions (skills and review agents) for Claude Code. It contains no programs of its own. The author operates no service for it and receives no data from your use of it.

## What Claude does when you run a skill

The skills direct Claude to work in your project with Claude Code's own tools, under Claude Code's permission settings:

- read files in the project;
- create and edit files, including source code, tests, and notes, specs and plans under `.workspace/`;
- run commands, such as your test suite, linters, `git`, and `gh` or `glab`;
- use the network: web search and documentation lookups, pushes and pull requests to your code host under your own account, and dependency audit tools that send package names and versions to their registry.

## Where data goes

Your conversation with Claude, including the file contents Claude reads, goes to Anthropic under Anthropic's terms and privacy policy, as in any Claude Code session. Data sent by a command or a search goes to the service that command or search talks to, under that service's terms. Files the skills write stay in your project until you commit and push them.

## Removing it

Uninstall the plugin with `/plugin uninstall magician`. Delete the `.workspace/` folder of a project to remove what the skills wrote there.

## Contact

Open an issue at https://github.com/Alexander-Tyagunov/magician/issues.
