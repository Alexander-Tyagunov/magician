#!/usr/bin/env bash
# Magician quality gate — the single pass/fail entrypoint for the whole plugin.
#
# Runs the offline tiers every time (fast, deterministic, no network, no cost):
#   1. Claude-side gates (tests/claude) — hooks and hook scripts, session start, compaction,
#      userConfig bridge, magician-ui, agents, skills, strict frontmatter, manifest, lore,
#      destructive guard, eval-suite shape, guardrails.
#   2. Official validator, strict: `claude plugin validate .claude-plugin/plugin.json --strict`,
#      `claude plugin validate . --strict`, and the same for every other plugin folder that
#      .claude-plugin/marketplace.json lists (today the optional HUD and Atlassian plugins under extras/). Warnings
#      fail. Skipped with a note when the `claude` CLI isn't installed (CI has no claude CLI; run it
#      locally before a release).
#   3. Repository limits: no non-image file of 256 KiB or more, no OS junk (.DS_Store, Thumbs.db,
#      desktop.ini, __MACOSX), and a sanity cap of 600 tracked files. The plugin directory's own limits
#      (512 files, file types, 500 KiB of text) no longer apply to this folder: the directory gets the
#      generated edition, which tier 3b holds to them.
#   3b. Directory edition: scripts/build-directory.sh builds the skills-only edition into a temporary
#      folder and lints it (file types, sizes, frontmatter keys, tool grants, links, secret shapes),
#      then tests/claude/test_directory_edition.py runs (one test per directory rule) and, when the
#      `claude` CLI is installed, `claude plugin validate <edition> --strict`.
#   4. Token budget: an offline estimate (bytes / 4) of the always-on cost (skill and agent names and
#      descriptions, which sit in every session) and of each skill body, and, when the `claude` CLI
#      is installed, the CLI's own projection from `claude --plugin-dir . plugin details magician`
#      (text output; the command has no JSON flag). Fails when the offline always-on estimate is
#      over 1,370, when an offline skill body is over 6,000 tokens, and when the offline always-on
#      estimate grew by more than 10% over the value recorded in evals/results/budget.json, unless
#      the top CHANGELOG entry mentions "token budget". The CLI figure is information only: it
#      depends on sign-in (signed in it is the real tokenizer, signed out an estimate), so it never
#      fails the gate; it prints a warning above 1,800. Both numbers are recorded in that file.
#   5. STE-lite (warn only): `tools/ste-lint --max 200` over skills/*/SKILL.md, README.md and lore/*.md;
#      prints the finding count and the rules that fire most, records the count as `ste_findings` in
#      evals/results/budget.json (merged into the file the token-budget tier wrote), and never fails.
#   (The Codex package is built and checked in tier 1: tests/claude/test_codex_build.py runs
#   scripts/build-codex.sh twice into temporary folders, validates the output and diffs the builds.)
#
# The behavioral eval suite (claude plugin eval --trust-plugin) spends API budget and needs the
# network, so it is OPT-IN and local-only: pass `--evals` (or set MAGICIAN_GATE_EVALS=1). CI never
# runs it. Both models are pinned by full id, so a model rollout is not read as a plugin regression:
# the evaluated model is MAGICIAN_EVAL_MODEL (default claude-sonnet-5-5: the first paid run on
# claude-opus-5-5 reached the 20 dollar cap after 6 of 19 cases) and the judge is MAGICIAN_JUDGE_MODEL
# (default claude-opus-5-5, never the evaluated model: the tier fails when the two are equal);
# --eval-model and --judge-model override them. Use full ids: a short alias can be refused. The tier
# runs both arms by default (--ablation with-without); MAGICIAN_EVAL_ABLATION=with runs only the
# with-plugin arm (the CLI's `none`), which halves the cost and reports no delta. It runs case scaffolds (--scaffold), grants
# the write tools the cases need (MAGICIAN_EVAL_ALLOW_TOOLS, default "Bash Edit Write"), stops at
# MAGICIAN_EVAL_MAX_COST dollars (default 20) and writes .gate-evals.json. Then evals/flip.py compares
# each case with evals/results/last.json: a case that passed every run there and fails a run now is
# a FLIP and fails the tier whatever the aggregate says; a case below the threshold fails it too;
# new and improved cases are only reported; cases tagged expected-fail are left out until they first
# pass; a baseline case missing from the run fails it too, unless the run was filtered with
# `--tag T` (repeatable, passed to claude plugin eval; the gate then sets MAGICIAN_EVAL_TAG_FILTERED=1
# for flip.py). `--update-baseline` (or MAGICIAN_EVAL_UPDATE_BASELINE=1) rewrites last.json from this
# run only when the tier passed; add `--force-baseline` to record a failed run anyway.
#
# Exit 0 only if every selected tier passes. Any failure → non-zero, and the gate stops reporting
# GO. Usage:  scripts/gate.sh [--evals] [--threshold N] [--eval-model M] [--judge-model M]
#                             [--tag T]... [--case GLOB] [--update-baseline [--force-baseline]]
set -uo pipefail
export LC_ALL=C

