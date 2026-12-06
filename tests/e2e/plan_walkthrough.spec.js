#!/usr/bin/env node
// tests/e2e/plan_walkthrough.spec.js — local-only Playwright pass over the plan walkthrough page.
// NOT part of scripts/gate.sh or CI (needs a browser and Node). Run: node tests/e2e/plan_walkthrough.spec.js
//
// Part 1 (static page, file://): keyboard contract, review marks, chat-line fallback.
// Part 3 (artifact transport): the same page with --transport artifact and a mock `window.claude.use("db")`
//   (the real capability only exists inside the Artifact host): events land in the `events` collection,
//   state/current and plan/current snapshots drive the revising ring and the v2 hot-swap, an
//   invalid_argument write turns the controls read-only, and a null capability falls back to static.
// Parts 2b–2d (live page): a click after an answer in the terminal (409); an answer in the terminal
//   shown with no click; the approve buttons and their choices, and a re-plan in the same folder.
// Part 2 (live page): starts tools/companion/vc-start.sh --plan when it exists and node is present,
//   opens the served page, posts a change request from the toolbar, writes a plan.json + state.json
//   revision into the plan dir exactly as the /breakdown skill would, asserts the card hot-swaps with
//   the v2 badge and the "what changed" panel, approves the plan, and asserts plan.approved landed in
//   events.jsonl. Skipped with a message when the companion or node is missing.
'use strict';
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync, spawnSync } = require('child_process');
const { chromium } = require('playwright');

const ROOT = path.resolve(__dirname, '..', '..');
const TOOL = path.join(ROOT, 'tools', 'plan-render');
const FIXTURE = path.join(ROOT, 'tests', 'claude', 'fixtures', 'plans', 'valid.json');
const VC_START = path.join(ROOT, 'tools', 'companion', 'vc-start.sh');
const VC_STOP = path.join(ROOT, 'tools', 'companion', 'vc-stop.sh');

let passed = 0, failed = 0;
function check(name, ok, extra) { if (ok) { passed++; console.log('  ok   ' + name); } else { failed++; console.log('  FAIL ' + name + (extra ? ' — ' + extra : '')); } }
async function waitFor(fn, ms = 8000, step = 100) { const t0 = Date.now(); for (;;) { const v = await fn(); if (v) return v; if (Date.now() - t0 > ms) return null; await new Promise(r => setTimeout(r, step)); } }

