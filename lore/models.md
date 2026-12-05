Model & effort currency — how magician skills should choose models and reasoning effort.

NEVER hardcode a model version in skill output (commit trailers, prompts, docs). Versions go stale. Use tier aliases (`opus`, `sonnet`, `haiku`, `fable`, `best`) which always resolve to the latest of that tier, or describe the capability ("the latest coding-optimal model").

Behavioral guidance for these models — what to stop telling them to do — lives in [model-behavior.md](model-behavior.md). Read it before writing or editing any skill prompt.

## Current tiers (as of 2026-12; verify, don't trust blindly)

This table is the one place in magician that names model versions. Verified on 2026-12-05 against the model-config page and the platform pricing page. Check both again before you quote a number.

| Tier | Model | Context | $/MTok in / out | Cache read / write (5 min) |
|---|---|---|---|---|
| **fable** | Fable 5.2 (`claude-fable-5-2`) | 1M | 8 / 40 | 0.20 / 10 |
| **opus** | Opus 5.5 (`claude-opus-5-5`) | 1M | 4 / 20 | 0.20 / 5 |
| **sonnet** | Sonnet 5.5 (`claude-sonnet-5-5`) | 1M | 2 / 10 | 0.10 / 2.50 |
| **haiku** | Haiku 5.5 (`claude-haiku-5-5`) | 1M (API) | 0.10 / 0.50 ≤100k; 0.50 / 2.50 above | 0.01 / 0.125 ≤100k; 0.05 / 0.625 above |

- **opus** — the default on Pro, Max, Ultra, Team, Enterprise and the API. Thinking is **always on and cannot be turned off**; Opus 5.5 at `medium` ≈ Opus 5 at `high`. Works longer autonomously and reads screenshots well. Fast mode bills $8 / $40.
- **fable** — the `fable` alias is Fable 5.2 since Claude Code 2.1.321 (Fable 5 in Claude apps gateway sessions). No Fable model is the default on any plan or provider. It costs less than Fable 5.1 did ($10 / $50), and fast mode bills $16 / $80. Its effort default is `medium` in Claude Code and `high` on the API. It delegates readily, and subagents can be a large part of what a session costs, so the delegation ceiling in [fold-first.md](fold-first.md) matters more on Fable, not less. **Escalate to Fable only after Opus 5.5 at `xhigh` has failed twice** on the same problem.
- **sonnet** — 30%+ faster than Sonnet 5, ~30% fewer tokens per task, batches tool calls aggressively; 128k max output, June 2026 knowledge cutoff; no fast mode. Thinking cannot be disabled (`between_tools` mode replaces it). **Preserved thinking ties its reasoning to the originating account** — switching accounts mid-session breaks the conversation.
- **haiku** — the documented coding subagent for search, log reading, classification, summarization and compaction. **First Haiku with an effort axis** (`low`…`max`); 1M context on the API but priced higher above 100k tokens, so keep Haiku subagents under 100k. ~75% cheaper than Haiku 4.5 on average (90% for ≤100k requests). Updated tokenizer like Sonnet/Opus 5.5: slightly more tokens per task.
- The whole 5.5 family plus Fable runs adaptive thinking; `MAX_THINKING_TOKENS=0` does not disable it there. Task tools (`TaskCreate`/`TodoWrite`) are absent on Opus 4.8, Sonnet 5, Fable and later unless `CLAUDE_CODE_ENABLE_TODO_TOOLS=1` — the plan file is the checklist.

Legacy but still selectable: Opus 5, Sonnet 5, Opus 4.8 / 4.7 / 4.6, Sonnet 4.6, Haiku 4.5.

### Aliases resolve per provider

