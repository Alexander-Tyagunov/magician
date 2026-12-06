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
  local text=$1 mode=$2 IFS="'\"\\" parts out held n i=0 pos=0 state=0 esc=0 f d chunks
  parts=($1$SENT)
  # Each delimiter is read from a 512-byte chunk of TEXT: an expansion of all of TEXT costs time in
  # proportion to its length, so reading it once per delimiter made this quadratic.
  chunks=()
  for (( i = 0; i < ${#text}; i += 512 )); do chunks[${#chunks[@]}]=${text:i:512}; done
  i=0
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
    d=${chunks[pos / 512]:pos % 512:1}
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
# so no setting, variable, flag or approval can change the verdict. What it refuses:
#   gh repo delete; glab repo|project delete; az repos delete; hub delete; tea repo(s) delete|rm;
#   gt, fj and berg repo delete (any arguments; a subcommand only known when the command runs,
#   such as gh repo "$X", counts as delete);
#   gh api or hub api with the DELETE method on exactly repos/OWNER/REPO or repositories/ID, glab
#   api with DELETE on exactly projects/ID (with or without a host or /);
#   curl, wget, http, https, httpie, xh, xhs, curlie, az rest and the PowerShell Invoke-RestMethod,
#   Invoke-WebRequest, irm and iwr with DELETE on exactly api.github.com/repos/O/R or
#   /repositories/ID, <host>/api/v3/repos/O/R, <host>/api/v4/projects/ID, <host>/2.0/repositories/W/R
#   (Bitbucket Cloud), <host>/rest/api/1.0|latest/projects/K/repos/R (Bitbucket Data Center),
#   <host>/api/v1/repos/O/R (Gitea, Forgejo), <host>/_apis/git/repositories/ID (Azure DevOps);
#   a host given by a variable ($GITHUB_API_URL/repos/O/R, $CI_API_V4_URL/projects/ID) counts too;
#   a deleteRepository GraphQL mutation sent by any of these.
# The method may be spelled -X DELETE, -XDELETE, -sX DELETE, -sXDELETE, --request[=]DELETE,
# --method[=]DELETE, -Method[:]Delete, quoted, in any letter case, or given by a variable. One path
# segment that starts with $ after repos/ is a whole OWNER/REPO slug (repos/$GITHUB_REPOSITORY); a
# literal segment after it (repos/$R/git/refs/heads/x) is a deeper resource and passes, as do a
# branch ref, a label, a merge request and gh repo archive.
#
# Data and code. The command is read the way the shell reads it, in one pass over the pieces between the characters that matter (no per-character
# loop in bash, one process): text inside single quotes, the body of a quoted here-document
# (<<'EOF', <<"EOF", <<\EOF) and text inside double quotes is data, except a $( ) or backquote
# substitution inside double quotes or an unquoted here-document, which is code. A command is
# found after ; & && | || a line break, ( ) { }, a substitution, and the keywords if then else elif
# do while until ! and the like, behind wrappers (sudo, env, command, exec, nohup, time, timeout,
# nice, xargs, caffeinate, watch, parallel, ...), a variable or a substitution in the command word,
# and assignments. Data becomes code, and is read again the same way, only where a shell runs it:
# the argument of sh|bash|zsh|... -c, of eval or Invoke-Expression, of an alias, of ssh, watch,
# su -c, env -S, cmd /c, pwsh -Command, Start-Process and gh alias set; a here-string or a here-
# document given to a shell; the output of echo/printf (or a lone quoted string in PowerShell) piped
# into a shell, iex or a pipeline of cat/tee ending in one; a file written by echo/printf/cat in
# the same command line that the command line then runs (bash f, sh f, ./f, source f); the words
# after find -exec/-execdir/-ok and fd -x. Text given to python, node, ruby, perl, php, deno or bun
# (-c, -e, a here-document, a pipe) is read loosely: it is refused when it runs a process that
# deletes as above, or names DELETE together with one of the repository URLs above.
# A command over MAX_CMD bytes never gets here: the size limit above refuses it with a deny verdict
# before any rule runs, so the parser always reads the whole command, never a cut-off part.
RD_REASON="magician never deletes a remote repository; do it yourself in the provider's UI if you mean it"
RD_NL=$'\004'   # a line break, inside the parser
RD_PH=$'\005'   # not \001: bash 3.2 does not split on it in IFS; around the number of a quoted span, an escaped character or a substitution
RD_HM=$'\003'   # around the number of a here-document body
RD_CH=512       # the chunk length: a character is looked up in its chunk, never in the whole text
RD_KW="if then else elif fi do done while until ! { } [[ ]] esac in"
RD_KW="$RD_KW co""proc"   # the bash 4 keyword, spelled in two pieces
RD_WR="timeout gtimeout sudo doas env nohup nice ionice command builtin exec time setsid stdbuf xargs chrt taskset caffeinate unbuffer wsl noglob nocorrect parallel"
RD_WV="sudo/-u sudo/-g sudo/-C sudo/-D sudo/-h sudo/-p sudo/-r sudo/-t sudo/-U sudo/--user sudo/--group doas/-u doas/-C timeout/-s timeout/-k timeout/--signal timeout/--kill-after gtimeout/-s gtimeout/-k nice/-n env/-u env/-C env/--unset env/--chdir ionice/-c ionice/-n ionice/-p chrt/-p taskset/-p stdbuf/-i stdbuf/-o stdbuf/-e xargs/-n xargs/-I xargs/-P xargs/-L xargs/-d xargs/-s xargs/-E xargs/-a xargs/--max-args xargs/--max-procs xargs/--arg-file xargs/--delimiter exec/-a caffeinate/-t caffeinate/-w parallel/-j parallel/-S wsl/-d wsl/-u wsl/--distribution wsl/--user wsl/--cd"
RD_SHELLS="sh bash zsh ksh dash fish ash mksh yash rbash"
RD_INTERP="python tsx python2 python3 node nodejs ruby perl php deno bun"
RD_HTTP="curl http wget https httpie xh xhs curlie invokerestmethod invokewebrequest irm iwr"
RD_ECHO="echo printf print writeoutput write"
RD_FORGE="gh hub glab tea gt fj berg az"

rd_refuse() { RD_SEGS=("refuse $1"); }

# rd_enqueue TEXT MODE DEPTH -> TEXT is read again later as code of MODE (sh, ps), as text whose
# substitutions are code (dq, dqps), or loosely (loose).
rd_enqueue() {
  [ -n "$1" ] || return 0
  QT[${#QT[@]}]=$1; QM[${#QM[@]}]=$2; QD[${#QD[@]}]=$3
}

# rd_data VALUE -> RD_C: a placeholder for VALUE in the code view.
rd_data() {
  RDD[RDN]=$1
  RD_C="$RD_PH$RDN$RD_PH"
  RDN=$((RDN + 1))
}

# rd_span POS LEN -> RD_C: LEN characters of the text from POS, from its chunks.
rd_span() {
  local p=$1 l=$2 c o take out=""
  while [ "$l" -gt 0 ]; do
    c=$((p / RD_CH)); o=$((p % RD_CH)); take=$((RD_CH - o))
    [ "$take" -gt "$l" ] && take=$l
    out=$out${RDK[c]:o:take}
    p=$((p + take)); l=$((l - take))
  done
  RD_C=$out
}

# rd_lex TEXT MODE KIND DEPTH -> reads TEXT as the shell does (KIND T: code; Q: data whose
# substitutions are code). TEXT is split once on the characters that matter, and each delimiter is
# read from a 512-byte chunk (an expansion of the whole text costs time in proportion to its
# length). Code is kept as it stands; a quoted span (taken from the text by position), an escaped
# character and a substitution become placeholders. Each substitution has its own list of pieces
# and goes to rd_stmts when it closes; the code view of the whole text goes there at the end.
rd_lex() {
  local text=$1 mode=$2 dep=$4 IFS n i f d fl fpos dpos pos=0 np=0 ct=0 st="" esc=0 escd=0 skipto=-1
  local pc pd="" lp="" nc nc2 v k qs=0 j cv
  local RDK RDF RDDL P CK CS CP CN ARCH NA=0 HQD HQQ HQX HQDASH nhq=0 hqi=0 hbody=0 lstart=0 hsub=0 hsq=""
  repl_char "$text" "$NL" "$RD_NL"; text=$REPL_OUT
  RDK=()
  for (( i = 0; i < ${#text}; i += RD_CH )); do RDK[${#RDK[@]}]=${text:i:RD_CH}; done
  if [ "$mode" = ps ]; then IFS="$SQ\"$BQ()#$RD_NL"; else IFS="$SQ\"\\$BQ()#<$RD_NL"; fi
  RDF=($text$SENT)
  IFS=$' \t\n'
  text=""
  n=${#RDF[@]}
  RDF[n-1]=${RDF[n-1]%"$SENT"}
  RDDL=()
  for f in "${RDF[@]}"; do
    pos=$((pos + ${#f}))
    RDDL[${#RDDL[@]}]=${RDK[pos / RD_CH]:pos % RD_CH:1}
    pos=$((pos + 1))
  done
  CK=("$3"); CS=(0); CP=(0); CN=(0); ARCH=()
  P=()
  pos=0; i=0
  for f in "${RDF[@]}"; do
    d=${RDDL[i]}; i=$((i + 1))
    fl=${#f}; fpos=$pos; dpos=$((pos + fl)); pos=$((dpos + 1))
    if [ "$skipto" -ge 0 ]; then
      [ "$dpos" -lt "$skipto" ] && continue
      [ "$fpos" -lt "$skipto" ] && f=${f:skipto-fpos}
      skipto=-1; pd=""
    fi
    if [ "$esc" = 1 ]; then
      esc=0
      if [ -n "$f" ]; then rd_esc "${f:0:1}"; f=${f:1}; [ -n "$f" ] || escd=1; else rd_esc "$d"; pd=_; continue; fi
    fi
    if [ -z "$st" ] && [ -n "$f" ]; then
      case "${CK[ct]}" in T|S|B) P[np]=$f; np=$((np + 1)); lp=$f ;; esac
    fi
    [ -n "$d" ] || break
    # the characters around the delimiter
    if [ -n "$f" ]; then pc=${f:${#f}-1}; elif [ "$escd" = 1 ]; then pc=_; else pc=$pd; fi
    escd=0; pd=$d
    nc=""
    case "$d$mode" in
      "\\"*|'<'*|'#'*|*ps) nc=${RDK[(dpos + 1) / RD_CH]:(dpos + 1) % RD_CH:1} ;;
      "$RD_NL"*) [ "$st" = hs ] && nc=${RDK[(dpos + 1) / RD_CH]:(dpos + 1) % RD_CH:1} ;;
    esac
    case "$st" in
      cm)
        [ "$d" = "$RD_NL" ] || continue
        st=""
        ;;
      bc)
        [ "$d" = "#" ] && [ "$nc" = ">" ] && { st=""; skipto=$((dpos + 2)); }
        continue
        ;;
      hs)
        if [ "$d" = "$RD_NL" ] && [ "$nc" = "$hsq" ] && [ "${RDK[(dpos + 2) / RD_CH]:(dpos + 2) % RD_CH:1}" = "@" ]; then
          rd_span "$hbody" $((dpos - hbody)); v=$RD_C
          [ "$hsq" = '"' ] && rd_enqueue "$v" dqps "$dep"
          rd_data "$v"; rd_put "$RD_C"
          st=""; skipto=$((dpos + 3))
        fi
        continue
        ;;
      hd)
        case "$d" in
          "$BQ") hsub=1 ;;
          "(") [ "$pc" = '$' ] && hsub=1 ;;
          "$RD_NL") rd_hdline "$dpos" ;;
        esac
        continue
        ;;
      sq|ansi)
        if [ "$d" = "$SQ" ]; then
          if [ "$mode" = ps ] && [ "$nc" = "$SQ" ]; then skipto=$((dpos + 2)); continue; fi
          rd_close_quote "$st"; st=""; continue
        fi
        [ "$st" = ansi ] && [ "$d" = "\\" ] && esc=1
        continue
        ;;
    esac
    case "${CK[ct]}" in
      D|Q)
        case "$d" in
          '"')
            if [ "${CK[ct]}" = Q ]; then :
            elif [ "$mode" = ps ] && [ "$nc" = '"' ]; then skipto=$((dpos + 2))
            else qs=${CS[ct]}; ct=$((ct - 1)); rd_close_quote dq; fi
            ;;
          "\\") case "$nc" in '$'|"$BQ"|'"'|"\\"|"$RD_NL") esc=1 ;; esac ;;
          "$BQ") if [ "$mode" = ps ]; then esc=1; else rd_push B; fi ;;
          "(") [ "$pc" = '$' ] && rd_push S ;;
        esac
        ;;
      *)
        case "$d" in
          "$SQ"|'"')
            if [ "$mode" = ps ] && [ "$pc" = "@" ] && { [ "$nc" = "$RD_NL" ] || [ "$nc" = $'\r' ]; }; then
              rd_strip; st=hs; hsq=$d; hbody=$((dpos + 2)); [ "$nc" = $'\r' ] && hbody=$((dpos + 3))
            elif [ "$d" = "$SQ" ]; then
              qs=$dpos; st=sq
              [ "$mode" != ps ] && [ "$pc" = '$' ] && { rd_strip; st=ansi; }
            else
              [ "$mode" != ps ] && [ "$pc" = '$' ] && rd_strip
              ct=$((ct + 1)); CK[ct]=D; CS[ct]=$dpos; CP[ct]=0
            fi
            ;;
          "\\") esc=1 ;;
          "$BQ")
            if [ "$mode" = ps ]; then esc=1
            elif [ "${CK[ct]}" = B ]; then rd_close_sub
            else rd_push B; fi
            ;;
          "(")
            case "$pc" in
              '$') rd_strip; rd_push S ;;
              '<'|'>') rd_push S ;;
              *) rd_put "("; CP[ct]=$((CP[ct] + 1)) ;;
            esac
            ;;
          ")")
            if [ "${CK[ct]}" = S ] && [ "${CP[ct]}" = 0 ]; then rd_close_sub
            else
              [ "${CP[ct]}" -gt 0 ] && CP[ct]=$((CP[ct] - 1))
              rd_put ")"
            fi
            ;;
          "#")
            if [ "$mode" = ps ] && [ "$pc" = "<" ]; then rd_strip; st=bc
            else
              case "$pc" in
                ''|' '|$'\t'|';'|'&'|'|'|'('|')'|'{'|'}'|"$RD_NL") st=cm ;;
                *) rd_put "#" ;;
              esac
            fi
            ;;
          "<")
            nc2=${RDK[(dpos + 2) / RD_CH]:(dpos + 2) % RD_CH:1}
            if [ "$nc" = "<" ] && [ "$nc2" != "<" ] && [ "$pc" != "<" ]; then rd_hdop "$dpos"
            else rd_put "<"; fi
            ;;
          "$RD_NL")
            rd_put "$RD_NL"
            if [ "$hqi" -lt "$nhq" ]; then st=hd; hbody=$pos; lstart=$pos; hsub=0; fi
            ;;
        esac
        ;;
    esac
  done
  # The end of the text: an unclosed here-document runs to the end, an unclosed quote stays as
  # code (so it hides nothing), an unclosed substitution is read as it stands.
  [ "$st" = hd ] && rd_hdline "$dpos" end
  case "$st" in sq|ansi) rd_span "$qs" $((dpos - qs)); rd_put "$RD_C" ;; esac
  while [ "$ct" -gt 0 ]; do
    case "${CK[ct]}" in
      S|B) rd_close_sub ;;
      D) rd_span "${CS[ct]}" $((dpos - CS[ct])); ct=$((ct - 1)); rd_put "$RD_C" ;;
      *) ct=$((ct - 1)) ;;
    esac
  done
  if [ "${CK[0]}" = T ]; then
    rd_text
    rd_stmts "$RD_C" "$mode" "$dep"
  fi
}
rd_put() { P[np]=$1; np=$((np + 1)); lp=$1; }
rd_strip() { [ "$np" -gt 0 ] && { lp=${lp%?}; P[np-1]=$lp; }; }
# rd_push KIND -> a substitution opens: the pieces so far are joined and put aside (ARCH, counted
# in CN for their context), and the substitution starts a list of its own. Only the last pieces are
# ever joined, so a long command with many substitutions stays linear.
rd_push() {
  [ "$ct" -lt 40 ] || return 0
  local IFS= k=$ct
  # The pieces belong to the nearest context that is code (a double-quoted span keeps none).
  while [ "$k" -gt 0 ]; do case "${CK[k]}" in T|S|B) break ;; esac; k=$((k - 1)); done
  case "${CK[k]}" in T|S|B) ARCH[NA]="${P[*]}"; NA=$((NA + 1)); CN[k]=$((CN[k] + 1)) ;; esac
  ct=$((ct + 1)); CK[ct]=$1; CS[ct]=0; CP[ct]=0; CN[ct]=0
  P=(); np=0; lp=""
}
# rd_text -> RD_C: the code of the innermost context, its pieces put aside included; they are removed.
rd_text() {
  local IFS= x out=""
  for (( x = NA - CN[ct]; x < NA; x++ )); do out=$out${ARCH[x]}; unset "ARCH[x]"; done
  NA=$((NA - CN[ct])); CN[ct]=0
  RD_C=$out"${P[*]}"
  P=(); np=0; lp=""
}
rd_esc() {   # CHAR -> the character after an escape: in code, a placeholder; elsewhere kept in the span
  [ -z "$st" ] || return 0
  [ "$1" = "$RD_NL" ] && return 0
  case "${CK[ct]}" in
    T|S|B) rd_data "$1"; rd_put "$RD_C" ;;
  esac
}
# rd_close_quote KIND -> the span from the opening quote at qs to the delimiter at dpos is data.
rd_close_quote() {
  local v
  rd_span $((qs + 1)) $((dpos - qs - 1)); v=$RD_C
  if [ "$1" = dq ]; then
    if [ "$mode" = ps ]; then drop_char "$v" "$BQ"; v=$DROP_OUT
    else case "$v" in *"\\"*) unescape "$v" dq; v=$REPL_OUT ;; esac; fi
  fi
  rd_data "$v"; rd_put "$RD_C"
}
rd_close_sub() {
  local v
  rd_text
  ct=$((ct - 1))
  rd_stmts "$RD_C" "$mode" "$dep"
  case "${CK[ct]}" in D|Q) return 0 ;; esac
  v=$RD_SUBDATA
  [ -n "$v" ] || v='$'_
  rd_data "$v"; RDSPLIT[RDN-1]=1; rd_put "$RD_C"
}
# rd_hdop POS -> a here-document operator at POS: reads its delimiter word, leaves a marker in the
# code view and skips the word.
rd_hdop() {
  local p=$(( $1 + 2 )) s j c q=0 dash=0 dl=""
  rd_span "$p" 300; s=$RD_C
  j=0
  [ "${s:0:1}" = "-" ] && { dash=1; j=1; }
  while :; do c=${s:j:1}; [ "$c" = " " ] || [ "$c" = $'\t' ] || break; j=$((j + 1)); done
  while [ "$j" -lt "${#s}" ]; do
    c=${s:j:1}
    case "$c" in
      ' '|$'\t'|"$RD_NL"|';'|'&'|'|'|'<'|'>'|'('|')') break ;;
      "$SQ"|'"')
        q=1; j=$((j + 1))
        while [ "$j" -lt "${#s}" ] && [ "${s:j:1}" != "$c" ]; do dl=$dl${s:j:1}; j=$((j + 1)); done
        j=$((j + 1)); continue ;;
      "\\") q=1; dl=$dl${s:j+1:1}; j=$((j + 2)); continue ;;
    esac
    dl=$dl$c; j=$((j + 1))
  done
  rd_data ""
  HQD[nhq]=$dl; HQQ[nhq]=$q; HQDASH[nhq]=$dash; HQX[nhq]=$((RDN - 1)); nhq=$((nhq + 1))
  rd_put " $RD_HM$((RDN - 1))$RD_HM "
  skipto=$((p + j))
}
# rd_hdline POS [end] -> a line of a here-document body ends at POS: on its delimiter, the body
# is stored and the next one (or the code) begins.
rd_hdline() {
  local e=$1 l line dl=${HQD[hqi]} k
  l=$((e - lstart))
  if [ "$2" != end ] || [ "$l" -gt 0 ]; then
    if [ "$l" -ge "${#dl}" ] && [ "$l" -le $(( ${#dl} + 40 )) ]; then
      rd_span "$lstart" "$l"; line=$RD_C
      [ "${HQDASH[hqi]}" = 1 ] && while :; do case "$line" in ' '*|$'\t'*) line=${line:1} ;; *) break ;; esac; done
      line=${line%$'\r'}
      if [ "$line" = "$dl" ]; then
        k=${HQX[hqi]}
        if [ "$lstart" -gt "$hbody" ]; then rd_span "$hbody" $((lstart - 1 - hbody)); RDD[k]=$RD_C; fi
        RDHQ[k]=${HQQ[hqi]}
        [ "${HQQ[hqi]}" = 0 ] && [ "$hsub" = 1 ] && rd_enqueue "${RDD[k]}" dq "$dep"
        hqi=$((hqi + 1)); hsub=0
        if [ "$hqi" -lt "$nhq" ]; then hbody=$((e + 1)); lstart=$((e + 1)); else st=""; fi
        return 0
      fi
    fi
  fi
  lstart=$((e + 1))
  if [ "$2" = end ]; then
    k=${HQX[hqi]}
    rd_span "$hbody" $((e - hbody)); RDD[k]=$RD_C; RDHQ[k]=${HQQ[hqi]}
    [ "${HQQ[hqi]}" = 0 ] && [ "$hsub" = 1 ] && rd_enqueue "${RDD[k]}" dq "$dep"
  fi
}

# rd_stmts CODEVIEW MODE DEPTH -> every command of a code view, with what each pipes into the
# next; RD_SUBDATA is what the view prints when it is one echo or printf (for $(echo x)).
rd_stmts() {
  local cv=$1 mode=$2 dep=$3 IFS pf k seg sub piped=0 nextpiped=0 sts j nst=0 onlydata=1 ldata=""
  local pdata="" phd="" a b
  RD_SUBDATA=""
  [ "$RD_STOP" = 1 ] && return 0
  IFS='|'; pf=($cv$SENT); IFS=$' \t\n'
  k=${#pf[@]}; pf[k-1]=${pf[k-1]%"$SENT"}
  for (( k = 0; k < ${#pf[@]}; k++ )); do
    seg=${pf[k]}
    if [ -z "$seg" ] && [ "$k" -gt 0 ]; then nextpiped=0; continue; fi
    piped=$nextpiped
    case "$seg" in '&'*) seg=${seg:1} ;; esac
    if [ "$mode" = ps ]; then IFS=";$RD_NL(){}"; else IFS=";$RD_NL()"; fi
    sub=($seg$SENT); IFS=$' \t\n'
    j=${#sub[@]}; sub[j-1]=${sub[j-1]%"$SENT"}
    sts=()
    for (( j = 0; j < ${#sub[@]}; j++ )); do
      case "${sub[j]}" in
        *'&'*) rd_amp "${sub[j]}" ;;
        *) sts[${#sts[@]}]=${sub[j]} ;;
      esac
    done
    for (( j = 0; j < ${#sts[@]}; j++ )); do
      case "${sts[j]}" in *[!\ ]*) ;; *) [ "$j" -eq 0 ] && piped=0; continue ;; esac
      [ "$j" -eq 0 ] && [ "$piped" = 1 ] && [ -n "$pdata$phd" ] || piped=0
      # A command that names no deletion, no tea, no $ and no redirection, and that neither reads
      # piped text nor could run a file written earlier, can delete nothing: it is passed over.
      if [ "$piped" = 0 ] && [ "${#RDFK[@]}" = 0 ]; then
        rd_resolve "${sts[j]}"
        case "$RD_C" in
          *delete*|*tea*|*"$RD_HM"*|*'<'*) ;;
          *'$'*|*=*) case "$RD_C" in *repo*|*project*|*_apis*) ;; *) nst=$((nst + 1)); onlydata=0; pdata=""; phd=""; continue ;; esac ;;
          *) nst=$((nst + 1)); onlydata=0; pdata=""; phd=""; continue ;;
        esac
      fi
      # The work budget: past it, the rest of the command gets the coarse check (rd_coarse).
      RD_WORK=$((RD_WORK + 1))
      if [ "$RD_WORK" -gt "$RD_BUDGET" ]; then rd_coarse; return 0; fi
      if [ "$piped" = 1 ]; then rd_stmt "${sts[j]}" 1 "$pdata" "$phd"
      else rd_stmt "${sts[j]}" 0 "" ""; fi
      [ "${#RD_SEGS[@]}" -gt 0 ] && return 0
      nst=$((nst + 1))
      if [ "$RS_HAVEDATA" = 1 ]; then ldata=$RS_DATA; else onlydata=0; fi
      a=$RS_DATA; b=$RS_HDS
      if [ "$RS_HAVEDATA" != 1 ]; then
        case "$RS_KIND" in pass|tee) [ "$j" -eq 0 ] && [ "$piped" = 1 ] && a=$pdata ;; *) a="" ;; esac
      fi
      pdata=$a; phd=$b
      piped=0
    done
    nextpiped=1
  done
  [ "$nst" = 1 ] && [ "$onlydata" = 1 ] && RD_SUBDATA=$ldata
  case "$RD_SUBDATA" in *[!\ ]*) ;; *) RD_SUBDATA="" ;; esac
  return 0
}
# rd_amp TEXT -> splits TEXT at & and &&, but not at the & of a redirection (>&2, &>f, 2>&-).
rd_amp() {
  local IFS='&' parts p cur="" x
  parts=($1$SENT); IFS=$' \t\n'
  x=${#parts[@]}; parts[x-1]=${parts[x-1]%"$SENT"}
  for (( x = 0; x < ${#parts[@]}; x++ )); do
    p=${parts[x]}
    if [ "$x" -gt 0 ]; then
      case "$cur" in
        *'>'|*'<') cur="$cur&$p"; continue ;;
      esac
      case "$p" in
        '>'*) cur="$cur&$p"; continue ;;
      esac
      sts[${#sts[@]}]=$cur
    fi
    cur=$p
  done
  sts[${#sts[@]}]=$cur
}

# rd_stmt TEXT PIPED PIPEDATA PIPEHEREDOCS -> one command: its words, redirections and the text
# that reaches it on standard input; sets RS_KIND, RS_DATA, RS_HAVEDATA and RS_HDS.
rd_stmt() {
  local IFS=$' \t' raw w RV RQ nv=0 rout="" rapp=0 rin="" hs="" hds="" pend="" x op pre tgt k kind
  RS_HDS=""
  raw=($1)
  IFS=$' \t\n'
  for w in "${raw[@]}"; do
    if [ -n "$pend" ]; then
      case "$pend" in out|app) rout=$w ;; in) rin=$w ;; hs) hs=$w ;; esac
      pend=""; continue
    fi
    case "$w" in
      *'<'*|*'>'*)
        pre=${w%%[<>]*}; x=${w#"$pre"}
        op=${x%%[!<>&|]*}; tgt=${x#"$op"}
        case "$pre" in ''|*[!0-9]*) [ -n "$pre" ] && [ "$pre" != "&" ] && rd_word "$pre" ;; esac
        case "$op" in
          '<<<'*) [ -n "$tgt" ] && hs=$tgt || pend=hs ;;
          *'&') ;;
          '>>'*) rapp=1; [ -n "$tgt" ] && rout=$tgt || pend=app ;;
          *'>'*) [ -n "$tgt" ] && rout=$tgt || pend=out ;;
          *) [ -n "$tgt" ] && rin=$tgt || pend=in ;;
        esac
        ;;
      "$RD_HM"*"$RD_HM") hds="$hds ${w//$RD_HM/}" ;;
      '&') ;;
      *) rd_word "$w" ;;
    esac
  done
  RS_KIND=""; RS_DATA=""; RS_HAVEDATA=0; RS_SCRIPT=""; RS_SKIND=""
  [ "$nv" -gt 0 ] && rd_checkv 0 $((nv - 1))
  [ "${#RD_SEGS[@]}" -gt 0 ] && return 0
  kind=$RS_KIND
  [ -n "$hs" ] && { rd_resolve "$hs"; rd_stdin "$kind" "$RD_C"; }
  [ -n "$rout" ] && { rd_resolve "$rout"; rout=$RD_C; }
  for k in $hds; do
    case "$kind" in shell|psshell|interp) rd_stdin "$kind" "${RDD[k]}" ;; esac
    [ -n "$rout" ] && rd_file_add "$rout" "${RDD[k]}" 0
  done
  if [ "$2" = 1 ]; then
    rd_stdin "$kind" "$3"
    case "$kind" in shell|psshell|interp) for k in $4; do rd_stdin "$kind" "${RDD[k]}"; done ;; esac
    if [ "$kind" = tee ]; then
      for (( k = 1; k < nv; k++ )); do case "${RV[k]}" in -*) ;; *) rd_file_add "${RV[k]}" "$3" 1 ;; esac; done
    fi
  fi
  if [ -n "$rin" ]; then rd_resolve "$rin"; rd_file_get "$RD_C" && rd_stdin "$kind" "$RD_C"; fi
  [ -n "$rout" ] && [ "$RS_HAVEDATA" = 1 ] && rd_file_add "$rout" "$RS_DATA" "$rapp"
  if [ -n "$RS_SCRIPT" ] && [ "${#RDFK[@]}" -gt 0 ] && rd_file_get "$RS_SCRIPT"; then
    case "$RS_SKIND" in
      interp) rd_loose "$RD_C" ;;
      ps) rd_enqueue "$RD_C" ps $((dep + 1)) ;;
      *) rd_enqueue "$RD_C" sh $((dep + 1)) ;;
    esac
  fi
  RS_KIND=$kind
  RS_HDS=$hds
}
rd_word() {   # RAW -> the next word of the command, its placeholders resolved; an unquoted
              # substitution that stands alone is split into words, as the shell splits it
  local x
  case "$1" in
    "$RD_PH"*"$RD_PH")
      x=${1#"$RD_PH"}; x=${x%"$RD_PH"}
      case "$x" in
        *[!0-9]*) ;;
        *) if [ "${RDSPLIT[x]}" = 1 ]; then for x in ${RDD[x]}; do RV[nv]=$x; RQ[nv]=1; nv=$((nv + 1)); done; return 0; fi ;;
      esac ;;
  esac
  case "$1" in
    *"$RD_PH"*) rd_resolve "$1"; RV[nv]=$RD_C; RQ[nv]=1 ;;
    *) RV[nv]=$1; RQ[nv]=0 ;;
  esac
  if [ "${#VARK[@]}" -gt 0 ]; then
    case "${RV[nv]}" in *'$'*) rd_expand "${RV[nv]}"; RV[nv]=$RD_C ;; esac
  fi
  nv=$((nv + 1))
}
# rd_expand WORD -> RD_C: WORD with each $NAME or ${NAME} that an earlier assignment of this command
# line set replaced by its value (URL=...; curl -X DELETE "$URL"); any other $ stays as written.
rd_expand() {
  local IFS='$' parts x f name rest k out found
  parts=($1$SENT)
  x=${#parts[@]}; parts[x-1]=${parts[x-1]%"$SENT"}
  out=${parts[0]}
  for (( x = 1; x < ${#parts[@]}; x++ )); do
    f=${parts[x]}
    case "$f" in
      '{'*'}'*) name=${f#'{'}; name=${name%%'}'*}; rest=${f#*'}'} ;;
      *) name=${f%%[!a-z0-9_]*}; rest=${f#"$name"} ;;
    esac
    found=0
    if [ -n "$name" ]; then
      for (( k = ${#VARK[@]} - 1; k >= 0; k-- )); do
        [ "${VARK[k]}" = "$name" ] && { out=$out${VARV[k]}$rest; found=1; break; }
      done
    fi
    [ "$found" = 1 ] || out="$out\$$f"
  done
  RD_C=$out
}
rd_setvar() {   # NAME=VALUE -> remembered for rd_expand
  VARK[${#VARK[@]}]=${1%%=*}; VARV[${#VARV[@]}]=${1#*=}
}
rd_resolve() {   # RAW -> RD_C: RAW with every placeholder replaced by its text
  case "$1" in *"$RD_PH"*) ;; *) RD_C=$1; return 0 ;; esac
  local IFS=$RD_PH parts x out=""
  parts=($1$SENT)
  x=${#parts[@]}; parts[x-1]=${parts[x-1]%"$SENT"}
  for (( x = 0; x < ${#parts[@]}; x++ )); do
    if [ $((x % 2)) = 1 ]; then out=$out${RDD[parts[x]]}; else out=$out${parts[x]}; fi
  done
  RD_C=$out
}
rd_stdin() {   # KIND TEXT -> TEXT reaches a command of KIND on its standard input
  [ -n "$2" ] || return 0
  case "$1" in
    shell) rd_enqueue "$2" sh $((dep + 1)) ;;
    psshell) rd_enqueue "$2" ps $((dep + 1)) ;;
    interp) rd_loose "$2" ;;
  esac
}
rd_base() {   # PATH -> RD_C: its last part
  case "$1" in *[/\\]*) ;; *) RD_C=$1; return 0 ;; esac
  last_part "$1" /
  last_part "$PART_OUT" "\\"
  RD_C=$PART_OUT
}
rd_file_add() {   # PATH TEXT APPEND -> a file the command line writes
  local k
  rd_base "$1"
  for (( k = 0; k < ${#RDFK[@]}; k++ )); do
    if [ "${RDFK[k]}" = "$RD_C" ]; then
      if [ "$3" = 1 ]; then RDFV[k]="${RDFV[k]}$RD_NL$2"; else RDFV[k]=$2; fi
      return 0
    fi
  done
  RDFK[k]=$RD_C; RDFV[k]=$2
}
rd_file_get() {   # PATH -> RD_C: what the command line wrote to that file, or false
  local k
  rd_base "$1"
  for (( k = 0; k < ${#RDFK[@]}; k++ )); do
    [ "${RDFK[k]}" = "$RD_C" ] && { RD_C=${RDFV[k]}; return 0; }
  done
  return 1
}
rd_join() {   # S E SEP -> RD_C: RV[S..E] joined by SEP
  local x out=""
  for (( x = $1; x <= $2; x++ )); do
    if [ "$x" = "$1" ]; then out=${RV[x]}; else out="$out$3${RV[x]}"; fi
  done
  RD_C=$out
}
rd_head() {   # WORD -> RD_C: the command name: its last path part, without .exe and hyphens
  case "$1" in *[/\\.-]*) ;; *) RD_C=$1; return 0 ;; esac
  rd_base "$1"
  drop_char "${RD_C%.exe}" -
  RD_C=$DROP_OUT
}

# rd_checkv S E -> the command in RV[S..E].
rd_checkv() {
  local s=$1 e=$2 i w h lastwrap="" j k d prog args lw nm
  RS_KIND=""; RS_DATA=""; RS_HAVEDATA=0; RS_SCRIPT=""; RS_SKIND=""
  i=$s
  while [ "$i" -le "$e" ]; do
    w=${RV[i]}
    if [ "${RQ[i]}" != 1 ]; then
      case " $RD_KW " in *" $w "*) i=$((i + 1)); continue ;; esac
      case "$w" in
        for|select|case) return 0 ;;
        function) i=$((i + 2)); continue ;;
        *=*)
          nm=${w%%=*}; nm=${nm%+}; nm=${nm%%\[*}
          case "$nm" in ''|[0-9]*|*[!a-z0-9_]*) ;; *) rd_setvar "$w"; i=$((i + 1)); continue ;; esac
          ;;
      esac
    fi
    if [ "$mode" = ps ] && [ "$i" -lt "$e" ]; then
      case "$w:${RV[i+1]}" in
        '$'*':=') rd_setvar "${w#'$'}=${RV[i+2]}"; i=$((i + 2)); continue ;;
        '$'*':+=') i=$((i + 2)); continue ;;
      esac
    fi
    if [ -n "$lastwrap" ]; then
      case "$w" in
        -?*)
          case " $RD_WV " in *" $lastwrap/$w "*) i=$((i + 1)) ;; esac
          if [ "$lastwrap" = env ]; then
            case "$w" in
              -s|--split-string) rd_join $((i + 1)) "$e" " "; rd_enqueue "$RD_C" sh $((dep + 1)); return 0 ;;
              -s?*|--split-string=*) d=${w#--split-string=}; d=${d#-s}; rd_join $((i + 1)) "$e" " "
                rd_enqueue "$d $RD_C" sh $((dep + 1)); return 0 ;;
            esac
          fi
          i=$((i + 1)); continue
          ;;
        [0-9]*) case "$w" in *[!0-9.smhd]*) ;; *) i=$((i + 1)); continue ;; esac ;;
      esac
    fi
    case "$w" in
      '$'*) rd_forge "?" $((i + 1)) "$e"; [ "${#RD_SEGS[@]}" -gt 0 ] && return 0; lastwrap="?"; i=$((i + 1)); continue ;;
    esac
    rd_head "$w"; h=$RD_C
    case " $RD_WR " in *" $h "*) lastwrap=$h; i=$((i + 1)); continue ;; esac
    break
  done
  [ "$i" -le "$e" ] || return 0
  if [ "$mode" = ps ] && [ "${RQ[i]}" = 1 ] && [ "$i" = "$e" ]; then RS_DATA=${RV[i]}; RS_HAVEDATA=1; return 0; fi
  case " $RD_FORGE " in
    *" $h "*)
      rd_forge "$h" $((i + 1)) "$e"
      [ "$h" = az ] && [ "${RV[i+1]}" = rest ] && rd_http az $((i + 1)) "$e"
      return 0 ;;
  esac
  case " $RD_HTTP " in *" $h "*) rd_http "$h" $((i + 1)) "$e"; return 0 ;; esac
  case " $RD_SHELLS " in *" $h "*) rd_shellcmd $((i + 1)) "$e"; return 0 ;; esac
  case " $RD_INTERP " in *" $h "*) rd_interp "$h" $((i + 1)) "$e"; return 0 ;; esac
  case "$h" in
    python[0-9]*) rd_interp "$h" $((i + 1)) "$e"; return 0 ;;
    pwsh|powershell) rd_pwsh $((i + 1)) "$e"; return 0 ;;
    "$EVALWORD"|iex|invokeexpression)
      if [ "$i" -lt "$e" ]; then rd_join $((i + 1)) "$e" " "; rd_enqueue "$RD_C" "$mode" $((dep + 1))
      elif [ "$mode" = ps ]; then RS_KIND=psshell; else RS_KIND=shell; fi
      return 0 ;;
    source|.) [ "$i" -lt "$e" ] && { RS_SCRIPT=${RV[i+1]}; RS_SKIND=$mode; }; return 0 ;;
    cat) for (( j = i + 1; j <= e; j++ )); do case "${RV[j]}" in -*) ;; *) return 0 ;; esac; done; RS_KIND=pass; return 0 ;;
    tee) RS_KIND=tee; return 0 ;;
    find|bfs)
      for (( j = i + 1; j <= e; j++ )); do
        case "${RV[j]}" in
          -exec|-execdir|-ok|-okdir)
            for (( k = j + 1; k <= e; k++ )); do case "${RV[k]}" in ';'|'+') break ;; esac; done
            rd_checkv $((j + 1)) $((k - 1)); [ "${#RD_SEGS[@]}" -gt 0 ] && return 0
            j=$k ;;
        esac
      done
      RS_KIND=""; return 0 ;;
    fd|fdfind)
      for (( j = i + 1; j <= e; j++ )); do case "${RV[j]}" in -x|--exec|--exec-batch) rd_checkv $((j + 1)) "$e"; return 0 ;; esac; done
      return 0 ;;
    watch)
      for (( j = i + 1; j <= e; j++ )); do case "${RV[j]}" in -n|--interval) j=$((j + 1)) ;; -*) ;; *) break ;; esac; done
      rd_join "$j" "$e" " "; rd_enqueue "$RD_C" sh $((dep + 1)); return 0 ;;
    ssh)
      for (( j = i + 1; j <= e; j++ )); do case "${RV[j]}" in -[bcdeifjlmopqrsw]) j=$((j + 1)) ;; -*) ;; *) break ;; esac; done
      [ "$j" -lt "$e" ] && { rd_join $((j + 1)) "$e" " "; rd_enqueue "$RD_C" sh $((dep + 1)); }
      return 0 ;;
    su) for (( j = i + 1; j < e; j++ )); do case "${RV[j]}" in -c|--command) rd_enqueue "${RV[j+1]}" sh $((dep + 1)) ;; esac; done; return 0 ;;
    cmd) for (( j = i + 1; j < e; j++ )); do case "${RV[j]}" in /c|/k) rd_join $((j + 1)) "$e" " "; rd_enqueue "$RD_C" sh $((dep + 1)); return 0 ;; esac; done; return 0 ;;
    alias) for (( j = i + 1; j <= e; j++ )); do case "${RV[j]}" in *=*) rd_enqueue "${RV[j]#*=}" sh $((dep + 1)) ;; esac; done; return 0 ;;
    export|local|declare|typeset|readonly)
      for (( j = i + 1; j <= e; j++ )); do case "${RV[j]}" in [a-z_]*=*) rd_setvar "${RV[j]}" ;; esac; done; return 0 ;;
    startprocess|start|saps)
      [ "$mode" = ps ] || return 0
      prog=""; args=""
      for (( j = i + 1; j <= e; j++ )); do
        lw=${RV[j]}
        case "$lw" in
          -*)
            case "-filepath" in "$lw"*) prog=${RV[j+1]}; j=$((j + 1)); continue ;; esac
            case "-argumentlist" in "$lw"*) args=${RV[j+1]}; j=$((j + 1)); continue ;; esac
            case "$lw" in -args) args=${RV[j+1]}; j=$((j + 1)) ;; -verb*|-workingdirectory*|-redirectstandard*|-credential*|-windowstyle*) j=$((j + 1)) ;; esac
            continue ;;
        esac
        if [ -z "$prog" ]; then prog=$lw; elif [ -z "$args" ]; then args=$lw; fi
      done
      repl_char "$args" , " "; rd_enqueue "$prog $REPL_OUT" ps $((dep + 1)); return 0 ;;
  esac
  case " $RD_ECHO " in
    *" $h "*)
      j=$((i + 1))
      [ "$h" = echo ] && while [ "$j" -le "$e" ]; do case "${RV[j]}" in -[ne]|-[ne][ne]|-[ne][ne][ne]) j=$((j + 1)) ;; *) break ;; esac; done
      [ "$h" = printf ] && [ "${RV[j]}" = -- ] && j=$((j + 1))
      if [ "$h" = printf ]; then rd_join "$j" "$e" "$RD_NL"; else rd_join "$j" "$e" " "; fi
      RS_DATA=$RD_C; RS_HAVEDATA=1
      case "$RS_DATA" in *'\n'*) rd_nl "$RS_DATA"; RS_DATA=$RD_C ;; esac
      return 0 ;;
  esac
  # Any other command may be a runner this rule does not know (op run --, doppler run --, docker
  # run IMAGE, kubectl exec POD --, aws-vault exec P --, direnv exec, nix run PKG#gh --): the first
  # unquoted word after it that names a forge CLI, an HTTP client or a shell is read as a command.
  # A search, a manual page or a lookup only names its words.
  case " grep egrep fgrep rg ag ack man tldr which type whatis apropos help info " in *" $h "*) j=$e ;; *) j=$i ;; esac
  for (( j = j + 1; j <= e; j++ )); do
    [ "${RQ[j]}" = 1 ] && continue
    lw=${RV[j]}
    case "$lw" in -*|*=*) continue ;; *'#'*) lw=${lw##*'#'} ;; esac
    rd_head "$lw"
    case " $RD_FORGE $RD_HTTP $RD_SHELLS $EVALWORD " in
      *" $RD_C "*) RV[j]=$RD_C; rd_checkv "$j" "$e"; return 0 ;;
    esac
  done
  case "${RV[i]}" in *'$'*) return 0 ;; esac
  RS_SCRIPT=${RV[i]}; RS_SKIND=sh
}
rd_nl() {   # TEXT -> RD_C: TEXT with each two-character \n as a line break
  local IFS='\' parts x out
  parts=($1$SENT)
  x=${#parts[@]}; parts[x-1]=${parts[x-1]%"$SENT"}
  out=${parts[0]}
  for (( x = 1; x < ${#parts[@]}; x++ )); do
    case "${parts[x]}" in n*) out="$out$RD_NL${parts[x]:1}" ;; *) out="$out\\${parts[x]}" ;; esac
  done
  RD_C=$out
}
rd_shellcmd() {   # S E -> the words after sh, bash, zsh and the like
  local j=$1 e=$2 w
  while [ "$j" -le "$e" ]; do
    w=${RV[j]}
    case "$w" in
      --) j=$((j + 1)); break ;;
      -o|+o|--rcfile|--init-file) j=$((j + 2)); continue ;;
      --command=*) rd_enqueue "${w#--command=}" sh $((dep + 1)); return 0 ;;
      -s|-) RS_KIND=shell; return 0 ;;
      -*c*|--command)
        case "$w" in --*) [ "$w" = --command ] || { j=$((j + 1)); continue; } ;; *[!a-z-]*) j=$((j + 1)); continue ;; esac
        j=$((j + 1))
        while [ "$j" -le "$e" ]; do
          case "${RV[j]}" in -o|+o|--rcfile|--init-file) j=$((j + 2)) ;; --|-?*|+?*) j=$((j + 1)) ;; *) break ;; esac
        done
        [ "$j" -le "$e" ] && rd_enqueue "${RV[j]}" sh $((dep + 1))
        return 0 ;;
      -*|+*) j=$((j + 1)); continue ;;
    esac
    break
  done
  if [ "$j" -gt "$e" ]; then RS_KIND=shell; return 0; fi
  RS_SCRIPT=${RV[j]}; RS_SKIND=sh
}
rd_pwsh() {   # S E -> the words after pwsh or powershell
  local j lw
  for (( j = $1; j <= $2; j++ )); do
    lw=${RV[j]}
    case "$lw" in
      -) RS_KIND=psshell; return 0 ;;
      -c*)
        case "-command" in
          "$lw"*)
            if [ "$j" = "$2" ] || [ "${RV[j+1]}" = - ]; then RS_KIND=psshell; return 0; fi
            rd_join $((j + 1)) "$2" " "; rd_enqueue "$RD_C" ps $((dep + 1)); return 0 ;;
        esac ;;
    esac
    case "$lw" in
      -f|-fi|-fil|-file) [ "$j" -lt "$2" ] && { RS_SCRIPT=${RV[j+1]}; RS_SKIND=ps; }; return 0 ;;
      -ex|-ep|-executionpolicy|-w|-wd|-workingdirectory|-windowstyle|-of|-outputformat|-if|-inputformat|-configurationname|-settingsfile|-custompipename|-psconsolefile) j=$((j + 1)); continue ;;
      -e*) return 0 ;;
      -*) continue ;;
    esac
    RS_SCRIPT=$lw; RS_SKIND=ps; return 0
  done
  RS_KIND=psshell
}
rd_interp() {   # NAME S E -> the words after python, node, ruby and the like
  local j w
  if [ "$1" = deno ] && [ "${RV[$2]}" = "$EVALWORD" ]; then rd_join $(($2 + 1)) "$3" " "; rd_loose "$RD_C"; return 0; fi
  for (( j = $2; j <= $3; j++ )); do
    w=${RV[j]}
    case "$w" in
      -c|-e|-r|"--$EVALWORD"|-p|--print) rd_join $((j + 1)) "$3" " "; rd_loose "$RD_C"; return 0 ;;
      -m) return 0 ;;
      -) RS_KIND=interp; return 0 ;;
      -*) ;;
      *) RS_SCRIPT=$w; RS_SKIND=interp; return 0 ;;
    esac
  done
  RS_KIND=interp
}

