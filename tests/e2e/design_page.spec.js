#!/usr/bin/env node
// tests/e2e/design_page.spec.js — local-only Playwright pass over the design page of /spec: the
// companion's page around a screen (gate controls, then the screen in a sandboxed frame).
// NOT part of scripts/gate.sh or CI (needs a browser and Node). Run: node tests/e2e/design_page.spec.js
//
// Part 1 (decision screen): the screen in the frame, nothing sent before a pick, Send choice, the
//   event wait-event returns, and what the sandboxed screen cannot reach.
// Part 2 (mockup): the next screen loads by itself, the frame fills the window at 1440, 700 and 390
//   wide (a 150 px frame was the 6.0 defect this file exists for), feedback, Approve.
// Part 3 (answered in the terminal): the page says so by itself; a reload says the same.
// Part 4 (409): the page has not heard of the terminal answer and the user clicks.
// Part 5 (the end): "Done here. You can close this tab."
'use strict';
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync, spawnSync } = require('child_process');
const { chromium } = require('playwright');

const ROOT = path.resolve(__dirname, '..', '..');
const VC_START = path.join(ROOT, 'tools', 'companion', 'vc-start.sh');
const VC_STOP = path.join(ROOT, 'tools', 'companion', 'vc-stop.sh');
const WAIT = path.join(ROOT, 'tools', 'companion', 'wait-event');

let passed = 0, failed = 0;
function check(name, ok, extra) { if (ok) { passed++; console.log('  ok   ' + name); } else { failed++; console.log('  FAIL ' + name + (extra ? ' — ' + extra : '')); } }
async function waitFor(fn, ms = 8000, step = 100) { const t0 = Date.now(); for (;;) { let v = null; try { v = await fn(); } catch (e) { v = null; } if (v) return v; if (Date.now() - t0 > ms) return null; await new Promise(r => setTimeout(r, step)); } }
const wait = (...args) => execFileSync('node', [WAIT, ...args], { encoding: 'utf8' });
const text = (page, sel) => page.textContent(sel);
const frameOf = (page, file) => page.frames().find(f => f.url().endsWith(file));
const eventsFile = (state) => fs.readdirSync(state).filter(n => /^events.*\.jsonl$/.test(n)).map(n => path.join(state, n))[0];
const eventsText = (state) => { const f = eventsFile(state); return f ? fs.readFileSync(f, 'utf8') : ''; };
const events = (state) => eventsText(state).trim().split('\n').filter(Boolean).map(l => JSON.parse(l));

const APPROACHES = `<h1>Export</h1>
<table class="compare"><thead><tr><th></th>
<th scope="col"><label data-choice="buffer" data-text="Buffer"><input type="radio" name="approach" value="buffer">Buffer</label></th>
<th scope="col"><label data-choice="stream" data-text="Stream"><input type="radio" name="approach" value="stream">Stream<span class="note">Recommended</span></label></th>
</tr></thead><tbody><tr><th scope="row">Effort</th><td>about 1 day</td><td>about 2 days</td></tr></tbody></table>`;
const ROWS = Array.from({ length: 60 }, (_, i) => `<tr><td>Order ${i + 1}</td><td>open</td></tr>`).join('');
const MOCKUP = `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Orders</title>
<style>body{margin:0;font-family:system-ui}table{width:100%}#foot{height:40px}</style></head>
<body><h1>Orders</h1><table>${ROWS}</table><div id="foot">end</div></body></html>`;

// The frame takes the window: as wide as it, and every pixel under the header and the gate bar.
async function frameBox(page) {
  return page.evaluate(() => {
    const f = document.getElementById('__vc_screen').getBoundingClientRect();
    const g = document.getElementById('__vc_gate').getBoundingClientRect();
    const buttons = Array.from(document.querySelectorAll('#__vc_gate button, #__vc_gate input')).filter(b => !b.hidden && b.getClientRects().length);
    return {
      w: Math.round(f.width), h: Math.round(f.height), top: Math.round(f.top), bottom: Math.round(f.bottom),
      gateBottom: Math.round(g.bottom), vw: window.innerWidth, vh: window.innerHeight,
      sideways: document.documentElement.scrollWidth > window.innerWidth,
      pageScrolls: document.documentElement.scrollHeight > window.innerHeight + 1,
      controlsInside: buttons.every(b => { const r = b.getBoundingClientRect(); return r.left >= 0 && r.right <= window.innerWidth + 0.5 && r.width > 0; }),
    };
  });
}