async function staticPass(browser, tmp) {
  console.log('Part 1 — static page (file://)');
  const html = path.join(tmp, 'static.html');
  execFileSync('python3', [TOOL, 'html', FIXTURE, '-o', html]);
  const page = await browser.newPage();
  const errors = []; page.on('pageerror', e => errors.push(e.message)); page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  await page.goto('file://' + html);
  check('transport resolves to static', (await page.evaluate(() => window.__magicianPage.link())) === 'static');
  check('step 0 is the context', (await page.textContent('#progress')).startsWith('Step 0 / 12'));
  check('step table: one row per step', (await page.$$('#steprows tr')).length === 12);
  check('the overview row is selected at load', (await page.getAttribute('#steptable tr[data-i="0"]', 'aria-selected')) === 'true');
  check('default view: no transport, no timeline', !(await page.isVisible('#play')) && !(await page.isVisible('#timeline')) && (await page.isVisible('#present')));
  await page.keyboard.press('ArrowRight');
  check('→ moves to T1', (await page.textContent('#progress')).includes('T1'));
  check('the T1 row is the selected one', JSON.stringify(await page.$$eval('#steptable tr[aria-selected="true"]', r => r.map(x => x.dataset.step))) === '["T1"]');
  await page.keyboard.press('j'); await page.keyboard.press('j'); await page.keyboard.press('k');
  check('J and K move the selection', (await page.textContent('#progress')).includes('T2'));
  await page.keyboard.press('k');
  await page.keyboard.press('ArrowRight'); await page.keyboard.press('ArrowLeft');
  check('← moves back', (await page.textContent('#progress')).includes('Step 1 /'));
  check('card not busy', (await page.getAttribute('#detail', 'aria-busy')) === 'false');
  await page.keyboard.press('a');
  check('A approves the step (tally)', (await page.textContent('#tally')).includes('1 approved'));
  check('the table row shows the mark', (await page.textContent('#steprows tr[data-step="T1"] td:nth-child(6)')) === 'approved');
  check('approve button pressed state', (await page.getAttribute('[data-act="approve"]', 'aria-pressed')) === 'true');
  await page.keyboard.press('c');
  check('C opens the change sheet', await page.isVisible('#sheet'));
  check('sheet explains the static fallback', (await page.textContent('#sheet-text')).includes('static'));
  await page.fill('#cr', 'use a managed Redis instead of self-hosted');
  await page.keyboard.press('Enter');
  check('Enter sends; sheet closes', !(await page.isVisible('#sheet')));
  // the chat line is written when the browser refuses the clipboard, which is asynchronous: wait for it
  await waitFor(() => page.$$eval('#helperlog .msg', els => els.some(e => e.textContent.includes('T1: use a managed Redis'))), 3000);
  const log = await page.$$eval('#helperlog .msg', els => els.map(e => e.textContent));
  check('helper transcript holds the request', log.some(t => t.includes('[T1] use a managed Redis')), JSON.stringify(log.slice(-3)));
  check('chat line composed (T1: …)', log.some(t => t.includes('T1: use a managed Redis')), JSON.stringify(log.slice(-3)));
  check('step is NOT marked revising on a static page', !(await page.textContent('#tally')).includes('revising'));
  // mouse checks come after the clipboard-refusal checks above: a click gives the page user activation
  await page.click('#steprows tr[data-step="T5"]');
  check('a click on a row selects it and shows its detail', (await page.textContent('#detailbody .stepmeta')).startsWith('T5,') && (await page.getAttribute('#steprows tr[data-step="T5"]', 'aria-selected')) === 'true');
  await page.keyboard.press('ArrowUp');
  check('Up moves in the table', (await page.textContent('#progress')).includes('T4'));
  await page.click('#steprows tr[data-step="T1"]');
  await page.evaluate(() => document.activeElement.blur());
  await page.keyboard.press('h');
  check('H opens the helper', !(await page.getAttribute('#helper', 'hidden')));
  check('helper status says static', (await page.textContent('#helperstatus')).startsWith('Static'));
  await page.keyboard.press('Escape');
  check('Esc closes the helper and moves focus to its button', (await page.evaluate(() => document.activeElement.id)) === 'helperbtn');
  await page.evaluate(() => document.activeElement.blur());
  await page.keyboard.press('?');
  check('? opens keyboard help', (await page.getAttribute('#help', 'open')) !== null);
  await page.click('#showmd');
  check('plan document dialog opens with Task headings', (await page.$$('#mdbody h3')).length === 12);
  await page.keyboard.press('Escape');
  check('Esc closes the dialog', !(await page.isVisible('#mddlg')));
  check('Esc returns focus to the opener', (await page.evaluate(() => document.activeElement.id)) === 'showmd');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.evaluate(() => document.activeElement.blur());
  await page.keyboard.press(' ');
  check('Space plays', (await page.getAttribute('#play', 'aria-pressed')) === 'true');
  check('Space opened Present mode: transport and timeline visible, table hidden', (await page.isVisible('#play')) && (await page.isVisible('#timeline')) && !(await page.isVisible('#steptable')));
  await page.keyboard.press(' ');
  check('Space pauses', (await page.getAttribute('#play', 'aria-pressed')) === 'false');
  await page.keyboard.press('Escape');
  check('Esc leaves Present mode', (await page.isVisible('#steptable')) && !(await page.isVisible('#play')) && (await page.getAttribute('#present', 'aria-pressed')) === 'false');
  await page.click('#present'); await page.click('#play');
  check('Present button, then #play by click', (await page.getAttribute('#play', 'aria-pressed')) === 'true');
  await page.click('#present');
  check('Close presentation stops Play', (await page.getAttribute('#play', 'aria-pressed')) === 'false' && (await page.textContent('#present')) === 'Present');
  // tab order: skip link first (fresh document position)
  await page.reload();
  await page.keyboard.press('Tab');
  check('skip link is first in the tab order', (await page.evaluate(() => document.activeElement.className)) === 'skip');
  check('no page errors', errors.length === 0, errors.join(' | '));
  await page.close();
}

