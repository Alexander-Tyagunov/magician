#!/usr/bin/env bash
# Start the Magician companion server (design studio for /spec, live plan page for /breakdown).
# Usage: vc-start.sh <design-dir> <project-name>                           design mode
#        vc-start.sh <plan-dir>   <project-name> --plan [--options <list>] plan mode
#
# <project-name>: letters, digits, . _ - only (at most 64): it is part of the page URL and is shown
# in the page. Any other name is refused with {"error":...} before anything is created.
# --options (plan mode): which approve buttons the plan page shows, a comma list of approve,
# approve-stay, approve-build; the first is the primary button; approve must be in it. Without
# it: approve,approve-stay ("Approve plan" and "Approve, stay on this branch").
#
# Screens or plan files stay in <dir> (e.g. .workspace/shared/designs/<date>-<feature> or
# .workspace/shared/plans/<date>-<feature>). The companion's runtime state — the event log, the
# outbox, pid and server record — goes to the matching folder under .workspace/local/ (always
# gitignored), so companion traffic never lands in the shared tree. That folder is owner-only
# (0700) and every file in it is created 0600: the records hold the URL token, the log typed text.
#
# Prints one JSON object on stdout. Design mode: pid, port, token, project, url_base (it holds the
# token), latest_url, design_dir, screens_dir, state_dir, events_file, outbox_file. Plan mode: pid, port, token, project, url_base,
# plan_url, plan_dir, state_dir, events_file, state_file (the same object is kept as
# <state>/server.json). Exit 1 with {"error":...} on stderr when node is missing or the server
# does not start within 3 s.

set -euo pipefail

DIR=""; PROJECT_NAME=""; PLAN=0; OPTIONS=""; WANT_OPTIONS=0; HAVE_OPTIONS=0
for arg in "$@"; do
  if [ "$WANT_OPTIONS" = 1 ]; then OPTIONS="$arg"; WANT_OPTIONS=0; HAVE_OPTIONS=1; continue; fi
  case "$arg" in
    --plan) PLAN=1 ;;
    --options) WANT_OPTIONS=1 ;;
    --options=*) OPTIONS="${arg#--options=}"; HAVE_OPTIONS=1 ;;
    *) if [ -z "$DIR" ]; then DIR="$arg"; elif [ -z "$PROJECT_NAME" ]; then PROJECT_NAME="$arg"; fi ;;
  esac
done
[ -n "$DIR" ] || { echo "Usage: vc-start.sh <dir> <project-name> [--plan [--options <list>]]" >&2; exit 1; }
[ -n "$PROJECT_NAME" ] || { echo "Missing project-name" >&2; exit 1; }
DIR="${DIR%/}"
case "$PROJECT_NAME" in
  *[!A-Za-z0-9._-]*) echo '{"error":"project-name may hold only letters, digits, . _ - (it is part of the page URL)"}' >&2; exit 1 ;;
