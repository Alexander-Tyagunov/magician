#!/usr/bin/env bash
# SessionStart hook: stack detection, bundled lore and per-project notes, emitted as the documented
# SessionStart JSON (hookSpecificOutput.additionalContext, plus a user-only systemMessage when there
# is a notice). Plain bash 3.2 and standard system utilities; all of its code is in
# this one file. It writes only under the plugin data dir (and the status-bar markers when the
# user enabled the status line), plus one empty marker, .workspace/local/renamed-6.0, in a project
# that has that folder; it never writes Claude Code settings or the session env file.
# No `set -e`/`-u` (an unset variable must not kill the hook) and no pipefail (`grep -q` closing a
# pipe early must not turn a match into a miss). Always exits 0.
export LC_ALL=C

PLUGIN_ROOT="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
PLUGIN_DATA="${CLAUDE_PLUGIN_DATA:-$HOME/.local/share/magician}"
MAG_HOME="${MAGICIAN_HOME:-$HOME/.claude/magician}"
UI_CFG="$MAG_HOME/cli-ui.json"
BUDGET=9500   # additionalContext cap (Claude Code truncates past 10,000 characters)

# ---------- helpers ----------
_json_field() {  # $1=single-line JSON  $2=key  -> raw (still-escaped) string value
  local re="\"$2\"[[:space:]]*:[[:space:]]*\"(([^\"\\\\]|\\\\.)*)\""
  if [[ $1 =~ $re ]]; then printf '%s' "${BASH_REMATCH[1]}"; fi
}
_json_unescape() {  # protect \\ first, then \" \/ and whitespace escapes (\uXXXX stays literal)
  local s=$1 bs=$'\001'
  s=${s//\\\\/$bs}; s=${s//\\\"/\"}; s=${s//\\\//\/}; s=${s//\\n/ }; s=${s//\\r/ }; s=${s//\\t/ }
  s=${s//$bs/\\}
  printf '%s' "$s"
}
_json_str() {  # escape for a JSON string body; other control bytes are dropped
  local s=$1
  s=${s//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\t'/\\t}; s=${s//$'\r'/\\r}; s=${s//$'\n'/\\n}
  printf '%s' "$s" | tr -d '\000-\010\013\014\016-\037'
}
_md5_12() {  # same project hash as the ctx CLI: md5 of the physical cwd, first 12 hex
  if command -v md5sum >/dev/null 2>&1; then md5sum | cut -c1-12
  elif command -v md5 >/dev/null 2>&1; then md5 -q | cut -c1-12
  elif [ -x /sbin/md5 ]; then /sbin/md5 -q | cut -c1-12   # macOS, /sbin not on PATH
  else openssl md5 -r 2>/dev/null | cut -c1-12; fi
}
_sha256_12() {  # same repo hash as the kg CLI: sha256 of the resolved git toplevel, first 12 hex
  if command -v sha256sum >/dev/null 2>&1; then sha256sum | cut -c1-12
  else openssl dgst -sha256 -r 2>/dev/null | cut -c1-12; fi
}
_cap() {  # $1=max bytes; stdin -> stdout, cut at a line boundary when over
  local max=$1 buf; buf=$(cat)
  if [ ${#buf} -le "$max" ]; then printf '%s' "$buf"; else printf '%s' "$buf" | head -c"$max" | sed '$d'; fi
}
_trunc() {  # $1=max bytes  $2=text -> cut to $1 bytes without ending inside a UTF-8 sequence
  local s=$2
  [ ${#s} -le "$1" ] && { printf '%s' "$s"; return; }
  s=${s:0:$1}
  case $s in   # drop a trailing sequence only when it is incomplete (a whole character stays)
    *[$'\xc0'-$'\xff']) s=${s%?} ;;
    *[$'\xe0'-$'\xff'][$'\x80'-$'\xbf']) s=${s%??} ;;
    *[$'\xf0'-$'\xff'][$'\x80'-$'\xbf'][$'\x80'-$'\xbf']) s=${s%???} ;;
  esac
  printf '%s' "$s"
}

# ---------- input ----------
SS_INPUT=""; [ ! -t 0 ] && SS_INPUT=$(head -c65536 | tr -d '\n\r')
SS_SOURCE=$(_json_field "$SS_INPUT" source)
case "$SS_SOURCE" in startup|resume|clear|compact|fork) ;; *) SS_SOURCE="" ;; esac
SS_SID=$(_json_field "$SS_INPUT" session_id)
SID_SAFE=$(printf '%s' "${SS_SID:-default}" | tr '/' '_' | cut -c1-64)   # same rule as the status-line renderer
PWD_P=$(pwd -P 2>/dev/null)
CWD_HASH=""; [ -n "$PWD_P" ] && CWD_HASH=$(printf '%s' "$PWD_P" | _md5_12)
re_hash='^[0-9a-f]{12}$'
[[ $CWD_HASH =~ $re_hash ]] || CWD_HASH=""
# Without a project hash every project-scoped feature is skipped (never a shared fallback folder).
PROJ_DIR=""; [ -n "$CWD_HASH" ] && PROJ_DIR="$PLUGIN_DATA/projects/$CWD_HASH"
mkdir -p "$PLUGIN_DATA" 2>/dev/null

# ---------- per-session start stamp (read by chronicle-stop.sh and compact-context.sh) ----------
re_sid='^[A-Za-z0-9_-]+$'
if [[ $SS_SID =~ $re_sid ]]; then
  case "$SS_SOURCE" in startup|clear|fork)
    if [ ! -e "$PLUGIN_DATA/sessions/$SS_SID.start" ] && mkdir -p "$PLUGIN_DATA/sessions" 2>/dev/null; then
      date -u +%Y-%m-%dT%H:%M:%SZ > "$PLUGIN_DATA/sessions/$SS_SID.start" 2>/dev/null
    fi ;;
  esac
fi
find "$PLUGIN_DATA/sessions" -maxdepth 1 -type f -name '*.start' -mtime +30 -exec rm -f {} + 2>/dev/null

ARCHETYPE="unknown"
TECHS=""

detect_append() {
  case ",$TECHS," in
    *",$1,"*) ;;
    *) TECHS="${TECHS:+$TECHS,}$1" ;;
  esac
}
# ERE match against $HAY (the lowercased manifest text of the current block): no grep fork per check.
_in() { [[ $HAY =~ $1 ]]; }
_arch() { [ "$ARCHETYPE" = unknown ] && ARCHETYPE=$1; }   # archetype only when nothing set one yet
_any() { compgen -G "$1" >/dev/null; }                     # glob has at least one match (builtin)

