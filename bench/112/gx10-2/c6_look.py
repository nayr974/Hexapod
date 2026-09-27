"""Render the Think page's two C.6 cards and read the DOM back.

The page is looked at over a SEEDED store and over an EMPTY one: a card that
draws "no writer" and one that draws 0 agree on every seeded row and part on
the empty store, which is the only place the difference shows.
"""
from __future__ import annotations
import base64, json, os, pathlib, subprocess, sys, time, urllib.request, urllib.error

BASE = os.environ.get("C1_BASE", "http://127.0.0.1:18793")
TOKEN, STORAGE_KEY = "c1-local-look-not-a-secret", "hexapod.console.token"
GECKO, PORT = "/snap/bin/geckodriver", int(os.environ.get("C1_WD", 4501))
OUT = pathlib.Path(sys.argv[1]).resolve()

def rq(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {url} -> {e.code}: {e.read().decode()[:800]}") from None

g = subprocess.Popen([GECKO, "--host", "127.0.0.1", "--port", str(PORT), "--log", "error"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
report = {}
try:
    wd = f"http://127.0.0.1:{PORT}"
    for _ in range(80):
        try: urllib.request.urlopen(wd + "/status", timeout=2); break
        except Exception: time.sleep(0.25)
    sid = rq("POST", wd + "/session", {"capabilities": {"alwaysMatch": {
        "browserName": "firefox",
        "moz:firefoxOptions": {"args": ["-headless", "-width", "1500", "-height", "1400"]}}}})["value"]["sessionId"]
    s = f"{wd}/session/{sid}"
    rq("POST", s + "/window/rect", {"width": 1500, "height": 1400, "x": 0, "y": 0})
    go = lambda u: rq("POST", s + "/url", {"url": u})
    js = lambda script, args=None: rq("POST", s + "/execute/sync",
                                      {"script": script, "args": args or []})["value"]
    go(BASE + "/console/")
    js("sessionStorage.setItem(arguments[0], arguments[1]);", [STORAGE_KEY, TOKEN])
    js("location.reload();"); time.sleep(3.0)
    go(BASE + "/console/#/think"); time.sleep(6.0)
    OUT.mkdir(parents=True, exist_ok=True)
    report = js("""
      const cards = Array.from(document.querySelectorAll('.grid > section.card'));
      const pick = t => cards.filter(c => c.querySelector('h2').textContent === t)[0] || null;
      const read = t => {
        const c = pick(t);
        if (!c) return null;
        const body = Array.from(c.querySelectorAll('tbody tr'));
        return {
          present: true,
          err: (c.querySelector('.err')||{}).textContent || null,
          loading: c.textContent.indexOf('loading') >= 0,
          tiles: Array.from(c.querySelectorAll('.tile')).map(x => ({
            k: x.querySelector('.k').textContent, v: x.querySelector('.v').textContent})),
          rows: body.filter(tr => tr.children.length > 1).map(tr =>
            Array.from(tr.children).map(td => td.textContent)),
          placeholder: body.filter(tr => tr.children.length === 1).length,
          titles: Array.from(c.querySelectorAll('[title]')).map(x => x.getAttribute('title')),
          notes: Array.from(c.querySelectorAll('p.note')).map(x => x.textContent),
          badges: Array.from(c.querySelectorAll('.b')).map(x => x.textContent),
          absent: Array.from(c.querySelectorAll('ul.absent li')).map(x => x.textContent),
          bad: c.querySelectorAll('.bad').length,
        };
      };
      return {cards: cards.map(c => c.querySelector('h2').textContent),
              errs: document.querySelectorAll('#view .err').length,
              curiosities: read('Curiosities'), reverie: read('Reverie'),
              leak: /hallway|flicker|kettle|looming|deadlines/.test(document.body.textContent)};
    """)
    (OUT / "c6-think.png").write_bytes(base64.b64decode(rq("GET", s + "/screenshot")["value"]))
finally:
    try: rq("DELETE", s)
    except Exception: pass
    g.terminate(); g.wait(timeout=20)
(OUT / "c6-look.json").write_text(json.dumps(report, indent=1))
print(json.dumps(report, indent=1))