esac
[ "${#PROJECT_NAME}" -le 64 ] || { echo '{"error":"project-name is longer than 64 characters"}' >&2; exit 1; }
if [ "$HAVE_OPTIONS" = 1 ] || [ "$WANT_OPTIONS" = 1 ]; then
  [ "$PLAN" = 1 ] || { echo '{"error":"--options needs --plan"}' >&2; exit 1; }
  case ",$OPTIONS," in
    ,,|*,,*|*[!a-z,-]*) echo '{"error":"--options is a comma list of approve, approve-stay, approve-build"}' >&2; exit 1 ;;
    *,approve,*) ;;
    *) echo '{"error":"--options must include approve"}' >&2; exit 1 ;;
  esac
  _rest=$OPTIONS
  while [ -n "$_rest" ]; do
    _one=${_rest%%,*}
    case "$_one" in approve|approve-stay|approve-build) ;; *) echo '{"error":"--options is a comma list of approve, approve-stay, approve-build"}' >&2; exit 1 ;; esac
    case "$_rest" in *,*) _rest=${_rest#*,} ;; *) _rest="" ;; esac
  done
fi

case "$DIR" in
  *.workspace/shared/*) STATE_DIR="${DIR%%.workspace/shared/*}.workspace/local/${DIR#*.workspace/shared/}/state" ;;
  *) STATE_DIR="$DIR/state" ;;
esac

if [ "$PLAN" = 1 ]; then
  [ -f "$DIR/plan.json" ] || { echo "{\"error\":\"no plan.json in $DIR\"}" >&2; exit 1; }
  mkdir -p "$STATE_DIR"
else
  mkdir -p "$DIR/screens" "$DIR/screenshots" "$STATE_DIR"
fi
# Keep the state folder out of git even when .workspace/local/ is not in .gitignore yet.
[ -e "$STATE_DIR/.gitignore" ] || printf '*\n' > "$STATE_DIR/.gitignore"
# From here on every file is private state: owner-only folder, files created 0600.
chmod 700 "$STATE_DIR" 2>/dev/null || true
umask 077

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$STATE_DIR/server.pid"
SERVER_INFO="$STATE_DIR/server-info"
SERVER_JSON="$STATE_DIR/server.json"

# Kill stale server if running
if [ -f "$PID_FILE" ]; then
  OLD_PID=$(cat "$PID_FILE")
  kill "$OLD_PID" 2>/dev/null || true
  rm -f "$PID_FILE" "$SERVER_INFO" "$SERVER_JSON"
fi

if ! command -v node >/dev/null 2>&1; then
  echo '{"error":"node not found — install Node.js to use the visual companion"}' >&2
  exit 1
fi

if [ "$PLAN" = 1 ]; then
  # Plan mode has one gate, "plan". The record lets tools/companion/wait-event and the gate-watch
  # monitor find it; a resolved-plan file beside it closes it. The server adds the plan version
  # ("v") at start and moves an answer to an OLDER plan version, with its log and cursor, to
  # state/history/, so a re-plan in the same folder is never answered by the previous review.
  [ -e "$STATE_DIR/gate.json" ] || printf '{"id":"plan","kind":"plan","status":"open"}\n' > "$STATE_DIR/gate.json"
  # The server prints its record (pid, port, token, URLs) as one line on stdout and nothing else;
  # that line becomes server.json. Its log goes to stderr.
  rm -f "$SERVER_JSON" "$STATE_DIR/server.log"   # files of an older run may be group-readable: create them anew
  : > "$SERVER_JSON"
  if [ -n "$OPTIONS" ]; then
    node "$SCRIPT_DIR/server.cjs" --plan "$DIR" --options "$OPTIONS" "$PROJECT_NAME" "$STATE_DIR" > "$SERVER_JSON" 2> "$STATE_DIR/server.log" &
  else
    node "$SCRIPT_DIR/server.cjs" --plan "$DIR" "$PROJECT_NAME" "$STATE_DIR" > "$SERVER_JSON" 2> "$STATE_DIR/server.log" &
  fi
  SERVER_PID=$!
  echo "$SERVER_PID" > "$PID_FILE"
  READY="$SERVER_JSON"
  PATTERN='"state_file"'
else
  # The record is printed from server-info below; the server's own output goes to a log so a
  # caller that captures stdout is not held open by the background process.
  rm -f "$STATE_DIR/server.log"
  node "$SCRIPT_DIR/server.cjs" "$DIR" "$PROJECT_NAME" "$STATE_DIR" > /dev/null 2> "$STATE_DIR/server.log" &
  SERVER_PID=$!
  echo "$SERVER_PID" > "$PID_FILE"
  READY="$SERVER_INFO"
  PATTERN='"url_base"'
fi

# Wait up to 3s for the server record
i=0
while [ "$i" -lt 30 ]; do
  if [ -s "$READY" ] && grep -q "$PATTERN" "$READY" 2>/dev/null; then
    cat "$READY"
    exit 0
  fi
  sleep 0.1
  i=$((i + 1))
done

echo '{"error":"server did not start in time"}' >&2
kill "$SERVER_PID" 2>/dev/null || true
rm -f "$PID_FILE"
exit 1
