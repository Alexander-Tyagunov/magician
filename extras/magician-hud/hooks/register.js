// magician-hud (experimental): a status band above the prompt and a workflow pane. An optional
// plugin of its own; the magician core plugin loads no mod. Claude Code mods are a research
// preview (see this plugin's README), so the events and methods used here can change.
//
// Opt-in is by install: there is no environment switch. Uninstall or disable the plugin to stop it.
//
// The module only observes and draws. Every hook hands its event on unchanged with next(e); none
// answers for a tool call, a permission check or a subagent start, and the hook on agent.spawn has
// a catch handler that hands the event on too, so a failure here can never stop a subagent.
// It runs one fixed read-only command (`git branch --show-current`), reads one file
// (.workspace/local/session-state.md in the project), and makes no network request.
//
// Removed in 5.1: the blast-radius confirm. The core plugin's own PreToolUse hook now asks the
// person directly (permissionDecision "ask"), in every surface, with no mod.

export const ROT_WARN = 80 // tools/magician-statusline _rot(): warning glyph from 80 %
export const ROT_SEVERE = 92 // and the red glyph from 92 %
const BAND_YELLOW = 70 // _band_color(): yellow from 70 %, red from 90 %
const BAND_RED = 90
const STATE_FILE = '.workspace/local/session-state.md'
const FLOW_PANE = 'magician-workflow'
const GIT_TIMEOUT_MS = 2000

// ---- module state (resets on reload; nothing here is persisted) ----
const band = { pct: undefined, model: '', effort: '', branch: '', cost: undefined }
const flow = { phase: '', wave: '', workers: 0, spawned: [] }

// ---- pure helpers (exported for the tests) ----
export function bar(pct, width = 10) {
  const p = Math.max(0, Math.min(100, Math.round(pct)))
  const fill = Math.round((width * p) / 100)
  return '█'.repeat(fill) + '░'.repeat(width - fill)
}

export function rotWarning(pct) {
  if (typeof pct !== 'number') return ''
  if (pct >= ROT_SEVERE) return '🔴 context rot'
  if (pct >= ROT_WARN) return '⚠ context rot'
  return ''
}

export function bandColor(pct) {
  if (typeof pct !== 'number') return 'gray'
  if (pct >= BAND_RED) return 'red'
  if (pct >= BAND_YELLOW) return 'yellow'
  return 'green'
}

export function bandSegments(s) {
  const out = []
  if (typeof s.pct === 'number') {
    const pct = Math.round(s.pct)
    out.push({ text: '[' + bar(pct) + '] ' + pct + '%', color: bandColor(pct) })
    const rot = rotWarning(pct)
    if (rot) out.push({ text: rot, color: pct >= ROT_SEVERE ? 'red' : 'yellow' })
  }
  if (s.effort) out.push({ text: '🧠 ' + s.effort, color: 'cyan' })
  const meta = []
  if (s.model) meta.push(s.model)
  if (s.branch) meta.push(s.branch)
  if (typeof s.cost === 'number' && s.cost > 0) meta.push('$' + s.cost.toFixed(2))
  if (meta.length) out.push({ text: meta.join(' · '), dim: true })
  return out
}

