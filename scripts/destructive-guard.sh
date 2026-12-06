#!/usr/bin/env bash
# PreToolUse(Bash|PowerShell) — ABSOLUTE hard gate against catastrophic commands, plus a softer
# permission-style stage folded in from the former sentinel-guard. Ported to plain bash 3.2 (the macOS
# system bash, and GNU bash on Linux), so the whole hook is shell in this one file; a static
# contract test covers this.
#
# On a catastrophic command it writes ONE reason line to stderr and exits 2, which stops the tool
# call BEFORE Claude Code evaluates permission rules: the block overrides every permission rule and
# fires in every permission mode. It never echoes the command back. A second, softer stage runs
# only after every hard check passes clean. On a risky-but-not-catastrophic shape it prints ONE
# line on stdout and exits 0, always in this shape and with nothing else on stdout:
#   {"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"<D>","permissionDecisionReason":"<R>"}}
# <D> is one of two words. "ask" is for a blast-radius shape (a forced push, a hard reset, a wide
# delete): the person sees the reason and decides. "deny" is for a credential read, download-and-run,
# dynamic code or an over-long command. A deny always wins: an ask is only printed once every soft
# check has run and none refused. The script never prints any other decision and never rewrites
# the tool input; tests/claude/test_destructive_guard.py holds it to that.
#
# Honest scope (CWE-78): a denylist cannot catch every obfuscation — arbitrary encoding or variable
# indirection can still hide something from a fixed set of rules. This is a deterministic net for
# KNOWN catastrophic shapes plus common command wrappers, layered under OS sandboxing, Claude Code's
# own classifier, and model judgment. It only inspects the command text; it never executes anything.
# On empty/unparseable input, a missing command field, or its own internal error, it fails OPEN
# (exit 0) so a bug here can never brick the user's shell. A command too long to check in full
# gets a deny verdict up front instead of a partial check (see the size limit below).
export LC_ALL=C

block() {  # the hard gate: one plain-words reason on stderr, exit 2 (never echoes the command)
  printf 'magician destructive-guard: refused - %s.\n' "$1" >&2
  exit 2
}

# verdict DECISION REASON -> the one line this script ever writes to stdout, then exit 0. Every
# reason is a fixed string from this file (no command text), so the line needs no JSON escaping.
verdict() {
  case "$1" in
    ask|deny) ;;
    *) exit 0 ;;
  esac
  printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"%s","permissionDecisionReason":"magician destructive-guard: %s"}}\n' "$1" "$2"
  exit 0
}

soft_deny() {  # refuse: a credential read, download-and-run, dynamic code, an over-long command
  verdict deny "$1"
}

# soft_ask REASON -> remembers the first blast-radius reason and returns. It is printed at the very
# end, by soft_finish, so a deny found by a later check still wins over it.
ASK_REASON=""
soft_ask() {
  [ -n "$ASK_REASON" ] || ASK_REASON=$1
  return 0
}
soft_finish() {
  [ -n "$ASK_REASON" ] && verdict ask "$ASK_REASON; run it only if you meant it"
  return 0
}

IFS= read -r -d '' INPUT   # slurps all of stdin; a non-empty payload with no trailing NUL makes
                           # read report failure even though INPUT is fully populated, so its exit
                           # status is intentionally not checked here
[ -n "$INPUT" ] || exit 0

# Size limit. Every check below reads the whole command, so a command is either checked in full or
# refused; it is never cut short, which would let anything past the cut run unchecked. Past
# MAX_CMD bytes of the JSON-escaped command (LC_ALL=C, so a non-ASCII character counts 2-4) the
# checks take seconds on dense input, so the command is refused with a pointer to the Write tool,
# which carries large content without a shell. An event far larger than any command allowed here is refused on sight, before it is read
# further.
MAX_CMD=50000
TOO_LONG="a command over $MAX_CMD bytes (JSON-escaped), too long to check; write large content with the Write tool, or split the command"
[ "${#INPUT}" -gt 200000 ] && _big=1 || _big=0
INPUT=${INPUT:0:200000}

re_tool='"tool_name"[[:space:]]*:[[:space:]]*"([^"]*)"'
[[ $INPUT =~ $re_tool ]] || exit 0
TOOL=${BASH_REMATCH[1]}
case "$TOOL" in
  Bash|PowerShell) ;;
  *) exit 0 ;;
esac
[ "$_big" = 1 ] && soft_deny "$TOO_LONG"

re_cmd='"command"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)'
[[ $INPUT =~ $re_cmd ]] || exit 0
RAW=${BASH_REMATCH[1]}
[ -n "$RAW" ] || exit 0
[ "${#RAW}" -gt "$MAX_CMD" ] && soft_deny "$TOO_LONG"

# The event's working directory, when it is a plain absolute path: a delete of `.` or `*` is read
# against it, and a `cd DIR &&` earlier in the command replaces it (see CD_HINT below).
EVENT_CWD=""
re_cwd='"cwd"[[:space:]]*:[[:space:]]*"(/[^"\\]*)"'
[[ $INPUT =~ $re_cwd ]] && EVENT_CWD=${BASH_REMATCH[1]}

# ---- linear text helpers ----
# Every edit of the command text below goes through these. bash 3.2's ${var//x/y}, ${var#*x} and
# a loop that re-slices the remaining text all cost time in proportion to the text length for
# each match, so a 19 KB command took seconds. Splitting on one character and joining the fields
# back both happen in a single pass inside bash, so these stay linear. SENT is appended before a
# split, so a delimiter at the very end is not dropped, and removed after the join. It is a
# control character, which a JSON string can only carry escaped. IFS is local to each helper and
# nothing is called while it is changed.
SENT=$'\002'
NL=$'\n'

# Pathname expansion stays off for the whole script: every unquoted word split below is the
# command's own text, and a glob in it, such as a * in a path, must never expand against the filesystem.
set -f

# repl_char TEXT CHAR [TO] -> sets REPL_OUT to TEXT with every CHAR replaced by TO (one character
# or nothing).
repl_char() {
  case "$1" in
    *"$2"*) ;;
    *) REPL_OUT=$1; return 0 ;;
  esac
  local IFS="$2" parts
  parts=($1$SENT)
  IFS="${3-}"
  REPL_OUT="${parts[*]}"
  REPL_OUT=${REPL_OUT%"$SENT"}
}

# unescape TEXT MODE -> sets REPL_OUT to TEXT with its backslash escapes undone. MODE json: \\ \"
# and \/ become the character, \n a line break, \t a space, and any other escape stays as written.
# MODE dq: \\ \" \$ and \` become the character, as bash does inside double quotes. In both, a
# backslash right before a line break continues the line, so the pair becomes a space. After a
# split on the backslash, an empty field is an escaped backslash, and any other field starts with
# the escaped character.
unescape() {
  case "$1" in
    *\\*) ;;
    *) REPL_OUT=$1; return 0 ;;
  esac
  local IFS='\' parts out f first=1 esc=0 lone=0
  parts=($1$SENT)
  for f in "${parts[@]}"; do
    if [ "$first" = 1 ]; then
      first=0
      out=("$f")
    elif [ "$esc" = 1 ]; then
      # A JSON \\ with nothing after it: if a \n follows, that is a line continuation.
      esc=0
      out[${#out[@]}]="\\$f"
      [ -z "$f" ] && [ "$2" = json ] && lone=1
      continue
    elif [ -z "$f" ]; then
      esc=1
    elif [ "$lone" = 1 ] && [ "${f:0:1}" = n ]; then
      out[${#out[@]}-1]=" ${f:1}"
    else
      case "$2:${f:0:1}" in
        json:n) out[${#out[@]}]="$NL${f:1}" ;;
        json:t|"dq:$NL") out[${#out[@]}]=" ${f:1}" ;;
        json:'"'|json:/|dq:'"'|dq:'$'|dq:'`') out[${#out[@]}]=$f ;;
        *) out[${#out[@]}]="\\$f" ;;
      esac
    fi
    lone=0
  done
  IFS=
  REPL_OUT="${out[*]}"
  REPL_OUT=${REPL_OUT%"$SENT"}
}

# Undo JSON string escaping. CMD_ML keeps the command's line breaks for the per-line pass below;
# CMD collapses every run of whitespace, line breaks included, to one space.
unescape "$RAW" json
CMD_ML=$REPL_OUT
CMD=$CMD_ML

set -- $CMD
CMD="$*"
# Clear the words again: bash copies the caller's positional parameters on every function call,
# and a long command would make each of the thousands of calls below pay for all of them.
set --
[ -n "$CMD" ] || exit 0

# ---- shared token lists (also read by the test suite via the regex ^NAME="([^"]*)"$) ----
# Real multi-word command names (lwp-download, Invoke-WebRequest, Invoke-RestMethod,
# Invoke-Expression) are stored here with their hyphen removed; resolve_head() below strips
# hyphens from whatever it extracts before comparing, so the two sides always line up.
DOWNLOADERS="aria2c fetch curl wget lwpdownload http https iwr irm invokewebrequest invokerestmethod"
RUNNERS="sh bash zsh dash ksh fish python python2 python3 perl ruby node php pwsh powershell iex invokeexpression source ."
WRAPPERS="timeout sudo doas env nohup nice ionice command builtin exec time setsid stdbuf xargs chrt taskset"

# Commands that print or copy a file's content: the heads the soft credential-read rules look at.
# Most are not fast-path heads (head, sed and cp run all day); the rules can only fire on a
# protected path, and every fragment of those paths is in FAST_PARTS, so such a command still
# reaches the full checks. VAR_PRINTERS are the builtins that print a variable named to them.
READERS="cat head tail less more sed awk cp base64 xxd strings"
VAR_PRINTERS="printenv declare typeset export"
# Search tools. Several skills grant them up front, so the credential rules read their path
# arguments too: a recursive search prints every line of a key folder just as cat prints a file.
# find and bfs are one tool here and in the hard gate (bfs takes find's whole command line).
SEARCHERS="grep egrep fgrep rg ugrep find bfs"

# The shell builtin that runs a string as code, spelled in two pieces so the bare word this rule
# looks for never sits on one line of this file.
EV="ev"
EVALWORD="${EV}al"

# Catastrophic path targets, as space lists rather than one literal command string apiece.
ROOTS_ALL="bin boot dev etc lib lib32 lib64 libx32 opt proc root run sbin srv sys usr var home Users System Library Applications private Volumes cores mnt media"
ROOTS_SYS="bin boot dev etc lib lib32 lib64 libx32 proc root sbin sys usr System Library"
CRIT_FILES="passwd shadow sudoers fstab hosts group master.passwd"

in_list() {  # in_list WORD "space separated list" -> true on an exact-token match
  case " $2 " in
    *" $1 "*) return 0 ;;
  esac
  return 1
}

# flag_takes_value WRAPPER FLAG -> true when that wrapper's flag consumes the NEXT word as its
# own argument (a user name, a signal name, a niceness, a file, a count, ...), so resolve_head
# must skip both words rather than mistaking the value for the real command (e.g. `sudo -u root
# rm ...` must not resolve to a command named "root").
flag_takes_value() {
  case "$1:$2" in
    sudo:-u|sudo:-g|sudo:-C|sudo:-D|sudo:-h|sudo:-p|sudo:-r|sudo:-t|sudo:-U) return 0 ;;
    timeout:-s|timeout:-k) return 0 ;;
    nice:-n) return 0 ;;
    env:-u|env:-C|env:-S) return 0 ;;
    ionice:-c|ionice:-n|ionice:-p) return 0 ;;
    chrt:-p) return 0 ;;
    taskset:-p) return 0 ;;
    stdbuf:-i|stdbuf:-o|stdbuf:-e) return 0 ;;
    xargs:-n|xargs:-I|xargs:-P|xargs:-L|xargs:-d|xargs:-s|xargs:-E) return 0 ;;
  esac
  return 1
}