ROOT="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
PY="${PYTHON:-python3}"

RUN_EVALS="${MAGICIAN_GATE_EVALS:-0}"
THRESHOLD="0.8"
EVAL_MODEL="${MAGICIAN_EVAL_MODEL:-claude-sonnet-5-5}"
JUDGE_MODEL="${MAGICIAN_JUDGE_MODEL:-claude-opus-5-5}"
EVAL_ABLATION="${MAGICIAN_EVAL_ABLATION:-with-without}"   # with-without | with (one arm; the CLI calls it none)
UPDATE_BASELINE="${MAGICIAN_EVAL_UPDATE_BASELINE:-0}"
FORCE_BASELINE=0
EVAL_TAGS=()

MAX_FILES=600      # sanity cap for this repository; the directory's 512 applies to the edition (tier 3b)
MAX_BYTES=262144   # 256 KiB; applies to every file that isn't an image

while [ $# -gt 0 ]; do
  case "$1" in
    --evals) RUN_EVALS=1 ;;
    --threshold) THRESHOLD="$2"; shift ;;
    --eval-model) EVAL_MODEL="$2"; shift ;;
    --judge-model) JUDGE_MODEL="$2"; shift ;;
    --update-baseline) UPDATE_BASELINE=1 ;;
    --force-baseline) FORCE_BASELINE=1 ;;
    --tag) EVAL_TAGS+=("$2"); shift ;;
    --case) EVAL_CASE="$2"; shift ;;
    -h|--help)
      grep -E '^#( |$)' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "gate: unknown option '$1'" >&2; exit 64 ;;
  esac
  shift
done

fail=0
hr() { printf '%s\n' "────────────────────────────────────────────────────────"; }
run_tier() {
  local label="$1"; shift
  hr; echo "▶ ${label}"; hr
  if "$@"; then
    echo "✔ ${label}: PASS"
  else
    echo "✘ ${label}: FAIL"
    fail=1
  fi
  echo
}

# Files that ship: tracked files still present in the working tree. Outside a git checkout
# (e.g. an installed plugin copy) every regular file except .git/, caches and the generated Codex
# package in dist/ (scripts/build-codex.sh) counts.
list_files() {
  if git -C "$ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    git -C "$ROOT" ls-files -z | while IFS= read -r -d '' f; do
      [ -f "$ROOT/$f" ] && printf '%s\n' "$f"
    done
  else
    (cd "$ROOT" && find . -type f ! -path './.git/*' ! -path '*/__pycache__/*' ! -path './dist/*' | sed 's|^\./||')
  fi
}

check_file_count() {
  local n
  n=$(list_files | wc -l | tr -d ' ')
  echo "files: ${n} (limit ${MAX_FILES})"
  [ "$n" -le "$MAX_FILES" ]
}

check_file_sizes() {
  local f sz big=0
  while IFS= read -r f; do
    case "$f" in
      *.png|*.PNG|*.jpg|*.JPG|*.jpeg|*.JPEG|*.gif|*.GIF|*.webp|*.WEBP|*.svg|*.SVG) continue ;;
    esac
    sz=$(wc -c < "$ROOT/$f" 2>/dev/null | tr -d ' ')
    if [ "${sz:-0}" -ge "$MAX_BYTES" ]; then
      echo "too large: ${f} (${sz} bytes; limit is under ${MAX_BYTES})"
      big=1
    fi
  done < <(list_files)
  [ "$big" = 0 ] && echo "no non-image file is ${MAX_BYTES} bytes or larger"
  [ "$big" = 0 ]
}