// Phase and wave from the free-form session-state notes /manifest, /orchestrate and /weave keep.
export function parseSessionState(text) {
  const found = { phase: '', wave: '' }
  if (typeof text !== 'string') return found
  const phases = [...text.matchAll(/\bphase\s*[:#]?\s*(\d+)(?:\s*[:\-–—]\s*([^\n|·]{1,40}))?/gi)]
  if (phases.length) {
    const m = phases[phases.length - 1]
    found.phase = m[1] + (m[2] ? ' ' + m[2].trim() : '')
  }
  const waves = [...text.matchAll(/\bwave\s*[:#]?\s*(\d+)(?:\s*(?:\/|of)\s*(\d+))?/gi)]
  if (waves.length) {
    const m = waves[waves.length - 1]
    found.wave = m[1] + (m[2] ? '/' + m[2] : '')
  }
  return found
}

// One line for the workflow pane's list of recent workers. The text comes from the session, so it
// is cut short and stripped of control characters before it is drawn.
export function spawnLabel(e) {
  const kind = typeof e.subagentType === 'string' && e.subagentType ? e.subagentType : 'agent'
  const what = typeof e.description === 'string' && e.description ? ': ' + e.description : ''
  return (kind + what).replace(/[\u0000-\u001f\u007f​-‏‪-‮⁦-⁩]/g, ' ').slice(0, 80)
}

// ---- helpers that call the mods API (top-level functions, so validate traces their calls) ----
async function refreshBand($) {
  try {
    const u = await $.session.usage()
    band.pct = u && u.context ? u.context.percent : undefined
    band.cost = u && u.cost ? u.cost.usd : undefined
  } catch {}
  try {
    band.model = await $.session.model()
  } catch {}
  try {
    const r = await $.process.run(['git', 'branch', '--show-current'], { timeoutMs: GIT_TIMEOUT_MS })
    band.branch = r.exitCode === 0 ? (r.stdout || '').trim().slice(0, 60) : ''
  } catch {
    band.branch = ''
  }
  $.ui.invalidate('ui.render')
}

async function refreshFlow($) {
  try {
    if (await $.fs.exists(STATE_FILE)) {
      const found = parseSessionState(await $.fs.read(STATE_FILE))
      flow.phase = found.phase
      flow.wave = found.wave
    } else {
      flow.phase = ''
      flow.wave = ''
    }
  } catch {}
  try {
    const agents = await $.agent.list()
    flow.workers = (agents || []).filter((a) => ['pending', 'running', 'waiting'].includes(a.status)).length
  } catch {}
  if (flow.phase || flow.wave || flow.workers > 0) {
    try {
      await $.ui.open({ id: FLOW_PANE, title: 'magician workflow' })
    } catch {}
  }
  $.ui.invalidate('ui.render')
}

// ---- the hooks: each one observes or draws, then hands the event on unchanged ----
export function register(on) {
  on('session.start', async ($, e, next) => {
    await refreshBand($)
    return next(e)
  })

  // Effort and model of the main loop's requests, read as they pass; the step is never changed.
  on('turn.step', async function* ($, e, next) {
    if (!e.agentId) {
      if (e.effort !== undefined) band.effort = String(e.effort)
      if (e.model) band.model = e.model
    }
    return yield* next(e)
  })

  on('turn.complete', async ($, e, next) => {
    await refreshBand($)
    return next(e)
  })

  // The status band above the prompt. Read-only: it only draws.
  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const segs = bandSegments(band)
    if (!segs.length) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    const children = []
    for (const s of segs) children.push(Text(s.dim ? { dimColor: true, children: [s.text] } : { color: s.color, children: [s.text] }))
    const line = Box({ key: 'magician-band', flexDirection: 'row', columnGap: 1, children })
    const theirs = await next(e)
    return theirs ? Box({ flexDirection: 'column', children: [theirs, line] }) : line
  })

  // The workflow pane, refreshed as turns start and workers spawn. Observes only.
  on('turn.start', async ($, e, next) => {
    await refreshFlow($)
    return next(e)
  })

  // A subagent start is only counted. The event goes on exactly as it came, and if anything in
  // this hook fails, the catch handler hands it on as well: the HUD never refuses a subagent.
  on('agent.spawn', async ($, e, next) => {
    try {
      if (!e.resume) {
        flow.spawned = [...flow.spawned, spawnLabel(e)].slice(-3)
        await refreshFlow($)
      }
    } catch {}
    return next(e)
  }).catch(async ($, e, next) => next(e))

  on('ui.render', { component: 'Pane' }, async ($, e, next) => {
    if (e.requestId !== FLOW_PANE) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    const rows = []
    rows.push(Text({ children: ['Phase: ' + (flow.phase || '-')] }))
    rows.push(Text({ children: ['Wave: ' + (flow.wave || '-')] }))
    rows.push(Text({ children: ['Workers: ' + flow.workers] }))
    for (const s of flow.spawned) rows.push(Text({ dimColor: true, children: ['· ' + s] }))
    return Box({ flexDirection: 'column', children: rows })
  })
}