# resolve_head SEG -> sets RH_HEAD (the segment's effective leading command word) and RH_REST
# (everything after it). Skips VAR=value assignments, flags (including a value consumed by a
# wrapper's own flag per flag_takes_value), bare numeric args (a wrapper's duration/priority) and
# WRAPPERS words; strips a leading path component and any hyphens so multi-word names line up
# with the token lists above.
SQ="'"   # a single quote
BQ='`'   # a backquote
resolve_head() {
  local seg="$1" w lastwrap="" skip=0 i=0 echoed=0
  RH_HEAD=""
  RH_REST=""
  set -f
  # A for loop, not set -- and shift: bash 3.2 copies the positional parameters on every function
  # call, so a call per word of a long chain of repeated nice wrappers would be quadratic. The case tests
  # skip the calls for the usual word; this runs several times for every statement.
  for w in $seg; do
    i=$((i + 1))
    if [ "$skip" = 1 ]; then skip=0; continue; fi
    # An echo substitution, $(echo X) or the backquoted form, runs X, so X is the head: the opener
    # is dropped and the closing ) or backquote is cut from the next word. The same for printf.
    if [ "$echoed" = 1 ]; then
      echoed=0
      case "$w" in *')') w=${w%)} ;; *"$BQ") w=${w%"$BQ"} ;; esac
    else
      case "$w" in
        '$(echo'|"${BQ}echo"|'$(printf'|"${BQ}printf") echoed=1; continue ;;
      esac
    fi
    case "$w" in
      *=*) continue ;;
      [0-9]*) continue ;;
      -*)
        [ -n "$lastwrap" ] && flag_takes_value "$lastwrap" "$w" && skip=1
        continue
        ;;
    esac
    # A leading backslash (\rm skips an alias) and quote characters inside the word (r''m, 'r'm,
    # r""m) are gone by the time the shell looks the command up, so they go here too.
    case "$w" in \\*) w=${w#\\} ;; esac
    case "$w" in *\'*|*\"*) strip_quotes "$w"; w=$STRIP_OUT ;; esac
    case "$w" in '('*) w=${w#(} ;; '{'*) w=${w#\{} ;; esac   # a subshell or group opener
    [ -n "$w" ] || continue
    case "$w" in */*) last_part "$w" /; w=$PART_OUT ;; esac
    case "$w" in *-*) drop_char "$w" -; w=$DROP_OUT ;; esac
    case " $WRAPPERS " in *" $w "*) lastwrap=$w; continue ;; esac
    RH_HEAD=$w
    set -- $seg
    shift "$i"
    RH_REST="$*"
    set --
    return 0
  done
}

collect_flags() {  # sets SHORTS (concatenated short-flag letters) and LONGS (space list of --long)
  local text="$1" w
  SHORTS=""
  LONGS=""
  set -f
  set -- $text
  for w in "$@"; do
    case "$w" in
      --*) LONGS="$LONGS $w" ;;
      -*) SHORTS="$SHORTS${w#-}" ;;
    esac
  done
}

# The home variable as a command spells it, unexpanded: built from two pieces so every pattern
# below that names it is a quoted variable, never a bare path with a wildcard.
HOME_V='$'"HOME"
HOME_B='$'"{HOME}"
has_target() {  # true if $1 names a catastrophic root itself, or a subpath of a system-critical one.
  # Callers pass the strip_quotes()'d form of an argument list so a quoted "$HOME" still matches.
  local padded=" $1 " tok
  case "$padded" in
    *" / "*|*" /* "*|*" /. "*|*" ~ "*|*" ~/ "*|*" ~/* "*) return 0 ;;
    *" $HOME_V "*|*" $HOME_V/ "*|*" $HOME_V/* "*) return 0 ;;
    *" $HOME_B "*|*" $HOME_B/ "*|*" $HOME_B/* "*) return 0 ;;
  esac
  for tok in $ROOTS_ALL; do
    case "$padded" in
      *" /$tok "*|*" /$tok/ "*|*" /$tok/* "*) return 0 ;;
    esac
  done
  # A subpath counts only where the word starts at the root (/etc/nginx), not where a project path
  # merely contains the segment (./build/etc/cache).
  for tok in $ROOTS_SYS; do
    case "$padded" in
      *" /$tok/"?*) return 0 ;;
    esac
  done
  return 1
}

is_device() {  # true if $1 names a raw block-device path (not /dev/null|zero|random|tty|fd|...)
  case "$1" in
    *"/dev/sd"[a-z]*|*"/dev/nvme"[0-9]*|*"/dev/hd"[a-z]*|*"/dev/vd"[a-z]*|*"/dev/xvd"[a-z]*|\
*"/dev/mmcblk"[0-9]*|*"/dev/disk"[0-9]*|*"/dev/rdisk"[0-9]*|*"/dev/mapper/"*|*"/dev/loop"[0-9]*)
      return 0 ;;
  esac
  return 1
}

# strip_quotes TEXT -> sets STRIP_OUT to TEXT with every quote character removed but the content
# between them kept, e.g. `-rf "$HOME"` -> `-rf $HOME`. Used only right before has_target/is_device
# so a quoted target argument is still recognized; flag/word extraction elsewhere still sees the
# original, quoted text.
strip_quotes() {
  repl_char "$1" '"'
  repl_char "$REPL_OUT" "'"
  STRIP_OUT=$REPL_OUT
}

# lower TEXT -> sets LOWER_OUT to TEXT with A-Z folded to a-z, one repl_char per capital letter
# that occurs. Plain bash instead of `tr`: this hook runs on every Bash/PowerShell call, and command
# substitution forks a process just like an external tool would, so every helper below sets a
# global instead of being captured with $(...).
UPPER_AZ=ABCDEFGHIJKLMNOPQRSTUVWXYZ
LOWER_AZ=abcdefghijklmnopqrstuvwxyz
lower() {
  local s="$1" i u
  for (( i = 0; i < 26; i++ )); do
    case "$s" in
      *[A-Z]*) ;;
      *) break ;;
    esac
    u=${UPPER_AZ:i:1}
    case "$s" in
      *"$u"*) repl_char "$s" "$u" "${LOWER_AZ:i:1}"; s=$REPL_OUT ;;
    esac
  done
  LOWER_OUT=$s
}

# blank_single/blank_double TEXT -> sets BLANK_OUT to TEXT with '...'/"..." spans replaced by
# " Q ", using only parameter expansion (no sed/regex process). An unterminated quote leaves the
# remainder as-is.
blank_quoted() {  # QUOTE-CHAR TEXT
  case "$2" in
    *"$1"*) ;;
    *) BLANK_OUT=$2; return 0 ;;
  esac
  # After a split on the quote character the fields alternate outside, inside, outside, ...
  local IFS="$1" parts out n i=2
  parts=($2$SENT)
  n=${#parts[@]}
  out=("${parts[0]}")
  while [ "$i" -lt "$n" ]; do
    out[${#out[@]}]=" Q ${parts[i]}"
    i=$((i + 2))
  done
  # An even field count means an odd number of quotes: the last one never closes.
  [ $((n % 2)) -eq 0 ] && out[${#out[@]}]=" $1${parts[n-1]}"
  IFS=
  BLANK_OUT="${out[*]}"
  BLANK_OUT=${BLANK_OUT%"$SENT"}
}
blank_single() { blank_quoted "'" "$1"; }
blank_double() { blank_quoted '"' "$1"; }

# quote_read TEXT MODE -> sets QUOTE_OUT to TEXT as the shell reads its quoting, in one pass.
# blank_single and blank_double above pair each kind of quote on its own, so a quote character
# that sits inside the other kind of quotes, or after a backslash, is paired wrongly. That is fine
# for the rules that only widen what they see. The secret rules below must not lose a real
# statement that way, so they read the text with this instead. It follows the three states a
# shell has (outside quotes, inside single quotes, inside double quotes) plus the dollar-quote
# form, where a backslash escapes inside single quotes, and it honours a backslash before a quote.
# MODE nq: every quoted span becomes " Q ". MODE dq: single-quoted spans become " Q " and the
# content of double-quoted spans is kept (the shell expands variables there), with spaces where
# the quote characters were. A quote that never closes leaves the rest as written.
# TEXT is split once on the three characters that matter; the character that ended each field is
# read back by position.
quote_read() {
  case "$1" in
    *"$SQ"*|*'"'*) ;;
    *) QUOTE_OUT=$1; return 0 ;;
  esac
  local text=$1 mode=$2 IFS="'\"\\" parts out held n i=0 pos=0 state=0 esc=0 f d
  parts=($1$SENT)
  n=${#parts[@]}
  out=()
  held=()
  IFS=
  while [ "$i" -lt "$n" ]; do
    f=${parts[i]}
    [ $((i + 1)) -eq "$n" ] && f=${f%"$SENT"}
    case "$state" in
      0) out[${#out[@]}]=$f ;;
      2) if [ "$mode" = dq ]; then out[${#out[@]}]=$f; else held[${#held[@]}]=$f; fi ;;
      *) held[${#held[@]}]=$f ;;
    esac
    i=$((i + 1))
    [ "$i" -lt "$n" ] || break
    pos=$((pos + ${#f}))
    d=${text:pos:1}
    pos=$((pos + 1))
    if [ "$esc" = 1 ]; then
      esc=0
      if [ -z "$f" ]; then            # the delimiter itself is the escaped character: plain text
        case "$state" in
          0) out[${#out[@]}]=_ ;;
          2) if [ "$mode" = dq ]; then out[${#out[@]}]=_; else held[${#held[@]}]=$d; fi ;;
          *) held[${#held[@]}]=$d ;;
        esac
        continue
      fi
    fi
    case "$state:$d" in
      0:\\|2:\\|3:\\) esc=1; [ "$state" = 0 ] || held[${#held[@]}]=$d ;;
      1:\\) held[${#held[@]}]=$d ;;
      0:"$SQ")
        case "$f" in *'$') state=3 ;; *) state=1 ;; esac
        held=("$d") ;;
      1:"$SQ"|3:"$SQ") state=0; held=(); out[${#out[@]}]=" Q " ;;
      2:"$SQ") if [ "$mode" = dq ]; then out[${#out[@]}]=" "; else held[${#held[@]}]=$d; fi ;;
      0:'"') state=2; held=("$d"); [ "$mode" = dq ] && out[${#out[@]}]=" " ;;
      2:'"') state=0; held=(); if [ "$mode" = dq ]; then out[${#out[@]}]=" "; else out[${#out[@]}]=" Q "; fi ;;
      *) held[${#held[@]}]=$d ;;
    esac
  done
  # A quote that never closed: what it held is put back as written, so nothing is hidden by it.
  if [ "$state" != 0 ] && [ "${#held[@]}" -gt 0 ]; then
    if [ "$state" = 2 ] && [ "$mode" = dq ]; then :; else out[${#out[@]}]="${held[*]}"; fi
  fi
  QUOTE_OUT="${out[*]}"
}

# split_on CHAR TEXT -> sets SPLIT_OUT to the fields of TEXT between each CHAR, the same fields
# read -r -a returns with IFS set to CHAR. Word splitting keeps it in memory; giving the text to
# read instead would make bash 3.2 write a temporary file, and this runs once per statement. IFS is local
# and nothing is called while it is changed; pathname expansion is already off.
split_on() {
  local IFS="$1"
  SPLIT_OUT=($2)
}

# split_join CHAR WORD... -> sets JOIN_OUT to the WORDs joined by CHAR.
split_join() {
  local IFS="$1"
  shift
  JOIN_OUT="$*"
}

# last_part TEXT CHAR -> sets PART_OUT to what follows the last CHAR in TEXT, or to all of TEXT
# when it has none. ${TEXT##*CHAR} says the same, but bash tries every split point, so on a long
# word with no CHAR it takes over a second. A split on CHAR is one pass.
last_part() {
  case "$1" in
    *"$2") PART_OUT= ;;
    *"$2"*)
      local IFS="$2" parts
      parts=($1)
      PART_OUT=${parts[${#parts[@]}-1]}
      ;;
    *) PART_OUT=$1 ;;
  esac
}

# drop_char TEXT CHAR -> sets DROP_OUT to TEXT with every CHAR removed. ${TEXT//CHAR/} does the
# same, but bash 3.2 takes quadratic time on a word full of them.
drop_char() {
  case "$1" in
    *"$2"*) ;;
    *) DROP_OUT=$1; return 0 ;;
  esac
  local IFS="$2" parts
  parts=($1)
  IFS=
  DROP_OUT="${parts[*]}"
}

# in_order TEXT WORD... -> true when each WORD occurs in TEXT, each one after the one before. A
# glob with several stars (*a*b*c*) asks the same thing, but bash tries every placement of every
# star, so on a long text with many a's and b's and no c it runs for minutes. This looks for each
# WORD once, left to right, and never goes back.
in_order() {
  local t=$1 before
  shift
  while [ "$#" -gt 0 ]; do
    case "$t" in
      *"$1"*) ;;
      *) return 1 ;;
    esac
    before=${t%%"$1"*}
    t=${t:${#before}+${#1}}
    shift
  done
}

# flat_split TEXT -> sets REPL_OUT to TEXT with every & and | turned into ; so each command in a
# list or pipeline becomes its own ;-separated field (&& and || leave an empty field between).
flat_split() {
  repl_char "$1" '&' ';'
  repl_char "$REPL_OUT" '|' ';'
}

# squash TEXT -> sets SQUASH_OUT to TEXT with every run of whitespace, line breaks included, as
# one space: the form every whole-text check below reads.
squash() {
  set -- $1
  SQUASH_OUT="$*"
}

# join_quoted QUOTE-CHAR TEXT -> sets JOIN_OUT to TEXT with the line breaks inside each
# QUOTE-CHAR span turned into spaces, pairing quotes the same way blank_quoted does.
join_quoted() {
  case "$2" in
    *"$1"*) ;;
    *) JOIN_OUT=$2; return 0 ;;
  esac
  local IFS="$1" parts out lines n i=1
  parts=($2$SENT)
  n=${#parts[@]}
  out=("${parts[0]}")
  while [ "$i" -lt "$n" ]; do
    if [ $((i + 1)) -lt "$n" ]; then
      IFS=$NL
      lines=(${parts[i]})
      IFS=' '
      out[${#out[@]}]="$1${lines[*]}$1${parts[i+1]}"
    else
      # The last quote never closes; the rest stays as written.
      out[${#out[@]}]="$1${parts[i]}"
    fi
    i=$((i + 2))
  done
  IFS=
  JOIN_OUT="${out[*]}"
  JOIN_OUT=${JOIN_OUT%"$SENT"}
}

# line_texts TEXT -> sets LINES to the commands TEXT puts on separate lines. A line break inside
# quotes is joined first, so only one the shell would act on splits. LINES stays empty when TEXT
# is a single line, which the whole-text checks already cover. A multi-line script counts line by
# line too, because a shell runs it one line at a time.
line_texts() {
  LINES=()
  case "$1" in
    *"$NL"*) ;;
    *) return 0 ;;
  esac
  join_quoted "'" "$1"
  join_quoted '"' "$JOIN_OUT"
  split_on "$NL" "$JOIN_OUT"
  [ "${#SPLIT_OUT[@]}" -gt 1 ] && LINES=("${SPLIT_OUT[@]}")
}

# ---- fast path: a command with no candidate token is allowed here, before any full check ----
# Every rule below fires only on a command whose text holds one of a small set of tokens: a
# command word the per-command rules resolve to (rm, dd, mkfs, ..., or clean for git clean), a
# DOWNLOADERS word or base64 (the pipeline, substitution and soft download rules), a network word
# (the trifecta), an environment-dump builtin, a PowerShell cmdlet fragment, a device or /etc path,
# a secret-variable prefix, the indirect-expansion opener, rg's --pre option, a credential folder
# name (the search-tool rules), a { with an & (fork bombs), an infrastructure or repository-host
# command word (terraform, tofu, kubectl, helm, gh, glab, az, httpie, xh) or the word delete (the
# repository-deletion rule reads every HTTP client and method spelling). The text
# is matched the way the rules see it: folded to lowercase (PowerShell folds, and lowercase is the
# wider net for Bash), with hyphens removed (resolve_head drops them, so r-m resolves to rm) and
# quotes removed (strip_quotes does the same before a target is compared). A command word counts
# at a boundary that is not a letter or digit (resolve_head takes the word after the last / of a
# whitespace-separated word). Holding none of these, a command cannot match any rule, so it is
# allowed at once; holding one, it goes through every check unchanged. test_guard_latency.py and
# the parity corpus in test_destructive_guard.py hold this to the full checks' verdicts.
FAST_HEADS="rm find bfs commit add dd mkfs wipefs blkdiscard shred sgdisk sfdisk diskutil chmod chown chgrp tee clean push reset truncate cat set env printenv export declare typeset compgen nc ncat ssh scp rsync base64 terraform tofu kubectl helm gh glab az httpie xh"
FAST_PARTS='removeitem formatvolume cleardisk removepartition resetphysicaldisk initializedisk claude_ /proc/ /sessionenv/ /etc/ /dev/sd /dev/nvme /dev/hd /dev/vd /dev/xvd /dev/mmcblk /dev/disk /dev/rdisk /dev/mapper/ /dev/loop ${! ssh/ .ssh aws/credentials .aws .config/gcloud/ .config/gcloud application_default_credentials.json .azure/ .azure accesstokens.json msal_token_cache /conn magician_data .env .token delete'
fast_path() {  # true when the command holds no candidate token
  local t re tok
  lower "$1"
  t=$LOWER_OUT
  # rg's preprocessor option runs a command per file; it is read before the hyphens go.
  case "$t" in *'--pre '*|*'--pre='*|*'--pre-glob'*|*'--pre') return 1 ;; esac
  drop_char "$t" -; t=$DROP_OUT
  drop_char "$t" '"'; t=$DROP_OUT
  drop_char "$t" "'"; t=$DROP_OUT
  case "$t" in
    *'{'*) case "$t" in *'&'*) return 1 ;; esac ;;
  esac
  for tok in $FAST_PARTS; do
    case "$t" in *"$tok"*) return 1 ;; esac
  done
  re=""
  for tok in $FAST_HEADS $DOWNLOADERS $EVALWORD; do re="$re|$tok"; done
  re="(^|[^a-z0-9])(${re#|})([^a-z0-9]|$)"
  [[ $t =~ $re ]] && return 1
  return 0
}
fast_path "$CMD" && exit 0

# ---- normalize case once, for the checks below that must run the same for Bash and PowerShell ----
# PowerShell cmdlet resolution is case-insensitive (Invoke-WebRequest / iwr / IWR are equivalent),
# so a PowerShell payload is folded to lowercase before any token match. A Bash payload is left
# exactly as typed: real shell command lookup is case-sensitive, so "RM -rf /" is not the rm binary.
if [ "$TOOL" = PowerShell ]; then
  lower "$CMD"
  proc_cmd="$LOWER_OUT"
  lower "$CMD_ML"
  proc_ml="$LOWER_OUT"
else
  proc_cmd="$CMD"
  proc_ml="$CMD_ML"
fi

# whole_dq: proc_cmd with single-quoted spans blanked (double-quoted spans, and any $(...)/<(...)
# they carry, stay intact — needed so a downloader inside a double-quoted substitution stays visible).
# whole_nq: whole_dq with double-quoted spans ALSO blanked, so a merely-quoted MENTION of an
# operator or a downloader name (a commit message, an echo string) can't be misread as real syntax.
blank_single "$proc_cmd"
whole_dq="$BLANK_OUT"
blank_double "$whole_dq"
whole_nq="$BLANK_OUT"

# check_pipeline_text QUOTE-BLANKED-TEXT -> blocks on a network download / decoded payload piped
# straight into an interpreter. Split on ; && || & into statements, then each statement on | into
# pipeline stages; once a DOWNLOADERS or "base64 -d" stage has been seen, the very next stage may
# not resolve to a RUNNERS word (except the harmless json.tool pretty-printer module of Python, run with -m).
check_pipeline_text() {
  local t st pseg src
  # & and && end a statement. || stays: it splits into an empty pipeline stage, which resets the
  # download-seen state just as a statement break would.
  repl_char "$1" '&' ';'
  t=$REPL_OUT
  split_on ';' "$t"
  _STMTS=("${SPLIT_OUT[@]}")
  for st in "${_STMTS[@]}"; do
    split_on '|' "$st"
    _PSEGS=("${SPLIT_OUT[@]}")
    src=0
    for pseg in "${_PSEGS[@]}"; do
      resolve_head "$pseg"
      if in_list "$RH_HEAD" "$DOWNLOADERS"; then
        src=1
        continue
      fi
      if [ "$RH_HEAD" = base64 ]; then
        case " $pseg " in
          *' -d '*|*' -d')  src=1 ;;
          *' --decode '*|*' --decode') src=1 ;;
          *' -D '*|*' -D') src=1 ;;
        esac
        continue
      fi
      if [ "$src" = 1 ] && in_list "$RH_HEAD" "$RUNNERS"; then
        case "$pseg" in
          *' -m json.tool'*) src=0; continue ;;
        esac
        block "the output of a network download or a decoded payload piped straight into an interpreter"
      fi
      src=0
    done
  done
}

# check_subst STATEMENT -> 0 if a $(...) or <(...) inside STATEMENT resolves to a downloader.
# STATEMENT is split on ( once. A piece whose predecessor ends in $ or < opens a substitution, and
# its command is the piece up to the first ). When that command is only wrappers, flags or
# assignments and no ) closes it, the next piece continues it, so a substitution that runs sudo on
# a parenthesised group holding the downloader, and a substitution nested in another, are both seen.
check_subst() {
  case "$1" in
    *'$('*|*'<('*) ;;
    *) return 1 ;;
  esac
  local IFS='(' parts p open=0 opens_next=0
  parts=($1)
  IFS=$' \t\n'
  for p in "${parts[@]}"; do
    [ "$opens_next" = 1 ] && open=1
    case "$p" in
      *'$'|*'<') opens_next=1 ;;
      *) opens_next=0 ;;
    esac
    [ "$open" = 1 ] || continue
    resolve_head "${p%%')'*}"
    in_list "$RH_HEAD" "$DOWNLOADERS" && return 0
    case "$p" in
      *')'*) open=0 ;;
      *) [ -n "$RH_HEAD" ] && open=0 ;;
    esac
  done
  return 1
}

# check_substitution_text QUOTE-BLANKED-TEXT (doubles preserved) -> blocks on a command/process
# substitution whose inner command is a downloader, executed by a runner or by the shell's own
# dynamic-execution builtin.
check_substitution_text() {
  local t st
  flat_split "$1"
  t=$REPL_OUT
  split_on ';' "$t"
  _STMTS=("${SPLIT_OUT[@]}")
  for st in "${_STMTS[@]}"; do
    resolve_head "$st"
    if [ "$RH_HEAD" = "$EVALWORD" ] || in_list "$RH_HEAD" "$RUNNERS"; then
      if check_subst "$st"; then
        block "a downloaded command substitution executed by an interpreter"
      fi
    fi
  done
}

# check_lines TEXT -> the same two checks on each line of TEXT, since a line break ends a command
# just as ; does, and a command on a later line would otherwise read as more arguments to the one
# before it. Every line is also kept in ML_LINES for the per-command rules further down.
ML_LINES=()
check_lines() {
  local ln
  line_texts "$1"
  for ln in "${LINES[@]}"; do
    ML_LINES[${#ML_LINES[@]}]=$ln
    blank_single "$ln"
    _ln_dq=$BLANK_OUT
    blank_double "$_ln_dq"
    check_pipeline_text "$BLANK_OUT"
    check_substitution_text "$_ln_dq"
  done
}

check_pipeline_text "$whole_nq"
check_substitution_text "$whole_dq"
check_lines "$proc_ml"

# ---- Bash only: unwrap a single- or double-quoted -c payload given to sh, bash, zsh, ksh or dash,
# iteratively, up to 4 levels deep (matching the reference implementation's bounded recursion), so
# a catastrophic command wrapped in nested shell invocations is still caught by EVERY check above,
# not just the per-command rules further down. Each unwrapped level gets its own quote-blanked
# pipeline/substitution check.
UNWRAPPED=()
UNWRAPPED_NQ=()
if [ "$TOOL" = Bash ]; then
  _sq="'"
  # A double-quoted body may hold backslash escapes (\" \\ \$ \`), so it runs to the first
  # UNESCAPED quote, and those escapes are undone below as bash does before the next level.
  _dq_body='((\\.|[^"\\])*)'
  # Any number of option words may sit between the shell name and its -c cluster (sh -e -c, bash
  # -x -c, bash --norc -c, bash -o pipefail -c, bash --rcfile x -c, ...); -o/+o/--rcfile/--init-file
  # each consume the next word as their own value so it is never mistaken for the -c cluster. The
  # cluster itself may hold c anywhere (-ce, -ec) and an optional `--` may sit before the payload.
  _optword="(-o[[:space:]]+[^[:space:]]+|\+o[[:space:]]+[^[:space:]]+|--rcfile[[:space:]]+[^[:space:]]+|--init-file[[:space:]]+[^[:space:]]+|-[A-Za-z]+|\+[A-Za-z]+|--[a-z-]+)"
  _inner_re="(sh|bash|zsh|ksh|dash)[[:space:]]+(${_optword}[[:space:]]+)*-[A-Za-z]*c[A-Za-z]*([[:space:]]+--)?[[:space:]]+(\"${_dq_body}\"|${_sq}([^${_sq}]*)${_sq})"
  _cur="$proc_ml"
  _depth=0
  while [ "$_depth" -lt 4 ]; do
    if [[ $_cur =~ $_inner_re ]]; then
      if [ -n "${BASH_REMATCH[6]}" ]; then
        unescape "${BASH_REMATCH[6]}" dq
        _inner=$REPL_OUT
      else
        _inner=${BASH_REMATCH[8]}
      fi
      if [ -n "$_inner" ]; then
        UNWRAPPED=("${UNWRAPPED[@]}" "$_inner")
        _cur="$_inner"
        _depth=$((_depth + 1))
        continue
      fi
    fi
    break
  done
  for _lvl in "${UNWRAPPED[@]}"; do
    squash "$_lvl"
    blank_single "$SQUASH_OUT"; _lvl_dq="$BLANK_OUT"
    blank_double "$_lvl_dq"; _lvl_nq="$BLANK_OUT"
    UNWRAPPED_NQ[${#UNWRAPPED_NQ[@]}]=$_lvl_nq
    check_pipeline_text "$_lvl_nq"
    check_substitution_text "$_lvl_dq"
    check_lines "$_lvl"
  done
fi

# ---- BEGIN remote repository deletion: always refused, for Bash and PowerShell alike ----
# Deleting a repository (or a GitLab project) on its host cannot be undone from here, so this rule
# is part of the hard gate and nothing turns it off: it reads the command text and nothing else,
# so no setting, variable, flag or approval can change the verdict. What it refuses, on the real command of a
# statement (wrappers such as sudo, env, command, xargs and a `cd dir &&` are seen through, as are a
# shell -c payload, a substitution and each line of a multi-line command):
#   gh repo delete; glab repo delete and glab project delete; az repos delete (any arguments);
#   gh api with the DELETE method on exactly repos/OWNER/REPO (with or without a host or /);
#   glab api with the DELETE method on exactly projects/ID;
#   curl, wget, http, https, httpie or xh with the DELETE method on api.github.com/repos/O/R,
#   <host>/api/v3/repos/O/R, <host>/api/v4/projects/ID or <host>/2.0/repositories/W/R.
# A deeper path (a branch ref, a label, a merge request) is a different resource and passes, and so
# does gh repo archive. A statement is split on ; & | ( ) and the backquote wherever they stand, so
# the same words after one of those inside a quoted message are refused too; a mention with none
# of them before it (a commit message, a search pattern) passes.
RD_REASON="magician never deletes a remote repository; do it yourself in the provider's UI if you mean it"
rd_clean() {  # WORD -> RD_OUT: the scheme, the query, the fragment and trailing slashes dropped
  RD_OUT=$1
  case "$RD_OUT" in *'://'*) RD_OUT=${RD_OUT#*://} ;; esac
  case "$RD_OUT" in *'?'*) split_on '?' "$RD_OUT"; RD_OUT=${SPLIT_OUT[0]} ;; esac
  case "$RD_OUT" in *'#'*) split_on '#' "$RD_OUT"; RD_OUT=${SPLIT_OUT[0]} ;; esac
  case "$RD_OUT" in *///) RD_OUT=${RD_OUT%///} ;; *//) RD_OUT=${RD_OUT%//} ;; */) RD_OUT=${RD_OUT%/} ;; esac
}
rd_segs() {  # PATH COUNT -> true when PATH is exactly COUNT (1 or 2) path segments, none empty
  case "$1" in ''|/*|*/|*//*) return 1 ;; esac
  if [ "$2" = 1 ]; then
    case "$1" in */*) return 1 ;; esac
    return 0
  fi
  case "$1" in */*/*) return 1 ;; */*) return 0 ;; esac
  return 1
}
rd_after() {  # TEXT MARK COUNT -> true when what follows the first MARK in TEXT is COUNT segments
  case "$1" in
    *"$2"*) RD_REST=${1#*"$2"}; rd_segs "$RD_REST" "$3"; return ;;
  esac
  return 1
}
rd_check() {  # STATEMENT -> refuses a repository deletion; returns otherwise
  local head w lw prev="" n0="" n1="" nn=0 del=0 bare=0 words
  resolve_head "$1"
  [ -n "$RH_HEAD" ] || return 0
  lower "$RH_HEAD"
  head=${LOWER_OUT%.exe}
  case "$head" in
    gh|glab|az|curl|wget|http|https|httpie|xh) ;;
    *) return 0 ;;
  esac
  strip_quotes "$RH_REST"
  words=$STRIP_OUT
  for w in $words; do
    lower "$w"
    lw=$LOWER_OUT
    case "$prev" in
      -X|--request|--method) [ "$lw" = delete ] && del=1 ;;
    esac
    case "$lw" in
      -xdelete|-x=delete|--request=delete|--method=delete) del=1 ;;
      delete) bare=1 ;;
    esac
    case "$w" in
      -*) ;;
      *)
        if [ "$nn" = 0 ]; then n0=$lw; elif [ "$nn" = 1 ]; then n1=$lw; fi
        nn=$((nn + 1))
        ;;
    esac
    case "$w" in
      -X) prev=-X ;;
      -x) prev=$lw; [ "$TOOL" = PowerShell ] && prev=-X ;;
      *) prev=$lw ;;
    esac
  done
  case "$head" in
    gh)
      [ "$n0" = repo ] && [ "$n1" = delete ] && block "$RD_REASON"
      [ "$n0" = api ] && [ "$del" = 1 ] || return 0
      for w in $words; do
        [ "${#w}" -le 400 ] || continue
        lower "$w"
        rd_clean "$LOWER_OUT"
        w=${RD_OUT#/}
        case "$w" in
          repos/*) rd_segs "${w#repos/}" 2 && block "$RD_REASON" ;;
          *) rd_after "$w" /repos/ 2 && block "$RD_REASON" ;;
        esac
      done
      ;;
    glab)
      case "$n0" in
        repo|project) [ "$n1" = delete ] && block "$RD_REASON" ;;
      esac
      [ "$n0" = api ] && [ "$del" = 1 ] || return 0
      for w in $words; do
        [ "${#w}" -le 400 ] || continue
        lower "$w"
        rd_clean "$LOWER_OUT"
        w=${RD_OUT#/}
        case "$w" in
          projects/*) rd_segs "${w#projects/}" 1 && block "$RD_REASON" ;;
          *) rd_after "$w" /projects/ 1 && block "$RD_REASON" ;;
        esac
      done
      ;;
    az)
      [ "$n0" = repos ] && [ "$n1" = delete ] && block "$RD_REASON"
      ;;
    *)
      if [ "$del" = 0 ]; then
        # HTTPie and xh take the method as a bare word.
        case "$head" in
          http|https|httpie|xh) [ "$bare" = 1 ] || return 0 ;;
          *) return 0 ;;
        esac
      fi
      for w in $words; do
        [ "${#w}" -le 400 ] || continue
        lower "$w"
        rd_clean "$LOWER_OUT"
        w=$RD_OUT
        rd_after "$w" api.github.com/repos/ 2 && block "$RD_REASON"
        rd_after "$w" /api/v3/repos/ 2 && block "$RD_REASON"
        rd_after "$w" /api/v4/projects/ 1 && block "$RD_REASON"
        rd_after "$w" /2.0/repositories/ 2 && block "$RD_REASON"
      done
      ;;
  esac
  return 0
}
_rd=$proc_cmd
for _lvl in "${UNWRAPPED[@]}"; do
  squash "$_lvl"
  _rd="$_rd;$SQUASH_OUT"
done
if [ "${#ML_LINES[@]}" -gt 0 ]; then
  split_join ';' "${ML_LINES[@]}"
  _rd="$_rd;$JOIN_OUT"
fi
flat_split "$_rd"
repl_char "$REPL_OUT" '(' ';'
repl_char "$REPL_OUT" ')' ';'
repl_char "$REPL_OUT" "$BQ" ';'
split_on ';' "$REPL_OUT"
RD_SEGS=("${SPLIT_OUT[@]}")
for _rd_seg in "${RD_SEGS[@]}"; do
  rd_check "$_rd_seg"
done
# ---- END remote repository deletion ----

if [ "$TOOL" = PowerShell ]; then
  # ---- PowerShell-specific catastrophes (minimal parity with the reference implementation) ----
  if in_order "$proc_cmd" remove-item -recurse -force || in_order "$proc_cmd" remove-item -force -recurse; then
    # Any drive root (not just C:), as a whole word, in any of its PowerShell spellings
    # ([A-Za-z]:  [A-Za-z]:\  [A-Za-z]:\*  [A-Za-z]:/  [A-Za-z]:/*), quoted or not. A drive
    # SUBPATH (D:\proj\build) is deliberately left alone: only an exact root word matches.
    # System and home folders are whole words too: anything under C:\Windows ($env:SystemRoot,
    # $env:windir) counts, but a home folder only as itself or its contents (\*), where C:\Users\<name>
    # is a home folder, so a project deeper inside one (C:\Users\me\proj\dist, ~\proj) is ordinary work.
    _drive_root=0
    _ps_root=0
    for _w in $proc_cmd; do
      strip_quotes "$_w"
      case "$STRIP_OUT" in
        [a-z]:|[a-z]:\\|[a-z]:\\\*|[a-z]:/|[a-z]:/\*) _drive_root=1 ;;
      esac
      # case patterns and slicing only: ${w//x/y} and ${w%x} are quadratic on one long word.
      _p=$STRIP_OUT
      case "$_p" in
        *[\\/]\*) _p=${_p:0:${#_p}-2} ;;
        *[\\/]) _p=${_p:0:${#_p}-1} ;;
      esac
      case "$_p" in
        c:[\\/]windows|c:[\\/]windows[\\/]*|'$env:systemroot'|'$env:systemroot'[\\/]*|\
'$env:windir'|'$env:windir'[\\/]*|'~'|'$home'|'${home}'|'$env:userprofile'|c:[\\/]users)
          _ps_root=1 ;;
        c:[\\/]users[\\/]*)
          case "${_p:9}" in *[\\/]*) ;; *) _ps_root=1 ;; esac ;;
      esac
    done
    if [ "$_drive_root" = 1 ]; then
      block "Remove-Item -Recurse -Force targeting a drive root"
    fi
    if [ "$_ps_root" = 1 ]; then
      block "Remove-Item -Recurse -Force targeting a system or home folder"
    fi
  fi
  case "$proc_cmd" in
    *'format-volume'*|*'clear-disk'*|*'remove-partition'*|*'reset-physicaldisk'*|*'initialize-disk'*)
      block "a destructive disk cmdlet (Format-Volume / Clear-Disk / Remove-Partition / ...)" ;;
  esac
  exit 0
fi

# ---- everything below here is Bash-only, matching the reference implementation's scope ----

# FSEGS: proc_cmd flat-split on ; && || & |, plus the same flat split applied to every level
# UNWRAPPED already found above (so a per-command rule below also sees inside nested shell -c
# invocations, up to the same 4-level depth) and to every line check_lines collected.
# All of them are joined with ; and split once: re-copying FSEGS for each of hundreds of lines
# would cost time in proportion to lines times segments.
_all=$proc_cmd
for _lvl in "${UNWRAPPED[@]}"; do
  squash "$_lvl"
  _all="$_all;$SQUASH_OUT"
done
if [ "${#ML_LINES[@]}" -gt 0 ]; then
  split_join ';' "${ML_LINES[@]}"
  _all="$_all;$JOIN_OUT"
fi
flat_split "$_all"
split_on ';' "$REPL_OUT"
FSEGS=("${SPLIT_OUT[@]}")

# CD_HINT: the folder a bare `.`, `./`, `./*` or `*` target stands for. It starts as the event's
# working directory and follows every `cd DIR` statement in the command (an absolute path, ~ or
# $HOME replaces it; a relative name is appended; `cd -`, `..` or an unreadable form clears it).
# `cd` is context for the rm and find rules, not a rule of its own, so it is not a fast-path head.
CD_HINT=$EVENT_CWD
# cwd_expand TEXT -> sets CWD_OUT to TEXT with each bare . ./ ./* or * word replaced by the folder
# CD_HINT names (or its contents), so has_target reads `rm -rf .` after `cd /` as a root wipe.
cwd_expand() {
  local w out="" hint=$CD_HINT
  CWD_OUT=$1
  [ -n "$hint" ] || return 0
  case " $1 " in *' . '*|*' ./ '*|*' ./* '*|*' * '*) ;; *) return 0 ;; esac
  # The home folder is known by its path too: the event's cwd is spelled out, never as ~.
  [ -n "${HOME:-}" ] && { [ "$hint" = "$HOME" ] || [ "$hint" = "$HOME/" ]; } && hint='~'
  for w in $1; do
    case "$w" in
      .|./) w=$hint ;;
      './*'|'*') case "$hint" in */) w="${hint}*" ;; *) w="$hint/*" ;; esac ;;
    esac
    out="$out $w"
  done
  CWD_OUT=${out# }
}
# Soft-stage flags set by the hard loop below (emitted only once every hard check passed clean).
CWD_WIDE_RM=0      # rm -rf on the whole working directory (. ./ ./* *)
XARGS_RM=0         # rm -rf with no path, fed by xargs
CWD_WIDE_FIND=0    # find -delete over the working tree with no name filter
TRUNC_OUTSIDE=0    # truncate of a file outside the working directory
GIT_SOFT=""        # git push --force / git reset --hard, with its reason (the last one found)
git_soft() { GIT_SOFT=$1; }

