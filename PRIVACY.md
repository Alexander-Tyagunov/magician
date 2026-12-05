# Privacy policy

Effective date: 2026-12-05.

This policy covers magician, the Claude Code plugin in this repository, from version 4.15.0 onwards. It explains what magician reads and stores on your computer, what it sends and to whom, and how to remove it.

## Summary

magician is open-source software that runs on your own computer. The author runs no servers and receives no data from you. There is no telemetry, analytics, crash reporting, usage statistics or account.

## What magician reads

- Project files that show which languages, frameworks and databases you use, such as package manifests and lock files. Stack detection never reads dotenv files.
- git metadata for the current project: branch, recent commits and the names of changed files.
- The records it saved in earlier sessions, listed below.
- When you run `/remember status` or ask for a context report, the `ctx` command reads the current session's transcript file for its token counts and model name only, and stores nothing from it.
- When `/security-scan` runs its local scan, the `magician-scan` command reads every file in the folder, dotenv files included. For each match it prints the file, the line and a short snippet into the conversation. For credential, key and private-key matches, including keys found in Dockerfiles, docker-compose files, LiteLLM configuration and unpacked mobile bundles, the snippet shows only the key name, never the value.
- When one of magician's own agents finishes, the `subagent-stop.sh` hook reads the last 4 KiB of that agent's transcript file, named by the hook event, to look for a line that starts with `STATUS: BLOCKED`, `STATUS: DEGRADED` or `STATUS: DONE`. For BLOCKED or DEGRADED it keeps the rest of that one line, at most 1 KB with control characters removed; for DONE it keeps only a `CLEAN` status with no text. The record goes to `.workspace/local/obstacles.jsonl` in your project, and nothing else from the transcript is kept. This is the one hook that reads a transcript; it runs only in a project that has a `.workspace/` folder.
- Hook events that carry a model name (`PostModelSwitch`) or a compaction trigger: the hooks read those fields and nothing else from the event. From a model switch the hook reads the two model names and the `source` field, and for a switch Claude Code made on its own it appends one line (time, old model, new model) to `.workspace/local/model-switches.log` in the project, when `.workspace/local/` exists.
- When STE-lite is on and Claude writes or edits a Markdown file under `.workspace/shared/` in your project, or one named by a glob in your `.magician/ste-paths` file, the `ste-lint-hook.sh` hook reads the file's path from the event and the bundled `ste-lint` command reads that file to check its prose. The findings (line numbers, rule ids and short messages, never the file's text beyond the word or identifier a rule names) go into the conversation; nothing is stored. The hook also reads your `.magician/ste`, `.magician/ste-paths` and `.magician/ste-terms` files when they exist.
- When you register the optional `kg-mcp` server yourself, it reads the code index for one repository. To mark results that changed since the index was built, it also reads the files it returns. It opens the index read-only, stores nothing and makes no network connections. Its answers go to the MCP client that started it, such as Claude Code or Codex, and become part of that conversation. magician does not register the server.

- The optional `magician-hud` plugin, which you install separately and the core plugin does not load, runs inside Claude Code on your computer. Its status band reads the session's context fill, cost and model through Claude Code's mods API, and the branch with `git branch --show-current`, the one command it runs. Its workflow pane reads `.workspace/local/session-state.md` and the list of this session's running subagents. It passes no command text anywhere, keeps these values in memory only, stores nothing and makes no network connections. The band and pane show them only to you.

magician does not store the text of your prompts, Claude's replies or your conversation transcripts, apart from the one status line described above.

## What magician stores on your computer

The plugin data folder is the folder Claude Code gives each plugin, usually `~/.claude/plugins/data/magician-<marketplace>/`, where the last part is the name of the marketplace you installed from. If Claude Code does not provide that folder, magician uses `~/.local/share/magician/` instead.