# ── Stack cache ──────────────────────────────────────────────────────────────
# Detection below reads every manifest with many cat/grep calls. Its result (archetype, stack
# techs, detected log SDKs) is kept per project under the plugin data folder, keyed by the git HEAD
# commit and the sizes of the manifest files, and is reused while no manifest is newer than the
# cache. Outside a git commit, or with MAGICIAN_LORE=eager (full cores at start), detection always runs.
MANIFESTS="package.json pyproject.toml go.mod Cargo.toml pom.xml build.gradle build.gradle.kts Gemfile composer.json Dockerfile"
STACK_CACHED=0; CACHE_FILE=""; CACHE_KEY=""
OBS_MATCHES=""
case "$(printf '%s' "${MAGICIAN_LORE:-}" | tr '[:upper:]' '[:lower:]')" in eager) ;; *)
  if [ -n "$PROJ_DIR" ]; then
    _head=$(git rev-parse HEAD 2>/dev/null)
    re_head='^[0-9a-f]{40,64}$'
    if [[ $_head =~ $re_head ]]; then
      _sizes=""
      for _m in $MANIFESTS *.csproj; do
        [ -f "$_m" ] && _sizes="$_sizes $_m:$(wc -c < "$_m" 2>/dev/null | tr -d ' ')"
      done
      CACHE_KEY="$_head$_sizes"
      CACHE_FILE="$PROJ_DIR/stack-cache"
      if [ -f "$CACHE_FILE" ]; then
        _newer=$(find ./ -maxdepth 1 \( -name package.json -o -name pyproject.toml -o -name go.mod -o -name Cargo.toml \
          -o -name pom.xml -o -name 'build.gradle*' -o -name Gemfile -o -name composer.json -o -name '*.csproj' \
          -o -name Dockerfile \) -newer "$CACHE_FILE" -print 2>/dev/null | head -1)
        if [ -z "$_newer" ]; then
          _k=""; _a=""; _t=""; _o=""
          { IFS= read -r _k; IFS= read -r _a; IFS= read -r _t; IFS= read -r _o; } < "$CACHE_FILE" 2>/dev/null
          re_val='^[a-z0-9,_ -]*$'
          if [ "$_k" = "$CACHE_KEY" ] && [[ $_a =~ $re_val ]] && [[ $_t =~ $re_val ]] && [[ $_o =~ $re_val ]] && [ -n "$_a" ]; then
            ARCHETYPE="$_a"; TECHS="$_t"; OBS_MATCHES="$_o"; STACK_CACHED=1
          fi
        fi
      fi
    fi
  fi ;;
esac

if [ "$STACK_CACHED" != 1 ]; then
# ── Base ecosystem detection ─────────────────────────────────────────────────
[ -f "package.json" ]      && { detect_append "javascript"; ARCHETYPE="web"; }
[ -f "tsconfig.json" ]     && detect_append "typescript"
[ -f "pom.xml" ]           && { detect_append "java";       ARCHETYPE="backend"; }
[ -f "build.gradle" ]      && { detect_append "java";       ARCHETYPE="backend"; }
[ -f "go.mod" ]            && { detect_append "go";         ARCHETYPE="backend"; }
# ── Go ecosystem: web frameworks + DB/ORM + tooling (go.mod / go.sum) ─────────
if [ -f "go.mod" ]; then
  HAY=$(cat go.mod go.sum 2>/dev/null | tr '[:upper:]' '[:lower:]')
  _in "gin-gonic/gin"       && detect_append "gin"
  _in "labstack/echo"       && detect_append "echo"
  _in "go-chi/chi"          && detect_append "chi"
  _in "gofiber/fiber"       && detect_append "fiber"
  _in "gorm\.io|jinzhu/gorm" && detect_append "gorm"
  { [ -f "sqlc.yaml" ] || [ -f "sqlc.json" ] || _in "sqlc-dev/sqlc"; } && detect_append "sqlc"
  _in "jmoiron/sqlx|jackc/pgx" && detect_append "sqlx"
  _in "entgo\.io/ent"       && detect_append "ent"
  _in "google\.golang\.org/grpc|google\.golang\.org/protobuf|connectrpc\.com" && detect_append "grpc"
  _in "spf13/cobra"         && detect_append "cobra"
  _in "spf13/viper"         && detect_append "viper"
  _in "go\.uber\.org/zap|uber-go/zap|rs/zerolog" && detect_append "slog"
fi
[ -f "Cargo.toml" ]        && { detect_append "rust";       ARCHETYPE="backend"; }
[ -f "pubspec.yaml" ]      && { detect_append "flutter";    ARCHETYPE="mobile"; }
[ -f "project.godot" ]     && { detect_append "godot";      ARCHETYPE="gamedev"; }
[ -d "Assets" ] && [ -d "ProjectSettings" ] && { detect_append "unity"; ARCHETYPE="gamedev"; }

if [ -f "requirements.txt" ] || [ -f "pyproject.toml" ]; then
  detect_append "python"; ARCHETYPE="backend"
fi

# ── Deep framework detection from package.json (dependencies + devDependencies keys) ──
# Dependency objects never nest, so the brace-to-brace match in the grep below captures each one whole.
if [ -f "package.json" ]; then
  PJ_DEPS=$(head -c1048576 package.json | tr -d '\n\r' \
    | grep -oE '"(dependencies|devDependencies)"[[:space:]]*:[[:space:]]*\{[^}]*\}' \
    | grep -oE '"[^"]+"[[:space:]]*:' | sed -E 's/^"([^"]+)".*/\1/' \
    | grep -vxE 'dependencies|devDependencies')
  _pj=$'\n'"$PJ_DEPS"$'\n'   # one dependency name per line; matched with case, not a grep per name
  _has_dep()    { case "$_pj" in *$'\n'"$1"$'\n'*) return 0 ;; esac; return 1; }
  _has_prefix() { case "$_pj" in *$'\n'"$1"*) return 0 ;; esac; return 1; }
  for _p in next:nextjs react:react vue:vue nuxt:nuxt svelte:svelte express:express fastify:fastify \
            graphql:graphql prisma:prisma typeorm:typeorm sequelize:sequelize mongoose:mongoose \
            kysely:kysely drizzle-orm:drizzle tailwindcss:tailwind sass:sass node-sass:sass less:less \
            bootstrap:bootstrap antd:antd styled-components:styled-components; do
    _has_dep "${_p%%:*}" && detect_append "${_p#*:}"
  done
  # scoped-package prefixes (@scope/...)
  for _p in @prisma:prisma @angular:angular @nestjs:nestjs @sveltejs/kit:sveltekit @mui:mui \
            @chakra-ui:chakra @mantine:mantine @emotion:emotion @radix-ui:radix \
            @vanilla-extract:vanilla-extract @pandacss:vanilla-extract @stylexjs:vanilla-extract; do
    _has_prefix "${_p%%:*}" && detect_append "${_p#*:}"
  done
fi

# ── Deep Python framework / data / ML detection ─────────────────────────────
if [ -f "requirements.txt" ] || [ -f "pyproject.toml" ] || [ -f "setup.py" ] || [ -f "setup.cfg" ] || [ -f "Pipfile" ] || [ -f "uv.lock" ]; then
  HAY=$(cat requirements.txt requirements*.txt pyproject.toml setup.py setup.cfg Pipfile uv.lock poetry.lock 2>/dev/null | tr '[:upper:]' '[:lower:]')
  # web / API
  _in "fastapi"            && detect_append "fastapi"
  _in "django"             && detect_append "django"
  _in "flask"              && detect_append "flask"
  _in "litestar"           && detect_append "litestar"
  # data
  _in "pandas"             && { detect_append "pandas";  ARCHETYPE="data"; }
  _in "numpy"              && { detect_append "numpy";   _arch data; }
  _in "polars"             && { detect_append "polars";  ARCHETYPE="data"; }
  # ML / AI
  _in "torch"              && { detect_append "pytorch";      ARCHETYPE="data"; }
  _in "tensorflow|keras"   && { detect_append "tensorflow";   ARCHETYPE="data"; }
  _in "scikit-learn|sklearn" && { detect_append "sklearn";    ARCHETYPE="data"; }
  _in "jax|flax"           && { detect_append "jax";          ARCHETYPE="data"; }
  _in "transformers"       && { detect_append "transformers"; ARCHETYPE="data"; }
  _in "langchain|llama-index|llama_index|llamaindex" && detect_append "langchain"
  _in "anthropic|openai"   && detect_append "llm-sdks"
  _in "jupyter|notebook|ipykernel" && { detect_append "jupyter"; _arch data; }
  # ORM / DB
  _in "sqlalchemy"         && detect_append "sqlalchemy"
  _in "alembic"            && detect_append "alembic"
  _in "sqlmodel"           && detect_append "sqlmodel"
  _in "tortoise"           && detect_append "tortoise"
  _in "peewee"             && detect_append "peewee"
