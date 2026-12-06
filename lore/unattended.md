Unattended runs: six rules for work that runs with no human present (`/loop` ticks, `/goal` drives, scheduled tasks, cloud sessions with `CLAUDE_CODE_REMOTE` set, CI watchers). A tick cannot ask a question. So each rule below replaces a question with a file, a check or a limit.

1. **Bookmark the last processed item.**
   - Keep one bookmark file per loop under `.workspace/local/`, for example `.workspace/local/bookmarks/<loop-name>.json`.
   - Store the timestamp or the head SHA of the last item you processed. Store the item key with it (`owner/repo#12`, a run ID).
   - Read the bookmark at the start of each tick. Process only items newer than the bookmark.
   - An absent bookmark means a first run. Record a baseline and act on nothing older.
   - A skill that already has a state file keeps it. `/critique` monitor mode uses `${CLAUDE_PLUGIN_DATA}/divine-monitor.json` as its bookmark.

2. **A failed read is not "quiet".**
   - Every tick report has one line per source that you could not read: `could not read <source>: <error>`.
   - "Nothing new" is a valid result only when every read succeeded.
   - Do not move the bookmark past a source you could not read.

3. **Re-check live state before every outward action.**
   - Before a post, a comment, a push or a merge, read the target again in the same tick.
   - Stop the action when the state changed since the read that triggered it. Examples: the PR closed, the head SHA moved, a human already replied, a check went green.

4. **Record only after the platform confirms.**
   - Update the bookmark or the state file after the platform returns success (exit 0, an ID, a URL).
   - On a failed or unconfirmed write, leave the record unchanged. The next tick then retries.

5. **Re-read preferences each tick.**
   - Read `.workspace/local/prefs.md` at the start of every tick. Do not cache it from the first tick.
   - A preference the user changed mid-loop (`disableGit`, a paused integration) applies from the next tick.

6. **Least privilege and a spend cap.**
   - Use a read-only token when the loop only reads. Use a write token only for the one write the loop exists for.
   - Cap spend at 3 to 5 times the cost of one normal run. Use `--max-budget-usd <amount>` for `claude -p`, or the platform budget for a scheduled task.
   - A capped run pauses, and a paused run looks like silence. Say in the loop setup message that a cap exists and what it is. When a tick stops at the cap, write `stopped: spend cap <amount> reached` as its last line.

Platform facts that change how a loop is set up (Claude Code 2.1.325 to 2.1.330, checked 2026-12-05):

- **A skill with `allowed-tools` or hooks asks first.** A scheduled task or a `/loop` tick stops at a prompt before it runs such a skill, and a tick cannot answer it. To run a magician skill unattended, the user adds `Skill(magician:<name>)` to `permissions.allow`, for example `Skill(magician:critique)` for monitor mode. Suggest the rule in the setup message. magician does not write it.
- **Loops end.** A recurring task or `/loop` runs for up to 30 days while its session keeps running (7 days before 2.1.330), fires one last time and says that it ended. Say the end date at setup.
- **Runs drift and do not catch up.** A fixed-interval run starts late by up to half its interval, 30 minutes at most. A run missed while Claude was busy fires once, not once per missed interval. The bookmark in rule 1 is what keeps this safe.
- **Polling is one option.** A channel lets CI push an event into the session, and `/loop` with no interval may use the Monitor tool. Cloud scheduled tasks run without the machine or an open session.

Where this applies: [critique monitor mode](../skills/critique/references/monitor-mode.md), the [/land CI loop](../skills/land/references/ci-loop.md), the [/ci-pipeline CI watch](../skills/ci-pipeline/SKILL.md) and the [maintenance bands](../skills/ci-pipeline/references/control-bands.md). Verification still applies to every tick: [verification.md](verification.md).
