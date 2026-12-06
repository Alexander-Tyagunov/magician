#!/usr/bin/env bash
# SessionStart hook: bridge magician's userConfig values to the bundled Jira and Confluence helpers.
#
# Claude Code exports each userConfig option to hook processes, named CLAUDE_PLUGIN_OPTION_ and the
# upper-cased key, but not to commands Claude runs through the Bash tool, where the bundled Jira and
# Confluence command-line helpers run. This hook appends one export line per NON-EMPTY base URL or
# email option to $CLAUDE_ENV_FILE, which Claude Code loads before each Bash command in this
# session. It also exports MAGICIAN_DATA (this plugin's data dir, from CLAUDE_PLUGIN_DATA) so the
# CLIs keep their cache in the same place as the hooks, and MAGICIAN_USERCONFIG_BRIDGE=1 to show it ran.
#   * The two API tokens never go into that file, so they are not in the environment of the
#     commands Claude runs (a test runner, a build, a script from the repository). Each token is
#     written to its own file, conn/jira.token and conn/confluence.token under the plugin data
#     dir: the folder is mode 0700 and each file 0600, readable by this user only. The helpers
#     read the file themselves. The token is plain text in that file. When an option is empty,
#     or holds a control character, its file is emptied, so a removed token does not linger.
#   * When the "learning" option is false it adds MAGICIAN_LEARNING=off, so the ctx command writes
#     no signal and proposes nothing in this session.
#   * It adds MAGICIAN_SESSION_ID, the session id from the hook event, so the ctx command counts
#     each session once even when two are open in one project. An id that is not a plain id
#     (letters, digits, - and _, at most 128) is not written.
#   * It never prints a value: stdout stays empty; stderr names a skipped option, never its value.
#   * Values are single-quoted with embedded ' written as '\'' so the file never expands anything.
#   * It only appends and never rewrites (SessionStart hooks run in parallel), and it skips lines
#     already present, so running it again (resume, clear, compact) adds nothing.
#   * It uses builtins only (printf/read/case), so no value ever appears in a process argv.
#   * A file it creates is mode 0600 (umask 077); an existing file keeps its mode.
#   * In a cloud session (CLAUDE_CODE_REMOTE is 1 or true) it reads and writes nothing and says so on stderr.
LC_ALL=C