async function livePass(browser, tmp) {
  console.log('Part 2 — live page (companion server)');
  if (!fs.existsSync(VC_START)) { console.log('  skip: tools/companion/vc-start.sh not present'); return; }
  if (spawnSync('node', ['--version']).status !== 0) { console.log('  skip: node not present'); return; }
  const planDir = path.join(tmp, 'plans', '2026-11-01-e2e');
  fs.mkdirSync(planDir, { recursive: true });
  fs.copyFileSync(FIXTURE, path.join(planDir, 'plan.json'));
  execFileSync('python3', [TOOL, 'all', path.join(planDir, 'plan.json')], { cwd: planDir });
  let info;
  try { info = JSON.parse(execFileSync('bash', [VC_START, planDir, 'e2e', '--plan'], { encoding: 'utf8' })); }
  catch (e) { console.log('  skip: companion did not start — ' + (e.stderr || e.message)); return; }
  console.log('  companion: ' + info.plan_url);
  const stateFile = info.state_file, eventsFile = info.events_file;
  try {
    const page = await browser.newPage();
    const errors = []; page.on('pageerror', e => errors.push(e.message)); page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
    await page.goto(info.plan_url);
    check('__MAGICIAN_LIVE injected', await page.evaluate(() => !!window.__MAGICIAN_LIVE && typeof window.__MAGICIAN_LIVE.base === 'string'));
    check('transport resolves to local', (await page.evaluate(() => window.__magicianPage.link())) === 'local');
    check('footer says live', (await page.textContent('#modenote')).startsWith('Live'));
    // go to T3 and request a change from the toolbar
    for (let i = 0; i < 3; i++) await page.keyboard.press('ArrowRight');
    check('on T3', (await page.textContent('#progress')).includes('T3'));
    await page.click('[data-act="change"]');
    check('sheet says Claude will revise', (await page.textContent('#sheet-text')).includes('Claude will revise this step'));
    await page.fill('#cr', 'split the renderer into md and html modules');
    await page.click('#sheet-ok');
    check('revising ring shown', await waitFor(() => page.$('.revising')));
    check('card aria-busy', (await page.getAttribute('#detail', 'aria-busy')) === 'true');
    check('elapsed counter present', /^\d\d:\d\d$/.test(await page.textContent('#elapsed')));
    check('✎ / ✏ disabled while revising', await page.isDisabled('[data-act="change"]') && await page.isDisabled('[data-act="edit"]'));
    const landed = await waitFor(() => fs.existsSync(eventsFile) && fs.readFileSync(eventsFile, 'utf8').includes('"step.change_request"'));
    check('step.change_request appended to events.jsonl', !!landed);
    const line = landed ? JSON.parse(fs.readFileSync(eventsFile, 'utf8').trim().split('\n').find(l => l.includes('step.change_request'))) : {};
    check('event carries step, text, v', line.step === 'T3' && /managed|split/.test(line.text) && line.v === 1, JSON.stringify(line));
    // the skill: write state.revising, then a v2 plan + state
    fs.writeFileSync(stateFile, JSON.stringify({ version: 1, status: 'in_review', revising: { step: 'T3', started_at: new Date().toISOString() }, changed: [], hint: '', notice: '', messages: [{ ts: new Date().toISOString(), text: 'Revising T3 as asked.' }], steps: {} }));
    check('state.messages shows in the transcript', await waitFor(() => page.$$eval('#helperlog .msg', els => els.some(e => e.textContent.includes('Revising T3 as asked.')))));
    const plan = JSON.parse(fs.readFileSync(path.join(planDir, 'plan.json'), 'utf8'));
    plan.version = 2;
    const t3 = plan.steps.find(s => s.id === 'T3');
    t3.intent = 'REVISED: the Markdown renderer and the HTML renderer are separate modules with one shared loader.';
    t3.files.create.push('tools/plan-render-md');
    t3.review.status = 'changed';
    t3.history = [{ v: 2, changed: ['files.create', 'intent'], summary: 'split renderer per reviewer request' }];
    fs.writeFileSync(path.join(planDir, 'plan.json'), JSON.stringify(plan, null, 1));
    execFileSync('python3', [TOOL, 'all', path.join(planDir, 'plan.json')], { cwd: planDir });
    fs.writeFileSync(stateFile, JSON.stringify({ version: 2, status: 'in_review', revising: null, changed: ['T3'], hint: 'T3 is revised — review it again', notice: '', messages: [{ ts: new Date().toISOString(), text: 'Revising T3 as asked.' }, { ts: new Date().toISOString(), text: 'Done: T3 split into two modules (v2).' }], steps: { T3: { review: 'changed' } } }));
    check('page moves to v2', await waitFor(() => page.evaluate(() => window.__magicianPage.version() === 2), 15000));
    check('v2 badge on the card', await waitFor(() => page.$('[data-badge="version"]')));
    check('badge reads v2', (await page.textContent('[data-badge="version"]')) === 'v2');
    check('card shows the revised intent', (await page.textContent('#detailbody')).includes('REVISED: the Markdown renderer'));
    check('step marked changed (re-review)', (await page.textContent('#detailbody')).includes('changed, review again'));
    check('revising ring gone', !(await page.$('.revising')) && (await page.getAttribute('#detail', 'aria-busy')) === 'false');
    const changed = await page.$('.whatchanged');
    check('"what changed" panel rendered', !!changed);
    const fields = changed ? await page.$$eval('.whatchanged th[scope="row"]', ths => ths.map(t => t.textContent)) : [];
    check('diff lists files.create and intent in plan-render diff order', JSON.stringify(fields) === JSON.stringify(['files.create', 'intent']), JSON.stringify(fields));
    check('hint shown in the transcript', await page.$$eval('#helperlog .msg', els => els.some(e => e.textContent.includes('T3 is revised — review it again'))));
    check('plan.revised line from Claude', await page.$$eval('#helperlog .msg', els => els.some(e => e.textContent.includes('Plan v2 landed — changed: T3'))));
    check('✎ enabled again', !(await page.isDisabled('[data-act="change"]')));
    // approve everything from the header
    await page.click('#approveplan');
    check('confirm sheet lists unreviewed steps', (await page.textContent('#sheet-text')).includes('are not reviewed yet'));
    await page.click('#sheet-ok');
    const approved = await waitFor(() => fs.readFileSync(eventsFile, 'utf8').includes('"plan.approved"'));
    check('plan.approved landed in events.jsonl', !!approved);
    const ap = approved ? JSON.parse(fs.readFileSync(eventsFile, 'utf8').trim().split('\n').find(l => l.includes('plan.approved'))) : {};
    check('plan.approved carries v2 and the per-step map', ap.v === 2 && ap.steps && Object.keys(ap.steps).length === 12 && ap.steps.T3 === 'approved', JSON.stringify(ap).slice(0, 200));
    check('header shows approved', (await page.textContent('#planstatus')) === 'approved');
    check('status line: Sent to Claude. If the session stays idle, reply in the terminal.', await waitFor(async () => (await page.textContent('#sendnote')) === 'Sent to Claude. If the session stays idle, reply in the terminal.'));
    check('step buttons are disabled once the plan is answered', await waitFor(() => page.isDisabled('[data-act="approve"]')) && await page.isDisabled('[data-act="change"]') && await page.isDisabled('#approveplan'));
    const sent = fs.readFileSync(eventsFile, 'utf8');
    check('the nonce is sent and never stored', !sent.includes('"nonce"') && typeof (await page.evaluate(() => window.__MAGICIAN_LIVE.nonce)) === 'string');
    check('no page errors', errors.length === 0, errors.join(' | '));
    console.log('  events.jsonl types: ' + fs.readFileSync(eventsFile, 'utf8').trim().split('\n').map(l => JSON.parse(l).type).join(', '));
    await page.close();
  } finally {
    try { execFileSync('bash', [VC_STOP, planDir], { stdio: 'ignore' }); } catch (_) { try { process.kill(info.pid); } catch (__) {} }
  }
}