`best` → the same model as `opus`. `fable` → Fable 5.2 (Fable 5 in Claude apps gateway sessions; on a cloud provider use the provider's model ID or pin it). `opusplan` → Opus while planning, Sonnet to execute. `sonnet[1m]` / `opus[1m]` have no effect on models that already have a 1M window.

Alias resolution is **provider-dependent** (model-config, 2026-12-05). `opus` is Opus 5.5 everywhere. `sonnet` and `haiku` differ:

| Provider | `sonnet` | `haiku` |
|---|---|---|
| Anthropic API | Sonnet 5.5 | Haiku 5.5 |
| Google Cloud Agent Platform, Microsoft Foundry, Claude Models on Google Cloud | Sonnet 5.5 | Haiku 4.5 |
| Mantle alone | Sonnet 5 | Haiku 4.5 |
| Claude Platform on AWS | Sonnet 4.6 | Haiku 4.5 |
| Amazon Bedrock | Sonnet 4.5 | Haiku 4.5 |

Foundry's default model is Sonnet 5.5; every other provider defaults to Opus 5.5. Pin a model with `ANTHROPIC_DEFAULT_{OPUS,SONNET,HAIKU,FABLE}_MODEL`. So: don't assume `sonnet` means Sonnet 5.5 — check the session's actual model before claiming a capability that depends on it.

## Effort (`/effort`) — support differs by model

Effort is a behavioral signal across **all** output tokens (thinking, prose, tool calls), not a token budget.

| Level | Supported on | Default |
|---|---|---|
| `low` / `medium` / `high` / `xhigh` / `max` | Fable, Opus 5.5, Sonnet 5.5, Haiku 5.5, Opus 5, Sonnet 5, Opus 4.8, Opus 4.7 | `medium` on Fable 5.2 and the 5.5 family; `xhigh` on Opus 4.7; `high` elsewhere |
| `low` / `medium` / `high` / `max` (no `xhigh`) | Opus 4.6, Sonnet 4.6 | `high` |

Precedence: `CLAUDE_CODE_EFFORT_LEVEL` / `--effort` / `/effort` > `modelSettings` per model or `effortLevel` > model default. A skill's or subagent's `effort:` frontmatter overrides the session level but never the env var; `maxEffortLevel` (any plan; lowest cap wins) caps everything. `max` is session-only. `CLAUDE_CODE_SUBAGENT_EFFORT` (2.1.316) and `CLAUDE_CODE_SUBAGENT_MODEL` set subagent defaults — frontmatter wins; magician only **suggests** them (see [autonomy.md](autonomy.md)).

### Name the intent, not the level

Skills ask for a **capability intent** and let this table resolve it:

- **`deep`** — `xhigh`. Migrations, whole-repo refactors, deep root-cause hunts, sprawling reviews. Mention `max` only as an opt-in for frontier problems with evals showing headroom: Sonnet 5.5 at `max` over-invoked Claude Code's code-review skill, spawned many subagents and timed out.
- **`standard`** — `high`. Where verification and edge cases matter: brownfield bug fixes, review, security (Terminal-Bench 3.0: effort lifts security pass rates 64→87%). Higher effort fixes missed edge cases, not a wrong approach.
- **`cheap`** — `low` for interactive sketching and mechanical single-file work, `medium` for routine feature and bugfix work.
- Every current tier, Haiku 5.5 included, has the effort axis; only the 4.5 generation lacks it — say so instead of suggesting a level there.

The recommended loop is **spec at high, implement and iterate at low/medium, verify and test at high** — not one level held for the whole run. On low/medium turns add the verification paragraph from [verification.md](verification.md). `ultrathink` anywhere in a prompt asks for deeper reasoning on **that one turn**, and typed at the prompt it also raises the turn to `xhigh` (2.1.311; `CLAUDE_CODE_DISABLE_ULTRATHINK=1` turns the keyword off), without changing the session level. Other phrases ("think hard") are ordinary text.

### Effort and the prompt cache

Each model has its own cache, and so does each effort level — **except the 5.5 family and current Fable on an API key or subscription, where an effort change keeps the cache**. On Bedrock, Vertex, the Claude apps gateway, HIPAA accounts or with `CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS` it still invalidates — hold one level for the run there. A model switch, compaction, the first fast-mode turn and an automatic safety fallback all invalidate too.

### Prompt cache rules

A cache write costs 1.25x the input price. A cache read costs 0.1x of it or less (the tier table above has the exact prices). A prefix that changes is written again at 1.25x on every turn, so keep the prefix stable:

1. **Static first.** Put instructions, lore and reference text at the start of a prompt, and keep their order the same on every call.
2. **Updates as messages.** Send new facts as a new message. Do not edit the system prompt or an earlier turn.
3. **One model per cache.** Do not switch models in the middle of a cached run. Each model has its own cache, so a switch writes the whole prefix again.
4. **A stable tool list.** Keep the same tool definitions in the same order for the whole run. Load extra tools as deferred tools (ToolSearch), not by changing the list.
5. **Volatile last.** Put dates, commit SHAs, timestamps and counters at the end of the prompt, after the static text.

Spawn prompts follow the same order ([subagent-context.md](subagent-context.md#rule-order-a-spawn-prompt-for-the-cache)).

### `ultracode` is a Claude Code setting, not an API effort level

`/effort ultracode on` sends `xhigh` to the model *and* has Claude orchestrate dynamic workflows for substantive tasks. The status bar reports it as `xhigh` unless magician's own mode marker is set.

## Fast mode

On Fable 5.2, Opus 5.5 and Opus 5 (research preview on Opus 5): up to 2.5x faster at about 2x the price, billed to usage credits on subscriptions; `/fast on|off`. Not on Sonnet 5.5, and provider support differs, so check the fast-mode page before you offer it. Fast mode on Opus 4.8 ended on 2026-11-30.

## Deprecations to honor

Fast mode on Opus 4.8 ended on 2026-11-30; standalone Claude Design closes **2026-12-14** (say "`/design` artboards", never "Claude Design"); Task tools need `CLAUDE_CODE_ENABLE_TODO_TOOLS=1` on current models; `/ultraplan` and the `ultraplan` keyword are removed — nothing in magician may reference them; Managed Agents `coordinator` → `multiagent_20261001`; MCP session ids, Roots, Sampling and Logging are deprecated. API-level removals (`thinking: disabled`, forced `tool_choice`, history edits) and the full table: [llm-sdks.md](llm-sdks.md) → `lore/deep/llm-sdks.md#deprecations`.

## Safety classifiers change which model you end up on

The Fable models, Opus 5.5, Opus 5 and Sonnet 5.5 run safety classifiers, most often for cybersecurity and biology. When one flags a request, Claude Code re-runs it on a fallback model and **the session continues there**: the Fable models and Opus 5.5 go to Opus 5 on a biology flag and to Opus 4.8 on a cybersecurity flag; Opus 5 goes to Opus 4.8 and Sonnet 5.5 to Sonnet 5 on a cybersecurity flag, and a biology flag on those two ends in a refusal. The switch invalidates the prompt cache. This is not a fallback model chain (`--fallback-model`), which covers availability errors and lasts one turn.

**No hook can hold this switch.** PreModelSwitch runs only for a switch that a person or a client requested; an automatic fallback reaches PostModelSwitch alone, with `source: "auto"`. magician's PostModelSwitch hook then tells the session that the model changed on its own and records the switch in `.workspace/local/model-switches.log`. A review or scan that was running states the switch in its report.

Make it visible or stop it: `switchModelsOnFlag: false` asks before switching; `CLAUDE_CODE_DISABLE_REFUSAL_FALLBACK=1` (2.1.312) disables the automatic switch; on Bedrock, Agent Platform and Foundry the fallback needs `ANTHROPIC_DEFAULT_OPUS_MODEL` set or it does not switch; `/feedback` reports a wrong flag. Security skills print the active model at start and end so a mid-run switch is visible — see [security.md](security.md).

## Value profile — models differ in *behavior*, not just capability

Anthropic's research on Claude's values across models & languages found the values a model expresses — how cautious vs. accommodating, how rigorous vs. warm, how candid about uncertainty — shift by **model version** in ways not deliberately chosen: frontier tiers push back more, flag risks unprompted and go deeper; lighter tiers lean warmer, more deferential, briefer. So model choice affects *tone and judgment*:

- **Critique / review / security / debugging** ([critique](../skills/critique/SKILL.md), [scrutinize](../skills/scrutinize/SKILL.md), [security-scan](../skills/security-scan/SKILL.md), [diagnose](../skills/diagnose/SKILL.md)) want the **cautious + candid + thorough** profile — the top tier (`opus`) at `high` for the correctness and security lenses; Haiku 5.5 at `high` is fine for the narrower simplification and test-coverage lenses, with an eval guarding against softened findings.
- **Ideation / design dialogue** ([spec](../skills/spec/SKILL.md)) tolerates the warmer, briefer profiles.
- **Re-verify posture after a model bump.** Don't assume a newer model is a drop-in on *behavior*; do not hardcode the research's per-version numbers. (anthropic.com/research/claude-values-models-languages.)
- **Trust is per task type.** A model that runs reviews clean has not earned trust for deploys. After a model switch, retest the last task type that ran clean before an unattended run relies on it (the PostModelSwitch hook says so). `/remember consolidate` prints clean and blocked runs per agent.

## Currency rule (history/planning/orchestration skills)

When a skill picks a model or spawns subagents and the session is on an older model than the latest available for the task, **suggest the upgrade** ("You're on an older model — Opus 5.5 would handle this better. Switch with `/model`?") and let the user decide. Never switch silently. For spawned subagents, choose the tier that fits the subtask — `haiku` for narrow search/summarize/classify work, `sonnet` for well-scoped implementation, `opus` as the lead and for review — rather than always inheriting.

Sources: code.claude.com/docs/en/{model-config,hooks,prompt-caching,fast-mode,sub-agents,changelog} (2.1.296–2.1.337) · platform.claude.com/docs/en/about-claude/pricing · platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2 · anthropic.com/claude-{opus,sonnet,haiku}-5-5 · claude.dev/blog/{spending-your-effort,what-a-task-costs-on-opus-5-5,building-with-claude-sonnet-5-5,getting-the-most-out-of-opus-5-5}.