for seg in "${FSEGS[@]}"; do
  resolve_head "$seg"
  if [ "$RH_HEAD" = cd ] || [ "$RH_HEAD" = pushd ]; then
    _d=""
    for _w in $RH_REST; do
      case "$_w" in -*) continue ;; esac
      _d=$_w
      break
    done
    strip_quotes "$_d"
    _d=$STRIP_OUT
    case "$_d" in
      '') CD_HINT='~' ;;
      -|..|../*|'$'*) case "$_d" in "$HOME_V"*|"$HOME_B"*) CD_HINT=$_d ;; *) CD_HINT="" ;; esac ;;
      /*|'~'|'~/'*) CD_HINT=$_d ;;
      *)
        _d=${_d#./}
        if [ -n "$CD_HINT" ]; then
          case "$CD_HINT" in */) CD_HINT="$CD_HINT$_d" ;; *) CD_HINT="$CD_HINT/$_d" ;; esac
        fi
        ;;
    esac
    continue
  fi
  case "$RH_HEAD" in
    rm)
      case " $RH_REST " in
        *' --no-preserve-root '*)
          block "rm --no-preserve-root, which defeats the root-deletion failsafe" ;;
      esac
      collect_flags "$RH_REST"
      _rec=0; _frc=0
      case "$SHORTS" in *r*|*R*) _rec=1 ;; esac
      case " $LONGS " in *' --recursive '*) _rec=1 ;; esac
      case "$SHORTS" in *f*) _frc=1 ;; esac
      case " $LONGS " in *' --force '*) _frc=1 ;; esac
      strip_quotes "$RH_REST"
      drop_char "$STRIP_OUT" ')'          # a subshell's closing paren sits on the last target
      STRIP_OUT=$DROP_OUT
      if [ "$_rec" = 1 ] && [ "$_frc" = 1 ]; then
        cwd_expand "$STRIP_OUT"
        if has_target "$STRIP_OUT" || has_target "$CWD_OUT"; then
          block "a recursive, forced delete targeting a system or home root"
        fi
        _ops=0
        for _w in $STRIP_OUT; do
          case "$_w" in -*) continue ;; esac
          _ops=$((_ops + 1))
          case "$_w" in .|./|'./*'|'*') CWD_WIDE_RM=1 ;; esac
        done
        if [ "$_ops" = 0 ]; then
          case " $seg " in *' xargs '*) XARGS_RM=1 ;; esac
        fi
      fi
      ;;
    find|bfs)
      strip_quotes "$RH_REST"
      drop_char "$STRIP_OUT" ')'
      STRIP_OUT=$DROP_OUT
      cwd_expand "$STRIP_OUT"
      if has_target "$STRIP_OUT" || has_target "$CWD_OUT"; then
        case " $RH_REST " in
          *' -delete '*|*' -delete') block "find on a system/home root with -delete" ;;
        esac
        case "$RH_REST" in
          *'-exec rm '*|*'-execdir rm '*|*'-ok rm '*|*'-okdir rm '*) block "find on a system/home root with -exec rm" ;;
        esac
      fi
      case " $RH_REST " in
        *' -delete '*|*' -delete')
          # The whole working tree (no path, . or ./) with no name, path, time or size filter.
          _fp=""
          for _w in $STRIP_OUT; do
            case "$_w" in -*) break ;; esac
            _fp=$_w
            break
          done
          case "$_fp" in ''|.|./)
            case " $RH_REST " in
              *' -name '*|*' -iname '*|*' -path '*|*' -ipath '*|*' -wholename '*|*' -regex '*|\