# OS junk never belongs in the repository. File types are no longer limited here: the plugin directory
# reads the generated edition, and tests/claude/test_directory_edition.py holds that to its type list.
check_os_junk() {
  local f base bad=0
  while IFS= read -r f; do
    base=${f##*/}
    case "/$f/" in
      */__MACOSX/*) echo "OS junk: ${f}"; bad=1; continue ;;
    esac
    case "$base" in
      .DS_Store|Thumbs.db|desktop.ini) echo "OS junk: ${f}"; bad=1 ;;
    esac
  done < <(list_files)
  [ "$bad" = 0 ] && echo "no OS junk"
  [ "$bad" = 0 ]
}

# Build the directory edition into a temporary folder, lint it, run its tests, validate it strictly.
check_directory_edition() {
  local tmp ok=1
  tmp=$(mktemp -d "${TMPDIR:-/tmp}/magician-directory.XXXXXX") || { echo "mktemp failed"; return 1; }
  if PYTHONDONTWRITEBYTECODE=1 bash "$ROOT/scripts/build-directory.sh" --out "$tmp/magician" --no-validate; then
    PYTHONDONTWRITEBYTECODE=1 "$PY" "$ROOT/scripts/build_directory.py" --lint-only "$tmp/magician" || ok=0
    (cd "$ROOT" && PYTHONDONTWRITEBYTECODE=1 "$PY" -m unittest tests/claude/test_directory_edition.py) || ok=0
    if command -v claude >/dev/null 2>&1; then
      claude plugin validate "$tmp/magician" --strict || ok=0
    else
      echo "claude CLI not found; strict validation of the edition skipped"
    fi
  else
    ok=0
  fi
  rm -rf "$tmp"
  [ "$ok" = 1 ]
}

# ---- Tier 1: Claude-side gates (always) --------------------------------------------------------
# The decision-loop tests (test_decision_loop, test_wait_event, test_companion and the shared-cursor
# test in test_plan_watch) need node. MAGICIAN_RELEASE_GATE=1 makes them FAIL when node is missing,
# so a release is never cut with the loop untested. A local run sets it; CI without node leaves it
# unset, skips them, and says so in capitals.
if command -v node >/dev/null 2>&1 || [ -z "${CI:-}" ]; then
  export MAGICIAN_RELEASE_GATE="${MAGICIAN_RELEASE_GATE:-1}"
fi
if ! command -v node >/dev/null 2>&1 && [ "${MAGICIAN_RELEASE_GATE:-0}" != "1" ]; then
  echo "WARNING: NODE IS NOT INSTALLED. test_decision_loop, test_wait_event, test_companion AND THE SHARED-CURSOR TEST ARE SKIPPED IN THIS RUN. THE DECISION LOOP IS UNTESTED." >&2
  echo
fi
run_tier "Claude gates (tests/claude)" \
  "$PY" -m unittest discover -s "$ROOT/tests/claude" -p 'test_*.py'

# Prints the folder of every marketplace plugin other than the root, one per line.
MARKET_SOURCES='
import json, sys
try:
    doc = json.load(open(sys.argv[1], encoding="utf-8"))
except (OSError, ValueError):
    sys.exit(0)
for plugin in doc.get("plugins", []):
    src = plugin.get("source")
    if isinstance(src, str) and src.strip("./") and ".." not in src:
        print(src[2:] if src.startswith("./") else src)
'

# ---- Tier 2: official manifest/skill validator (local, no cost; needs the `claude` CLI) ---------
# `claude plugin validate` is Anthropic's own schema/frontmatter/path check. --strict turns warnings
# into failures. Skip (do not fail) where the CLI isn't installed, as in CI.
if command -v claude >/dev/null 2>&1; then
  run_tier "Plugin validator, manifest (claude plugin validate .claude-plugin/plugin.json --strict)" \
    claude plugin validate "$ROOT/.claude-plugin/plugin.json" --strict
  run_tier "Plugin validator, repository (claude plugin validate . --strict)" \
    claude plugin validate "$ROOT" --strict
  # Every other plugin the marketplace file lists (the optional HUD and Atlassian plugins) is validated the same way.
  while IFS= read -r extra; do
    [ -n "$extra" ] || continue
    run_tier "Plugin validator, ${extra} (claude plugin validate ${extra} --strict)" \
      claude plugin validate "$ROOT/$extra" --strict
  done < <("$PY" -c "$MARKET_SOURCES" "$ROOT/.claude-plugin/marketplace.json")
else
  echo "· Plugin validator skipped ('claude' CLI not found; run it locally before a release)."
  echo
fi

# ---- Tier 3: repository limits (always) ---------------------------------------------------
run_tier "File count (sanity cap: at most ${MAX_FILES} tracked files)" check_file_count
run_tier "File sizes (no non-image file of 256 KiB or more)" check_file_sizes
run_tier "OS junk (none)" check_os_junk

# ---- Tier 3b: directory edition (always) --------------------------------------------------
run_tier "Directory edition (build, lint, one test per directory rule, strict validation)" check_directory_edition

# ---- Tier 4: token budget (always; the CLI projection when the `claude` CLI is installed) ------
BUDGET_FILE="$ROOT/evals/results/budget.json"
# The gating figure is the offline estimate (bytes / 4), so the result is the same on every machine.
# Limit derivation, measured 2026-11-02: signed in, the CLI (real tokenizer) reported ~2,002
# always-on tokens when the offline estimate was ~1,522, a ratio of 2002 / 1522 = 1.315. A real
# ceiling of 1,800 tokens is 1800 / 1.315 = 1,369, so the offline limit is 1,370.
MAX_ALWAYS_ON=1370
CLI_WARN_ALWAYS_ON=1800
MAX_SKILL_BODY=6000
GROWTH_PCT=10

# frontmatter_bytes FILE -> bytes of the name, description and when_to_use lines of the frontmatter
frontmatter_bytes() {
  local n=0 line infm=0 first=1
  while IFS= read -r line || [ -n "$line" ]; do
    if [ "$first" = 1 ]; then first=0; [ "$line" = "---" ] && { infm=1; continue; } || break; fi
    [ "$line" = "---" ] && break
    case "$line" in
      name:*|description:*|when_to_use:*) n=$((n + ${#line} + 1)) ;;
    esac
  done < "$1"
  printf '%s' "$n"
}
# body_bytes FILE -> bytes after the frontmatter
body_bytes() {
  local total fm
  total=$(wc -c < "$1" | tr -d ' ')
  fm=$(awk 'NR==1 && $0!="---" {exit} NR>1 && $0=="---" {print NR; exit}' "$1")
  if [ -n "$fm" ]; then
    printf '%s' "$(( total - $(head -n "$fm" "$1" | wc -c | tr -d ' ') ))"
  else
    printf '%s' "$total"
  fi
}
# Number in text such as ~1,797 or ~5k or ~730 -> plain integer
tok_number() {
  local s=$1
  s=${s#\~}; s=${s//,/}
  case "$s" in
    *k) s=${s%k}; case "$s" in *.*) s=$(( ${s%.*} * 1000 + ${s#*.} * 100 )) ;; *) s=$(( s * 1000 )) ;; esac ;;
  esac
  printf '%s' "$s"
}

check_token_budget() {
  local ok=1 bytes=0 f name b tok body_json="" line comp always invoke cli_always="" cli_json="" prev
  local changelog_ok=0 top
  # Offline estimate: always-on = name + description lines of every skill and agent, / 4.
  for f in "$ROOT"/skills/*/SKILL.md "$ROOT"/agents/*.md; do
    [ -f "$f" ] || continue
    bytes=$(( bytes + $(frontmatter_bytes "$f") ))
  done
  local offline_always=$(( bytes / 4 ))
  echo "offline estimate: always-on ~${offline_always} tokens (skill and agent names and descriptions, bytes / 4; limit ${MAX_ALWAYS_ON})"
  if [ "$offline_always" -gt "$MAX_ALWAYS_ON" ]; then
    echo "always-on estimate over ${MAX_ALWAYS_ON} (offline estimate): ~${offline_always}"
    ok=0
  fi
  for f in "$ROOT"/skills/*/SKILL.md; do
    [ -f "$f" ] || continue
    name=${f%/SKILL.md}; name=${name##*/}
    b=$(body_bytes "$f"); tok=$(( b / 4 ))
    body_json="${body_json:+$body_json, }\"$name\": $tok"
    if [ "$tok" -gt "$MAX_SKILL_BODY" ]; then
      echo "skill body over ${MAX_SKILL_BODY} tokens (offline estimate): ${name} ~${tok}"
      ok=0
    fi
  done
  # The CLI's own projection, when available. `claude plugin details` prints text (no JSON flag is
  # documented); the "Always-on:" line and the per-component table are read from it.
  if command -v claude >/dev/null 2>&1; then
    local out
    out=$(cd "$ROOT" && claude --plugin-dir "$ROOT" plugin details magician 2>/dev/null) || out=""
    if [ -n "$out" ]; then
      always=$(printf '%s\n' "$out" | grep -E '^[[:space:]]*Always-on:' | head -1 | sed -E 's/.*Always-on:[[:space:]]*~?([0-9,.k]+).*/\1/')
      [ -n "$always" ] && cli_always=$(tok_number "$always")
      if [ -n "$cli_always" ]; then
        echo "claude plugin details: always-on ~${cli_always} tokens (information only; an estimate when signed out)"
        if [ "$cli_always" -gt "$CLI_WARN_ALWAYS_ON" ]; then
          echo "warning: claude plugin details reports always-on over ${CLI_WARN_ALWAYS_ON} (~${cli_always}); the gate does not fail on this figure"
        fi
      fi
      while IFS= read -r line; do
        set -- $line
        [ "$#" -eq 3 ] || continue
        comp=$1; invoke=$3
        case "$invoke" in ~[0-9]*) ;; *) continue ;; esac
        tok=$(tok_number "$invoke")
        [ -d "$ROOT/skills/$comp" ] || comp="agent:$comp"   # skills and agents can share a name
        cli_json="${cli_json:+$cli_json, }\"$comp\": $tok"
        if [ -d "$ROOT/skills/$comp" ] && [ "$tok" -gt "$MAX_SKILL_BODY" ]; then
          echo "warning: skill body over ${MAX_SKILL_BODY} tokens (claude plugin details, information only): ${comp} ~${tok}"
        fi
      done <<EOF_DETAILS
$(printf '%s\n' "$out" | sed -n '/^Per-component/,/^$/p' | sed -n '3,$p')
EOF_DETAILS
    else
      echo "claude plugin details gave no output; CLI projection skipped"
    fi
  else
    echo "claude CLI not found; CLI projection skipped (offline estimate only)"
  fi
  # Growth check against the recorded offline value, waived by a CHANGELOG note.
  top=$(awk '/^## /{n++} n==1' "$ROOT/CHANGELOG.md" 2>/dev/null)
  case "$top" in *"token budget"*) changelog_ok=1 ;; esac
  if [ -f "$BUDGET_FILE" ]; then
    prev=$(grep -oE '"offline_always_on_tokens": *[0-9]+' "$BUDGET_FILE" | head -1 | grep -oE '[0-9]+$')
    if [ -n "$prev" ] && [ "$prev" -gt 0 ]; then
      if [ $(( offline_always * 100 )) -gt $(( prev * (100 + GROWTH_PCT) )) ]; then
        if [ "$changelog_ok" = 1 ]; then
          echo "always-on estimate grew over ${GROWTH_PCT}% (${prev} -> ${offline_always}); accepted, the CHANGELOG's top entry mentions the token budget"
        else
          echo "always-on estimate grew over ${GROWTH_PCT}% (${prev} -> ${offline_always}) with no \"token budget\" note in the CHANGELOG's top entry"
          ok=0
        fi
      else
        echo "always-on estimate within ${GROWTH_PCT}% of the recorded ${prev}"
      fi
    fi
  else
    echo "no recorded budget yet; this run sets the baseline"
  fi
  # The file is the baseline the next run is measured against, so only a passing tier writes it:
  # a run that failed the limits or the growth check leaves the recorded value where it was, and
  # the same tree fails again.
  if [ "$ok" != 1 ]; then
    echo "not recorded: ${BUDGET_FILE#$ROOT/} keeps its value until this tier passes"
    return 1
  fi
  mkdir -p "${BUDGET_FILE%/*}" 2>/dev/null
  {
    printf '{\n  "recorded_at": "%s",\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    printf '  "offline_always_on_tokens": %s,\n' "$offline_always"
    printf '  "offline_skill_body_tokens": {%s},\n' "$body_json"
    printf '  "cli_always_on_tokens": %s,\n' "${cli_always:-null}"
    if [ -n "$cli_json" ]; then printf '  "cli_on_invoke_tokens": {%s}\n' "$cli_json"; else printf '  "cli_on_invoke_tokens": null\n'; fi
    printf '}\n'
  } > "$BUDGET_FILE" 2>/dev/null && echo "recorded in ${BUDGET_FILE#$ROOT/}"
  [ "$ok" = 1 ]
}
run_tier "Token budget (offline always-on under ${MAX_ALWAYS_ON}, skill bodies under ${MAX_SKILL_BODY}, growth under ${GROWTH_PCT}%)" check_token_budget

