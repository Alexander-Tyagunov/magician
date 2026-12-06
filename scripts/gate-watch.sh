#!/usr/bin/env bash
# Monitor gate-watch (starts the first time the user runs /magician:spec or /magician:breakdown in
# a session; monitors/monitors.json has one entry per skill, both run this script).
# It prints the one line "gate-watch: listening" when it starts, so the session knows a listener
# is active and need not arm another one. Then, every 2 s, it looks for the newest open browser
# gate: a gate.json under .workspace/local/<kind>/<name>/state/ (or in the folder
# MAGICIAN_GATE_STATE names) that says open or paused and has no resolved-<gate> file beside it.
# It prints each page event of that gate once, as one line that starts with "gate-event: " and
# holds the WHOLE stored JSON line with control characters removed. The line is never cut: the
# server caps an event at 8 KiB, and a line over 16 KiB (not written by the server) is skipped and
# not recorded, exactly as wait-event skips it. Gate events are decision, approve and feedback
# lines that name the gate, and for the gate "plan" every step.* and plan.* line.
# A monitor starts once per session, so this one process serves every later gate too: when a gate
# closes it moves to the next open one. The ids already printed are kept in the file "cursor"
# beside the log, one per line, under the lock file "cursor.lock". The companion's wait-event
# reader uses the same two files, so an event is printed by one reader only. An id goes into the
# cursor only after its whole line was printed.
# Stops after 3 h (MAGICIAN_GATE_WATCH_MAX_SECONDS shortens that) or at session end; stops after
# 5,400 checks too, should the clock not move. Prints nothing else. Plain bash; always exits 0.
export LC_ALL=C
umask 077   # the cursor holds event ids of a private review: owner only
MAX_LINE=16384

MAX=${MAGICIAN_GATE_WATCH_MAX_SECONDS:-10800}
case "$MAX" in ''|*[!0-9]*) MAX=10800 ;; esac
POLLS=$((MAX / 2)); [ "$POLLS" -gt 0 ] || POLLS=1   # checks 2 s apart; 5400 is about 3 h
PINNED=${MAGICIAN_GATE_STATE:-}

# Sets GATE to the id in the gate record $1 when that gate is open or paused (empty otherwise).
gate_of() {
  local text
  GATE=""
  [ -f "$1" ] || return 0
  text=$(head -c 2048 "$1" | tr -d '\000-\037\177')
  case "$text" in *'"status":"open"'*|*'"status":"paused"'*) ;; *) return 0 ;; esac
  case "$text" in *'"id":"'*) ;; *) return 0 ;; esac
  text=${text#*\"id\":\"}
  text=${text%%\"*}
  case "$text" in ''|*[!A-Za-z0-9._-]*) return 0 ;; esac
  [ "${#text}" -le 64 ] || return 0
  GATE=$text
  return 0
}