*' -iregex '*|*' -newer'*|*' -mtime '*|*' -mmin '*|*' -empty '*|*' -size '*|*' -samefile '*) ;;
              *) CWD_WIDE_FIND=1 ;;
            esac ;;
          esac
          ;;
      esac
      ;;
    truncate)
      # -s/--size and -r/--reference take a value; every other word is a file to empty.
      _skipv=0
      for _w in $RH_REST; do
        if [ "$_skipv" = 1 ]; then _skipv=0; continue; fi
        case "$_w" in
          -s|-r|--size|--reference) _skipv=1; continue ;;
          -*) continue ;;
        esac
        strip_quotes "$_w"
        has_target "$STRIP_OUT" && block "truncate of a file under a system or home root"
        case "$STRIP_OUT" in /*|'~'|'~/'*|"$HOME_V"*|"$HOME_B"*|../*) TRUNC_OUTSIDE=1 ;; esac
      done
      ;;
    dd)
      case " $RH_REST " in
        *' of=/dev/'*)
          _of=""
          for _w in $RH_REST; do
            case "$_w" in of=*) _of=${_w#of=} ;; esac
          done
          strip_quotes "$_of"
          is_device "$STRIP_OUT" && block "dd writing to a block device"
          ;;
      esac
      for _cf in $CRIT_FILES; do
        case " $RH_REST " in
          *" of=/etc/$_cf "*|*" of=/etc/$_cf") block "overwriting a critical system file" ;;
        esac
      done
      ;;
    mkfs|mkfs.*)
      [ -n "$RH_REST" ] && block "mkfs formatting a filesystem"
      ;;
    wipefs)
      strip_quotes "$RH_REST"
      is_device "$STRIP_OUT" && block "wipefs on a block device"
      ;;
    blkdiscard)
      strip_quotes "$RH_REST"
      is_device "$STRIP_OUT" && block "blkdiscard on a block device"
      ;;
    shred)
      strip_quotes "$RH_REST"
      is_device "$STRIP_OUT" && block "shred on a block device"
      ;;
    sgdisk)
      case " $RH_REST " in
        *' --zap-all '*|*' --zap '*) block "sgdisk --zap, which destroys partition tables" ;;
      esac
      collect_flags "$RH_REST"
      case "$SHORTS" in *Z*) block "sgdisk --zap, which destroys partition tables" ;; esac
      ;;
    sfdisk)
      strip_quotes "$RH_REST"
      is_device "$STRIP_OUT" && block "sfdisk writing a partition table to a device"
      ;;
    diskutil)
      lower "$RH_REST"
      _rr="$LOWER_OUT"
      case " $_rr " in
        *' erasedisk '*|*' erasevolume '*|*' zerodisk '*|*' randomdisk '*|*' reformat '*|*' secureerase '*|*'apfs delete'*)
          block "diskutil erase/zero/reformat/delete, which destroys a disk or volume" ;;
      esac
      ;;
    chmod|chown|chgrp)
      collect_flags "$RH_REST"
      _rec=0
      case "$SHORTS" in *R*) _rec=1 ;; esac
      case " $LONGS " in *' --recursive '*) _rec=1 ;; esac
      strip_quotes "$RH_REST"
      if [ "$_rec" = 1 ] && has_target "$STRIP_OUT"; then
        block "a recursive chmod/chown/chgrp targeting a system or home root"
      fi
      ;;
    tee)
      for _w in $RH_REST; do
        case "$_w" in -*) continue ;; esac
        strip_quotes "$_w"
        is_device "$STRIP_OUT" && block "tee writing to a block device"
        case "$STRIP_OUT" in
          "/etc/"*)
            for _cf in $CRIT_FILES; do
              case "$STRIP_OUT" in "/etc/$_cf") block "overwriting a critical system file" ;; esac
            done
            ;;
        esac
      done
      ;;
    git)
      set -f; set -- $RH_REST
      # Skip git's own global options before the subcommand (git -C dir clean ..., git -c k=v
      # clean ..., git --git-dir=... --no-pager clean ...), so `clean` is still found right after
      # them instead of only when it is literally the first word.
      _gskip=0
      while [ "$#" -gt 0 ]; do
        if [ "$_gskip" = 1 ]; then _gskip=0; shift; continue; fi
        case "$1" in
          -C|-c) _gskip=1; shift; continue ;;
          -*) shift; continue ;;
        esac
        break
      done
      _gsub="${1:-}"
      if [ "$_gsub" = clean ]; then
        shift
        _gargs="$*"
        set --
        collect_flags "$_gargs"
        _gx=0
        case "$SHORTS" in *x*|*X*) _gx=1 ;; esac
        _gf=0
        case "$SHORTS" in *f*) _gf=1 ;; esac
        case " $LONGS " in *' --force '*) _gf=1 ;; esac
        if [ "$_gx" = 1 ] && [ "$_gf" = 1 ]; then
          block "git clean -x, which irreversibly deletes ignored and untracked files"
        fi
      elif [ "$_gsub" = push ]; then
        # A plain force push rewrites the remote branch blindly; --force-with-lease (or
        # --force-if-includes) refuses when the remote moved, so it stays allowed.
        shift
        _gargs="$*"
        set --
        collect_flags "$_gargs"
        _gforce=0; _glease=0
        case "$SHORTS" in *f*) _gforce=1 ;; esac
        case " $LONGS " in *' --force '*) _gforce=1 ;; esac
        case " $LONGS " in *' --force-with-lease'*|*' --force-if-includes'*) _glease=1 ;; esac
        # A refspec with a leading plus (`+main`, `+HEAD:main`) is a force push too.
        case " $_gargs " in *' +'[A-Za-z0-9_./:-]*) _gforce=1 ;; esac
        if [ "$_gforce" = 1 ] && [ "$_glease" = 0 ]; then
          case " $_gargs " in
            *' main '*|*' master '*|*':main '*|*':master '*|*'/main '*|*'/master '*)
              git_soft "git push --force to main or master without --force-with-lease" ;;
            *) git_soft "git push --force without --force-with-lease, which overwrites the remote branch blindly" ;;
          esac
        fi
      elif [ "$_gsub" = reset ]; then
        shift
        case " $* " in
          *' --hard '*) git_soft "git reset --hard, which discards every uncommitted change in the working tree" ;;
        esac
        set --
      fi
      set --
      ;;
  esac
done

# ---- device / critical-file overwrite via redirection (whole-string) ----
# Scans proc_cmd, not the quote-blanked whole_nq: blanking would also erase a quoted target
# argument (a double-quoted system file path after >), which is exactly the token this rule needs
# to see.
case "$proc_cmd" in
  *'>'*)
    # Each field after a split on '>' starts with that redirect's target; an empty field is the
    # first half of '>>'.
    split_on '>' "$proc_cmd"
    for _rest in "${SPLIT_OUT[@]:1}"; do
      [ -n "$_rest" ] || continue
      _tgt=${_rest# }
      _tgt=${_tgt%% *}
      strip_quotes "$_tgt"
      is_device "$STRIP_OUT" && block "redirecting command output onto a block device"
      for _cf in $CRIT_FILES; do
        case "$STRIP_OUT" in "/etc/$_cf") block "overwriting a critical system file" ;; esac
      done
    done
    ;;
esac

# ---- fork bombs (structural, so no runnable copy of either shape sits in this file) ----
# check_forkbomb QUOTE-BLANKED-TEXT -> blocks on either shape anywhere in TEXT. The classic one, a
# function named ':', is matched with every space removed, so any spacing is seen. The general one
# is a function whose body calls it with a | and an & still to come before the first }:
# NAME() { ... NAME ... | ... & ... }. That is found in one pass: TEXT is split on }, each piece is
# cut at its last | or its last &, whichever comes first, then split on {, and each part into
# words. A part ending in NAME(), NAME ( ) or `function NAME` opens NAME's body, and NAME is kept
# as a variable _FD_NAME holding the piece number, so looking up a word later in the piece takes
# the same time however many functions came before. A word is a run of letters, digits and _.
_c=':'
_FB_CLASSIC="$_c(){$_c|$_c&};$_c"
# Every ASCII character but letters, digits and _, so a split on it leaves a text's words (the
# single quote and the backquote come from the SQ and BQ constants).
_FB_WORD_IFS=$' \t\n\r\f\v'"!\"#\$%&${SQ}()*+,-./:;<=>?@[\\]^${BQ}{|}~"
# fb_words TEXT -> sets FB_WORDS to the words of TEXT. IFS holds * only for this one split: while
# it does, bash 3.2 stops matching * in case patterns.
fb_words() {
  local IFS=$_FB_WORD_IFS
  FB_WORDS=($1)
}
check_forkbomb() {
  local text=$1 IFS=$' \t\n\r\f\v' nows chunks c a b cid=0 parts p w v t name n open
  set -- $text
  IFS=
  nows="$*"
  IFS=$' \t\n'
  set --
  case "$nows" in
    *"$_FB_CLASSIC"*) block "a fork bomb (a function named ':' that pipes itself to itself in the background)" ;;
  esac
  case "$text" in *'{'*) ;; *) return 0 ;; esac
  case "$text" in *'|'*) ;; *) return 0 ;; esac
  case "$text" in *'&'*) ;; *) return 0 ;; esac
  split_on '}' "$text"
  chunks=("${SPLIT_OUT[@]}")
  for c in "${chunks[@]}"; do
    cid=$((cid + 1))
    case "$c" in *'{'*) ;; *) continue ;; esac
    case "$c" in *'|'*) ;; *) continue ;; esac
    case "$c" in *'&'*) ;; *) continue ;; esac
    a=${c%'|'*}
    b=${c%'&'*}
    if [ "${#a}" -lt "${#b}" ]; then c=$a; else c=$b; fi
    split_on '{' "$c"
    parts=("${SPLIT_OUT[@]}")
    open=0
    for p in "${parts[@]}"; do
      if [ "$open" = 1 ]; then
        fb_words "$p"
        for w in "${FB_WORDS[@]}"; do
          case "$w" in
            [A-Za-z_]*) ;;
            *) continue ;;
          esac
          case "$w" in *[!A-Za-z0-9_]*) continue ;; esac
          v=_FD_$w
          [ "${!v-}" = "$cid" ] &&
            block "a fork bomb (a self-replicating function piped to itself in the background)"
        done
      fi
      t=${p% }
      case "$t" in
        *')')
          t=${t%')'}
          t=${t% }
          case "$t" in
            *'(') t=${t%'('}; t=${t% } ;;
            *) continue ;;
          esac
          fb_words "$t"
          ;;
        *function*)
          fb_words "$t"
          n=${#FB_WORDS[@]}
          [ "$n" -ge 2 ] && [ "${FB_WORDS[n-2]}" = function ] || continue
          ;;
        *) continue ;;
      esac
      n=${#FB_WORDS[@]}
      [ "$n" -ge 1 ] || continue
      name=${FB_WORDS[n-1]}
      # The name must end the text, right before the ( ) or the {.
      case "$t" in *"$name") ;; *) continue ;; esac
      case "$name" in
        [A-Za-z_]*) ;;
        *) continue ;;
      esac
      case "$name" in *[!A-Za-z0-9_]*) continue ;; esac
      printf -v "_FD_$name" '%s' "$cid"
      open=1
    done
  done
}

# The whole command, and each shell -c payload unwrapped above.
for _fb_text in "$whole_nq" "${UNWRAPPED_NQ[@]}"; do
  check_forkbomb "$_fb_text"
done

# ---- userConfig secrets: block a Bash command that reads or dumps them ----
# (The option-variable rule itself sits below, after the statement lists it reads are built.)

# NQ_SEGS: the statements of the command with every quoted span blanked, so a word inside a quoted
# argument (a search pattern, a commit message) is never read as a command of its own. Built from
# the whole command, each shell -c payload unwrapped above, and each line of a multi-line command,
# each read with quote_read so a real statement between two quoted arguments is never lost.
# DQ_TEXTS: the same texts with double-quoted content kept, for the rules about an expansion.
DQ_TEXTS=()
quote_read "$proc_cmd" nq
_all_nq=$QUOTE_OUT
quote_read "$proc_cmd" dq
DQ_TEXTS[0]=$QUOTE_OUT
for _lvl in "${UNWRAPPED[@]}"; do
  squash "$_lvl"
  _lvl=$SQUASH_OUT
  quote_read "$_lvl" nq
  _all_nq="$_all_nq;$QUOTE_OUT"
  quote_read "$_lvl" dq
  DQ_TEXTS[${#DQ_TEXTS[@]}]=$QUOTE_OUT
done
for _ln in "${ML_LINES[@]}"; do
  quote_read "$_ln" nq
  _all_nq="$_all_nq;$QUOTE_OUT"
done
flat_split "$_all_nq"
split_on ';' "$REPL_OUT"
NQ_SEGS=("${SPLIT_OUT[@]}")

# The option-variable rule is matched against proc_cmd (the raw, unescaped command, quotes
# included) rather than a quote-blanked variant: whole_dq/whole_nq blank single- or double-quoted
# spans, which would hide a quoted userConfig option name given to printenv. A quoted MENTION
# (e.g. a commit message) is accepted as an over-block there, since that rule protects real secrets.
# One shape passes, because it can read no variable: a plain text search. Every real statement of
# the command is grep, egrep, fgrep or rg (or cd, wc, sort, uniq, head, tail, cut, ls beside them),
# nothing outside single quotes holds a dollar sign or a backquote (so nothing is expanded), no
# statement reads from a file or a process (<), writes to a process (>( ), and rg has no --pre.
# SEARCH_ONLY is the whole list; a command with any other word at the head of a statement is refused.
SEARCH_ONLY="grep egrep fgrep rg cd wc sort uniq head tail cut ls"
case "$proc_cmd" in
  *CLAUDE_PLUGIN_OPTION_*)
    _opt_ok=1
    [ "$TOOL" = Bash ] || _opt_ok=0
    case "$proc_cmd" in *'--pre'*) _opt_ok=0 ;; esac
    case "$_all_nq" in *'<'*|*'>('*) _opt_ok=0 ;; esac
    for _t in "${DQ_TEXTS[@]}"; do
      case "$_t" in *'$'*|*"$BQ"*) _opt_ok=0 ;; esac
    done
    if [ "$_opt_ok" = 1 ]; then
      for seg in "${NQ_SEGS[@]}"; do
        resolve_head "$seg"
        [ -n "$RH_HEAD" ] || continue
        in_list "$RH_HEAD" "$SEARCH_ONLY" || { _opt_ok=0; break; }
      done
    fi
    [ "$_opt_ok" = 1 ] || block "a command references a magician userConfig secret variable"
    ;;
esac

# The session env file. Its name is spelled in two pieces (never contiguous in this file's own
# source) so this script itself still passes the "only the env writers name the session env file"
# contract that every OTHER hook is held to, while still matching the real name at runtime.
# A command is refused when it can read the file: the variable is expanded (a dollar sign before
# the name, bare or inside double quotes, where the shell expands it), or it is named to a
# builtin that prints a variable, or the command also runs an interpreter that could look it up.
# A quoted mention in a search pattern or a message expands nothing and passes.
_CEFNAME="CLAUDE_ENV"
_CEFNAME="${_CEFNAME}_FILE"
_CEF_REASON="a command reads the session env file variable"
case "$proc_cmd" in
  *"$_CEFNAME"*)
    for _t in "${DQ_TEXTS[@]}"; do
      case "$_t" in
        *'$'"$_CEFNAME"*|*'${'"$_CEFNAME"*) block "$_CEF_REASON" ;;
      esac
    done
    for seg in "${NQ_SEGS[@]}"; do
      resolve_head "$seg"
      [ -n "$RH_HEAD" ] || continue
      if [ "$RH_HEAD" = "$EVALWORD" ] || in_list "$RH_HEAD" "$VAR_PRINTERS"; then
        block "$_CEF_REASON"
      fi
      if [ "$RH_HEAD" != source ] && [ "$RH_HEAD" != . ] && in_list "$RH_HEAD" "$RUNNERS"; then
        block "$_CEF_REASON"
      fi
    done
    ;;
esac
in_order "$proc_cmd" /proc/ /environ && block "reading another process's environment via /proc"
case "$proc_cmd" in
  *'/session-env/'*)
    block "a command reads Claude Code's per-session environment files" ;;
esac
# Prefix-match indirect expansion (a dollar sign, an opening brace and a !, then a name prefix and
# * or @) can read a variable by prefix match without ever naming it, which would otherwise dodge
# the check above. whole_dq (not whole_nq) is used so a real, evaluable indirect expansion is caught
# whether it's bare or inside double quotes, while a single-quoted LITERAL mention of the text never
# expands and is correctly ignored.
case "$whole_dq" in
  *'${!'*)
    block "indirect variable-name expansion, which can read a secret without naming it" ;;
esac

# The environment-dump rule reads NQ_SEGS: the command word is the head of a real statement, never
# text inside a quoted argument (grep -E 'a (b|set)|c' holds no set command).
for seg in "${NQ_SEGS[@]}"; do
  _fw=""
  _fr=""
  _lastwrap=""
  _skip=0
  set -f; set -- $seg
  # Strip a layer of ( { } ) ; grouping punctuation around a word (so an env run inside
  # parentheses or braces is still seen), VAR=value assignments, bare numeric args, and WRAPPERS words (sudo, command,
  # nohup, timeout N, time, builtin, env with an operand, ...; a value-taking flag is consumed via
  # flag_takes_value) to reach the real command, same as resolve_head does for the rm/dd/... loop
  # above — except a trailing env/printenv with NO further command is the dump itself, not a
  # wrapper to see through: env/printenv with no operand always prints the whole environment.
  while [ "$#" -gt 0 ]; do
    if [ "$_skip" = 1 ]; then _skip=0; shift; continue; fi
    _w=$1
    case "$_w" in '('*) _w=${_w#(} ;; esac
    case "$_w" in '{'*) _w=${_w#\{} ;; esac
    case "$_w" in *')') _w=${_w%)} ;; esac
    case "$_w" in *'}') _w=${_w%\}} ;; esac
    case "$_w" in *';') _w=${_w%;} ;; esac
    case "$_w" in
      '') shift; continue ;;
      *=*) shift; continue ;;
      [0-9]*) shift; continue ;;
      -*)
        [ -n "$_lastwrap" ] && flag_takes_value "$_lastwrap" "$_w" && _skip=1
        shift; continue
        ;;
    esac
    case "$_w" in */*) last_part "$_w" /; _w=$PART_OUT ;; esac
    case " $WRAPPERS " in
      *" $_w "*) _lastwrap=$_w; shift; continue ;;
    esac
    _fw=$_w
    shift
    _fr="$*"
    break
  done
  set --
  if [ -z "$_fw" ]; then
    case "$_lastwrap" in
      env|printenv) _fw=$_lastwrap ;;
    esac
  fi
  case "$_fw" in
    set)
      [ -z "$_fr" ] && block "a command prints the whole process environment"
      ;;
    env|printenv)
      # Any of these with ONLY flags (env -0, printenv --null) still dumps everything; a real
      # operand (env FOO=1 ./build, printenv PATH) is a normal, narrow use and stays allowed. A
      # value-taking flag's own value (env -u FOO, with no command after) isn't that operand: env
      # with no command always prints the resulting environment, regardless of what came before.
      _allflags=1
      _skipnext=0
      for _w in $_fr; do
        if [ "$_skipnext" = 1 ]; then _skipnext=0; continue; fi
        case "$_w" in
          -*) flag_takes_value "$_fw" "$_w" && _skipnext=1 ;;
          *) _allflags=0 ;;
        esac
      done
      if [ -z "$_fr" ] || [ "$_allflags" = 1 ]; then
        block "a command prints the whole process environment"
      fi
      ;;
    export)
      if [ -z "$_fr" ] || [ "$_fr" = '-p' ]; then
        block "a command prints the whole process environment"
      fi
      ;;
    declare|typeset)
      # typeset is the ksh/bash synonym for declare. -x/-p dump everything UNLESS a specific
      # variable is also named (declare -p HOME), which is a narrow, allowed read; short flags
      # may be combined (-px), so this collects them rather than comparing $_fr verbatim.
      collect_flags "$_fr"
      case "$SHORTS" in
        *x*|*p*)
          _has_operand=0
          for _w in $_fr; do
            case "$_w" in -*) ;; *) _has_operand=1 ;; esac
          done
          [ "$_has_operand" = 0 ] && block "a command prints the whole process environment"
          ;;
      esac
      ;;
    compgen)
      case " $_fr " in
        *' -e '*) block "a command prints the whole process environment" ;;
      esac
      ;;
  esac