// A plan answered in the terminal first: the click on the page gets 409 and says where the answer came from.
async function answeredPass(browser, tmp) {
  console.log('Part 2b — live page, answered in the terminal first');
  const WAIT = path.join(ROOT, 'tools', 'companion', 'wait-event');
  if (!fs.existsSync(VC_START) || !fs.existsSync(WAIT)) { console.log('  skip: companion or wait-event not present'); return; }
  if (spawnSync('node', ['--version']).status !== 0) { console.log('  skip: node not present'); return; }
  const planDir = path.join(tmp, 'plans', '2026-12-05-answered');
  fs.mkdirSync(planDir, { recursive: true });
  fs.copyFileSync(FIXTURE, path.join(planDir, 'plan.json'));
  execFileSync('python3', [TOOL, 'all', path.join(planDir, 'plan.json')], { cwd: planDir });
  let info;
  try { info = JSON.parse(execFileSync('bash', [VC_START, planDir, 'e2e2', '--plan'], { encoding: 'utf8' })); }
  catch (e) { console.log('  skip: companion did not start — ' + (e.stderr || e.message)); return; }
  try {
    const page = await browser.newPage();
    // This part is the click that loses the race: the page must not have heard of the answer yet,
    // so its two ways of hearing (the stream and the state poll) are cut. Part 2c is the other case.
    await page.route('**/events-stream', route => route.abort());
    await page.route('**/plan/state', route => route.abort());
    await page.goto(info.plan_url);
    check('transport resolves to local', (await page.evaluate(() => window.__magicianPage.link())) === 'local');
    const r = spawnSync('node', [WAIT, 'resolve', path.dirname(info.state_file), '--gate', 'plan', '--choice', 'approve'], { encoding: 'utf8' });
    check('wait-event resolve answers the plan gate', r.status === 0, (r.stdout || '') + (r.stderr || ''));
    await page.click('#approveplan');
    if (await page.isVisible('#sheet')) await page.click('#sheet-ok');
    check('409: Already answered in the terminal', await waitFor(async () => (await page.textContent('#sendnote')) === 'Already answered in the terminal'), await page.textContent('#sendnote'));
    await page.keyboard.press('ArrowRight');
    check('review controls are disabled', await page.isDisabled('[data-act="approve"]') && await page.isDisabled('[data-act="change"]') && await page.isDisabled('[data-act="edit"]') && await page.isDisabled('#approveplan') && await page.isDisabled('#helpersend'));
    check('no plan.approved from the page in events.jsonl', !fs.existsSync(info.events_file) || !fs.readFileSync(info.events_file, 'utf8').includes('"plan.approved"'));
    await page.close();
  } finally {
    try { execFileSync('bash', [VC_STOP, planDir], { stdio: 'ignore' }); } catch (_) { try { process.kill(info.pid); } catch (__) {} }
  }
}