fi

# ── Infra / DevOps detection ─────────────────────────────────────────────────
_any '*.tf' && { detect_append "terraform"; _arch devops; }
([ -f "Dockerfile" ] || [ -f "docker-compose.yml" ] || [ -f "docker-compose.yaml" ]) && detect_append "docker"
[ -d ".github/workflows" ] && detect_append "github-actions"
{ _any '*.yaml' || _any '*.yml'; } && grep -qs -e 'kind: Deployment' -e 'kind: Service' -- *.yaml *.yml 2>/dev/null && detect_append "kubernetes"

# ── Jupyter notebook detection ───────────────────────────────────────────────
_any '*.ipynb' && { detect_append "jupyter"; _arch data; }

# ── Additional framework detection ──────────────────────────────────────────
[ -f "Package.swift" ]                           && { detect_append "swift"; ARCHETYPE="mobile"; }
# ── Kotlin / Scala language detection (JVM) ──────────────────────────────────
if [ -f "build.gradle.kts" ] || _any '*.kt' || { [ -f "build.gradle" ] && grep -q "kotlin" build.gradle 2>/dev/null; }; then
  detect_append "kotlin"; _arch backend
fi
if [ -f "build.sbt" ] || _any '*.scala' || _any 'project/*.sbt'; then
  detect_append "scala"; _arch backend
fi