# ---- Tier 5: STE-lite over magician's own prose (always; warn only, never fails) ---------------
# Skill bodies, the README and the lore cores are read by the model and by people; the count of
# ste-lint findings is a size and clarity signal recorded next to the token budget. The tier
# prints the count and the rules that fire most and passes whatever the count is.
STE_LINT="$ROOT/tools/ste-lint"
# Reads ste-lint's JSON report on stdin, prints one summary line, and merges ste_findings into the
# budget file (argument 1) without touching its other keys.
STE_MERGE='
import json, sys
from collections import Counter
budget = sys.argv[1]
try:
    doc = json.load(sys.stdin)
except ValueError:
    print("unreadable report"); sys.exit(0)
total = int(doc.get("total", 0))
tally = Counter(f.get("rule", "?") for f in doc.get("findings", []))
top = ", ".join("%s %d" % (r, c) for r, c in tally.most_common(6))
print("%d findings (%d errors, %d warnings) over %d files; most frequent among the first %d: %s" % (
    total, doc.get("errors", 0), doc.get("warnings", 0), len(doc.get("files", [])), doc.get("shown", 0), top or "none"))
try:
    cur = json.load(open(budget, encoding="utf-8"))
    if not isinstance(cur, dict):
        cur = {}
except (OSError, ValueError):
    cur = {}
