(function () {
  "use strict";

  // Roles. "chrome": the top-level page the server builds around a screen; it owns the connection,
  // the gate controls and the gate nonce. "screen": a screen file inside the chrome's sandboxed
  // frame; it has no token, no nonce and no connection, and only tells the chrome which choice was
  // clicked. No role: a framed page opened on its own (tests, file://), which behaves like the chrome.
  const ROLE    = window.__VC_ROLE || "page";
  const PORT    = window.__VC_PORT;
  const VERSION = window.__VC_VERSION;
  const PROJECT = window.__VC_PROJECT || (location.pathname.split("/")[2]) || "project";
  const CHAT_ON = !!window.__VC_CHAT;
  const BASE    = window.__VC_BASE || `/magician/${PROJECT}/v${VERSION}`;
  const GATE    = (window.__VC_GATE && typeof window.__VC_GATE === "object") ? window.__VC_GATE : null;
  const RELAY   = ROLE === "screen";
  let ws;

  // A screen relays only from the chrome's own frame. A preview inside another screen (an <iframe>
  // in a side-by-side comparison) and a screen opened in its own tab stay inert: no status strip,
  // no connection, no click events.
  if (RELAY ? (window.parent === window.self || window.parent !== window.top) : (window.top !== window.self)) return;

  // ─── styles for the parts this script adds (status strip, Ask Claude panel) ──
  // A full-document mockup brings its own custom properties, so these are namespaced --vc-*.
  // The values are the shared view tokens (tools/companion/frame-template.html); the style lint
  // (tests/claude/test_view_style.py) fails on any colour here that is not one of them.
  const CSS = `
#__vc_bar,#__vc_chat_panel,#__vc_chat_btn{--vc-surface:#FFFFFF;--vc-sunk:#F1F1EE;--vc-ink:#1B1D21;--vc-ink-3:#646A73;--vc-line:#D9D9D4;--vc-line-strong:#85888E;--vc-accent:#1F4FD8;--vc-on-accent:#FFFFFF;--vc-ok:#1B6B3A;--vc-warn:#8A5300;
  --vc-sans:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) #__vc_bar,:root:not([data-theme="light"]) #__vc_chat_panel,:root:not([data-theme="light"]) #__vc_chat_btn{--vc-surface:#1D2024;--vc-sunk:#24272C;--vc-ink:#E6E7E9;--vc-ink-3:#9197A0;--vc-line:#34383E;--vc-line-strong:#7A808A;--vc-accent:#8FB0FF;--vc-on-accent:#0E1730;--vc-ok:#7CCB95;--vc-warn:#E3B45C}}
:root[data-theme="dark"] #__vc_bar,:root[data-theme="dark"] #__vc_chat_panel,:root[data-theme="dark"] #__vc_chat_btn{--vc-surface:#1D2024;--vc-sunk:#24272C;--vc-ink:#E6E7E9;--vc-ink-3:#9197A0;--vc-line:#34383E;--vc-line-strong:#7A808A;--vc-accent:#8FB0FF;--vc-on-accent:#0E1730;--vc-ok:#7CCB95;--vc-warn:#E3B45C}
#__vc_bar{position:fixed;left:0;right:0;bottom:0;z-index:9999;display:flex;align-items:center;gap:16px;min-height:40px;padding:4px 16px;background:var(--vc-surface);color:var(--vc-ink);border-top:1px solid var(--vc-line);font-family:var(--vc-sans);font-size:13px;line-height:1.5;font-weight:400}
#__vc_bar b{font-weight:600}
#__vc_bar #__vc_selection{color:var(--vc-ink-3)}
#__vc_selection[data-state="ok"]{color:var(--vc-ok)}
#__vc_selection[data-state="warn"]{color:var(--vc-warn)}
#__vc_selection a{color:var(--vc-accent)}
#__vc_chat_btn,#__vc_chat_panel button{font-family:var(--vc-sans);font-size:13px;font-weight:400;line-height:1.5;color:var(--vc-ink);background:var(--vc-surface);border:1px solid var(--vc-line-strong);border-radius:4px;min-height:32px;padding:0 12px;cursor:pointer}
#__vc_bar #__vc_chat_btn{margin-left:auto}
#__vc_chat_btn[aria-expanded="true"]{background:var(--vc-sunk)}
#__vc_chat_panel button.__vc_primary{background:var(--vc-accent);border-color:var(--vc-accent);color:var(--vc-on-accent);font-weight:600}
#__vc_chat_panel{display:flex;flex-direction:column;width:340px;max-width:100%;flex:none;background:var(--vc-surface);color:var(--vc-ink);border-left:1px solid var(--vc-line);font-family:var(--vc-sans);font-size:13px;line-height:1.5}
#__vc_chat_panel[hidden]{display:none}
#__vc_chat_panel.__vc_in_frame{position:sticky;top:0;height:calc(100vh - 45px)}
#__vc_chat_panel.__vc_over_page{position:fixed;top:0;right:0;bottom:41px;z-index:9998}
#__vc_chat_panel .__vc_head{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:8px 12px;border-bottom:1px solid var(--vc-line);font-weight:600}
#__vc_chat_log{flex:1;overflow-y:auto;padding:8px 12px}
#__vc_chat_log .__vc_row{margin:0 0 12px;overflow-wrap:anywhere}
#__vc_chat_log .__vc_who{display:block;font-size:12px;font-weight:600;color:var(--vc-ink-3)}
#__vc_chat_status{min-height:20px;padding:0 12px;font-size:12px;color:var(--vc-warn)}
#__vc_chat_panel form{display:flex;gap:8px;padding:8px 12px 12px;border-top:1px solid var(--vc-line);margin:0}
#__vc_chat_input{flex:1;min-width:0;font-family:var(--vc-sans);font-size:13px;color:var(--vc-ink);background:var(--vc-surface);border:1px solid var(--vc-line-strong);border-radius:4px;min-height:32px;padding:4px 8px}
#__vc_bar :focus-visible,#__vc_chat_panel :focus-visible,#__vc_chat_btn:focus-visible{outline:2px solid var(--vc-accent);outline-offset:2px}
@media (max-width:720px){#__vc_chat_panel.__vc_in_frame{position:static;width:100%;height:60vh;border-left:0;border-top:1px solid var(--vc-line)}}
@media (prefers-reduced-motion:reduce){#__vc_bar,#__vc_chat_panel,#__vc_chat_panel *{transition:none!important;animation:none!important}}
@media print{#__vc_bar,#__vc_chat_panel,#__vc_chat_btn{display:none!important}}
`;
  const style = document.createElement("style");
  style.id = "__vc_style";
  style.textContent = CSS;
  document.head.appendChild(style);

  // ─── selection locator: a stable-ish handle for any clicked element ──────────
  function locate(el) {
    if (!el || el === document.body) return { selector: "body", tag: "body" };
    if (el.dataset && el.dataset.mid) return { mid: el.dataset.mid, selector: `[data-mid="${el.dataset.mid}"]`, tag: el.tagName.toLowerCase() };
    if (el.id) return { id: el.id, selector: `#${el.id}`, tag: el.tagName.toLowerCase() };
    // build a short CSS path (max 4 hops) with :nth-of-type for stability
    const parts = [];
    let node = el;
    for (let i = 0; node && node.nodeType === 1 && i < 4 && node !== document.body; i++) {
      let seg = node.tagName.toLowerCase();
      const cls = (node.className && typeof node.className === "string")
        ? node.className.trim().split(/\s+/).filter(c => !/^__vc/.test(c))[0] : null;
      if (cls) seg += "." + cls;
      const parent = node.parentElement;
      if (parent) {
        const sib = Array.from(parent.children).filter(c => c.tagName === node.tagName);
        if (sib.length > 1) seg += `:nth-of-type(${sib.indexOf(node) + 1})`;
      }
      parts.unshift(seg);
      node = node.parentElement;
    }
    const r = el.getBoundingClientRect();
    return {
      selector: parts.join(" > "),
      tag: el.tagName.toLowerCase(),
      text: (el.textContent || "").trim().slice(0, 80),
      rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
    };
  }

  function connect() {
    ws = new WebSocket(`ws://127.0.0.1:${PORT}${BASE}/`);
    // A selection always wins over the connection message: both orders of "frame loaded" and
    // "socket open" end with the selection shown.
    ws.onopen  = function () { if (selectedText) updateBar(selectedText, "picked"); else updateBar("Connected to the session", "ok"); };
    ws.onclose = function () { updateBar("Reconnecting to the session", "warn"); setTimeout(connect, 1500); };
    ws.onerror = function () { ws.close(); };
    ws.onmessage = function (e) {
      let msg; try { msg = JSON.parse(e.data); } catch { return; }
      if (msg.type === "reload") { location.reload(); return; }
      if (msg.type === "gate") { gateChanged(msg.gate); return; }
      if (msg.type === "new_version") {
        // A real link, so it is reachable by keyboard; the URL comes from the local server.
        const bar = document.getElementById("__vc_selection");
        if (bar && typeof msg.url === "string") {
          bar.textContent = "A newer screen set is ready. ";
          bar.removeAttribute("data-state");
          const a = document.createElement("a");
          a.href = msg.url;
          a.textContent = "Open version " + (msg.version || "");
          bar.appendChild(a);
        }
        return;
      }
      if (msg.type === "chat_ack")   { chatWorking(true); return; }
      if (msg.type === "chat_reply") { chatWorking(false); chatAppend("claude", msg.text || ""); return; }
      if (msg.type === "toast")      { updateBar(msg.text || ""); return; }
    };
  }

  // The chrome sends to the session. A screen hands the message to the chrome, which checks that
  // it came from its own frame and sends it on; the chrome never trusts it for more than a label.
  function send(msg) {
    if (RELAY) { try { window.parent.postMessage({ __vc: 1, msg: msg }, "*"); } catch (e) {} return; }
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
  }

  // state: "ok" | "warn" | "picked" | undefined. The words carry the meaning; colour only backs them up.
  let selectedText = null;   // the last "Selected: …" line, shown again after a reconnect
  function updateBar(text, state) {
    if (state === "picked") selectedText = text;
    else if (state === "ok" && selectedText) return;
    const bar = document.getElementById("__vc_selection");
    if (!bar) return;
    bar.textContent = text;
    if (state) bar.setAttribute("data-state", state); else bar.removeAttribute("data-state");
  }

  // The form control a choice wraps or is: the radio or checkbox inside a <label data-choice>.
  function controlOf(choiceEl) {
    if (choiceEl.matches("input")) return choiceEl;
    if (choiceEl.tagName === "LABEL") return choiceEl.control || choiceEl.querySelector("input");
    return null;
  }

  function choiceTextOf(el) { return el.dataset.text || el.textContent.trim().replace(/\s+/g, " ").slice(0, 80); }

  // ─── click / selection capture ──────────────────────────────────────────────
  document.addEventListener("click", function (e) {
    if (e.target.closest && e.target.closest("#__vc_chat_panel, #__vc_chat_btn, #__vc_bar, #__vc_gate, .vc-head")) return; // ignore our own UI
    const choiceEl = e.target.closest("[data-choice]");
    if (choiceEl) {
      // A click on a <label> is followed by a synthetic click on its input, which bubbles through
      // the same label. Count only that second one; it is also the only one a keyboard user fires
      // (arrow keys and Space on a radio dispatch click on the input).
      const control = controlOf(choiceEl);
      if (control && !control.disabled && e.target !== control && !e.target.closest("a, button")) return;
      const container  = choiceEl.closest("[data-multiselect]");
      const choiceKey  = choiceEl.dataset.choice;
      const choiceText = choiceTextOf(choiceEl);
      if (container) {
        if (control) choiceEl.classList.toggle("selected", !!control.checked); else choiceEl.classList.toggle("selected");
      } else {
        const group = choiceEl.closest("[data-group], form, table, .options, .approaches");
        if (group) group.querySelectorAll("[data-choice]").forEach(c => c.classList.remove("selected"));
        choiceEl.classList.add("selected");
      }
      updateBar(`Selected: ${choiceText}`, "picked");
      send({ type: "click", choice: choiceKey, text: choiceText, target: locate(choiceEl), timestamp: Date.now() });
    } else {
      // general "what did the user click" — a stable locator the session can act on
      send({ type: "selection", target: locate(e.target), text: (e.target.textContent || "").trim().slice(0, 80), timestamp: Date.now() });
    }
  });

  window.vcToggle = function (el) {
    el.classList.toggle("selected");
    send({ type: "click", choice: el.dataset.choice, text: choiceTextOf(el), target: locate(el), timestamp: Date.now() });
  };

  if (RELAY) {
    // Tell the chrome which option the screen shows as already selected (the recommended one), so
    // the user can send it without clicking it again. A screen has no strip, connection or panel.
    const first = Array.from(document.querySelectorAll("[data-choice]")).find(function (el) { const c = controlOf(el); return c && c.checked && c.type === "radio"; });
    if (first) send({ type: "click", initial: true, choice: first.dataset.choice, text: choiceTextOf(first) });
    return;
  }

  // ─── status strip (a page without the frame header) ──────────────────────────
  if (!document.getElementById("__vc_selection")) {
    const bar = document.createElement("div");
    bar.id = "__vc_bar";
    const word = document.createElement("b");
    word.textContent = "Magician";
    const sel = document.createElement("span");
    sel.id = "__vc_selection";
    sel.setAttribute("role", "status");
    sel.textContent = "Connecting to the session";
    bar.appendChild(word); bar.appendChild(sel);
    document.body.appendChild(bar);
  }

  // ─── the gate: Approve and Send feedback live here, outside the sandboxed screen ─────────────
  let picked = null;        // { choice, text } last selected in the screen
  let gateSent = false;

  function gateNote(text, state) {
    const n = document.getElementById("__vc_gate_note");
    if (!n) return;
    n.textContent = text;
    if (state) n.setAttribute("data-state", state); else n.removeAttribute("data-state");
  }
  function gateEnable(on) {
    ["__vc_gate_ok", "__vc_gate_then", "__vc_gate_send", "__vc_gate_text"].forEach(function (id) {
      const el = document.getElementById(id);
      const answers = id === "__vc_gate_ok" || id === "__vc_gate_then";
      if (el) el.disabled = !on || (answers && GATE && GATE.kind === "decision" && !picked);
    });
  }
  function gatePost(body) {
    body.gate = GATE.id; body.nonce = GATE.nonce;
    return fetch(`${BASE}/event`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) {
        if (r.status === 409) return r.json().then(function (j) { return { taken: true, source: j && j.source }; }, function () { return { taken: true }; });
        if (r.status === 403) return { stale: true };
        return { ok: r.ok };
      });
  }
  function gateFailed() {
    gateEnable(true);
    gateNote("That did not reach the session. Check that Claude Code is still running, then try again, or answer in the terminal.", "warn");
  }
  function gateAnswer(body) {
    gateEnable(false);
    gateNote("Sending");
    gatePost(body).then(function (r) {
      if (r.taken) { gateSent = true; gateNote(r.source === "chat" ? "Already answered in the terminal" : "Already answered"); return; }
      if (r.stale) { gateNote("This page is out of date. Reload it.", "warn"); return; }
      if (!r.ok) { gateFailed(); return; }
      gateSent = true;
      gateNote(GATE.state === "paused" ? "Saved. Claude continues when the session is reopened." : "Sent to Claude. If the session stays idle, reply in the terminal.", "ok");
    }, gateFailed);
  }
  function gateChanged(next) {
    if (!next) { if (GATE) location.reload(); return; }
    if (GATE && GATE.id && next.id === GATE.id && next.state === "resolved") {
      gateEnable(false);
      if (!gateSent) gateNote(next.source === "chat" ? "Answered in the terminal" : "Sent to Claude. If the session stays idle, reply in the terminal.", next.source === "chat" ? undefined : "ok");
      gateSent = true;
      return;
    }
    location.reload();     // a new gate, a pause or the end: the fresh document carries the new state
  }
  function buildGate() {
    const bar = document.getElementById("__vc_gate");
    if (!bar || !GATE) return;
    const title = document.getElementById("__vc_gate_title");
    const ok = document.getElementById("__vc_gate_ok");
    const form = document.getElementById("__vc_gate_form");
    bar.hidden = false;
    const then = document.getElementById("__vc_gate_then");
    if (GATE.state === "done") {
      form.hidden = true; ok.hidden = true; if (then) then.hidden = true;
      gateNote("Done here. You can close this tab.");
      return;
    }
    title.textContent = GATE.title || (GATE.kind === "decision" ? "Pick an option in the screen, then send it." : "Approve this screen, or describe a change.");
    ok.textContent = GATE.kind === "decision" ? "Send choice" : "Approve";
    // The session opened the gate with --then plan: a second button answers and goes on to the task plan.
    if (then && GATE.then === "plan") {
      then.textContent = GATE.kind === "decision" ? "Send choice and plan the tasks" : "Approve and plan the tasks";
      then.hidden = false;
    }
    if (GATE.state === "resolved") {
      gateSent = true; gateEnable(false);
      gateNote(GATE.source === "chat" ? "Answered in the terminal" : "Sent to Claude. If the session stays idle, reply in the terminal.", GATE.source === "chat" ? undefined : "ok");
      return;
    }
    if (!GATE.nonce) { gateEnable(false); gateNote("Open this page in its own tab to answer.", "warn"); return; }
    gateEnable(true);
    if (GATE.state === "paused") gateNote("The session paused this review. An answer here is saved; you can also answer in the terminal.");
    function answer(extra) {
      const body = GATE.kind === "decision" ? (picked ? { type: "decision", choice: picked.choice, text: picked.text } : null) : { type: "approve" };
      if (!body) return;
      if (extra) body.then = extra;
      gateAnswer(body);
    }
    ok.addEventListener("click", function () { answer(null); });
    if (then) then.addEventListener("click", function () { if (GATE.then === "plan") answer("plan"); });
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      const input = document.getElementById("__vc_gate_text");
      const text = input.value.trim(); if (!text) return;
      gateEnable(false);
      gateNote("Sending");
      gatePost({ type: "feedback", text: text }).then(function (r) {
        if (r.taken) { gateSent = true; gateNote(r.source === "chat" ? "Already answered in the terminal" : "Already answered"); return; }
        if (r.stale) { gateNote("This page is out of date. Reload it.", "warn"); return; }
        if (!r.ok) { gateFailed(); return; }
        input.value = "";
        gateEnable(true);
        gateNote("Sent to Claude. The screen reloads when the change is ready.", "ok");
      }, gateFailed);
    });
  }

  // A choice clicked inside the sandboxed screen. Only the chrome's own frame is heard, the message
  // is reduced to short strings, and it never answers the gate: the user presses the button here.
  function short(v, n) { return typeof v === "string" ? v.replace(/\s+/g, " ").trim().slice(0, n) : ""; }
  window.addEventListener("message", function (e) {
    const frame = document.getElementById("__vc_screen");
    if (!frame || e.source !== frame.contentWindow) return;
    const m = e.data && e.data.__vc === 1 ? e.data.msg : null;
    if (!m || typeof m !== "object") return;
    const t = (m.target && typeof m.target === "object") ? m.target : {};
    const target = { selector: short(t.selector, 200), tag: short(t.tag, 20) };
    if (m.type === "click" && typeof m.choice === "string") {
      picked = { choice: short(m.choice, 200), text: short(m.text, 80) };
      updateBar(`Selected: ${picked.text || picked.choice}`, "picked");
      if (GATE && GATE.nonce && GATE.state !== "resolved" && !gateSent) gateEnable(true);
      if (m.initial) return;
      send({ type: "click", choice: picked.choice, text: picked.text, target: target, timestamp: Date.now() });
    } else if (m.type === "selection") {
      send({ type: "selection", target: target, text: short(m.text, 80), timestamp: Date.now() });
    }
  });

  buildGate();
  connect();

  // ─── Ask Claude: a labelled button and a docked panel (opt-in via window.__VC_CHAT) ───
  function chatWorking(on) {
    const s = document.getElementById("__vc_chat_status");
    if (s) s.textContent = on ? "Claude is working on it" : "";
  }
  function chatAppend(who, text) {
    const log = document.getElementById("__vc_chat_log");
    if (!log) return;
    const row = document.createElement("div");
    row.className = "__vc_row";
    const name = document.createElement("span");
    name.className = "__vc_who";
    name.textContent = who === "you" ? "You" : "Claude";
    row.appendChild(name);
    row.appendChild(document.createTextNode(text));
    log.appendChild(row); log.scrollTop = log.scrollHeight;
  }
  function buildChat() {
    if (document.getElementById("__vc_chat_panel")) return;
    let btn = document.getElementById("__vc_chat_btn");
    if (!btn) {                      // full-document mockup: the button sits in the status strip
      btn = document.createElement("button");
      btn.type = "button"; btn.id = "__vc_chat_btn"; btn.textContent = "Ask Claude";
      btn.setAttribute("aria-controls", "__vc_chat_panel");
      const bar = document.getElementById("__vc_bar");
      (bar || document.body).appendChild(btn);
    }
    btn.hidden = false;
    btn.setAttribute("aria-expanded", "false");

    const panel = document.createElement("aside");
    panel.id = "__vc_chat_panel";
    panel.hidden = true;
    panel.setAttribute("aria-label", "Ask Claude about this screen");
    panel.innerHTML = `
      <div class="__vc_head"><span>Ask Claude</span><button type="button" id="__vc_chat_close">Close</button></div>
      <div id="__vc_chat_log" aria-live="polite"></div>
      <div id="__vc_chat_status" role="status"></div>
      <form id="__vc_chat_form">
        <input id="__vc_chat_input" type="text" aria-label="Message to Claude" placeholder="For example: move the title above the table" autocomplete="off">
        <button type="submit" class="__vc_primary" id="__vc_chat_send">Send</button>
      </form>`;
    const shell = document.getElementById("__vc_shell");
    panel.className = shell ? "__vc_in_frame" : "__vc_over_page";
    (shell || document.body).appendChild(panel);

    const input = document.getElementById("__vc_chat_input");
    const toggle = (show) => {
      panel.hidden = !show;
      btn.setAttribute("aria-expanded", show ? "true" : "false");
      if (show) input.focus(); else btn.focus();
    };
    btn.addEventListener("click", () => toggle(panel.hidden));
    document.getElementById("__vc_chat_close").addEventListener("click", () => toggle(false));
    panel.addEventListener("keydown", e => { if (e.key === "Escape") toggle(false); });
    document.getElementById("__vc_chat_form").addEventListener("submit", e => {
      e.preventDefault();
      const text = input.value.trim(); if (!text) return;
      input.value = ""; chatAppend("you", text); chatWorking(true);
      fetch(`${BASE}/chat`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) })
        .catch(() => { chatWorking(false); chatAppend("claude", "The message did not reach the session. Check that Claude Code is still running, then send it again."); });
    });
    chatAppend("claude", "Say what to change on this screen. The reply appears here when the Claude session picks it up.");
  }
  if (CHAT_ON) buildChat();
})();