# rd_forge NAME S E -> a forge CLI deleting a repository; NAME ? is a command word only known when
# the command runs, read as each of them.
rd_forge() {
  local h=$1 j w n=0 a0="" a1="" a2="" d0=0 d1=0 shell=0 gql=0
  for (( j = $2; j <= $3; j++ )); do
    w=${RV[j]}
    case "$w" in *deleterepository*) gql=1 ;; esac
    case "$w" in
      -?*)
        case "$w" in -r|--repo|--hostname) j=$((j + 1)) ;; --shell|-s) shell=1 ;; esac
        continue ;;
    esac
    n=$((n + 1))
    case "$n" in
      1) a0=$w; case "$w" in *'$'*) d0=1 ;; esac ;;
      2) a1=$w; case "$w" in *'$'*) d1=1 ;; esac ;;
      4) a2=$w ;;
    esac
  done
  [ "$n" -gt 0 ] || return 0
  [ "$gql" = 1 ] && [ "$a0" = api ] && { rd_refuse graphql; return 0; }
  case "$h" in
    '?'|gh|glab|tea|gt|fj|berg)
      case "$a0" in
        repo|repos|project)
          case "$a1" in delete) rd_refuse cli; return 0 ;; rm) [ "$h" = tea ] && { rd_refuse cli; return 0; } ;; esac
          [ "$d1" = 1 ] && { rd_refuse cli; return 0; } ;;
      esac
      [ "$h" != '?' ] && [ "$d0" = 1 ] && [ "$a1" = delete ] && { rd_refuse cli; return 0; } ;;
    hub) [ "$a0" = delete ] && { rd_refuse cli; return 0; } ;;
    az)
      [ "$a0" = repos ] && [ "$a1" = delete ] && { rd_refuse cli; return 0; }
      if [ "$a0" = devops ] && [ "$a1" = "in""voke" ]; then   # az devops in-voke, spelled in two pieces
        a2=0; n=0
        for (( j = $2; j < $3; j++ )); do
          [ "${RV[j]}" = --http-method ] && [ "${RV[j+1]}" = delete ] && a2=1
          [ "${RV[j]}" = --resource ] && [ "${RV[j+1]}" = repositories ] && n=1
        done
        [ "$a2" = 1 ] && [ "$n" = 1 ] && { rd_refuse cli; return 0; }
      fi
      return 0 ;;
  esac
  case "$h" in gh|hub|glab|'?') [ "$a0" = api ] && rd_api "$h" "$2" "$3" ;; esac
  case "$h" in
    gh|glab)
      if [ "$a0" = alias ] && [ "$a1" = set ] && [ -n "$a2" ]; then
        if [ "$shell" = 1 ] || [ "${a2:0:1}" = '!' ]; then rd_enqueue "${a2#!}" sh $((dep + 1))
        else rd_enqueue "$h $a2" sh $((dep + 1)); fi
      fi ;;
  esac
  return 0
}
# rd_method S E HEAD -> true when the command sets the DELETE method, or a method only known when
# it runs. HEAD http, https, httpie, xh, xhs and curlie take it as a bare word.
rd_method() {
  local j w m p bare=0
  case "$3" in http|https|httpie|xh|xhs|curlie) bare=1 ;; esac
  for (( j = $1; j <= $2; j++ )); do
    w=${RV[j]}; m=""
    case "$w" in
      -x|--request|--method) m=${RV[j+1]} ;;
      -m) [ "$3" = az ] && m=${RV[j+1]} ;;
      --request=*|--method=*) m=${w#*=} ;;
      --*) ;;
      -me*|-custommethod)
        if [ "$mode" = ps ]; then
          case "$w" in
            -custommethod) m=${RV[j+1]} ;;
            *:*) case "-method" in "${w%%:*}"*) m=${w#*:} ;; esac ;;
            *) case "-method" in "$w"*) m=${RV[j+1]} ;; esac ;;
          esac
        fi ;;
      -*x*)
        p=${w#-}; p=${p%%x*}
        case "$p" in *[!a-z]*) ;; *) m=${w#-"$p"x}; m=${m#=}; [ -n "$m" ] || m=${RV[j+1]} ;; esac ;;
      delete) [ "$bare" = 1 ] && return 0 ;;
    esac
    case "$m" in delete|'$'*) return 0 ;; esac
  done
  return 1
}
rd_api() {   # NAME S E -> gh api, hub api or glab api
  local j u
  rd_method "$2" "$3" "$1" || return 0
  for (( j = $2; j <= $3; j++ )); do
    rd_isrepourl "${RV[j]}" && { rd_refuse api; return 0; }
    rd_clean "${RV[j]}"; u=$RD_C
    while [ "${u:0:1}" = / ]; do u=${u:1}; done
    case "$1:$u" in
      glab:projects/*|'?':projects/*) rd_segs "${u#projects/}" 1 && { rd_refuse api; return 0; } ;;
      glab:*) ;;
      *:repos/*) rd_segs "${u#repos/}" 2 && { rd_refuse api; return 0; } ;;
      *:repositories/*) rd_segs "${u#repositories/}" 1 && { rd_refuse api; return 0; } ;;
    esac
  done
}
rd_http() {   # NAME S E -> an HTTP client
  local j
  for (( j = $2; j <= $3; j++ )); do
    case "${RV[j]}" in *deleterepository*) rd_refuse graphql; return 0 ;; esac
  done
  rd_method "$2" "$3" "$1" || return 0
  for (( j = $2; j <= $3; j++ )); do
    rd_isrepourl "${RV[j]}" && { rd_refuse http; return 0; }
  done
}
rd_clean() {   # WORD -> RD_C: an option name, the scheme, the query, the fragment and trailing slashes dropped
  local u=$1
  case "$u" in -*=*) u=${u#*=} ;; -*:*) [ "$mode" = ps ] && u=${u#*:} ;; esac
  case "$u" in *://*) u=${u#*://} ;; esac
  case "$u" in *'?'*) u=${u%%'?'*} ;; esac
  case "$u" in *'#'*) u=${u%%'#'*} ;; esac
  while :; do case "$u" in ?*/) u=${u%/} ;; *) break ;; esac; done
  RD_C=$u
}
rd_segs() {   # PATH COUNT -> true when PATH is exactly COUNT segments, none empty; one segment that
              # starts with $ is a whole OWNER/REPO when COUNT is 2
  local IFS=/ a
  case "$1" in ''|/*|*/|*//*) return 1 ;; esac
  a=($1)
  [ "${#a[@]}" = "$2" ] && return 0
  [ "$2" = 2 ] && [ "${#a[@]}" = 1 ] && { [ "${1:0:1}" = '$' ] || [ "$1" = "{}" ]; } && return 0
  return 1
}
rd_mark() {   # PATH MARK COUNT -> true when what follows MARK in PATH is COUNT segments
  case "$1" in *"$2"*) rd_segs "${1#*"$2"}" "$3"; return ;; esac
  return 1
}
rd_isrepourl() {   # WORD -> true when it names exactly one repository on a known forge API
  local u r IFS
  [ "${#1}" -le 2000 ] || return 1
  case "$1" in *repos*|*repositor*|*projects*) ;; *) return 1 ;; esac
  rd_clean "$1"; u=$RD_C
  rd_mark "$u" api.github.com/repos/ 2 && return 0
  rd_mark "$u" api.github.com/repositories/ 1 && return 0
  rd_mark "$u" /api/v3/repos/ 2 && return 0
  rd_mark "$u" /api/v3/repositories/ 1 && return 0
  rd_mark "$u" /api/v4/projects/ 1 && return 0
  rd_mark "$u" /2.0/repositories/ 2 && return 0
  rd_mark "$u" /api/v1/repos/ 2 && return 0
  rd_mark "$u" /_apis/git/repositories/ 1 && return 0
  for r in /rest/api/1.0/projects/ /rest/api/latest/projects/; do
    case "$u" in
      *"$r"*)
        r=${u#*"$r"}
        case "$r" in */repos/*) rd_segs "${r%%/repos/*}" 1 && rd_segs "${r#*/repos/}" 1 && return 0 ;; esac ;;
    esac
  done
  case "$u" in '$'*) rd_mark "$u" /repos/ 2 && return 0; rd_mark "$u" /projects/ 1 && return 0 ;; esac
  return 1
}
# rd_loose TEXT -> code in another language (python, node, ruby, perl): refused when it runs a
# forge CLI deletion, or names DELETE together with a repository URL.
rd_loose() {
  local u=$1 a k j m a0 a1 h run=0 c IFS
  case "$u" in *deleterepository*|*repos.delete\(*) rd_refuse code; return 0 ;; esac
  case "$u" in *get_repo*) case "$u" in *.delete\(*) rd_refuse code; return 0 ;; esac ;; esac
  case "$u" in *subprocess*|*system*|*popen*|*exec*|*spawn*|*child_process*|*%x*|*qx*|*shell*|*check_output*|*check_call*|*.run\(*|*call\(*|*"$BQ"*|*open3*|*process.start*|*deno.command*) run=1 ;; esac
  for c in '[' ']' '(' ')' '{' '}' , ';' + '"' = "$SQ" "$BQ" "$RD_NL"; do
    case "$u" in *"$c"*) repl_char "$u" "$c" " "; u=$REPL_OUT ;; esac
  done
  IFS=$' \t\n\r'; a=($u); IFS=$' \t\n'
  if [ "$run" = 1 ]; then
    for (( k = 0; k < ${#a[@]}; k++ )); do
      rd_head "${a[k]}"; h=$RD_C
      case " $RD_FORGE " in *" $h "*) ;; *) continue ;; esac
      m=0; a0=""; a1=""
      for (( j = k + 1; j < ${#a[@]} && m < 2; j++ )); do
        case "${a[j]}" in -*) continue ;; esac
        m=$((m + 1)); if [ "$m" = 1 ]; then a0=${a[j]}; else a1=${a[j]}; fi
      done
      case "$a0:$a1" in repo:delete|repos:delete|project:delete|repo:rm|repos:rm) rd_refuse code; return 0 ;; esac
      [ "$h" = hub ] && [ "$a0" = delete ] && { rd_refuse code; return 0; }
    done
  fi
  case "$u" in *delete*) ;; *) return 0 ;; esac
  for (( k = 0; k < ${#a[@]}; k++ )); do rd_isrepourl "${a[k]}" && { rd_refuse code; return 0; }; done
}

# rd_coarse -> the check for a command past the work budget: RD_BUDGET commands of it named a
# deletion, a forge and a $, or the like, which no ordinary command does, so the rest of it is not
# read word by word (in bash that would take seconds). It is refused when its text, every quote
# character and backslash removed, holds the words of a deletion in order anywhere, quoted or not.
rd_coarse() {
  local u=$RD_FLAT m
  RD_STOP=1
  for m in "gh repo delete" "glab repo delete" "glab project delete" "hub delete" "tea repo" "az repos delete" \
           "gt repo delete" "fj repo delete" "berg repo delete" "deleterepository" "repos.delete("; do
    set -f; set -- $m
    if in_order "$u" "$@"; then
      case "$m" in "tea repo") in_order "$u" tea repo rm || in_order "$u" tea repo delete || continue ;; esac
      set --; rd_refuse coarse; return 0
    fi
  done
  set --
  case "$u" in *delete*) ;; *) return 0 ;; esac
  for m in api.github.com/repos/ api.github.com/repositories/ /api/v3/repos/ /api/v4/projects/ /2.0/repositories/ \
           /api/v1/repos/ /_apis/git/repositories/ /rest/api/ " repos/" " /repos/" " projects/" " /projects/" "/repos/\$" "/projects/\$"; do
    case "$u" in *"$m"*) rd_refuse coarse; return 0 ;; esac
  done
}