cur["ste_findings"] = total
with open(budget, "w", encoding="utf-8") as fh:
    json.dump(cur, fh, indent=2)
    fh.write("\n")
'
check_ste_lite() {
  local n
  if [ ! -x "$STE_LINT" ]; then
    echo "tools/ste-lint not executable; STE-lite tier skipped"
    return 0
  fi
  n=$(cd "$ROOT" && "$STE_LINT" --json --max 200 skills/*/SKILL.md README.md lore/*.md 2>/dev/null | "$PY" -c "$STE_MERGE" "$BUDGET_FILE")
  echo "STE-lite: ${n:-no report}"
  echo "recorded as ste_findings in ${BUDGET_FILE#$ROOT/} (warn only; the gate never fails on this count)"
  return 0
}
run_tier "STE-lite (warn)" check_ste_lite

# ---- Tier 6: behavioral evals (opt-in, local only) ---------------------------------------------
EVAL_JSON="$ROOT/.gate-evals.json"
EVAL_BASELINE="$ROOT/evals/results/last.json"
# check_evals: run the suite, then the flip check. The CLI exits 1 when any case is under the
# threshold, expected-fail cases included, so its status goes to flip.py, which decides.
check_evals() {
  local rc allow flip_args ablation
  case "$EVAL_ABLATION" in
    with-without) ablation="with-without" ;;
    with|none) ablation="none" ;;
    *) echo "MAGICIAN_EVAL_ABLATION must be with-without or with (got '${EVAL_ABLATION}')"; return 1 ;;
  esac
  if [ "$EVAL_MODEL" = "$JUDGE_MODEL" ]; then
    echo "the judge model must not be the evaluated model (both are ${EVAL_MODEL})"; return 1
  fi
  read -r -a allow <<< "${MAGICIAN_EVAL_ALLOW_TOOLS:-Bash Edit Write}"
  # The CLI compares a float score with no tolerance: 2 of 3 passing gave 0.7999999999999999 and failed
  # a 0.8 threshold that flip.py (tolerance 1e-9) accepts. The CLI gets the threshold less that tolerance.
  local cli_threshold
  cli_threshold=$(awk -v t="$THRESHOLD" 'BEGIN { printf "%.9f", t - 0.000000001 }')
  eval_cmd=(claude plugin eval "$ROOT" --trust-plugin --json "$EVAL_JSON" --threshold "$cli_threshold"
            --no-publish --max-cost-usd "${MAGICIAN_EVAL_MAX_COST:-20}" --ablation "$ablation" --scaffold)
  eval_cmd+=(--model "$EVAL_MODEL" --judge-model "$JUDGE_MODEL")
  # MAGICIAN_EVAL_KEEP_TEMP=1 keeps each run's scaffold and trace, to read a failed run's last message.
  [ "${MAGICIAN_EVAL_KEEP_TEMP:-0}" = "1" ] && eval_cmd+=(--keep-temp)
  # --case GLOB runs only the cases whose name matches (a re-run of one failed case).
  [ -n "${EVAL_CASE:-}" ] && eval_cmd+=(--case "$EVAL_CASE")
  [ "${#EVAL_TAGS[@]}" -gt 0 ] && eval_cmd+=(--tag "${EVAL_TAGS[@]}")
  # --allow-tools takes a list, so it goes last.
  [ "${#allow[@]}" -gt 0 ] && eval_cmd+=(--allow-tools "${allow[@]}")
  rm -f "$EVAL_JSON"
  # An installed magician puts its own launcher folder on PATH (tools-path hook). An eval child would
  # then run that copy's ctx, kg and the rest, not the tree under test, and the eval sandbox cannot even
  # read it: every tool call failed and the case measured nothing. Drop those entries for the eval.
  local eval_path="" entry rest="$PATH:"
  while [ -n "$rest" ]; do
    entry=${rest%%:*}; rest=${rest#*:}
    case "$entry" in
      */plugins/data/magician*|*/plugins/cache/*magician*) ;;
      *) eval_path="${eval_path:+$eval_path:}$entry" ;;
    esac
  done
  local eval_log; eval_log=$(mktemp "${TMPDIR:-/tmp}/gate-eval.XXXXXX")
  PATH="$eval_path" "${eval_cmd[@]}" 2>&1 | tee "$eval_log"
  rc=${PIPESTATUS[0]}
  # A case file the runner cannot load is skipped with one line, and the run can still exit 0.
  local unloaded=0
  if grep -q "Couldn't load" "$eval_log"; then
    unloaded=1; [ "$rc" = 0 ] && rc=1
    echo; echo "✘ claude plugin eval could not load every case file:"; grep -E "^✗|Couldn't load" "$eval_log"
  fi
  echo
  echo "flip check against ${EVAL_BASELINE#$ROOT/} (claude plugin eval exited ${rc}):"
  flip_args=(compare --results "$EVAL_JSON" --baseline "$EVAL_BASELINE" --evals-dir "$ROOT/evals"
             --threshold "$THRESHOLD" --exit-code "$rc")
  [ "$UPDATE_BASELINE" = "1" ] && flip_args+=(--update-baseline)
  [ "$FORCE_BASELINE" = "1" ] && flip_args+=(--force-baseline)
  local flip_rc
  if [ "${#EVAL_TAGS[@]}" -gt 0 ] || [ -n "${EVAL_CASE:-}" ]; then
    MAGICIAN_EVAL_TAG_FILTERED=1 "$PY" "$ROOT/evals/flip.py" "${flip_args[@]}"; flip_rc=$?
  else
    "$PY" "$ROOT/evals/flip.py" "${flip_args[@]}"; flip_rc=$?
  fi
  [ "$unloaded" = 1 ] && return 1
  return "$flip_rc"
}
if [ "$RUN_EVALS" = "1" ]; then
  if command -v claude >/dev/null 2>&1; then
    run_tier "Behavioral evals (claude plugin eval, flip-aware; model ${EVAL_MODEL}, judge ${JUDGE_MODEL}, arms ${EVAL_ABLATION})" check_evals
  else
    hr; echo "▶ Behavioral evals (claude plugin eval)"; hr
    echo "✘ 'claude' CLI not found — cannot run the eval tier."; fail=1; echo
  fi
else
  echo "· Behavioral eval tier skipped (pass --evals or set MAGICIAN_GATE_EVALS=1 to run it)."
  echo
fi

hr
if [ "$fail" = "0" ]; then
  echo "GATE: GO — all selected tiers passed."
else
  echo "GATE: NO-GO — at least one tier failed (see above)."
fi
hr
exit "$fail"