magician_bridge_userconfig() (
  if [ "${CLAUDE_CODE_REMOTE:-}" = 1 ] || [ "${CLAUDE_CODE_REMOTE:-}" = true ]; then   # cloud session: no credential reads or writes
    printf 'magician: cloud session, userConfig values not copied; bundled commands run by full path only\n' >&2
    exit 0
  fi
  [ -n "${CLAUDE_ENV_FILE:-}" ] || exit 0
  umask 077
  sq="'"; rep="'\\''"

  # Append $1 as one line unless the file already has that exact line. If the file's last line has
  # no trailing newline (written by something else), start a new line first.
  emit() {
    line=$1
    needs_nl=0
    if [ -f "$CLAUDE_ENV_FILE" ]; then
      while :; do
        if IFS= read -r existing; then
          [ "$existing" = "$line" ] && return 0
        else
          [ -n "$existing" ] || break
          [ "$existing" = "$line" ] && return 0
          needs_nl=1
          break
        fi
      done < "$CLAUDE_ENV_FILE"
    fi
    if [ "$needs_nl" = 1 ]; then
      printf '\n%s\n' "$line" >> "$CLAUDE_ENV_FILE"
    else
      printf '%s\n' "$line" >> "$CLAUDE_ENV_FILE"
    fi
  }

  # Emit an export line with the value single-quoted when it is non-empty; a value with a control
  # character (a newline would break the line-based file) is skipped with a note that names the
  # variable only.
  emit_quoted() {
    name=$1; val=$2; hint=$3
    [ -n "$val" ] || return 0
    case "$val" in
      *[[:cntrl:]]*)
        printf '%s\n' "magician: skipped $name (contains a control character); $hint" >&2
        return 0 ;;
    esac
    esc=${val//$sq/$rep}
    emit "export $name=$sq$esc$sq"
  }

  # keep_token NAME VALUE FILE -> writes VALUE to conn/FILE under the plugin data dir, or empties
  # that file when VALUE is empty or unusable. The value goes through the printf builtin only, so
  # it is never in a process argv, and it is written to a new 0600 file that then replaces the old
  # one. A folder or file that is a link is left alone: the token is only ever written to a real
  # file in a real folder that this hook made.
  keep_token() {
    name=$1; val=$2; file=$3
    [ -n "${CLAUDE_PLUGIN_DATA:-}" ] || return 0
    dir="$CLAUDE_PLUGIN_DATA/conn"
    target="$dir/$file"
    case "$val" in
      *[[:cntrl:]]*)
        printf '%s\n' "magician: skipped $name (contains a control character); $again" >&2
        val="" ;;
    esac
    if [ -z "$val" ]; then
      if [ -f "$target" ] && [ ! -L "$target" ] && [ ! -L "$dir" ]; then : > "$target"; fi
      return 0
    fi
    if [ -L "$dir" ] || [ -L "$target" ]; then
      printf '%s\n' "magician: skipped $name (its token file or folder is a link)" >&2
      return 0
    fi
    mkdir -p "$dir" 2>/dev/null || return 0
    chmod 700 "$dir" 2>/dev/null
    if printf '%s' "$val" > "$target.$$" 2>/dev/null; then
      chmod 600 "$target.$$" 2>/dev/null
      mv -f "$target.$$" "$target" 2>/dev/null || rm -f "$target.$$" 2>/dev/null
    fi
  }

  again="re-enter it with /plugin configure magician"
  emit_quoted CLAUDE_PLUGIN_OPTION_JIRA_BASE_URL "${CLAUDE_PLUGIN_OPTION_JIRA_BASE_URL:-}" "$again"
  emit_quoted CLAUDE_PLUGIN_OPTION_JIRA_EMAIL "${CLAUDE_PLUGIN_OPTION_JIRA_EMAIL:-}" "$again"
  keep_token CLAUDE_PLUGIN_OPTION_JIRA_API_TOKEN "${CLAUDE_PLUGIN_OPTION_JIRA_API_TOKEN:-}" jira.token
  emit_quoted CLAUDE_PLUGIN_OPTION_CONFLUENCE_BASE_URL "${CLAUDE_PLUGIN_OPTION_CONFLUENCE_BASE_URL:-}" "$again"
  emit_quoted CLAUDE_PLUGIN_OPTION_CONFLUENCE_EMAIL "${CLAUDE_PLUGIN_OPTION_CONFLUENCE_EMAIL:-}" "$again"
  keep_token CLAUDE_PLUGIN_OPTION_CONFLUENCE_API_TOKEN "${CLAUDE_PLUGIN_OPTION_CONFLUENCE_API_TOKEN:-}" confluence.token
  emit_quoted MAGICIAN_DATA "${CLAUDE_PLUGIN_DATA:-}" "the CLIs fall back to their default data dir"
  case "${CLAUDE_PLUGIN_OPTION_LEARNING:-true}" in
    false|False|FALSE|0|no|off) emit "export MAGICIAN_LEARNING=off" ;;
  esac
  # This session's id, from the hook event on stdin, so `ctx signal` counts two sessions that are
  # open in one project as two. Written only when it is a plain id (letters, digits, - and _).
  ev=""
  [ -t 0 ] || IFS= read -r -d '' -t 2 ev
  re_sid='"session_id"[[:space:]]*:[[:space:]]*"([A-Za-z0-9_-]{1,128})"'
  if [[ $ev =~ $re_sid ]]; then
    emit "export MAGICIAN_SESSION_ID=${BASH_REMATCH[1]}"
  fi
  emit "export MAGICIAN_USERCONFIG_BRIDGE=1"
  exit 0
)

magician_bridge_userconfig
exit 0