# True when the gate GATE in the folder $1 still has something to print: it is not answered, or a
# click answered it and that click's event is not in the cursor yet.
pending() {
  local res="$1/resolved-$GATE" text id
  [ -f "$res" ] || return 0
  text=$(head -c 2048 "$res" | tr -d '\000-\037\177')
  case "$text" in *'"source":"page"'*'"event_id":"'*) ;; *) return 1 ;; esac
  id=${text#*\"event_id\":\"}
  id=${id%%\"*}
  [ -n "$id" ] || return 1
  [ -f "$1/cursor" ] && grep -qxF -- "$id" "$1/cursor" 2>/dev/null && return 1
  return 0
}

# Sets DIR and GID to the state folder and id of the gate to follow (both empty while there is
# none). Costs no process while no gate record exists.
locate() {
  local f best
  DIR=""; GID=""
  if [ -n "$PINNED" ]; then
    gate_of "$PINNED/gate.json"
    if [ -n "$GATE" ] && pending "$PINNED"; then DIR=$PINNED; GID=$GATE; fi
    return 0
  fi
  set -- .workspace/local/*/*/state/gate.json
  [ -f "$1" ] || return 0
  best=""
  for f in "$@"; do
    gate_of "$f"
    [ -n "$GATE" ] || continue
    pending "${f%/gate.json}" || continue
    if [ -z "$best" ] || [ "$f" -nt "$best" ]; then best=$f; DIR=${f%/gate.json}; GID=$GATE; fi
  done
  return 0
}

# Prints the byte offset of the end of the last complete line of $1 (0 when the file is missing).
complete_end() {
  local size tail_bytes
  [ -f "$1" ] || { echo 0; return 0; }
  size=$(wc -c < "$1" | tr -d ' ')
  [ "$size" -gt 0 ] || { echo 0; return 0; }
  if [ "$(tail -c 1 "$1" | wc -l | tr -d ' ')" = 1 ]; then
    echo "$size"
  else
    tail_bytes=$(tail -n 1 "$1" | wc -c | tr -d ' ')
    echo $((size - tail_bytes))
  fi
  return 0
}

# Takes the cursor lock of the folder $1 (exclusive creation). A lock left behind for 5 s by a
# reader that died is removed. Returns 1 when the lock cannot be taken.
lock() {
  local n=0
  while ! ( set -C; : > "$1/cursor.lock" ) 2>/dev/null; do
    n=$((n + 1))
    if [ "$n" -ge 50 ]; then rm -f "$1/cursor.lock" 2>/dev/null; n=0; LOCK_STEALS=$((LOCK_STEALS + 1)); fi
    [ "$LOCK_STEALS" -le 3 ] || return 1
    sleep 0.1
  done
  return 0
}

# Prints the gate events of GID in the bytes OFF..END of LOG that are not in the cursor yet.
emit() {
  local line id mine
  tail -c +$((OFF + 1)) "$LOG" | head -c $((END - OFF)) | tr -d '\000-\011\013-\037\177' | {
    while IFS= read -r line; do
      case "$line" in *'"id":"'*) ;; *) continue ;; esac
      mine=0
      case "$line" in
        *'"type":"decision"'*|*'"type":"approve"'*|*'"type":"feedback"'*)
          case "$line" in *"\"gate\":\"$GID\""*) mine=1 ;; esac ;;
        *'"type":"step.'*|*'"type":"plan.'*)
          [ "$GID" = plan ] && mine=1 ;;
      esac
      [ "$mine" = 1 ] || continue
      id=${line#*\"id\":\"}
      id=${id%%\"*}
      case "$id" in ''|*[!A-Za-z0-9._-]*) continue ;; esac
      [ -f "$DIR/cursor" ] && grep -qxF -- "$id" "$DIR/cursor" 2>/dev/null && continue
      # LC_ALL=C: the length is in bytes. An over-long line is not ours: skip it, record nothing.
      [ "${#line}" -le "$MAX_LINE" ] || continue
      printf 'gate-event: %s\n' "$line" || continue
      printf '%s\n' "$id" >> "$DIR/cursor" 2>/dev/null
    done
  }
  return 0
}

printf 'gate-watch: listening\n'
LOG=""; OFF=0; KEY=""
SECONDS=0; i=0
while [ "$i" -lt "$POLLS" ] && [ "$SECONDS" -lt "$MAX" ]; do
  i=$((i + 1))
  locate
  if [ -z "$DIR" ]; then
    sleep 2
    continue
  fi
  if [ "$DIR/$GID" != "$KEY" ]; then                 # first sighting, or another gate took over
    KEY="$DIR/$GID"; LOG="$DIR/events.jsonl"; OFF=0   # the cursor says what was printed before
  fi
  END=$(complete_end "$LOG")
  if [ "$END" -lt "$OFF" ]; then OFF=0; fi           # the log was replaced: read it from the start
  if [ "$END" -gt "$OFF" ]; then
    LOCK_STEALS=0
    if lock "$DIR"; then
      emit
      rm -f "$DIR/cursor.lock" 2>/dev/null
      OFF=$END
    fi
  fi
  sleep 2
done
exit 0
