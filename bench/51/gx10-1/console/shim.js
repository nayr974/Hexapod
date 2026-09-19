// ---------------------------------------------------------------------------
// A minimal DOM/host shim, so the REAL `console/index.html` script can be run
// under quickjs. Nothing in this file reimplements a handler: it supplies only
// what a browser supplies (document, elements, timers, EventSource, fetch,
// sessionStorage, location, window, console). The transcript logic under test
// is the bundle's own, evaluated verbatim after this.
// ---------------------------------------------------------------------------
var __errors = [];
var __timers = [];

function _classListFor(node) {
  return {
    add(c) { const s = new Set((node.className || "").split(/\s+/).filter(Boolean)); s.add(c); node.className = [...s].join(" "); },
    remove(c) { const s = new Set((node.className || "").split(/\s+/).filter(Boolean)); s.delete(c); node.className = [...s].join(" "); },
    contains(c) { return (node.className || "").split(/\s+/).includes(c); },
    toggle(c, on) { if (on === undefined) { this.contains(c) ? this.remove(c) : this.add(c); } else { on ? this.add(c) : this.remove(c); } }
  };
}

class Node {
  constructor(tag) {
    this.tagName = (tag || "").toUpperCase();
    this.childNodes = [];
    this.parentNode = null;
    this.className = "";
    this.attributes = {};
    this.dataset = {};
    this.style = {};
    this.value = "";
    this.scrollTop = 0; this.scrollHeight = 0;
    this._text = null;                       // set only on text nodes
    this._listeners = {};
    this.classList = _classListFor(this);
  }
  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  get textContent() {
    if (this._text !== null) return this._text;
    return this.childNodes.map(c => c.textContent).join("");
  }
  set textContent(v) {
    if (this._text !== null) { this._text = String(v); return; }
    for (const c of this.childNodes) c.parentNode = null;
    this.childNodes = [];
    if (v !== "" && v !== null && v !== undefined) {
      const t = document.createTextNode(String(v)); t.parentNode = this; this.childNodes.push(t);
    }
  }
  set innerHTML(v) { this.textContent = String(v); }
  get innerHTML() { return this.textContent; }
  appendChild(n) { if (n.parentNode) n.parentNode.removeChild(n); n.parentNode = this; this.childNodes.push(n); return n; }
  insertBefore(n, ref) {
    if (n.parentNode) n.parentNode.removeChild(n);
    const i = ref ? this.childNodes.indexOf(ref) : -1;
    n.parentNode = this;
    if (i < 0) this.childNodes.push(n); else this.childNodes.splice(i, 0, n);
    return n;
  }
  removeChild(n) { const i = this.childNodes.indexOf(n); if (i >= 0) { this.childNodes.splice(i, 1); n.parentNode = null; } return n; }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  setAttribute(k, v) { this.attributes[k] = String(v); }
  getAttribute(k) { return this.attributes[k]; }
  addEventListener(n, f) { (this._listeners[n] = this._listeners[n] || []).push(f); }
  removeEventListener() {}
  focus() {}
  querySelector() { return null; }
  querySelectorAll() { return []; }
}

const __byId = {};
const document = {
  createElement(tag) { return new Node(tag); },
  createTextNode(v) { const n = new Node("#text"); n._text = String(v); return n; },
  querySelector(sel) { return sel[0] === "#" ? (__byId[sel.slice(1)] || null) : null; },
  querySelectorAll() { return []; },
  addEventListener() {}
};
for (const id of ["c-brain", "chrome", "c-session", "c-stream", "d-stream", "gate",
                  "gate-err", "gate-form", "gate-token", "lock", "nav", "view"]) {
  const n = new Node("div"); n.id = id; __byId[id] = n;
}
__byId["c-stream"].appendChild(document.createTextNode("stream off"));

const window = { addEventListener() {} };
const console = {
  log(...a) { print(a.map(String).join(" ")); },
  warn(...a) { print("WARN " + a.map(String).join(" ")); },
  error(...a) { __errors.push(a.map(String).join(" ")); print("HANDLER ERROR: " + a.map(String).join(" ")); }
};
const location = { hash: "#/live", replace(h) { this.hash = h; } };
const _ss = new Map();
const sessionStorage = {
  getItem(k) { return _ss.has(k) ? _ss.get(k) : null; },
  setItem(k, v) { _ss.set(k, String(v)); },
  removeItem(k) { _ss.delete(k); }
};
sessionStorage.setItem("hexapod.console.token", "harness-token");   // so boot() runs

function setTimeout(fn, ms) { __timers.push(fn); return __timers.length; }
function setInterval(fn, ms) { __timers.push(fn); return __timers.length; }
function clearInterval() {}
function clearTimeout() {}

// The console's only network reads on the Live view are the two backfills.
// Both answer empty, so every bubble counted below came from a live event.
const __fetched = [];
function fetch(path, opts) {
  __fetched.push(path);
  return Promise.resolve({
    ok: true, status: 200, statusText: "OK",
    json() { return Promise.resolve({ turns: [], runs: [], ledger: [], count: 0, limit: 0 }); }
  });
}

// The SSE stub: it records the bundle's own per-event listeners and lets the
// driver hand them real `Event.sse()` payloads.
var __es = null;
class EventSource {
  constructor(url) { this.url = url; this.readyState = 1; this._l = {}; __es = this; }
  addEventListener(n, f) { (this._l[n] = this._l[n] || []).push(f); }
  close() { this.readyState = 2; }
  deliver(name, lastEventId, data) {
    for (const f of (this._l[name] || [])) f({ lastEventId: String(lastEventId), data });
  }
}

class URLSearchParams {
  constructor() { this._p = []; }
  append(k, v) { this._p.push([k, v]); }
  set(k, v) { this._p.push([k, v]); }
  toString() { return this._p.map(([k, v]) => encodeURIComponent(k) + "=" + encodeURIComponent(v)).join("&"); }
}