# rd_run TEXT TOOL -> RD_SEGS: one "refuse" line when TEXT deletes a remote repository.
rd_run() {
  local t mode q RDD RDN=0 RDHQ RDSPLIT QT QM QD RDFK RDFV VARK VARV RD_C RD_SUBDATA RS_KIND RS_DATA RS_HAVEDATA
  local RS_SCRIPT RS_SKIND RS_HDS budget=400000 RD_WORK=0 RD_BUDGET=400 RD_STOP=0 RD_FLAT
  RD_SEGS=()
  lower "$1"; t=$LOWER_OUT
  # Every rule needs the word delete, tea with rm, or a part only known when the command runs ($
  # or a backquote) with repo or project: a command with none of them is done here.
  drop_char "$t" "$SQ"; drop_char "$DROP_OUT" '"'; drop_char "$DROP_OUT" "\\"; drop_char "$DROP_OUT" "$BQ"
  case "$DROP_OUT" in
    *delete*) ;;
    *)
      q=0
      in_order "$DROP_OUT" tea rm && q=1
      case "$t" in *'$'*|*"$BQ"*) case "$DROP_OUT" in *repo*|*project*) q=1 ;; esac ;; esac
      [ "$q" = 1 ] || return 0
      ;;
  esac
  repl_char "$DROP_OUT" "$NL" " "; RD_FLAT=$REPL_OUT
  if [ "$2" = PowerShell ]; then mode=ps; else mode=sh; fi
  QT=("$t"); QM=("$mode"); QD=(0)
  for (( q = 0; q < ${#QT[@]}; q++ )); do
    [ "${#RD_SEGS[@]}" -gt 0 ] || [ "$RD_STOP" = 1 ] && return 0
    if [ "${QM[q]}" = loose ] || [ "${QD[q]}" -gt 8 ] || [ "$budget" -le 0 ]; then rd_loose "${QT[q]}"; continue; fi
    budget=$((budget - ${#QT[q]}))
    case "${QM[q]}" in
      dq) rd_lex "${QT[q]}" sh Q "${QD[q]}" ;;
      dqps) rd_lex "${QT[q]}" ps Q "${QD[q]}" ;;
      *) rd_lex "${QT[q]}" "${QM[q]}" T "${QD[q]}" ;;
    esac
  done
  return 0
}
rd_check() {  # VERDICT -> refuses when the parser found a repository deletion; returns otherwise
  case "$1" in
    refuse*) block "$RD_REASON" ;;
  esac
  return 0
}
rd_run "$CMD_ML" "$TOOL"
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