// An answer typed in the terminal reaches the open page by itself (A14): no click, then a reload.
async function terminalPass(browser, tmp) {
  console.log('Part 2c — live page, answered in the terminal, no click');
  const WAIT = path.join(ROOT, 'tools', 'companion', 'wait-event');
  if (!fs.existsSync(VC_START) || !fs.existsSync(WAIT)) { console.log('  skip: companion or wait-event not present'); return; }
  if (spawnSync('node', ['--version']).status !== 0) { console.log('  skip: node not present'); return; }
  const planDir = path.join(tmp, 'plans', '2026-12-05-terminal');
  fs.mkdirSync(planDir, { recursive: true });
  fs.copyFileSync(FIXTURE, path.join(planDir, 'plan.json'));
  execFileSync('python3', [TOOL, 'all', path.join(planDir, 'plan.json')], { cwd: planDir });
  let info;
  try { info = JSON.parse(execFileSync('bash', [VC_START, planDir, 'e2e3', '--plan'], { encoding: 'utf8' })); }
  catch (e) { console.log('  skip: companion did not start — ' + (e.stderr || e.message)); return; }
  try {
    const page = await browser.newPage();
    const errors = []; page.on('pageerror', e => errors.push(e.message));
    await page.goto(info.plan_url);
    check('approve buttons are live before the answer', !(await page.isDisabled('#approveplan')) && !(await page.isDisabled('#approvestay')));
    const r = spawnSync('node', [WAIT, 'resolve', path.dirname(info.state_file), '--gate', 'plan', '--choice', 'approve-stay'], { encoding: 'utf8' });
    check('wait-event resolve --choice approve-stay answers the plan gate', r.status === 0 && JSON.parse(r.stdout).choice === 'approve-stay', (r.stdout || '') + (r.stderr || ''));
    check('the page says "Answered in the terminal" without a click', await waitFor(async () => (await page.textContent('#sendnote')) === 'Answered in the terminal', 5000), await page.textContent('#sendnote'));
    await page.keyboard.press('ArrowRight');
    check('every control is read-only', await page.isDisabled('#approveplan') && await page.isDisabled('#approvestay') && await page.isDisabled('#reject') && await page.isDisabled('[data-act="approve"]') && await page.isDisabled('#helpersend'));
    await page.reload();
    check('a reload says the same', await waitFor(async () => (await page.textContent('#sendnote')) === 'Answered in the terminal', 5000), await page.textContent('#sendnote'));
    check('and stays read-only', await page.isDisabled('#approveplan'));
    check('the page posted nothing', !fs.existsSync(info.events_file) || fs.readFileSync(info.events_file, 'utf8').trim() === '');
    check('no page errors', errors.length === 0, errors.join(' | '));
    await page.close();
  } finally {
    try { execFileSync('bash', [VC_STOP, planDir], { stdio: 'ignore' }); } catch (_) { try { process.kill(info.pid); } catch (__) {} }
  }
}

