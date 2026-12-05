#!/usr/bin/env bash
# PostModelSwitch hook: after the model changed, adds one line of context naming the old and new
# model, since effort tables and prompt-cache behaviour differ per model, and asks for a retest of the
# last clean task type before unattended runs trust the new model. Plain text on stdout is
# the documented context form for this event.
#
# A switch Claude Code makes on its own (source "auto": an automatic fallback, for example after a
# safety classifier flagged a turn) reaches this event only. No hook runs before it, so nothing can
# hold it. For that source the line says the switch was automatic, that nothing held it, and that
# a review or security scan in progress continues on a different tier. The switch is also recorded
# as one line in .workspace/local/model-switches.log, when that folder already exists, so a report
# written later can state it. A model restored on resume (source "resume") prints nothing.
#
# Reads only from_model, to_model and source. Writes nothing but that one log line. Plain bash 3.2;
# always exits 0.
export LC_ALL=C

INPUT=""; [ ! -t 0 ] && INPUT=$(head -c65536 2>/dev/null | tr -d '\n\r')
[ -n "$INPUT" ] || exit 0
_field() {  # $1=key -> value when it is a plain model name or word, or nothing
  local re="\"$1\"[[:space:]]*:[[:space:]]*\"([A-Za-z0-9._:/-]{1,80})\""
  if [[ $INPUT =~ $re ]]; then printf '%s' "${BASH_REMATCH[1]}"; fi
}
FROM=$(_field from_model)
TO=$(_field to_model)
SOURCE=$(_field source)
[ -n "$TO" ] || exit 0
[ "$SOURCE" = resume ] && exit 0
[ "$FROM" = "$TO" ] && exit 0
[ -n "$FROM" ] || FROM="the previous model"

TAIL='re-check effort and cache assumptions, since the effort table and the prompt cache (invalidated by a model switch) differ per model; trust is per task type, so the last task type that ran clean is retested on the new model before unattended runs rely on it (lore/models.md).'

if [ "$SOURCE" = auto ]; then
  LOG=".workspace/local/model-switches.log"
  if [ -d ".workspace/local" ] && [ ! -L "$LOG" ]; then
    NOW=$(date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null)
    printf '%s auto %s -> %s\n' "$NOW" "$FROM" "$TO" >> "$LOG" 2>/dev/null
  fi
  printf 'magician: Claude Code switched the model on its own from %s to %s (an automatic fallback); nothing held this switch and the session stays on %s until it is changed back with /model. A review or security scan in progress now runs on a different tier: its report states the switch, and a lens whose result matters is run again on the intended model. Also %s\n' "$FROM" "$TO" "$TO" "$TAIL"
  exit 0
fi

printf 'magician: model changed from %s to %s; %s\n' "$FROM" "$TO" "$TAIL"
exit 0
