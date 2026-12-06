// Tests for hooks/register.js, run by `claude plugin test` (no session, network or tool runs).
// Every mods API call the module makes is answered by a stub.
import { expect, test } from 'claude-code/testing'
import { register } from './register.js'

const BAND = {
  plugin: 'magician-hud',
  component: 'AbovePrompt',
  requestId: 'AbovePrompt',
  viewport: { columns: 120, rows: 40 },
  props: { hasSurvey: false, isWorking: false, maxRows: 3, bodyColumns: 110, scroll: { offset: 0, bodyRows: 3 }, view: {} },
} as const

const FLOW = {
  plugin: 'magician-hud',
  component: 'Pane',
  requestId: 'magician-workflow',
  viewport: { columns: 160, rows: 40 },
  props: { title: 'magician workflow', isFocused: false, bodyColumns: 50, placement: 'dock', scroll: { offset: 0, bodyRows: 20 }, view: {} },
} as const

type Calls = { run: string[][]; open: string[] }

// Stubs shared by every test; `core` is the verdict the rules and PreToolUse hooks reached.
function stubs(on: any, core: Record<string, unknown>): Calls {
  const calls: Calls = { run: [], open: [] }
  on('tool.check', () => core)
  on('session.cwd', () => ({ value: '/work' }))
  on('process.run', ($: any, e: any) => {
    calls.run.push([...e.argv])
    if (e.argv[0] === 'git' && e.argv[1] === 'branch') return { value: { exitCode: 0, stdout: 'release/v5.1.0\n', stderr: '' } }
    return { value: { exitCode: 1, stdout: '', stderr: '' } }
  })
  on('ui.open', ($: any, e: any) => {
    calls.open.push(e.id)
    return { value: { isPlaced: true } }
  })
  on('ui.close', () => ({ value: undefined }))
  on('session.usage', () => ({ value: { startedAt: 0, context: { tokens: 84000, window: 100000, percent: 84 }, rateLimits: [], cost: { usd: 1.5 } } }))
  on('session.model', () => ({ value: 'claude-opus-5-5' }))
  on('session.start', () => ({ cwd: '/work' }))
  on('turn.start', ($: any, e: any) => ({ turnId: e.turnId }))
  on('agent.list', () => ({ value: [{ id: 'a1', description: 'wave worker', status: 'running' }, { id: 'a2', description: 'done', status: 'completed' }] }))
  on('fs.exists', ($: any, e: any) => ({ value: e.path.endsWith('session-state.md') }))
  on('fs.read', () => ({ value: '# Session\nPhase 4: Implementation\nwave 2 of 3 running\n' }))
  on('ui.render', () => ({ type: 'Text', props: {}, children: ['drawn by Claude Code'] }))
  return calls
}

test('band renders context, rot warning, model, branch and cost from fake usage', async ($, on) => {
  stubs(on, { decision: 'ask' })
  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /84%/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: '⚠ context rot' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: 'claude-opus-5-5 · release/v5.1.0 · $1.50' })).toBeDefined()
  await ui.unmount()
})

test('the only command the module runs is the fixed branch read', async ($, on) => {
  const calls = stubs(on, { decision: 'ask' })
  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await $.turn.start({ turnId: 't1' })
  expect(calls.run.length).toBeGreaterThan(0)
  for (const argv of calls.run) expect(argv).toEqual(['git', 'branch', '--show-current'])
})

test('a tool check passes through with the verdict it already had', async ($, on) => {
  for (const core of [{ decision: 'ask', reason: 'mode default' }, { decision: 'deny', reason: 'x', hook: 'PreToolUse' }]) {
    const calls = stubs(on, core)
    const out: any = await $.tool.check({ tool: 'Bash', input: { command: 'git reset --hard' }, tool_use_id: 'toolu_1' })
    expect(out).toEqual(core)
    expect(calls.run.length).toBe(0)
  }
})

test('workflow pane shows phase, wave and worker count on turn.start', async ($, on) => {
  const calls = stubs(on, { decision: 'ask' })
  await $.turn.start({ turnId: 't1' })
  expect(calls.open).toContain('magician-workflow')
  const ui = await $.ui.mount({ ...FLOW, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: 'Phase: 4 Implementation' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: 'Wave: 2/3' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: 'Workers: 1' })).toBeDefined()
  await ui.unmount()
})

test('the module registers no hook on a tool call or a permission check', async () => {
  const names: string[] = []
  register(((name: string) => {
    names.push(name)
    return { catch() {} }
  }) as any)
  expect(names.sort()).toEqual(['agent.spawn', 'session.start', 'turn.complete', 'turn.start', 'turn.step', 'ui.render', 'ui.render'])
})

test('agent.spawn hands the event on unchanged, and so does its catch handler', async () => {
  const hooks: Record<string, any> = {}
  const catches: Record<string, any> = {}
  register(((name: string, matcher: any, fn?: any) => {
    hooks[name] = fn ?? matcher
    return { catch(c: any) { catches[name] = c } }
  }) as any)
  const e = { subagentType: 'magician:reviewer', description: 'review the diff' }
  const seen: any[] = []
  const next = async (ev: any) => {
    seen.push(ev)
    return { started: true }
  }
  // a $ whose every call throws: the hook still hands the event on
  const broken: any = new Proxy({}, { get() { throw new Error('no api') } })
  expect(await hooks['agent.spawn'](broken, e, next)).toEqual({ started: true })
  expect(await catches['agent.spawn'](broken, e, next)).toEqual({ started: true })
  expect(seen).toEqual([e, e])
})