// The approve buttons and their choices (A15/A11), and a re-plan in the same folder (K1): an answer
// to plan v1 never answers v2, with a restart of the companion and without one.
async function replanPass(browser, tmp) {
  console.log('Part 2d — approve choices, then a re-plan in the same folder');
  const WAIT = path.join(ROOT, 'tools', 'companion', 'wait-event');
  if (!fs.existsSync(VC_START) || !fs.existsSync(WAIT)) { console.log('  skip: companion or wait-event not present'); return; }
  if (spawnSync('node', ['--version']).status !== 0) { console.log('  skip: node not present'); return; }
  const planDir = path.join(tmp, 'plans', '2026-12-05-replan');
  fs.mkdirSync(planDir, { recursive: true });
  fs.copyFileSync(FIXTURE, path.join(planDir, 'plan.json'));
  const render = () => execFileSync('python3', [TOOL, 'all', path.join(planDir, 'plan.json')], { cwd: planDir });
  const bump = () => { const plan = JSON.parse(fs.readFileSync(path.join(planDir, 'plan.json'), 'utf8')); plan.version += 1; plan.status = 'in_review'; fs.writeFileSync(path.join(planDir, 'plan.json'), JSON.stringify(plan, null, 1)); render(); return plan.version; };
  const start = (...extra) => JSON.parse(execFileSync('bash', [VC_START, planDir, 'e2e4', '--plan', ...extra], { encoding: 'utf8' }));
  const stop = () => { try { execFileSync('bash', [VC_STOP, planDir], { stdio: 'ignore' }); } catch (_) {} };
  const lastApproved = (file) => { const l = fs.existsSync(file) ? fs.readFileSync(file, 'utf8').trim().split('\n').filter(x => x.includes('"plan.approved"')) : []; return l.length ? JSON.parse(l[l.length - 1]) : null; };
  const approveWith = async (page, sel) => { await page.click(sel); if (await page.isVisible('#sheet')) await page.click('#sheet-ok'); };
  render();
  let info;
  try { info = start(); } catch (e) { console.log('  skip: companion did not start — ' + (e.stderr || e.message)); return; }
  const stateDir = path.dirname(info.state_file);
  try {
    let page = await browser.newPage();
    const errors = []; page.on('pageerror', e => errors.push(e.message));
    await page.goto(info.plan_url);
    check('default buttons: Approve plan and Approve, stay on this branch', (await page.isVisible('#approveplan')) && (await page.isVisible('#approvestay')) && !(await page.isVisible('#approvebuild')));
    check('button labels', (await page.textContent('#approveplan')) === 'Approve plan' && (await page.textContent('#approvestay')) === 'Approve, stay on this branch');
    check('Approve plan is the one primary button', JSON.stringify(await page.$$eval('.actions .btn.primary', b => b.map(x => x.id))) === '["approveplan"]');
    await approveWith(page, '#approvestay');
    const ev1 = await waitFor(() => lastApproved(info.events_file));
    check('Approve, stay on this branch sends choice approve-stay', !!ev1 && ev1.choice === 'approve-stay' && ev1.v === 1, JSON.stringify(ev1).slice(0, 160));
    check('status line: Sent to Claude. If the session stays idle, reply in the terminal.', await waitFor(async () => (await page.textContent('#sendnote')) === 'Sent to Claude. If the session stays idle, reply in the terminal.'));
    check('the marker records the choice and the version', (() => { const m = JSON.parse(fs.readFileSync(path.join(stateDir, 'resolved-plan'), 'utf8')); return m.choice === 'approve-stay' && m.v === 1 && m.source === 'page'; })());
    await page.close();
    // the session never read that click; the user asks for a re-plan; the companion is started again
    stop();
    check('re-plan writes v2 into the same folder', bump() === 2);
    info = start('--options', 'approve-build,approve,approve-stay');
    check('the v1 answer is history', !fs.existsSync(path.join(stateDir, 'resolved-plan')) && fs.readdirSync(path.join(stateDir, 'history')).some(n => n.startsWith('v1-')));
    const rd = spawnSync('node', [WAIT, stateDir, '--gate', 'plan', '--follow', '--timeout', '1'], { encoding: 'utf8' });
    check('the reader is NOT answered by the old approval (timeout, exit 3)', rd.status === 3 && !rd.stdout.includes('plan.approved'), rd.status + ' ' + rd.stdout);
    page = await browser.newPage();
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(info.plan_url);
    check('v2 page is in review, its buttons live', (await page.evaluate(() => window.__magicianPage.version())) === 2 && !(await page.isDisabled('#approveplan')) && (await page.textContent('#sendnote')) === '');
    check('standalone options: three approve buttons, Approve and build is primary', (await page.isVisible('#approvebuild')) && (await page.textContent('#approvebuild')) === 'Approve and build' && JSON.stringify(await page.$$eval('.actions .btn.primary', b => b.map(x => x.id))) === '["approvebuild"]');
    check('at most three approve buttons', (await page.$$eval('#approves .btn', b => b.filter(x => !x.hidden).length)) === 3);
    await page.setViewportSize({ width: 390, height: 844 });
    check('390 wide: no sideways scroll, every header button inside the window', await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth && Array.from(document.querySelectorAll('.actions .btn')).filter(b => !b.hidden).every(b => { const r = b.getBoundingClientRect(); return r.left >= 0 && r.right <= window.innerWidth && r.width > 0; })));
    await page.setViewportSize({ width: 1280, height: 720 });
    await approveWith(page, '#approvebuild');
    const ev2 = await waitFor(() => lastApproved(info.events_file));
    check('the v2 approval is accepted: choice approve-build, v2', !!ev2 && ev2.choice === 'approve-build' && ev2.v === 2, JSON.stringify(ev2).slice(0, 160));
    const rd2 = spawnSync('node', [WAIT, stateDir, '--gate', 'plan', '--follow', '--timeout', '3'], { encoding: 'utf8' });
    const got = rd2.stdout.trim().split('\n').filter(Boolean).map(l => JSON.parse(l));
    check('the reader prints exactly the v2 approval', rd2.status === 0 && got.length === 1 && got[0].type === 'plan.approved' && got[0].choice === 'approve-build' && got[0].v === 2, rd2.stdout.slice(0, 200));
    check('buttons disabled after the answer', await waitFor(() => page.isDisabled('#approvebuild')) && await page.isDisabled('#approveplan'));
    // a re-plan while this page and this companion stay open
    check('re-plan writes v3 while the page is open', bump() === 3);
    fs.writeFileSync(info.state_file, JSON.stringify({ version: 3, status: 'in_review', revising: null, changed: [], hint: '', notice: '', messages: [], steps: {} }));
    check('the open page moves to v3 and its approve buttons are live again', await waitFor(async () => (await page.evaluate(() => window.__magicianPage.version())) === 3 && !(await page.isDisabled('#approveplan')), 15000));
    check('the old "Sent" note is gone', (await page.textContent('#sendnote')) === '');
    await approveWith(page, '#approveplan');
    const ev3 = await waitFor(() => { const e = lastApproved(info.events_file); return e && e.v === 3 ? e : null; });
    check('plain Approve plan sends choice approve for v3', !!ev3 && ev3.choice === 'approve', JSON.stringify(ev3).slice(0, 160));
    check('no page errors', errors.length === 0, errors.join(' | '));
    await page.close();
  } finally { stop(); }
}