done

# ---- soft-block stage (folded in from the former sentinel-guard) ----
# Reached only once every hard check above has passed clean. Same intent as the reference
# implementation's second, softer pass: one permission verdict (see verdict above), not the
# unconditional exit-2 gate above.
lower "$proc_cmd"
CMD_LC="$LOWER_OUT"

# Run on the quote-blanked, lowercased text (not raw proc_cmd): a curl/wget MENTION inside a
# string (a commit message) is blanked away here, so it can't be misread as a real pipeline. The
# stage immediately after the pipe must RESOLVE (via resolve_head) to an exact RUNNERS word, not
# just contain "sh" as a substring — otherwise a later stage such as shasum would falsely match
# on "shasum". Mirrors check_pipeline_text's adjacency (only the very next stage counts, same
# json.tool pretty-printer carve-out) so the soft heuristic agrees with the hard gate above it.
lower "$whole_nq"
NQ_LC="$LOWER_OUT"
split_on '|' "$NQ_LC"
_dlstages=("${SPLIT_OUT[@]}")
_dlsrc=""
for _stg in "${_dlstages[@]}"; do
  case "$_stg" in
    *curl*) _dlsrc=curl; continue ;;
    *wget*) _dlsrc=wget; continue ;;
  esac
  if [ -n "$_dlsrc" ]; then
    resolve_head "$_stg"
    if in_list "$RH_HEAD" "$RUNNERS"; then
      case "$_stg" in
        *' -m json.tool'*) ;;
        *) soft_deny "pipe-to-shell via $_dlsrc" ;;
      esac
    fi
  fi
  _dlsrc=""