# ── JVM ecosystem: frameworks + SHARED data layer ────────────────────────────
# Frameworks and the data layer (JDBC / ORM / migrations) are library-keyed and
# language-agnostic: the same Hibernate/Flyway/jOOQ knowledge applies whether the
# project is Java, Kotlin, Scala, or Groovy. Detect from ANY JVM build (Maven/Gradle/sbt).
if [ -f "pom.xml" ] || [ -f "build.gradle" ] || [ -f "build.gradle.kts" ] || [ -f "build.sbt" ]; then
  HAY=$(cat pom.xml build.gradle build.gradle.kts settings.gradle settings.gradle.kts gradle/libs.versions.toml build.sbt project/*.sbt project/Dependencies.scala 2>/dev/null | tr '[:upper:]' '[:lower:]')
  _in "spring"    && detect_append "spring"
  _in "micronaut" && detect_append "micronaut"
  _in "quarkus"   && detect_append "quarkus"
  _in "hibernate|jakarta\.persistence|javax\.persistence|data-jpa|jooq|mybatis" && detect_append "orm"
  _in "flyway|liquibase" && detect_append "db-migrations"
  _in "postgresql|mysql-connector|mysql:mysql|mariadb|com\.h2database|ojdbc|mssql-jdbc|starter-jdbc|hikaricp|r2dbc" && detect_append "jdbc"
fi
[ -e ".git" ]                                    && detect_append "git"   # a file in linked worktrees
# shadcn/ui: copy-in components (not a package dependency) — detected by its components.json marker
[ -f "components.json" ] && grep -qi "shadcn\|tailwind\|aliases" components.json 2>/dev/null && detect_append "radix"
# node: already detected as javascript; inject node lore for server-side Node projects
[ -f "package.json" ] && [ ! -f "tsconfig.json" ] && grep -qiE '"main"|"bin"' package.json 2>/dev/null && detect_append "node"

([ -d "tests" ] || [ -d "test" ] || [ -d "spec" ] || [ -f "jest.config.js" ] || [ -f "jest.config.ts" ] || [ -f "pytest.ini" ] || [ -f "vitest.config.ts" ]) && detect_append "tdd"

# ── Database ENGINE detection (cross-ecosystem) ───────────────────────────────
# Keyed on the engine actually in use — drivers/clients in ANY manifest or docker-compose
# service images — independent of language and ORM. Dotenv files are never read. When any engine is
# found, the shared databases foundation is listed before the specific engine cores (when the lore
# budget is short, the lore loader keeps the engine cores first). Each engine's deep-dive file,
# including its performance section, stays on-demand.
DB_HAY=$(cat package.json requirements.txt requirements*.txt pyproject.toml Pipfile uv.lock poetry.lock setup.py setup.cfg go.mod go.sum pom.xml build.gradle build.gradle.kts settings.gradle settings.gradle.kts gradle/libs.versions.toml build.sbt docker-compose.yml docker-compose.yaml compose.yml compose.yaml 2>/dev/null | tr '[:upper:]' '[:lower:]')
if [ -n "$DB_HAY" ]; then
  DBS=""
  db_detect() { if [[ $DB_HAY =~ $2 ]]; then DBS="${DBS:+$DBS }$1"; fi; }
  # relational / OLTP
  db_detect postgres      'psycopg|asyncpg|jackc/pgx|lib/pq|postgresql|postgres|"pg"'
  db_detect mysql         'mysql|mariadb|go-sql-driver'
  db_detect sqlite        'sqlite'
  db_detect oracle        'oracledb|cx_oracle|ojdbc|godror'
  db_detect sqlserver     'mssql|sqlserver|go-mssqldb|tedious'
  # analytics / OLAP
  db_detect duckdb        'duckdb'
  db_detect clickhouse    'clickhouse'
  db_detect snowflake     'snowflake'
  db_detect bigquery      'bigquery'
  db_detect redshift      'redshift'
  # document / nosql / kv / wide-column
  db_detect mongodb       'mongodb|mongoose|pymongo|go\.mongodb'
  db_detect dynamodb      'dynamodb'
  db_detect cassandra     'cassandra|gocql|scylla'
  db_detect couchbase     'couchbase'
  db_detect firestore     'firestore|firebase-admin'
  db_detect redis         'redis|ioredis'
  db_detect memcached     'memcached|gomemcache'
  # vector
  db_detect pinecone      'pinecone'
  db_detect weaviate      'weaviate'
  db_detect qdrant        'qdrant'
  db_detect milvus        'milvus'
  db_detect chroma        'chromadb'
  db_detect pgvector      'pgvector'
  # graph
  db_detect neo4j         'neo4j|py2neo'
  db_detect arangodb      'arangodb|arangojs|python-arango'
  db_detect neptune       'amazon-neptune|neptune\.amazonaws|neptune-cluster'
  # search / time-series
  db_detect elasticsearch 'elasticsearch|opensearch|@elastic'
  db_detect influxdb      'influxdb'
  db_detect timescaledb   'timescale'
  db_detect prometheus    'prometheus'
  if [ -n "$DBS" ]; then
    detect_append "databases"                       # foundation first (universal discipline)
    for d in $DBS; do detect_append "$d"; done      # then the specific engine cores
  fi
fi
# ── Log-platform SDKs in the manifests (one match → confident; resolved with the record below) ──
OBS_HAY=$(cat package.json requirements.txt requirements*.txt pyproject.toml Pipfile go.mod go.sum pom.xml build.gradle build.gradle.kts build.sbt docker-compose.yml docker-compose.yaml compose.yml compose.yaml 2>/dev/null | tr '[:upper:]' '[:lower:]')
obs_try() { if [[ $OBS_HAY =~ $2 ]]; then OBS_MATCHES="${OBS_MATCHES:+$OBS_MATCHES }$1"; fi; }
obs_try dynatrace     'dynatrace|oneagent'
obs_try grafana       'grafana|(^|[^a-z0-9_])loki([^a-z0-9_]|$)|promtail|-loki'   # loki as a whole word
obs_try splunk        'splunk'
obs_try gcp-logging   'google-cloud-logging|@google-cloud/logging|google\.cloud\.logging|stackdriver'
obs_try cloudwatch    'cloudwatch|aws-embedded-metrics|watchtower'
obs_try azure-monitor 'applicationinsights|azure-monitor|opencensus-ext-azure'
if [ -n "$CACHE_FILE" ] && mkdir -p "$PROJ_DIR" 2>/dev/null; then
  printf '%s\n%s\n%s\n%s\n' "$CACHE_KEY" "$ARCHETYPE" "$TECHS" "$OBS_MATCHES" > "$CACHE_FILE" 2>/dev/null
fi
fi   # end of stack detection (skipped on a cache hit)
STACK_TECHS="$TECHS"   # what the directory's own markers revealed (before logging/security are added)

# ── Observability / log-platform detection + per-project record ───────────────
# Precedence: a recorded per-project choice (only a known platform name is accepted) > exactly one
# detected SDK > unknown. The record is written by the user or by Claude at the user's request.
KNOWN_OBS=" dynatrace grafana splunk gcp-logging cloudwatch azure-monitor "
OBS_FILE=""; [ -n "$PROJ_DIR" ] && OBS_FILE="$PROJ_DIR/observability.json"
OBS_PLATFORM=""; OBS_SRC=""
if [ -n "$OBS_FILE" ] && [ -f "$OBS_FILE" ]; then
  _op=$(_json_field "$(head -c8192 "$OBS_FILE" 2>/dev/null | tr -d '\n\r')" platform | tr '[:upper:]' '[:lower:]')
  case "$KNOWN_OBS" in *" $_op "*) [ -n "$_op" ] && { OBS_PLATFORM="$_op"; OBS_SRC="recorded"; } ;; esac
fi
if [ -z "$OBS_PLATFORM" ]; then
  case "$OBS_MATCHES" in ""|*" "*) ;; *) OBS_PLATFORM="$OBS_MATCHES"; OBS_SRC="detected" ;; esac   # exactly one → confident
fi
case "$ARCHETYPE" in backend|web|data|mobile|gamedev) OBS_APP=1 ;; *) OBS_APP=0 ;; esac
if [ -n "$OBS_PLATFORM" ]; then
  detect_append "logging"; detect_append "$OBS_PLATFORM"
elif [ "$OBS_APP" = 1 ]; then
  detect_append "logging"
fi

detect_append "security"

# ── Lore enable/disable flag (default ENABLED) and lazy/eager mode (default LAZY) ────────────
# Bundled lore is a baseline BELOW the repo's own rules; a user can turn it off when it conflicts with
# local/project knowledge or gives wrong judgment. Resolution (first match wins): env MAGICIAN_LORE=
# 0/off/false → a per-project .magician/lore.off file → global cli-ui.json "lore":"disabled" → default ENABLED.
# When disabled, NO lore is injected (the rest of the SessionStart context is unaffected).
# Lazy (default): only the security core goes in here, with a one-line index of the other detected
# cores; pattern-detect.sh (UserPromptSubmit) adds a core on the first prompt that names its stack or
# starts a skill that uses it, once per session. MAGICIAN_LORE=eager injects every core here instead.
LORE_ENABLED=1
LORE_MODE=lazy
case "$(printf '%s' "${MAGICIAN_LORE:-}" | tr '[:upper:]' '[:lower:]')" in
  0|off|false|no|disabled) LORE_ENABLED=0 ;;
  eager) LORE_MODE=eager ;;
esac
[ -f ".magician/lore.off" ] && LORE_ENABLED=0
if [ "$LORE_ENABLED" = 1 ] && [ -f "$UI_CFG" ] && grep -q '"lore"[[:space:]]*:[[:space:]]*"disabled"' "$UI_CFG" 2>/dev/null; then
  LORE_ENABLED=0
fi

# ── Voice — output-brevity level (default scribe) ─────────────────────────────
# Fewer OUTPUT tokens = lower cost (output costs several× input) with NO quality loss: the
# injected style cuts filler (preambles, recaps, restating the request) but keeps ALL
# substance and code/commands/errors verbatim — it never compresses prose into fragments/jargon.
# Levels least→most wordy: warrior (minimal) · scribe (default, leaner) · bard (native, no inject).
# Resolution (first match wins): env MAGICIAN_VOICE → per-project .magician/voice → cli-ui.json → scribe.
VOICE_LEVEL="scribe"
_vc=""
case "$(printf '%s' "${MAGICIAN_VOICE:-}" | tr '[:upper:]' '[:lower:]')" in
  warrior|scribe|bard) _vc="$(printf '%s' "$MAGICIAN_VOICE" | tr '[:upper:]' '[:lower:]')" ;;
esac
if [ -z "$_vc" ] && [ -f ".magician/voice" ]; then
  _pv="$(head -c64 .magician/voice 2>/dev/null | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')"
  case "$_pv" in warrior|scribe|bard) _vc="$_pv" ;; esac
fi
if [ -z "$_vc" ] && [ -f "$UI_CFG" ]; then   # portable extract (grep -oE works on BSD + GNU)
  _cv="$(grep -oE '"voice"[[:space:]]*:[[:space:]]*"(warrior|scribe|bard)"' "$UI_CFG" 2>/dev/null | grep -oE 'warrior|scribe|bard' | head -1)"
  case "$_cv" in warrior|scribe|bard) _vc="$_cv" ;; esac
fi
[ -n "$_vc" ] && VOICE_LEVEL="$_vc"

VOICE_CORE="Output style selected in magician (voice: ${VOICE_LEVEL}): lean responses without lost substance, since output tokens cost several times more than input. Every claim, step and caveat stays; code, commands, paths, identifiers, numbers and error text stay verbatim. Length comes out of filler (preambles like 'Let me…', postambles, restating the request, recaps of finished work) and the outcome comes first, in full readable sentences without fragments, arrow-chains, abbreviations or invented jargon. Code, tests, diffs and the work itself are unaffected."
case "$VOICE_LEVEL" in
  warrior) VOICE_NOTE="

${VOICE_CORE} Warrior level (minimal): the shortest response that is fully correct and complete, without optional commentary, unrequested examples or closing summaries, in tight prose or short bullets; when the answer is a single fact or action, the response is just that." ;;
  scribe)  VOICE_NOTE="

${VOICE_CORE} Scribe level (default): necessary explanation and structure stay, trimmed to what changes the reader's next action." ;;
  *)       VOICE_NOTE="" ;;   # bard → native verbosity, nothing injected
esac

# ── STE-lite — simplified technical English for prose (default OFF) ──────────
# Orthogonal to the voice: the voice sets length, STE-lite sets grammar. When on, one note (under 600
# characters) with the checkable rules follows the voice note. STE-inspired, paraphrased, no compliance
# claim; code, identifiers, numbers and error text stay verbatim. Resolution (first match wins): env
# MAGICIAN_STE=1|0 → per-project .magician/ste (content on/off) → cli-ui.json "ste": true|false → off.
STE_ON=0
_sc=""
case "$(printf '%s' "${MAGICIAN_STE:-}" | tr '[:upper:]' '[:lower:]')" in
  1|on|true|yes)   _sc=on ;;
  0|off|false|no)  _sc=off ;;
esac
if [ -z "$_sc" ] && [ -f ".magician/ste" ]; then
  _ps="$(head -c64 .magician/ste 2>/dev/null | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')"
  case "$_ps" in 1|on|true|yes) _sc=on ;; 0|off|false|no) _sc=off ;; esac
fi
if [ -z "$_sc" ] && [ -f "$UI_CFG" ] && grep -qE '"ste"[[:space:]]*:[[:space:]]*true' "$UI_CFG" 2>/dev/null; then
  _sc=on
fi
[ "$_sc" = on ] && STE_ON=1
STE_NOTE=""
if [ "$STE_ON" = 1 ]; then
  STE_NOTE="

STE-lite selected in magician (STE-inspired, no compliance claim). A descriptive sentence has 25 words or fewer, and a step has 20 words or fewer with one instruction and an imperative verb. A condition comes before its command, and a paragraph has one topic and 6 sentences or fewer. Sentences use the active voice and simple tenses, with no \`-ing\` word first and no semicolons, contractions or Latin abbreviations. Three or more items go in a vertical list, and code, identifiers, numbers and error text stay verbatim (details: \`lore/ste.md\` under the plugin root)."
fi

# ── Previous session in THIS directory (chronicle; off when session_history=false) ──
# Only records whose working_dir equals the physical cwd count; the current session's own record is skipped.
# The line carries a date, so it is the volatile part of the context: TAIL puts it last, after every
# static note, which keeps the static prefix the same from one session to the next (prompt cache).
# _cap trims from the end, so over the budget the dated line is the first text to go.
CHRONICLE_NOTE=""
case "$(printf '%s' "${CLAUDE_PLUGIN_OPTION_SESSION_HISTORY:-true}" | tr '[:upper:]' '[:lower:]')" in
  false|0|no|off) ;;
  *)
    if [ -n "$PWD_P" ] && [ -d "$PLUGIN_DATA/chronicle" ]; then
      _list=$(ls -t "$PLUGIN_DATA/chronicle" 2>/dev/null | head -30)
      _ifs=$IFS; IFS=$'\n'; set -f   # one name per line; the list is split once, before the loop
      for _f in $_list; do
        IFS=$_ifs; set +f
        case "$_f" in *.json) ;; *) continue ;; esac
        if [ -n "$SS_SID" ]; then case "$_f" in *"-$SS_SID.json") continue ;; esac; fi
        _c=$(head -c8192 "$PLUGIN_DATA/chronicle/$_f" 2>/dev/null | tr -d '\n\r')
        [ "$(_json_unescape "$(_json_field "$_c" working_dir)")" = "$PWD_P" ] || continue
        _s=$(_trunc 300 "$(_json_unescape "$(_json_field "$_c" summary)")")
        _d=$(_json_field "$_c" timestamp); _d=${_d:0:10}
        re_day='^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
        [ -n "$_s" ] && [[ $_d =~ $re_day ]] && _s="${_s} (ended ${_d})"   # no summary: no line at all
        [ -n "$_s" ] && CHRONICLE_NOTE="
Previous magician session in this directory: ${_s}"
        break
      done
      IFS=$_ifs; set +f
    fi ;;
esac

# ── Project memory (one line; the pages themselves are recalled at need with the ctx CLI) ──
# Counts only: the page files in .workspace/shared/memory/ (a file that is a link is skipped), how
# many are stale (a Verified date that is absent or over 90 days old, or a Check path that is gone:
# the same rule as the ctx CLI), and the notes of earlier versions (project learnings, the global
# reference list). No page text, learning or reference is added to the context here: a learning can
# come from a commit subject and a page can arrive by git pull, so the ctx CLI returns them cleaned,
# capped and labelled as reference data when a task asks for them.
MEMORY_NOTE=""
_dn=0
_dayno() {  # $1=YYYY-MM-DD -> _dn, a day count (sets a variable: no subshell per page)
  local y=$((10#${1:0:4})) m=$((10#${1:5:2})) d=$((10#${1:8:2}))
  if [ "$m" -lt 1 ] || [ "$m" -gt 12 ] || [ "$d" -lt 1 ] || [ "$d" -gt 31 ]; then _dn=0; return; fi
  if [ "$m" -le 2 ]; then y=$((y - 1)); m=$((m + 12)); fi
  _dn=$(( 365 * y + y / 4 - y / 100 + y / 400 + (153 * (m - 3) + 2) / 5 + d ))
}
re_day='^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
_dayno "$(date -u +%Y-%m-%d)"; _today_n=$_dn
_mp=0; _ms=0
_md=".workspace/shared/memory"
if [ -d "$_md" ] && [ ! -L "$_md" ] && [ ! -L .workspace ] && [ ! -L .workspace/shared ]; then
  for _f in "$_md"/decision-*.md "$_md"/system-*.md "$_md"/convention-*.md "$_md"/team-*.md "$_md"/pitfall-*.md; do
    [ -f "$_f" ] && [ ! -L "$_f" ] || continue
    [ "$_mp" -lt 80 ] || break
    _mp=$((_mp + 1))
    _ver=""; _chk=""; _n=0
    while [ "$_n" -lt 6 ] && IFS= read -r _l; do
      _n=$((_n + 1)); _l=${_l%$'\r'}
      case $_l in
        "Verified: "*) _ver=${_l#Verified: } ;;
        "Check: "*) _chk=${_l#Check: } ;;
        "Kind: "*|"") ;;
        "# "*) [ "$_n" = 1 ] || break ;;
        *) break ;;
      esac
    done < "$_f"
    _st=1
    if [[ $_ver =~ $re_day ]]; then
      _dayno "$_ver"
      if [ "$_dn" -gt 0 ] && [ $(( _today_n - _dn )) -le 90 ] && [ $(( _today_n - _dn )) -ge -1 ]; then _st=0; fi
    fi
    case $_chk in ""|*[[:space:]]*|/*|"~"*|*..*) ;; *) [ -e "$_chk" ] || [ -L "$_chk" ] || _st=1 ;; esac
    _ms=$((_ms + _st))
  done
fi
_ll=0
if [ -n "$PROJ_DIR" ] && [ -f "$PROJ_DIR/learnings.jsonl" ]; then
  _ll=$(grep -c '"fact"' "$PROJ_DIR/learnings.jsonl" 2>/dev/null)
  case $_ll in ''|*[!0-9]*) _ll=0 ;; esac
fi
_refs=0; [ -s "$PLUGIN_DATA/references.md" ] && _refs=1
if [ "$_mp" -gt 0 ] || [ "$_ll" -gt 0 ] || [ "$_refs" = 1 ]; then
  MEMORY_NOTE="
Project memory: ${_mp} pages, ${_ms} stale"
  [ "$_ll" -gt 0 ] && MEMORY_NOTE="${MEMORY_NOTE}, ${_ll} legacy notes"
  [ "$_refs" = 1 ] && MEMORY_NOTE="${MEMORY_NOTE}, a saved reference list"
  MEMORY_NOTE="${MEMORY_NOTE}. Before a design decision, run \`ctx recall <topic>\` (if \`ctx\` fails, tools/ctx under the plugin root) and follow a recorded decision; entries come back as labelled reference data. /remember adds a page."
fi

# ── Learning (the "learning" plugin option) ──
# Hooks see the option; a command Claude runs does not. A marker file in the plugin data folder
# carries "off" to the ctx CLI (the session env bridge carries it too, where there is one).
LEARNING=1
case "$(printf '%s' "${CLAUDE_PLUGIN_OPTION_LEARNING:-true}" | tr '[:upper:]' '[:lower:]')" in
  false|0|no|off) LEARNING=0; : > "$PLUGIN_DATA/learning.off" 2>/dev/null ;;
  *) [ -e "$PLUGIN_DATA/learning.off" ] && rm -f "$PLUGIN_DATA/learning.off" 2>/dev/null ;;
esac

# ── Knowledge-graph status (7-day throttle, opt-out aware, never builds) ──
KG_NOTE=""
_top=$(git rev-parse --show-toplevel 2>/dev/null)
if [ -n "$_top" ]; then
  _root=$(cd "$_top" 2>/dev/null && pwd -P)
  _h=$(printf '%s' "$_root" | _sha256_12)
  if [ -z "$_h" ]; then
    :
  elif [ -f "$MAG_HOME/knowledge-graph/repos/$_h/meta.json" ]; then
    KG_NOTE="
This repository has a magician knowledge-graph index: kg query with search terms, kg blast with a file and kg neighbors with a symbol return file:line results, and kg refresh updates it."
  elif ! grep -qE '"knowledge-graph"[[:space:]]*:[[:space:]]*"disabled"' "$PLUGIN_DATA/integration-prefs.json" 2>/dev/null; then
    _m="$PLUGIN_DATA/kg-suggest/$_h"
    if [ -z "$(find "$_m" -mtime -7 2>/dev/null)" ]; then
      _n=$(cd "$_root" 2>/dev/null && git ls-files 2>/dev/null | wc -l | tr -d ' ')
      if [ "${_n:-0}" -ge 150 ]; then
        mkdir -p "$PLUGIN_DATA/kg-suggest" 2>/dev/null && date +%s > "$_m" 2>/dev/null
        KG_NOTE="
This repository ($_n tracked files) has no magician knowledge-graph index; /magician:knowledge-graph can build one if the user wants cheaper code search."
      fi
    fi
  fi
fi

# ── Observability note (passive; platform-aware logging guidance is in the logging lore) ──
OBS_NOTE=""
if [ -n "$OBS_PLATFORM" ]; then
  OBS_NOTE="
Log platform for this project: ${OBS_PLATFORM} (${OBS_SRC}); its query syntax is in the plugin's ${OBS_PLATFORM} lore and logging conventions are in the plugin's logging lore.${OBS_FILE:+ Record: ${OBS_FILE}.}"
elif [ "$OBS_APP" = 1 ] && [ -n "$OBS_FILE" ]; then
  OBS_NOTE="
No log platform is recorded for this project. Later sessions read a JSON record at ${OBS_FILE} ({\"platform\":\"<name>\",\"envs\":[…],\"note\":\"…\"}; known platforms: dynatrace, grafana, splunk, gcp-logging, cloudwatch, azure-monitor); logging conventions are in the plugin's logging lore."
fi

# ── Cloud session: no launchers, no credential bridge ──
CLOUD_NOTE=""
if [ "${CLAUDE_CODE_REMOTE:-}" = 1 ]; then
  CLOUD_NOTE="
Cloud session (CLAUDE_CODE_REMOTE=1): the launcher and credential hooks are skipped here, so magician's bundled commands run by full path only, as tools/<name> under the plugin root. Scheduled or unattended runs follow lore/unattended.md."
fi

# ── Post-compaction / resume: conventions the compaction may have dropped ──
DOCTRINE_NOTE=""
case "$SS_SOURCE" in compact|resume)
  DOCTRINE_NOTE="
Magician conventions, re-stated after ${SS_SOURCE}: completion claims rest on fresh verification evidence (the plugin's verification lore); work is sized first and stops only at the gates for its size (the plugin's gates lore)." ;;
esac

# ── Open delivery run (tools/run-state): one line so a resumed or compacted session continues ──
# A hook runs no bundled tool, so this reads the record with bash only. run-state cleaned and capped
# every value when it wrote the file (indent 2, one key per line); the patterns filter them again.
# The record is in this directory, or, inside a linked git worktree, in the main checkout: the same
# rule as run-state, which reads the worktree's .git file and its commondir (no git process). The
# walk goes up from the working directory to the first .git entry and reads at most those two files.
RUN_NOTE=""
_rpre=""
_rwhere="in this directory"
_rd=$(pwd -P 2>/dev/null)
_rn=0
while [ -n "$_rd" ] && [ "$_rn" -lt 64 ]; do
  [ -d "$_rd/.git" ] && break
  if [ -f "$_rd/.git" ]; then
    _rl=""; IFS= read -r _rl < "$_rd/.git" 2>/dev/null
    case "$_rl" in
      gitdir:*)
        _rg=${_rl#gitdir:}
        _rg=${_rg#"${_rg%%[! ]*}"}
        _rg=${_rg%$'\r'}
        case "$_rg" in /*) ;; *) _rg="$_rd/$_rg" ;; esac
        if [ -f "$_rg/commondir" ]; then
          _rc=""; IFS= read -r _rc < "$_rg/commondir" 2>/dev/null
          _rc=${_rc%$'\r'}
          case "$_rc" in /*) ;; *) _rc="$_rg/$_rc" ;; esac
          _rc=$(cd "$_rc" 2>/dev/null && pwd -P)
          case "$_rc" in
            /*/.git)
              _rm=${_rc%/.git}
              if [ -d "$_rm" ] && [ "$_rm" != "$_rd" ]; then
                _rpre="$_rm/"
                _rwhere="for this worktree (the record is in the main checkout)"
              fi ;;
          esac
        fi ;;
    esac
    break
  fi
  [ "$_rd" = / ] && break
  _rd=${_rd%/*}
  [ -n "$_rd" ] || _rd=/
  _rn=$((_rn + 1))
done
_run="${_rpre}.workspace/local/run.json"
if [ -f "$_run" ] && [ ! -L "$_run" ] && [ ! -L "${_rpre}.workspace" ] && [ ! -L "${_rpre}.workspace/local" ]; then
  _rt=$(head -c 4096 "$_run" 2>/dev/null | tr -d '\000-\011\013-\037\177')
  case "$_rt" in *'"status": "running"'*)
    _rid=$(printf '%s\n' "$_rt" | sed -n 's/^  "run_id": "\([A-Za-z0-9._-]*\)",$/\1/p' | head -n 1)
    _rsz=$(printf '%s\n' "$_rt" | sed -n 's/^  "size": "\([A-Z]*\)",$/\1/p' | head -n 1)
    _rst=$(printf '%s\n' "$_rt" | sed -n 's/^  "stage": "\([a-z0-9-]*\)",$/\1/p' | head -n 1)
    if [ -n "$_rid" ] && [ -n "$_rst" ] && [ -n "$(find "$_run" -mtime -3 2>/dev/null)" ]; then
      RUN_NOTE="
A magician delivery run is open ${_rwhere}: ${_rid}, size ${_rsz:-?}, current stage ${_rst}. The run-state tool's show command prints where it stands (the plugin's progression lore)."
    fi ;;
  esac
fi

# ── User-only notices (systemMessage; never part of Claude's context) ──
SYS_MSG=""
# First session in a project directory: a single optional pointer, shown once per project.
if [ -n "$PROJ_DIR" ] && [ -n "$STACK_TECHS" ] && [ ! -e "$PROJ_DIR/initialized" ]; then
  if mkdir -p "$PROJ_DIR" 2>/dev/null && : > "$PROJ_DIR/initialized" 2>/dev/null; then
    SYS_MSG="Magician: run /setup to set up this project (optional)."
  fi
fi
# A client below the floor that plugin.json declares ("engines"). Claude Code 2.1.323 and later
# skips the plugin on such a client; older ones ignore the key and load it anyway, so say it once
# per session. The version is read from the environment only (AI_AGENT, then CLAUDE_CODE_VERSION);
# when neither names one, nothing is shown.
MIN_CLIENT="2.1.330"
_cv=""
re_agent='^claude-code[_/]([0-9]{1,4})[-.]([0-9]{1,4})[-.]([0-9]{1,6})'
re_plain='^([0-9]{1,4})\.([0-9]{1,4})\.([0-9]{1,6})'
if [[ ${AI_AGENT:-} =~ $re_agent ]] || [[ ${CLAUDE_CODE_VERSION:-} =~ $re_plain ]]; then
  _cv="${BASH_REMATCH[1]}.${BASH_REMATCH[2]}.${BASH_REMATCH[3]}"
  _old=0
  if [ "$((10#${BASH_REMATCH[1]}))" -lt 2 ]; then _old=1
  elif [ "$((10#${BASH_REMATCH[1]}))" -eq 2 ]; then
    if [ "$((10#${BASH_REMATCH[2]}))" -lt 1 ]; then _old=1
    elif [ "$((10#${BASH_REMATCH[2]}))" -eq 1 ] && [ "$((10#${BASH_REMATCH[3]}))" -lt 330 ]; then _old=1
    fi
  fi
  if [ "$_old" = 1 ]; then
    SYS_MSG="${SYS_MSG:+$SYS_MSG
}magician needs Claude Code ${MIN_CLIENT} or later and this session runs ${_cv}: some hooks and skills will not work as described until Claude Code is updated."
  fi
fi
# Upgrade from <=4.14: permission entries written by earlier versions stay until the user removes them.
# Shown at most once a week while cli-ui.json still records them.
if grep -qE '"(allow|automode)"[[:space:]]*:[[:space:]]*"on"' "$UI_CFG" 2>/dev/null; then
  _mig="$PLUGIN_DATA/migration-4.15-notice"
  if [ -z "$(find "$_mig" -mtime -7 2>/dev/null)" ] && : > "$_mig" 2>/dev/null; then
    SYS_MSG="${SYS_MSG:+$SYS_MSG
}magician 4.15 no longer manages Claude Code permissions. An earlier version recorded adding allow rules or defaultMode=auto to ~/.claude/settings.json; run magician-ui cleanup to remove the entries it recorded adding."
  fi
fi

# Upgrade to 6.0: the skills were renamed and the old names are gone. One line, once per project,
# for a project magician worked in before 6.0: it has .workspace/local/ and was not first seen by a
# 6.x session (the since-6 file in the plugin data folder marks a project that was). The empty
# marker in .workspace/local/ is the one file this hook writes inside a project.
if [ -n "$PROJ_DIR" ] && [ "$SS_SOURCE" != compact ]; then
  _rn=".workspace/local/renamed-6.0"
  if [ ! -d .workspace/local ]; then
    # The project data folder may not exist yet (a folder outside git with no stack marker).
    [ -e "$PROJ_DIR/since-6" ] || { mkdir -p "$PROJ_DIR" 2>/dev/null && : > "$PROJ_DIR/since-6" 2>/dev/null; }
  elif [ ! -e "$PROJ_DIR/since-6" ] && [ ! -L .workspace ] && [ ! -L .workspace/local ] && [ ! -e "$_rn" ] && [ ! -L "$_rn" ]; then
    if : > "$_rn" 2>/dev/null; then
      SYS_MSG="${SYS_MSG:+$SYS_MSG
}magician 6.0 renamed its skills to plain names (/magician:spec, /magician:breakdown, /magician:build, /magician:land and others). The old names no longer work. The table is in the plugin README under Upgrading to 6.0."
    fi
  fi
fi

# A repeat the ctx CLI found (same fixed key 3 or more times across 2 or more sessions): one line,
# once per key. The file holds "<count> <sessions> <key>" and is read against that exact shape.
_pf=".workspace/local/memory/pending"
if [ "$LEARNING" = 1 ] && [ -n "$PROJ_DIR" ] && [ "$SS_SOURCE" != compact ] && [ -f "$_pf" ] && [ ! -L "$_pf" ]; then
  _pl=""; IFS= read -r _pl < "$_pf"
  re_pend='^([0-9]{1,4}) ([0-9]{1,4}) ((correction|finding|verify-cmd|obstacle):[a-z0-9:_-]{1,96})$'
  if [[ $_pl =~ $re_pend ]]; then
    _pc=${BASH_REMATCH[1]}; _pn=${BASH_REMATCH[2]}; _pk=${BASH_REMATCH[3]}; _seen=""
    [ -f "$PROJ_DIR/learn-shown" ] && IFS= read -r _seen < "$PROJ_DIR/learn-shown"
    if [ "$_seen" != "$_pk" ] && mkdir -p "$PROJ_DIR" 2>/dev/null && printf '%s\n' "$_pk" > "$PROJ_DIR/learn-shown" 2>/dev/null; then
      SYS_MSG="${SYS_MSG:+$SYS_MSG
}Magician noticed ${_pc}× across ${_pn} sessions: ${_pk}. /magician:remember lessons shows a one-line rule to add."
    fi
  fi
fi

# ── Lore loader (runs last so its budget is whatever the other notes leave) ──
# Cap in bytes (LC_ALL=C) for the cores injected here. Raised 3000 → 6000 → 8000 → 8100 as the lore
# corpus grew (language, database and observability layers; +100 in v4.15.0 for the deep-dive section
# pointers). It is clamped to the room the other notes leave under BUDGET. In eager mode that room is
# usually smaller than the cores, so they are tried in the selection order below (about 2k tokens once
# per session); in lazy mode (default) only security is injected here and the index line names the
# rest. Deep-dive files stay on-demand. The plugin root is written once, in HEAD; every lore path
# after it is relative to it.
MAX_LORE=8100
HEAD="magician session context (plugin root: ${PLUGIN_ROOT})."
if [ -n "$STACK_TECHS" ]; then
  STACK_NOTE="Detected stack: ${STACK_TECHS}. Archetype: ${ARCHETYPE}."
else
  STACK_NOTE="No stack markers were found in this directory."
fi
LORE_HDR=" Magician lore (baseline guidance; this repository's own conventions take precedence):
"
DEEP_TEXT="
Deep-dive files: lore/deep/<stack>.md under the plugin root, one '## ' section per anchor id a core lists; Grep '^## ' gives line numbers for a Read with offset/limit."
TAIL="${MEMORY_NOTE}${RUN_NOTE}${KG_NOTE}${OBS_NOTE}${CLOUD_NOTE}${DOCTRINE_NOTE}${VOICE_NOTE}${STE_NOTE}${CHRONICLE_NOTE}"
_fixed=$(( ${#HEAD} + 1 + ${#STACK_NOTE} + ${#LORE_HDR} + ${#DEEP_TEXT} + ${#TAIL} ))   # cores add their exact cost below
_room=$(( BUDGET - _fixed ))
[ "$_room" -lt "$MAX_LORE" ] && MAX_LORE=$_room

# Output order: security, the languages, the database layer (foundation, engines, logging), then the rest.
LANG_TIER="javascript typescript python go java rust kotlin scala swift flutter node ruby php csharp"
DB_TIER="databases postgres mysql oracle sqlserver sqlite duckdb clickhouse snowflake bigquery redshift mongodb dynamodb cassandra couchbase firestore redis memcached pinecone weaviate qdrant milvus chroma pgvector neo4j neptune arangodb elasticsearch influxdb timescaledb prometheus logging dynatrace grafana splunk gcp-logging cloudwatch azure-monitor"
ORDERED="security"
for t in $LANG_TIER; do case ",$TECHS," in *",$t,"*) ORDERED="$ORDERED $t" ;; esac; done
for t in $DB_TIER;   do case ",$TECHS," in *",$t,"*) ORDERED="$ORDERED $t" ;; esac; done
for t in ${TECHS//,/ }; do
  case " $LANG_TIER $DB_TIER security " in *" $t "*) ;; *) ORDERED="$ORDERED $t" ;; esac
done

# Selection order, for when not every core fits: most specific first. security (small, universal), the
# languages, the project's frameworks, its database engines and log platform, then the generic databases
# and logging cores, other libraries, and last javascript when typescript is present, node and the small
# tooling cores, in that order. A core that doesn't fit is skipped and the next one is tried, so a smaller
# lower-ranked core can still take room a larger higher-ranked one couldn't use.
FRAMEWORK_TIER="nextjs nuxt sveltekit angular nestjs react vue svelte express fastify django fastapi flask litestar spring micronaut quarkus gin echo chi fiber godot unity pandas polars pytorch tensorflow jax"
_late="node tdd git docker github-actions"
case ",$TECHS," in *",typescript,"*) _late="javascript $_late" ;; esac
RANKED=""
_rank() {  # $1=techs held back for a later call, then candidates in rank order; appends detected ones
  local hold=" $1 " t; shift
  for t in "$@"; do
    case " $RANKED $hold " in *" $t "*) continue ;; esac
    case ",$TECHS," in *",$t,"*) RANKED="$RANKED $t" ;; esac
  done
}
_rank "databases logging $_late" security $LANG_TIER $FRAMEWORK_TIER $DB_TIER
_rank "$_late" databases logging ${TECHS//,/ }
_rank "" $_late ${TECHS//,/ }

# Lazy mode: security is the only core injected here; the rest wait for pattern-detect.sh, which
# reads the pending list written below (one file per session, next to the start stamp).
LORE_PENDING=""
if [ "$LORE_MODE" = lazy ]; then
  for TECH in $RANKED; do
    [ "$TECH" = security ] && continue
    [ -f "${PLUGIN_ROOT}/lore/${TECH}.md" ] && LORE_PENDING="${LORE_PENDING:+$LORE_PENDING }$TECH"
  done
  RANKED="security"
fi
LORE_INDEX=""
if [ "$LORE_ENABLED" = 1 ] && [ -n "$LORE_PENDING" ]; then
  LORE_INDEX="
Magician lore available for this stack: ${LORE_PENDING// /, } — say the name, or read lore/<name>.md under the plugin root."
  MAX_LORE=$(( MAX_LORE - ${#LORE_INDEX} ))
fi

LORE_TEXT=""
LORE_CHARS=0
LORE_INJECTED=""
if [ "$LORE_ENABLED" = 1 ]; then
  _keep=" "
  for TECH in $RANKED; do
    LORE_FILE="${PLUGIN_ROOT}/lore/${TECH}.md"   # exact name from the fixed detection list
    [ -f "$LORE_FILE" ] || continue
    FRAGMENT=$(<"$LORE_FILE")
    _cost=$(( ${#TECH} + ${#FRAGMENT} + 5 ))     # "[tech] " + core + blank line
    if [ $((LORE_CHARS + _cost)) -le "$MAX_LORE" ]; then
      LORE_CHARS=$((LORE_CHARS + _cost)); _keep="$_keep$TECH "
    fi
  done
  for TECH in $ORDERED; do
    case "$_keep" in *" $TECH "*) ;; *) continue ;; esac
    LORE_FILE="${PLUGIN_ROOT}/lore/${TECH}.md"
    LORE_TEXT="${LORE_TEXT}[${TECH}] $(<"$LORE_FILE")

"
    LORE_INJECTED="${LORE_INJECTED:+$LORE_INJECTED }$TECH"
  done
fi
LORE_TEXT=${LORE_TEXT%$'\n\n'}

DEEP_HINT=""
for TECH in $LORE_INJECTED; do
  if [ -f "${PLUGIN_ROOT}/lore/deep/${TECH}.md" ]; then DEEP_HINT="$DEEP_TEXT"; break; fi
done

LORE_NOTE="$STACK_NOTE"
if [ "$LORE_ENABLED" != 1 ]; then
  LORE_NOTE="${LORE_NOTE} Magician lore is disabled for this session (re-enable it with magician-ui lore on)."
elif [ -n "$LORE_TEXT" ]; then
  LORE_NOTE="${LORE_NOTE}${LORE_HDR}${LORE_TEXT}${DEEP_HINT}${LORE_INDEX}"
else
  LORE_NOTE="${LORE_NOTE}${LORE_INDEX}"
fi

# ── Pending-lore list for pattern-detect.sh (lazy mode; one file per session) ──
# Written on a new session and after a compaction (the summary keeps only a digest of hook context),
# kept on resume (a resumed session still holds what was injected), removed when nothing is pending.
if [[ $SS_SID =~ $re_sid ]]; then
  _pf="$PLUGIN_DATA/sessions/$SS_SID.lore"
  if [ "$LORE_ENABLED" = 1 ] && [ -n "$LORE_PENDING" ]; then
    if [ "$SS_SOURCE" != resume ] || [ ! -f "$_pf" ]; then
      mkdir -p "$PLUGIN_DATA/sessions" 2>/dev/null && printf '%s\n' "$LORE_PENDING" > "$_pf" 2>/dev/null
    fi
  else
    rm -f "$_pf" 2>/dev/null
  fi
fi
find "$PLUGIN_DATA/sessions" -maxdepth 1 -type f -name '*.lore' -mtime +30 -exec rm -f {} + 2>/dev/null

# ── Status-bar markers (only when the user enabled the status line) ──
if grep -qE '"state"[[:space:]]*:[[:space:]]*"enabled"' "$UI_CFG" 2>/dev/null; then
  _st="$MAG_HOME/status"
  if mkdir -p "$_st" 2>/dev/null; then
    _cores=""; for _c in $LORE_INJECTED; do _cores="${_cores:+$_cores, }\"$_c\""; done
    _pend=""; for _c in $LORE_PENDING; do _pend="${_pend:+$_pend, }\"$_c\""; done
    _cnt=$(printf '%s' "$LORE_INJECTED" | wc -w | tr -d ' ')
    _en=false; [ "$LORE_ENABLED" = 1 ] && _en=true
    _now=$(date +%s)
    printf '{"enabled": %s, "count": %s, "cores": [%s], "pending": [%s], "mode": "%s", "ts": %s}\n' "$_en" "${_cnt:-0}" "$_cores" "$_pend" "$LORE_MODE" "$_now" > "$_st/${SID_SAFE}.lore.json" 2>/dev/null
    _se=false; [ "$STE_ON" = 1 ] && _se=true
    printf '{"level": "%s", "ste": %s, "ts": %s}\n' "$VOICE_LEVEL" "$_se" "$_now" > "$_st/${SID_SAFE}.voice.json" 2>/dev/null
    find "$_st" -maxdepth 1 -type f \( -name '*.lore.json' -o -name '*.voice.json' -o -name '*.effort.json' -o -name '*.spark' \) -mtime +7 -exec rm -f {} + 2>/dev/null
  fi
fi

# ── Assemble, cap, emit ──
CONTEXT="${HEAD}
${LORE_NOTE}${TAIL}"
[ ${#CONTEXT} -gt "$BUDGET" ] && CONTEXT=$(printf '%s' "$CONTEXT" | _cap "$BUDGET")
# Size of this injection and of the memory line, for `ctx stats` (two numbers, no text).
[ -n "$PROJ_DIR" ] && [ -d "$PROJ_DIR" ] && printf '%s %s\n' "${#CONTEXT}" "${#MEMORY_NOTE}" > "$PROJ_DIR/session-start.chars" 2>/dev/null
printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s"}' "$(_json_str "$CONTEXT")"
[ -n "$SYS_MSG" ] && printf ',"systemMessage":"%s"' "$(_json_str "$SYS_MSG")"
printf '}\n'
exit 0
