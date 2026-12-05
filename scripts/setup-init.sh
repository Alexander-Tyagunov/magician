#!/usr/bin/env bash
# Setup hook (matcher "init", run by `claude --init` and `--init-only`): the non-interactive part of
# /setup for a first run on a cloud or CI machine. In the current folder, when it is the top of a
# git work tree, it creates .workspace/shared/ (decisions, specs, plans, research, postmortems) and
# .workspace/local/, and appends the .workspace/local/ entry to .gitignore when no line already
# covers it. It changes nothing when .workspace/ already exists and prints nothing. It reads
# nothing from the event. Plain bash 3.2; always exits 0.
export LC_ALL=C

[ ! -t 0 ] && head -c65536 >/dev/null 2>&1   # drain stdin; nothing in the event is used

TOP=$(git rev-parse --show-toplevel 2>/dev/null) || exit 0
[ -n "$TOP" ] || exit 0
HERE=$(pwd -P 2>/dev/null)
[ "$HERE" = "$(cd "$TOP" 2>/dev/null && pwd -P)" ] || exit 0
[ -e ".workspace" ] && exit 0

mkdir -p .workspace/shared/decisions .workspace/shared/specs .workspace/shared/plans \
         .workspace/shared/research .workspace/shared/postmortems .workspace/local 2>/dev/null || exit 0

# Claude Code discards the JSON fields a Setup hook prints and ignores its exit code and stderr, so
# this hook prints nothing: the folders and the ignore line are its whole effect.
if [ -e ".gitignore" ] && [ ! -f ".gitignore" ]; then
  :   # not a regular file: left alone
elif grep -qsE '^\.?/?\.workspace/?$|^\.?/?\.workspace/local/?$' .gitignore 2>/dev/null; then
  :   # a line already covers .workspace/local/
else
  NL=""
  if [ -s ".gitignore" ] && [ "$(tail -c 1 .gitignore 2>/dev/null)" != "" ]; then NL=$'\n'; fi
  printf '%s# Magician workspace (local machine only)\n.workspace/local/\n' "$NL" >> .gitignore 2>/dev/null
fi
exit 0
