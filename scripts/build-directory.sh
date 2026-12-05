#!/usr/bin/env bash
# Build the directory (skills-only) edition of magician from this tree, then check it.
#
# Usage: scripts/build-directory.sh [--out DIR] [--no-validate] [--stats]
#   --out DIR      the plugin folder to write (default dist/directory/magician). An existing DIR is
#                  replaced only when it holds a .claude-plugin/plugin.json from an earlier build.
#   --no-validate  skip the offline lint (file types, sizes, frontmatter keys, tool grants, links,
#                  plugin variables, secret shapes) and `claude plugin validate --strict`.
#   --stats        print the measured sizes as JSON.
#   --lint-only DIR  lint an edition that is already built, and build nothing.
#
# The work is done by scripts/build_directory.py (Python 3, stdlib only). The output is deterministic
# and is not committed on main: dist/ is gitignored. The owner publishes it as the root of the
# `claude-directory` branch.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PYTHON:-python3}"

case "${1:-}" in
  -h|--help) grep -E '^#( |$)' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
esac

if ! command -v "$PY" >/dev/null 2>&1; then
  echo "build-directory: python3 not found" >&2
  exit 1
fi
exec "$PY" "$ROOT/scripts/build_directory.py" "$@"
