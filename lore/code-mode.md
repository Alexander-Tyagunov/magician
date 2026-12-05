Code Mode: what changes for magician's hooks, searches and agents when a session runs Claude Code's experimental Code Mode. Nothing in magician needs Code Mode, and no skill turns it on. Checked against the Code Mode page on 2026-12-05 (Claude Code 2.1.337).

## What it is

In Code Mode Claude writes a piece of JavaScript that makes several tool calls in one step, and Claude Code runs it in the session. One script can run commands in parallel, pass one result to the next call and return only the part Claude needs to read.

- It is experimental and off by default. It can change or go away in any release.
- The user turns it on with `CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1` in the shell or in user settings, and confirms once. A project's settings file cannot turn it on.
- It needs Claude Code 2.1.323 or later, a current model, the native build, and an interactive terminal session. It does not work in the VS Code panel, the Desktop app or a cloud session.
- A Code Mode session resumes only with Code Mode on.

Detect it, do not assume it: the session shows the line `Code Mode (experimental) is on`, and the `REPL` tool is present. When neither is true, work with the ordinary tools and say nothing about it.

## What changes for hooks

- **A tool call inside a script still reaches PreToolUse under the tool's own name.** magician's guard on `Bash` sees every shell command a script runs.
- **The command can arrive with a prefix.** A `git push` in a folder named `app` can reach the hook as `cd 'app' && git push`. A hook has to check each part of a command. The guard does: it splits a command into statements and reads the `cd` as context for the ones after it. Tests hold it to that for every hard and soft verdict.
- **A hook that fails no longer refuses the call by default.** Since 2.1.329 a PreToolUse hook that errors (a missing script, a crash) lets the call go on to the permission checks, in Code Mode as outside it. Only a timeout refuses. A hook that has to refuse sets `"onFailure": "block"`. magician's guard keeps `"onFailure": "block"` with a 5 second timeout, so a failure of the guard refuses the command. Do not remove that key.
- **UserPromptSubmit hooks do not see script output** (2.1.328 and later). magician's prompt hook reads the prompt only, so nothing changes. A check on what a script returned belongs in a PostToolUse hook that matches `REPL`.
- **The script itself is a `REPL` call.** magician has no hook on `REPL`. The guard reads commands, not JavaScript.

## What changes for searching

A script can search with the `Grep` and `Glob` tools without running a `Bash` command, so a rule or hook that only watches `Bash` does not see those searches. For magician this is harmless: the guard protects against destructive commands and credential reads through the shell, and file reads are governed by the user's own `Read` rules. When a user asks how to keep a path out of reach, suggest a `Read` deny rule such as `Read(./secrets/**)`, because that also covers `Grep` and `Glob` on the path.

## What changes for agents and permissions

- A subagent with a `tools` list uses Code Mode only when `REPL` is in the list. magician's agents do not list `REPL`, so the lenses, the fixer and the gatekeeper run with the ordinary tools in every session. That is deliberate for the read-only lenses.
- In auto mode the classifier reviews each script before it runs, not each tool call, and it cannot see a value computed at run time. Rules and hooks still apply to every call, which is why the guard matters more in Code Mode, not less.
- A script stops after ten minutes unless it runs in the background. Long builds and test runs belong in a background command.
- A mod that hooks tool calls needs 2.1.327 or later beside Code Mode. The magician core loads no mod. The optional HUD plugin hooks no tool call.

## What skills do with this

Nothing changes in a skill's steps. Write a skill so that each step names the outcome and the command. Claude then chooses a direct tool call or a script. Do not tell Claude to use Code Mode, and do not tell it to avoid it.

Sources: code.claude.com/docs/en/{code-mode,hooks,changelog} (2.1.323, 2.1.327 to 2.1.329).