| Location | What is stored | How long it is kept |
|---|---|---|
| Plugin data folder | One record per session: time, folder, branch, commit count, names of changed files and a one-line summary taken from git | The newest 50 records |
| Same folder | Session start times, and per session the names of the lore guides not yet added to the conversation (the prompt hook removes a name once it adds the guide) | 30 days |
| Same folder | Per-project learnings (facts recorded with the `ctx` command and commit subjects that describe a decision, stored cut to 120 characters with links and backquotes removed), the log platform you use, and references you asked it to remember | Until you delete them or uninstall |
| Same folder | `conn/jira.token` and `conn/confluence.token`: the Jira and Confluence API tokens you entered, as plain text, each in a file only your user account can read (mode 0600, in a folder of mode 0700). See [Credentials](#credentials) | Rewritten at each session start; emptied when you clear the option; deleted when you uninstall |
| Same folder | Jira and Confluence memory: the names of people, projects, boards, epics, spaces, pages and repositories you work with, which the `/jira` and `/confluence` skills record without asking and announce with "Remembered" | Until you edit or delete `jira-memory.md` and `confluence-memory.md`, or uninstall |
| Same folder | Your integration opt-outs, the workspace mode you chose in `/setup`, and the pull requests `/critique` has reviewed with the commit it reviewed | Until you uninstall |
| Same folder | A short-lived cache of Jira and Confluence responses, reused for 30 seconds and replaced by later requests, and the time of the last request, used for pacing | Until you uninstall |
| Same folder | One launcher per bundled command in a `tools/` folder, in a subfolder per installed version: a two-line script that runs the command from the installed plugin, with no personal data | Rewritten each session; a version's subfolder is deleted once that version is no longer installed, the rest when you uninstall |
| Same folder | Small marker files, such as a note that a one-time or weekly message was shown | Until you uninstall |
| Same folder | Per project, the detected stack (archetype, technology names, log SDK names) with the git commit and the manifest file sizes it was read at, so the next session can skip the detection | Until the next detection or uninstall |
| Same folder | With `auto_format` on, one file per formatted file path holding the time of the last format (the path itself is stored as a checksum) | One hour |
| `.workspace/local/` in your projects | `obstacles.jsonl`, one line per finished magician agent run that reported a status (time, agent name, status, and for a blocked or degraded run the status line's text), `session-state.md`, the running state the planning and building skills write so a compaction loses nothing, and `model-switches.log`, one line (time, old model, new model) per automatic model switch | Until you delete them |
| `~/.claude/magician/` | Your magician preferences (status line, voice, STE-lite and lore settings), a copy of the status line renderer, and the local code index for repositories you index, including a local socket file while the optional index helper runs | Until you delete them |
| `~/.claude/magician/status/` | Per-session status line markers such as the active skill name and the session cost Claude Code reports to the status line (`<session>.cost`), written only while the status line is on | 7 days |
| `~/.claude/settings.json.bak-magician-ui-*` | Backups of your Claude Code settings, taken before `magician-ui` changes them, readable only by you | The newest 3 |
| `.workspace/` in your projects | Specs, plans, research notes, decision records, post-mortems, `/spec` designs and mockups, `/critique` and `/scrutinize` review diffs and round ledgers (one table per remediation round: tag, severity, `file:line`, a one-line finding, status and reason), and `/migrate` session state | Until you delete them |
| `.claude/agent-memory/<agent>/` in your projects | A `MEMORY.md` that Claude Code keeps for the `reviewer`, `sentinel` and `simplifier` agents (`memory: project`). The agents are told to record a finding class only after it recurs twice, with the `file:line` of both occurrences, and never code, secrets or personal data. The folder is tracked by git by default, so it is shared with everyone who clones the repository. For a private workspace, copy the agent into `.claude/agents/` with `memory: local`, which uses `.claude/agent-memory-local/<agent>/` instead. With Claude Code's auto memory off, no memory file is written | Until you delete them |
| `REVIEW.md` and `.claude/skills/verify/SKILL.md`, `.claude/skills/simplify/SKILL.md` in your projects | Written by `/setup` only when you choose them. `REVIEW.md` is the review contract for `/critique` and `/scrutinize`. The two skills are short delegators that Claude Code runs before each commit | Until you delete them |
| `.workspace/shared/plans/<date>-<feature>/` in your projects | The plan `/breakdown` writes as `plan.json`, the `plan.md`, `plan.html` and `plan.workflow.js` rendered from it, and earlier versions in `history/`. `plan.html` is a self-contained page: it opens from the file, loads no fonts, libraries or images from anywhere, and when served locally talks only to the local server on your machine. It embeds the same information as `plan.md`: file paths, test names, commands, diff sketches and effort and risk notes | Until you delete them |
| `.workspace/local/` in your projects | The `/spec` design preview's log of your clicks and chat messages, and its server files | Until you delete them |
| `.workspace/local/plans/<date>-<feature>/state/` in your projects | The plan page's review state while `/breakdown` serves it: `events.jsonl`, one line per action you take on the page (the text you typed in a change request or edit, the step id, a timestamp and the plan version); `state.json`, what Claude wrote back (version, step marks, its replies); `server.json`, the local server's port and token; `plan-watch.offset`, how far the monitor has read. The folder is gitignored and nothing in it leaves your machine | Until you delete them |
| `.magician/` in your projects | Optional voice, STE-lite (`ste`, `ste-paths`, `ste-terms`) and lore files you create yourself | Until you delete them |

The session record is not kept when you turn off the `session_history` option. Claude Code deletes the plugin data folder when you uninstall the plugin.

## What is sent, and to whom

magician sends data only to services you already use, and only when you use a feature that needs them:

- Your Jira and Confluence sites, at the URLs you configure, over HTTPS. Requests carry your token and whatever you asked Claude to read or change.
- GitHub or GitLab, through your own `gh` or `glab` login, when you use `/land`, `/ci-pipeline`, `/critique`, `/postmortem` or `/jira`, or when the CI monitor runs after `/ci-pipeline`. `/land` also pushes to your git remote.
- Vulnerability databases, when `/security-scan` runs a dependency audit: `npm audit` sends the dependency list to the npm registry; `pip-audit` sends package names and versions to PyPI (or OSV, if you choose it); `safety check` downloads Safety's vulnerability database and, when you use a Safety API key, sends the package list to Safety's servers; `govulncheck` asks the Go vulnerability database at vuln.go.dev about the modules you use, and the go command downloads any module missing from its cache from your module proxy (proxy.golang.org by default); and `cargo audit` downloads the RustSec advisory database from GitHub and, to spot yanked versions, fetches the crates.io index entry of each crate in Cargo.lock.
- Web search and web pages, through Claude Code's own web tools, which follow your permission settings. `/research` can hand a broad web question to Claude Code's bundled `/deep-research` workflow, with a question made from the public topic only; Claude Code shows its own prompt first. If you added the Context7 documentation MCP server, `/research`, `/critique` and `/migrate` may query it without a permission prompt.
- Websites you name, when `/migrate` uses the Claude in Chrome tools to open them in your browser. Each browser action goes through your normal permission prompt. Page text and captured network requests enter the conversation; the skill is told to mask secrets and stay read-only, and it asks in chat before typing into a page.
- Your own design pages, when `/spec` uses a Playwright MCP server, if you have one, to open and screenshot them.
- Nothing, when you open the `/spec` preview or the plan page: they load no script, font or image from the network. A hosted web font service is contacted from your browser only if you ask for such a font in a mockup.
- Claude Artifacts, when `/research`, `/spec`, `/postmortem`, `/perf`, `/scrutinize` or `/critique` offers to publish a result and you accept.
- Claude Artifacts, when `/breakdown` reviews a plan in artifact mode. It uses that mode only when you pass `--artifact`, or when Node is not installed and the session has the Artifact tool, and it says so in its "Plan ready" line. It then uploads `plan.html` and `plan.json` to claude.ai as a private artifact: file paths, test names, commands, diff sketches and effort and risk notes, the same information `plan.md` holds. Your review actions on that page are stored in the artifact's database, and Claude reads them from there. In the default local mode nothing is uploaded: the page is served from your machine and your review actions stay in `.workspace/local/`.

The hosts magician's own commands and the CLIs it calls reach are declared in the plugin manifest: `*.atlassian.net`, `api.github.com`, `github.com`, `gitlab.com`, `localhost` and `127.0.0.1`. A Jira or Confluence Server or Data Center host is the one you configure, and it cannot be listed there.

Each of these services handles your data under its own privacy policy. Nothing is sent to the author.

Text that magician adds to your session, such as lore, project notes and scan results, becomes part of your conversation. Claude Code sends your conversation to your model provider under Claude Code's and that provider's terms.

## Credentials

You enter Jira and Confluence settings in the plugin's options (`/plugin configure magician`). Claude Code stores the tokens in your system keychain, or in its credentials file where no keychain is available, and stores the other values in its settings.

At the start of each session, a magician hook copies the non-empty Jira and Confluence base URLs and emails into the session environment file that Claude Code provides. The hook also writes, in every session, the path of magician's data folder and a variable showing that it ran; these hold no personal data. A second hook adds one line to the same file that puts magician's launcher folder first on the PATH, which holds no personal data either. When the hook creates that file it is readable only by your user account, and Claude Code manages the file's lifetime. While a session runs, any command Claude runs in it can read the base URLs and emails from its environment.

The tokens do not go into that file. Up to 5.0 they did, and every command Claude ran inherited them. From 5.1 the hook stores each token a second time, as plain text, in its own file in the plugin data folder: `conn/jira.token` and `conn/confluence.token`, mode 0600 in a folder of mode 0700, so only your user account can read them. The `jira` and `confluence` commands read the token from that file (an environment variable of the same name, if you set one yourself, is used first). The token is not placed in the environment of the commands Claude runs, but any program running as you can read the file, including a command Claude runs that opens it through an interpreter: the safety guard refuses the common shell readers only. The hook never prints the values, leaves a symlinked file or folder alone, empties the file when you clear the option, writes nothing in a cloud session, and Claude Code removes the file with the data folder when you uninstall.

Tokens are sent only to the site you configured, over HTTPS; the commands refuse plain HTTP URLs unless the site runs on your own computer, pass the token to curl without putting it on the command line, and don't follow redirects. magician never writes tokens to your repositories or to settings files.

## How to delete everything

Steps 1 and 2 use magician's own commands, so ask Claude to run them while the plugin is still enabled, and in this order.

1. Run `magician-ui cleanup`. This removes the permission rules and auto-mode setting that versions 4.14 and earlier recorded adding to your settings.
2. Run `magician-ui disable --purge`. This removes magician's status line entry from your settings, the renderer copy, the status markers and your preferences. It refuses while cleanup still has recorded entries to remove, because cleanup needs magician's record of what it added; `--purge --force` purges anyway and leaves those entries.
3. Uninstall the plugin with `/plugin uninstall magician@magician`. Claude Code deletes the plugin data folder.
4. Delete `~/.claude/magician/` to remove the code index and anything left there, and `~/.local/share/magician/` if it exists.
5. Delete the `~/.claude/settings.json.bak-magician-ui-*` backups if you don't want them.
6. In each project, delete `.workspace/`, `.magician/`, `.claude/agent-memory/`, `.claude/agent-memory-local/`, `REVIEW.md` and the `verify` and `simplify` skills under `.claude/skills/` if you no longer want them. Files you committed from `.workspace/shared/` or `.claude/agent-memory/` stay in your git history.
7. Clear the Jira and Confluence options, and revoke the tokens on your sites if you no longer use them.

## Changes to this policy

Changes are recorded in the changelog and the repository history, and the effective date above is updated.

## Contact

Email tyagunov.alex@gmail.com with privacy questions. For questions that are not sensitive, you can also [open an issue on GitHub](https://github.com/Alexander-Tyagunov/magician/issues).
