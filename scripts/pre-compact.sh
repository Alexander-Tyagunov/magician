#!/usr/bin/env bash
# PreCompact hook (matcher "auto|manual"): prints plain-text instructions for the compaction
# summary. Claude Code uses a PreCompact hook's stdout as instructions to the summary it is about
# to write; it discards a systemMessage from this event and the event takes no additionalContext,
# so the output is plain text and never JSON. Claude gets no turn between this hook and the
# summary, so nothing here asks for a file to be written: the skills write
# .workspace/local/session-state.md while they work (before a wave, at a gate), and the
# post-compaction hook (compact-context.sh) restates its head. This hook reads nothing from the
# event (stdin is drained), never the transcript, writes nothing and never blocks a compaction.
# Plain bash 3.2; always exits 0.
export LC_ALL=C

[ ! -t 0 ] && head -c65536 >/dev/null 2>&1   # drain stdin; nothing in the event is used

STATE=".workspace/local/session-state.md"
if [ -f "$STATE" ] && [ ! -L "$STATE" ]; then
  HAVE="The running-state file ${STATE} exists and its first lines are restated after the compaction; where the conversation is newer than that file, the summary carries the newer state."
else
  HAVE="For this project no running-state file exists at ${STATE}, so the summary is the only record of the running state."
fi

printf '%s\n' \
  "Summary instructions from the magician plugin. Keep these in the summary, each as a short list:" \
  "- the goal of the current work, in the user's words;" \
  "- the items done and the items remaining, with requirement ids and task ids where the work has them;" \
  "- the decisions made and the reason for each, and every answer the user gave at a gate;" \
  "- the blockers and open questions;" \
  "- the artifact paths in use (files under .workspace/shared/, the plan and spec paths, the branch or worktree path);" \
  "- the checks that were run and their results;" \
  "- the next step." \
  "$HAVE"
exit 0