// A tiny in-page stand-in for the artifact `db` capability (collections of docs, add(), doc().onSnapshot()).
const MOCK_DB = `
  window.__mock = { docs: {}, subs: {}, events: [], failWrites: false, nullDb: false };
  function snap(path) { const d = window.__mock.docs[path]; return { id: path.split('/').pop(), exists: !!d, data: () => d, metadata: { fromCache: false, hasPendingWrites: false } }; }
  window.__mock.write = (path, body) => { window.__mock.docs[path] = body; (window.__mock.subs[path] || []).forEach(fn => fn(snap(path))); };
  const db = {
    doc: (path) => ({ path, get: async () => snap(path), onSnapshot: (next, err) => { (window.__mock.subs[path] = window.__mock.subs[path] || []).push(next); setTimeout(() => next(snap(path)), 0); return () => {}; } }),
    collection: (path) => ({ path, add: async (body) => { if (window.__mock.failWrites) throw { code: 'invalid_argument', message: 'write below the rule level' }; window.__mock.events.push(body); return { id: 'e' + window.__mock.events.length }; } }),
  };
  window.claude = { use: (name) => new Promise((resolve) => setTimeout(() => resolve(name === 'db' && !window.__mock.nullDb ? db : null), 20)) };
`;

async function artifactPass(browser, tmp) {
  console.log('Part 3 — artifact transport (mock claude.use("db"))');
  const html = path.join(tmp, 'artifact.html');
  execFileSync('python3', [TOOL, 'html', FIXTURE, '-o', html, '--transport', 'artifact']);
  const page = await browser.newPage();
  const errors = []; page.on('pageerror', e => errors.push(e.message)); page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  await page.addInitScript(MOCK_DB);
  await page.goto('file://' + html);
  check('starts pending, resolves to artifact', await waitFor(() => page.evaluate(() => window.__magicianPage.link() === 'artifact')));
  check('helper status says Artifact', (await page.textContent('#helperstatus')).startsWith('Artifact'));
  check('subscribed once to state/current and plan/current', await page.evaluate(() => (window.__mock.subs['state/current'] || []).length === 1 && (window.__mock.subs['plan/current'] || []).length === 1));
  check('a /1 plan has no coverage panel', (await page.$('#coverage')) === null);
  await page.keyboard.press('ArrowRight'); await page.keyboard.press('a');
  check('step.review written as one events document', await waitFor(() => page.evaluate(() => window.__mock.events.length === 1 && window.__mock.events[0].type === 'step.review' && window.__mock.events[0].step === 'T1' && typeof window.__mock.events[0].ts === 'string')));
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('c'); await page.fill('#cr', 'use yaml'); await page.keyboard.press('Enter');
  check('step.change_request written; ring shown', await waitFor(() => page.evaluate(() => window.__mock.events.some(e => e.type === 'step.change_request' && e.step === 'T2'))) && !!(await page.$('.revising')));
  await page.evaluate(() => window.__mock.write('state/current', { version: 1, status: 'in_review', revising: { step: 'T2', started_at: new Date().toISOString() }, changed: [], hint: '', notice: 'queued behind nothing', messages: [], steps: {} }));
  check('state notice lands in the transcript', await waitFor(() => page.$$eval('#helperlog .msg', els => els.some(e => e.textContent.includes('queued behind nothing')))));
  const plan = JSON.parse(fs.readFileSync(FIXTURE, 'utf8')); plan.version = 2; const t2 = plan.steps.find(s => s.id === 'T2'); t2.intent = 'REVISED for YAML'; t2.review.status = 'changed';
  await page.evaluate((p) => window.__mock.write('plan/current', p), plan);
  await page.evaluate(() => window.__mock.write('state/current', { version: 2, status: 'in_review', revising: null, changed: ['T2'], hint: '', notice: '', messages: [], steps: { T2: { review: 'changed' } } }));
  check('hot-swapped to v2 from the plan document', await waitFor(() => page.evaluate(() => window.__magicianPage.version() === 2)));
  check('v2 badge + revised intent', (await page.textContent('#detailbody')).includes('REVISED for YAML') && (await page.textContent('[data-badge="version"]')) === 'v2');
  { const f = JSON.stringify(await page.$$eval('.whatchanged th[scope="row"]', t => t.map(x => x.textContent))); check('what changed lists intent', f === '["intent"]', f); }
  await page.evaluate(() => { window.__mock.failWrites = true; });
  await page.keyboard.press('a');
  check('invalid_argument turns the controls read-only', await waitFor(() => page.isDisabled('[data-act="approve"]')) && (await page.isDisabled('#approveplan')) && (await page.isDisabled('#helpersend')));
  check('read-only notice', await page.$$eval('#helperlog .msg', els => els.some(e => e.textContent.includes('read-only'))));
  check('no page errors', errors.length === 0, errors.join(' | '));
  await page.close();
  // null capability ⇒ static with the notice
  const p2 = await browser.newPage();
  await p2.addInitScript(MOCK_DB + 'window.__mock.nullDb = true;');
  await p2.goto('file://' + html);
  check('null db falls back to static', await waitFor(() => p2.evaluate(() => window.__magicianPage.link() === 'static')));
  check('"Artifact without a database — reply in chat" notice', await p2.$$eval('#helperlog .msg', els => els.some(e => e.textContent.includes('Artifact without a database — reply in chat'))));
  check('send button composes chat lines again', (await p2.textContent('#helpersend')) === 'Copy chat line');
  await p2.close();
}

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'plan-e2e-'));
  const browser = await chromium.launch();
  try { await staticPass(browser, tmp); await artifactPass(browser, tmp); await livePass(browser, tmp); await answeredPass(browser, tmp); await terminalPass(browser, tmp); await replanPass(browser, tmp); }
  catch (e) { failed++; console.log('  ERROR ' + (e.stack || e)); }
  finally { await browser.close(); fs.rmSync(tmp, { recursive: true, force: true }); }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