async function designPass(browser, tmp) {
  if (!fs.existsSync(VC_START) || spawnSync('node', ['--version']).status !== 0) { console.log('Design page — SKIPPED (companion or node missing)'); return; }
  const design = path.join(tmp, 'design');
  const screens = path.join(design, 'screens', 'v1');
  fs.mkdirSync(screens, { recursive: true });
  fs.writeFileSync(path.join(screens, 'approaches.html'), APPROACHES);
  const info = JSON.parse(execFileSync('bash', [VC_START, design, 'e2e'], { encoding: 'utf8' }));
  const state = info.state_dir;
  const stop = () => { try { execFileSync('bash', [VC_STOP, design], { stdio: 'ignore' }); } catch (e) { /* already stopped */ } };
  const errors = [];
  try {
    wait('open', state, '--gate', 'brief', '--kind', 'decision');
    const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
    page.on('pageerror', e => errors.push(e.message));
    // A switch the 409 part uses: while window.__deaf is set, the page does not hear the session.
    await page.addInitScript(() => {
      const Real = window.WebSocket;
      const desc = Object.getOwnPropertyDescriptor(Real.prototype, 'onmessage');
      window.WebSocket = function (url) {
        const ws = new Real(url);
        Object.defineProperty(ws, 'onmessage', { configurable: true, get() { return desc.get.call(ws); }, set(fn) { desc.set.call(ws, (e) => { if (sessionStorage.getItem('__deaf') === '1') return; fn(e); }); } });
        return ws;
      };
      window.WebSocket.prototype = Real.prototype;
    });

    console.log('Part 1 — decision screen');
    await page.goto(info.url_base + '/v1/');
    const frame = await waitFor(() => frameOf(page, 'approaches.html'));
    check('the screen renders inside the frame', !!frame && (await frame.textContent('h1')) === 'Export');
    check('the frame is sandboxed', (await page.getAttribute('#__vc_screen', 'sandbox')) !== null && !(await page.getAttribute('#__vc_screen', 'sandbox')).includes('allow-same-origin'));
    check('the page header is not repeated inside the screen', !(await frame.isVisible('.vc-head')));
    check('the gate button reads Send choice', (await text(page, '#__vc_gate_ok')) === 'Send choice');
    check('nothing picked: Send choice is disabled', await page.isDisabled('#__vc_gate_ok'));
    check('nothing picked: the feedback field is open', !(await page.isDisabled('#__vc_gate_text')) && !(await page.isDisabled('#__vc_gate_send')));
    check('gate title asks for a pick', (await text(page, '#__vc_gate_title')).startsWith('Pick an option'));
    await frame.click("label[data-choice='stream']");
    check('a click in the screen shows the pick on the page', !!(await waitFor(async () => (await text(page, '#__vc_selection')).includes('Selected: Stream'))), await text(page, '#__vc_selection'));
    check('Send choice is enabled after the pick', !(await page.isDisabled('#__vc_gate_ok')));
    await frame.click("label[data-choice='buffer']");
    check('a second click replaces the pick', !!(await waitFor(async () => (await text(page, '#__vc_selection')).includes('Selected: Buffer'))));
    { const b = await frameBox(page); check('1280 wide: the frame fills the window under the gate bar', b.w >= b.vw - 2 && b.top >= b.gateBottom - 1 && b.bottom >= b.vh - 2 && b.h > 500 && !b.sideways, JSON.stringify(b)); }
    const probe = await frame.evaluate(async () => {
      const out = {};
      try { out.parentDoc = !!window.parent.document.body; } catch (e) { out.parentDoc = 'blocked'; }
      try { out.gate = window.parent.__VC_GATE ? 'readable' : 'undefined'; } catch (e) { out.gate = 'blocked'; }
      try { const r = await fetch('event', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ type: 'approve', gate: 'brief', nonce: 'x' }) }); out.post = r.status; } catch (e) { out.post = 'blocked'; }
      try { const r = await fetch('./'); out.readPage = (await r.text()).includes('nonce') ? 'leaked' : 'no nonce'; } catch (e) { out.readPage = 'blocked'; }
      out.origin = window.origin;
      return out;
    });
    check('the screen has an opaque origin', probe.origin === 'null', JSON.stringify(probe));
    check('the screen cannot read the page or its gate', probe.parentDoc === 'blocked' && probe.gate === 'blocked', JSON.stringify(probe));
    check('the screen cannot answer the gate or read the nonce', (probe.post === 'blocked' || probe.post === 403) && probe.readPage !== 'leaked', JSON.stringify(probe));
    check('no decision event before the button is pressed', !events(state).some(e => e.type === 'decision'));
    await page.click('#__vc_gate_ok');
    check('the page says Sent to Claude. If the session stays idle, reply in the terminal.', !!(await waitFor(async () => (await text(page, '#__vc_gate_note')) === 'Sent to Claude. If the session stays idle, reply in the terminal.')), await text(page, '#__vc_gate_note'));
    check('every gate control is disabled after the answer', (await page.isDisabled('#__vc_gate_ok')) && (await page.isDisabled('#__vc_gate_send')) && (await page.isDisabled('#__vc_gate_text')));
    const ev = JSON.parse(wait(state, '--gate', 'brief', '--timeout', '3'));
    check('wait-event returns the choice made on the page', ev.type === 'decision' && ev.choice === 'buffer' && ev.text === 'Buffer' && ev.source === 'page', JSON.stringify(ev));
    check('the nonce is not in the event log', eventsText(state).length > 0 && !eventsText(state).includes('nonce'));

    console.log('Part 2 — mockup screen');
    wait('open', state, '--gate', 'mockup', '--kind', 'approve');
    fs.writeFileSync(path.join(screens, 'mockup.html'), MOCKUP);
    // The page reloads for the new gate and again for the new file: read the frame only once it holds the screen.
    const mock = await waitFor(async () => { const f = frameOf(page, 'mockup.html'); return f && (await f.textContent('h1', { timeout: 1000 })) === 'Orders' ? f : null; }, 15000);
    check('the next screen loads by itself', !!mock);
    check('the gate button reads Approve and is enabled', !!(await waitFor(async () => (await text(page, '#__vc_gate_ok')) === 'Approve' && !(await page.isDisabled('#__vc_gate_ok')))));
    check('gate title asks for approval or a change', (await text(page, '#__vc_gate_title')).startsWith('Approve this screen'));
    check('no second approve button without --then plan', !(await page.isVisible('#__vc_gate_then')));
    for (const [w, h] of [[1440, 900], [700, 800], [390, 844]]) {
      await page.setViewportSize({ width: w, height: h });
      await page.waitForTimeout(150);
      const b = await frameBox(page);
      const m = frameOf(page, 'mockup.html');
      const inner = await m.evaluate(() => ({ w: window.innerWidth, h: window.innerHeight, scrolls: document.documentElement.scrollHeight > window.innerHeight }));
      check(`${w} wide: the frame is as wide as the window, no sideways scroll`, b.w >= w - 2 && !b.sideways && inner.w >= w - 2, JSON.stringify(b));
      check(`${w} wide: the frame takes all the height under the gate bar`, b.top >= b.gateBottom - 1 && b.bottom >= h - 2 && b.h >= h - b.gateBottom - 2 && b.h > h * 0.55, JSON.stringify(b));
      check(`${w} wide: the mockup scrolls inside the frame, the page does not`, inner.scrolls && !b.pageScrolls && inner.h === b.h, JSON.stringify({ b, inner }));
      check(`${w} wide: every gate control is inside the window`, b.controlsInside, JSON.stringify(b));
    }
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.fill('#__vc_gate_text', 'make the table denser');
    await page.click('#__vc_gate_send');
    check('feedback: the page says the screen reloads when the change is ready', !!(await waitFor(async () => (await text(page, '#__vc_gate_note')) === 'Sent to Claude. The screen reloads when the change is ready.')), await text(page, '#__vc_gate_note'));
    check('feedback: the field is cleared and the controls stay live', (await page.inputValue('#__vc_gate_text')) === '' && !(await page.isDisabled('#__vc_gate_ok')));
    const fb = JSON.parse(wait(state, '--gate', 'mockup', '--timeout', '3'));
    check('wait-event returns the feedback text', fb.type === 'feedback' && fb.text === 'make the table denser' && fb.source === 'page', JSON.stringify(fb));
    check('the gate is still open after feedback', JSON.parse(wait('status', state, '--gate', 'mockup')).state !== 'resolved');
    await page.click('#__vc_gate_ok');
    check('Approve: the page says Sent to Claude. If the session stays idle, reply in the terminal.', !!(await waitFor(async () => (await text(page, '#__vc_gate_note')) === 'Sent to Claude. If the session stays idle, reply in the terminal.')), await text(page, '#__vc_gate_note'));
    const ap = JSON.parse(wait(state, '--gate', 'mockup', '--type', 'approve', '--timeout', '3'));
    check('wait-event returns the approval from the page', ap.type === 'approve' && ap.source === 'page', JSON.stringify(ap));
    check('controls disabled after Approve', (await page.isDisabled('#__vc_gate_ok')) && (await page.isDisabled('#__vc_gate_send')));

    console.log('Part 3 — answered in the terminal, no click');
    wait('open', state, '--gate', 'mockup-2', '--kind', 'approve', '--then', 'plan');
    check('a new gate: Approve is live again', !!(await waitFor(async () => (await text(page, '#__vc_gate_ok')) === 'Approve' && !(await page.isDisabled('#__vc_gate_ok')) && (await text(page, '#__vc_gate_note')) === '', 15000)));
    check('--then plan: the second button reads Approve and plan the tasks', (await page.isVisible('#__vc_gate_then')) && (await text(page, '#__vc_gate_then')) === 'Approve and plan the tasks');
    const before = events(state).length;
    wait('resolve', state, '--gate', 'mockup-2', '--choice', 'approve');
    check('the page says Answered in the terminal by itself', !!(await waitFor(async () => (await text(page, '#__vc_gate_note')) === 'Answered in the terminal')), await text(page, '#__vc_gate_note'));
    check('every control is disabled', (await page.isDisabled('#__vc_gate_ok')) && (await page.isDisabled('#__vc_gate_then')) && (await page.isDisabled('#__vc_gate_send')) && (await page.isDisabled('#__vc_gate_text')));
    await page.reload();
    check('a reload says the same and stays read-only', !!(await waitFor(async () => (await text(page, '#__vc_gate_note')) === 'Answered in the terminal' && (await page.isDisabled('#__vc_gate_ok')))));
    check('the page sent nothing for this gate', events(state).slice(before).every(e => e.source !== 'page'), JSON.stringify(events(state).slice(before)));

    console.log('Part 4 — answered in the terminal, then a click (409)');
    wait('open', state, '--gate', 'mockup-3', '--kind', 'approve');
    check('a new gate is live', !!(await waitFor(async () => !(await page.isDisabled('#__vc_gate_ok')) && (await text(page, '#__vc_gate_note')) === '', 15000)));
    await page.evaluate(() => sessionStorage.setItem('__deaf', '1'));
    wait('resolve', state, '--gate', 'mockup-3', '--choice', 'reject', '--text', 'not this one');
    await page.waitForTimeout(700);
    check('the page has not heard of the answer', !(await page.isDisabled('#__vc_gate_ok')) && (await text(page, '#__vc_gate_note')) === '');
    const count = events(state).length;
    const [resp] = await Promise.all([page.waitForResponse(r => r.url().endsWith('/event') && r.request().method() === 'POST'), page.click('#__vc_gate_ok')]);
    check('the server answers 409', resp.status() === 409, String(resp.status()));
    check('the page says Already answered in the terminal', !!(await waitFor(async () => (await text(page, '#__vc_gate_note')) === 'Already answered in the terminal')), await text(page, '#__vc_gate_note'));
    check('every control is disabled after the 409', (await page.isDisabled('#__vc_gate_ok')) && (await page.isDisabled('#__vc_gate_send')) && (await page.isDisabled('#__vc_gate_text')));
    check('the late click wrote no event', events(state).length === count);
    const st = JSON.parse(wait('status', state, '--gate', 'mockup-3'));
    check('the terminal answer stands', st.state === 'resolved' && st.choice === 'reject', JSON.stringify(st));
    await page.evaluate(() => sessionStorage.removeItem('__deaf'));

    console.log('Part 5 — the end of the design');
    wait('done', state);
    check('the page says Done here. You can close this tab.', !!(await waitFor(async () => (await text(page, '#__vc_gate_note')) === 'Done here. You can close this tab.', 15000)), await text(page, '#__vc_gate_note'));
    check('no answer control is left', !(await page.isVisible('#__vc_gate_ok')) && !(await page.isVisible('#__vc_gate_form')));
    check('no page errors', errors.length === 0, errors.join(' | '));
    await page.close();
  } finally { stop(); }
}

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'design-e2e-'));
  const browser = await chromium.launch();
  try { await designPass(browser, tmp); }
  catch (e) { failed++; console.log('  ERROR ' + (e.stack || e)); }
  finally { await browser.close(); fs.rmSync(tmp, { recursive: true, force: true }); }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