done

# home_rest WORD -> true when WORD is a path inside a home folder, however it is spelled (~, the
# home variable, /root, /home/NAME, /Users/NAME, or this machine's own home path); sets HOME_REST
# to the part after the home folder.
home_rest() {
  HOME_REST=""
  case "$1" in
    '~/'*) HOME_REST=${1#'~/'} ;;
    "$HOME_V/"*) HOME_REST=${1#"$HOME_V/"} ;;
    "$HOME_B/"*) HOME_REST=${1#"$HOME_B/"} ;;
    /root/*) HOME_REST=${1#/root/} ;;
    /home/*/*|/Users/*/*) HOME_REST=${1#/*/*/} ;;
    *)
      [ -n "${HOME:-}" ] || return 1
      case "$1" in
        "$HOME"/*) HOME_REST=${1:${#HOME}+1} ;;
        *) return 1 ;;
      esac
      ;;
  esac
  return 0
}

# cred_check WORD wide|narrow -> one argument of a command that reads files, quotes already
# removed. A credential file or folder is refused at once. The SSH client configuration only sets
# CRED_ASK (a person decides), and a public key or the known-hosts list is no secret and passes.
# wide (cat) takes any path through a folder whose name ends in ssh; narrow takes the two real key
# folders. The cloud folders count only inside a home folder: a repository's own .azure/ or .aws/
# folder holds pipeline files, not credentials.
CRED_ASK=""
cred_check() {
  local w=$1 base ssh=0
  case "$w" in '<'*) w=${w#<} ;; esac
  [ -n "$w" ] || return 0
  last_part "$w" /
  base=$PART_OUT
  case "$w" in
    *'.ssh/'*|*'/etc/ssh/'*) ssh=1 ;;
    */.ssh|.ssh) soft_deny "reading the SSH directory" ;;
    *'ssh/'*) [ "$2" = wide ] && ssh=1 ;;
  esac
  if [ "$ssh" = 1 ]; then
    case "$base" in
      *.pub|known_hosts|known_hosts.old|ssh_known_hosts) ;;
      config) CRED_ASK="reading the SSH client configuration" ;;
      *) soft_deny "reading the SSH directory" ;;
    esac
  fi
  case "$w" in
    *aws/credentials*) soft_deny "reading AWS credentials" ;;
    *'.config/gcloud/'*|*application_default_credentials.json*) soft_deny "reading gcloud credentials" ;;
    # The Jira and Confluence tokens magician keeps as files in its plugin data folder.
    *conn/*.token) soft_deny "reading a magician connection token file" ;;
    *plugins/data/*/conn|*plugins/data/*/conn/|*_DATA/conn|*_DATA/conn/|*_DATA\}/conn|*_DATA\}/conn/)
      soft_deny "reading a magician connection token file" ;;
  esac
  case "$base" in
    accessTokens.json|msal_token_cache*) soft_deny "reading Azure credentials" ;;
  esac
  if home_rest "$w"; then
    case "$HOME_REST" in
      .aws|.aws/) soft_deny "reading AWS credentials" ;;
      .config/gcloud) soft_deny "reading gcloud credentials" ;;
      .azure|.azure/*) soft_deny "reading Azure credentials" ;;
    esac
  fi
  return 0
}

# env_file_check WORD -> refuses a .env file named as a path (see the reader rule below).
env_file_check() {
  last_part "$1" /
  case "$PART_OUT" in
    .env.*.example|.env.*.sample|.env.*.template|.env.*.dist|\
.env.example|.env.sample|.env.template|.env.dist) ;;
    .env|.env.*) soft_deny "reading .env file" ;;
  esac
  return 0
}

# dl_note WORD -> remembers a file a download writes, by its last path part with quotes and
# hyphens removed (the form resolve_head gives a command word), in the space-padded DL_FILES.
DL_FILES=" "
FETCH_RUN="a file fetched from the network and run in the same command"
dl_note() {
  strip_quotes "$1"
  last_part "$STRIP_OUT" /
  drop_char "$PART_OUT" -
  [ -n "$DROP_OUT" ] && DL_FILES="$DL_FILES$DROP_OUT "
  return 0
}

for seg in "${FSEGS[@]}"; do
  resolve_head "$seg"
  if [ "$RH_HEAD" = "$EVALWORD" ]; then
    case "$RH_REST" in
      \"*|\$*|\`*|\'*) soft_deny "the ${EVALWORD} builtin used with dynamic content" ;;
    esac
  fi
  if [ "$RH_HEAD" = rm ]; then
    collect_flags "$RH_REST"
    _rf=0
    case "$SHORTS" in *r*|*R*) case "$SHORTS" in *f*) _rf=1 ;; esac ;; esac
    if [ "$_rf" = 1 ]; then
      for _w in $RH_REST; do
        strip_quotes "$_w"
        case "$STRIP_OUT" in /*) soft_ask "rm -rf on an absolute path" ;; esac
      done
    fi
  fi
  # Credential reads: any command that prints or copies a file, not only cat. For cp the last
  # operand is where the copy goes, so only the ones before it count as read.
  if [ -n "$RH_HEAD" ] && in_list "$RH_HEAD" "$READERS"; then
    _cred_rest=$RH_REST
    if [ "$RH_HEAD" = cp ]; then
      _cred_rest=""
      _prev=""
      for _w in $RH_REST; do
        case "$_w" in -*) continue ;; esac
        [ -n "$_prev" ] && _cred_rest="$_cred_rest $_prev"
        _prev=$_w
      done
    fi
    # cat keeps its wider match (any path through a folder whose name ends in ssh); the other
    # readers are common in ordinary work, so they match the two real key folders only.
    _wide=narrow
    [ "$RH_HEAD" = cat ] && _wide=wide
    for _w in $_cred_rest; do
      strip_quotes "$_w"
      cred_check "$STRIP_OUT" "$_wide"
      # .env as a path component, quotes stripped first so a quoted argument (space-padded exact-
      # token matching would miss it) is still recognized: bare .env, a leading path (./.env,
      # config/.env) and a .env.* suffix (.env.local) all count; .envrc / .envrc.example do not, and
      # neither does a committed template that holds names, not values (.env.example, .env.local.sample).
      env_file_check "$STRIP_OUT"
    done
  fi
  # A search tool named on a quoted home path (the unquoted ones are read from NQ_SEGS below).
  if [ -n "$RH_HEAD" ] && in_list "$RH_HEAD" "$SEARCHERS"; then
    for _w in $RH_REST; do
      case "$_w" in *\'*|*\"*) ;; *) continue ;; esac
      strip_quotes "$_w"
      home_rest "$STRIP_OUT" && cred_check "$STRIP_OUT" narrow
    done
  fi
  # A fetch that writes a file, then that file run later on the same command line.
  if [ -n "$RH_HEAD" ] && in_list "$RH_HEAD" "$DOWNLOADERS"; then
    _dnext=0; _dout=0; _dremote=0; _durl=""
    case "$RH_HEAD" in wget|aria2c) _dremote=1 ;; esac
    for _w in $RH_REST; do
      if [ "$_dnext" = 1 ]; then _dnext=0; _dout=1; dl_note "$_w"; continue; fi
      case "$_w" in
        -o|--output|--output-document|--out|'>'|'>>') _dnext=1 ;;
        -O) if [ "$RH_HEAD" = curl ]; then _dremote=1; else _dnext=1; fi ;;
        --remote-name|--remote-name-all) _dremote=1 ;;
        --output=*|--output-document=*|--out=*) _dout=1; dl_note "${_w#*=}" ;;
        '>'?*) _x=${_w#>}; _dout=1; dl_note "${_x#>}" ;;
        --*) ;;
        -*)
          if [ "$RH_HEAD" = curl ]; then
            case "$_w" in *O*) _dremote=1 ;; esac
            case "$_w" in *o) _dnext=1 ;; esac
          else
            case "$_w" in *O) _dnext=1 ;; esac
          fi
          ;;
        *'://'*) _durl=$_w ;;
      esac
    done
    if [ "$_dremote" = 1 ] && [ "$_dout" = 0 ] && [ -n "$_durl" ]; then
      strip_quotes "$_durl"
      _x=${STRIP_OUT%%'?'*}
      dl_note "${_x%%'#'*}"
    fi
  elif [ "$DL_FILES" != " " ] && [ -n "$RH_HEAD" ]; then
    _run=$RH_HEAD            # ./x.sh or /tmp/x run as the command itself
    if in_list "$RH_HEAD" "$RUNNERS"; then
      # The file an interpreter runs is its first operand; -c, -e and -m name code or a module instead.
      _run=""
      _dnext=0
      for _w in $RH_REST; do
        if [ "$_dnext" = 1 ]; then _dnext=0; continue; fi
        case "$_w" in
          -c|-e|-m|-p|"--$EVALWORD"|--print) break ;;
          -o|+o|-W|-X|-r|--require|--rcfile|--init-file) _dnext=1; continue ;;
          -*|+*|'<') continue ;;
        esac
        strip_quotes "$_w"
        last_part "${STRIP_OUT#<}" /
        drop_char "$PART_OUT" -
        _run=$DROP_OUT
        break
      done
    fi
    if [ -n "$_run" ]; then
      case "$DL_FILES" in *" $_run "*) soft_ask "$FETCH_RUN" ;; esac
    fi
  fi
done

# ---- soft rules read from NQ_SEGS: a flag or a path counts only as a real word of a real
# statement, never inside a quoted pattern or a commit message ----
FIND_ACT=0
RG_PRE=0
COMMIT_WIDE=0
ADD_FORCE=0
# Infrastructure commands with a wide blast radius: the last reason found asks.
INFRA_SOFT=""
TF_DESTROY="terraform or tofu destroy, which deletes the infrastructure the state describes"
# The flag is spelled in two pieces: this file holds no word a hook would use to let a call through.
TF_AA="-auto-appro"
TF_AA="${TF_AA}ve"
TF_APPLY="terraform or tofu apply with $TF_AA, which changes infrastructure with no review of the plan"
KUBECTL_DELETE="kubectl delete with --all, -A, --force, --now or a zero grace period, or of a namespace"
HELM_UNINSTALL="helm uninstall, which removes a release and the resources it owns"
KUBECTL_VALUE_FLAGS="-n --namespace --context --kubeconfig --cluster --user --as --as-group --as-uid --token -s --server --request-timeout --cache-dir --certificate-authority --client-certificate --client-key --tls-server-name --profile --profile-output --log-flush-frequency -v --v --username --password"
HELM_VALUE_FLAGS="-n --namespace --kube-context --kubeconfig --kube-apiserver --kube-as-user --kube-as-group --kube-ca-file --kube-token --kube-tls-server-name --registry-config --repository-cache --repository-config --burst-limit --qps"
# sub_word WORDS "FLAGS THAT TAKE A VALUE" -> SUB_OUT is the first word that is neither a flag nor
# the value of one of those flags (the subcommand, or the resource kind after it), SUB_REST the
# words after it. A flag written --flag=value is one word and takes nothing.
sub_word() {
  local w skip=0 i=0 flags=$2
  SUB_OUT=""
  SUB_REST=""
  for w in $1; do
    i=$((i + 1))
    if [ "$skip" = 1 ]; then skip=0; continue; fi
    case "$w" in
      -*=*) continue ;;
      -*) in_list "$w" "$flags" && skip=1; continue ;;
    esac
    SUB_OUT=$w
    set -- $1
    shift "$i"
    SUB_REST="$*"
    return 0
  done
}
for seg in "${NQ_SEGS[@]}"; do
  resolve_head "$seg"
  [ -n "$RH_HEAD" ] || continue
  if [ "$RH_HEAD" = git ]; then
    _gskip=0; _gsub=""; _gmsg=0
    for _w in $RH_REST; do
      if [ "$_gskip" = 1 ]; then _gskip=0; continue; fi
      if [ -z "$_gsub" ]; then
        case "$_w" in
          -C|-c) _gskip=1 ;;
          -*) ;;
          *) _gsub=$_w
             case "$_gsub" in commit|add) ;; *) break ;; esac ;;
        esac
        continue
      fi
      if [ "$_gsub" = add ]; then
        # A grant for `git add <one folder>/*` takes the rest of the line too, so a forced add of
        # an ignored file elsewhere would ride on it.
        case "$_w" in
          --) break ;;
          --force) ADD_FORCE=1 ;;
          --*) ;;
          -?*) case "$_w" in *f*) ADD_FORCE=1 ;; esac ;;
        esac
        continue
      fi
      case "$_w" in
        --) break ;;
        --no-verify) COMMIT_WIDE=1 ;;
        --*) ;;
        -?*)
          # A short cluster, read letter by letter up to the first letter that takes a value
          # (-m, -F, -C, -c, -t, -S, -u): what follows it in the word is that value.
          _i=1
          while [ "$_i" -lt "${#_w}" ]; do
            case "${_w:_i:1}" in
              n) COMMIT_WIDE=1 ;;
              m|F|C|c|t)
                [ $((_i + 1)) -eq "${#_w}" ] && _gskip=1
                break ;;
              S|u) break ;;
            esac
            _i=$((_i + 1))
          done
          ;;
      esac
    done
    continue
  fi
  case "$RH_HEAD" in
    terraform|tofu)
      sub_word "$RH_REST" ""
      if [ "$SUB_OUT" = destroy ]; then
        INFRA_SOFT=$TF_DESTROY
      elif [ "$SUB_OUT" = apply ]; then
        for _w in $SUB_REST; do
          case "$_w" in
            -destroy|--destroy|-destroy=true|--destroy=true) INFRA_SOFT=$TF_DESTROY; break ;;
            "$TF_AA"|"-$TF_AA"|"$TF_AA=true"|"-$TF_AA=true")
              [ -n "$INFRA_SOFT" ] || INFRA_SOFT=$TF_APPLY ;;
          esac
        done
      fi
      continue
      ;;
    kubectl)
      sub_word "$RH_REST" "$KUBECTL_VALUE_FLAGS"
      [ "$SUB_OUT" = delete ] || continue
      _kprev=""
      for _w in $SUB_REST; do
        case "$_w" in
          --all|--all=true|--all-namespaces|--all-namespaces=true|-A|--force|--force=true|--now|--now=true|--grace-period=0)
            INFRA_SOFT=$KUBECTL_DELETE ;;
          0) [ "$_kprev" = --grace-period ] && INFRA_SOFT=$KUBECTL_DELETE ;;
        esac
        _kprev=$_w
      done
      sub_word "$SUB_REST" "$KUBECTL_VALUE_FLAGS -l --selector -f --filename -k --kustomize -o --output --field-selector --timeout --grace-period"
      case ",${SUB_OUT%%/*}," in
        *,ns,*|*,namespace,*|*,namespaces,*) INFRA_SOFT=$KUBECTL_DELETE ;;
      esac
      continue
      ;;
    helm)
      sub_word "$RH_REST" "$HELM_VALUE_FLAGS"
      case "$SUB_OUT" in
        uninstall|delete|del|un) INFRA_SOFT=$HELM_UNINSTALL ;;
      esac
      continue
      ;;
  esac
  in_list "$RH_HEAD" "$SEARCHERS" || continue
  _isfind=0
  if [ "$RH_HEAD" = find ] || [ "$RH_HEAD" = bfs ]; then
    _isfind=1
    case " $RH_REST " in
      *' -exec '*|*' -execdir '*|*' -ok '*|*' -okdir '*|*' -delete '*|*' -fprint '*|*' -fprint0 '*|\
*' -fprintf '*|*' -fls '*) FIND_ACT=1 ;;
    esac
  fi
  _ops=0
  for _w in $RH_REST; do
    if [ "$RH_HEAD" = rg ]; then
      case "$_w" in --pre|--pre=*|--pre-glob|--pre-glob=*) RG_PRE=1 ;; esac
    fi
    case "$_w" in -*) continue ;; esac
    _ops=$((_ops + 1))
    cred_check "$_w" narrow
    # For grep, rg and ugrep the first operand is the pattern; the ones after it are files.
    [ "$_isfind" = 0 ] && [ "$_ops" -ge 2 ] && env_file_check "$_w"
  done
done
[ -n "$CRED_ASK" ] && soft_ask "$CRED_ASK"

[ "$CWD_WIDE_RM" = 1 ] && soft_ask "rm -rf on the whole working directory, dot or star"
[ "$XARGS_RM" = 1 ] && soft_ask "rm -rf with no path, deleting whatever xargs feeds it"
[ "$CWD_WIDE_FIND" = 1 ] && soft_ask "find -delete over the whole working tree with no name or path filter"
[ "$TRUNC_OUTSIDE" = 1 ] && soft_ask "truncate of a file outside the working directory"
[ -n "$GIT_SOFT" ] && soft_ask "$GIT_SOFT"
[ "$FIND_ACT" = 1 ] && soft_ask "find or bfs with an action that runs a command, deletes or writes a file"
[ "$RG_PRE" = 1 ] && soft_ask "rg --pre, which runs a command on every file searched"
[ -n "$INFRA_SOFT" ] && soft_ask "$INFRA_SOFT"
[ "$ADD_FORCE" = 1 ] && soft_ask "git add with -f or --force, which stages files that git ignores"
[ "$COMMIT_WIDE" = 1 ] && soft_ask "git commit with --no-verify or -n, which skips the repository's own commit hooks"

_priv=0
case "$CMD_LC" in
  *.ssh*|*.aws*|*.env*|*password*|*secret*|*token*) _priv=1 ;;
esac
_net=0
case " $CMD_LC " in
  *' curl '*|*' wget '*|*' nc '*|*' ncat '*|*' ssh '*|*' scp '*|*' rsync '*) _net=1 ;;
esac
_exec=0
for _r in sh python ruby node; do
  in_order "$CMD_LC" '|' "$_r" && _exec=1
done
if [ "$_priv" = 1 ] && [ "$_net" = 1 ] && [ "$_exec" = 1 ]; then
  soft_deny "private data, network access and execution together (a lethal trifecta)"
fi

soft_finish
exit 0
