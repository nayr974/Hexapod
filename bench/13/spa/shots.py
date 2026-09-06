#!/usr/bin/env python3
"""Headless-Firefox screenshots of the console's five views, with the token
seeded into sessionStorage from inside the page and never through a URL.

Why not `firefox --headless --screenshot <url>` on its own, which is what the
brief names: that mode renders the document and exits at load, so (a) it
cannot seed same-origin sessionStorage before the app boots -- a file:// or
other-origin bootstrap page has a different origin and shares no storage -- and
(b) it cannot wait for the view's fetches to land, so every shot would be an
empty skeleton or the token gate. So the same headless Firefox binary is driven
through geckodriver's WebDriver endpoint instead: navigate to the origin,
`sessionStorage.setItem(...)` via `execute/sync` (the token is passed as a
script ARGUMENT, so it is never in a URL and never in the page source), reload,
switch view by hash, wait for the view to have content, then screenshot.

The token is read from ~/.config/hexapod/brain.env in this process and is never
printed, never written to a file, and never put on a command line.
"""
from __future__ import annotations

import argparse
import base64
import json
import pathlib
import subprocess
import time
import urllib.error
import urllib.request

ENV_FILE = "~/.config/hexapod/brain.env"
KEY = "CONSOLE_TOKEN"
STORAGE_KEY = "hexapod.console.token"
GECKO = "/snap/bin/geckodriver"


def token(env_file: str = ENV_FILE) -> str:
    path = pathlib.Path(env_file).expanduser()
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith(KEY + "="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit(f"{KEY} is not in {env_file}")


def rq(method: str, url: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {url} -> {e.code}: {e.read().decode()[:600]}") from None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:18792")
    ap.add_argument("--out", default="bench/13/spa/screenshots")
    ap.add_argument("--port", type=int, default=4488)
    ap.add_argument("--width", type=int, default=1400)
    ap.add_argument("--height", type=int, default=900)
    ap.add_argument("--settle", type=float, default=3.0)
    a = ap.parse_args()

    out = pathlib.Path(a.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    tok = token()

    gecko = subprocess.Popen(
        [GECKO, "--host", "127.0.0.1", "--port", str(a.port), "--log", "error"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"geckodriver pid={gecko.pid} port={a.port}")
    base_wd = f"http://127.0.0.1:{a.port}"
    session = None
    report: dict = {"base": a.base, "views": [], "geckodriver_pid": gecko.pid}
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(base_wd + "/status", timeout=2)
                break
            except Exception:
                time.sleep(0.25)

        caps = {"capabilities": {"alwaysMatch": {
            "browserName": "firefox",
            "moz:firefoxOptions": {"args": ["-headless", "-width", str(a.width),
                                            "-height", str(a.height)]},
            "acceptInsecureCerts": True,
        }}}
        session = rq("POST", base_wd + "/session", caps)["value"]["sessionId"]
        s = f"{base_wd}/session/{session}"
        rq("POST", s + "/window/rect",
           {"width": a.width, "height": a.height, "x": 0, "y": 0})

        def go(url):
            rq("POST", s + "/url", {"url": url})

        def js(script, args=None):
            return rq("POST", s + "/execute/sync",
                      {"script": script, "args": args or []})["value"]

        def shot(path):
            b64 = rq("GET", s + "/screenshot")["value"]
            path.write_bytes(base64.b64decode(b64))
            return path.stat().st_size

        # 1. same origin, then seed sessionStorage with the token as a script
        #    ARGUMENT. Nothing about it touches the URL.
        go(a.base + "/console/")
        gate_visible = js("return !document.getElementById('gate').classList.contains('hidden');")
        report["gate_shown_without_a_token"] = bool(gate_visible)
        js("sessionStorage.setItem(arguments[0], arguments[1]);", [STORAGE_KEY, tok])
        # Reload so the app boots with the token already in storage. A hash
        # change alone is a same-document navigation: the script would not
        # re-run and the gate overlay would stay up.
        js("location.reload();")
        time.sleep(2.0)

        views = [("1", "overview"), ("2", "live"), ("3", "ledgers"),
                 ("4", "knobs"), ("5", "health"), ("6", "notyet")]
        for i, (n, view) in enumerate(views):
            t0 = time.time()
            go(f"{a.base}/console/#/{view}")
            if i == 0:
                # a cold load of the app: count what the document fetched
                time.sleep(a.settle)
                report["cold_load"] = js(
                    "const nav = performance.getEntriesByType('navigation')[0] || {};"
                    "return {requests: performance.getEntriesByType('resource').length + 1,"
                    " resources: performance.getEntriesByType('resource').map(r => "
                    "   ({name: r.name.split('?')[0], ms: Math.round(r.duration), "
                    "     bytes: r.transferSize})),"
                    " dom_content_loaded_ms: Math.round(nav.domContentLoadedEventEnd || 0),"
                    " load_ms: Math.round(nav.loadEventEnd || 0)};")
            else:
                time.sleep(a.settle)
            ready = js("const v = document.getElementById('view');"
                       "return {chars: v ? v.textContent.length : 0,"
                       " gate: !document.getElementById('gate').classList.contains('hidden'),"
                       " hash: location.hash, search: location.search,"
                       " nav_on: (document.querySelector('#nav a.on')||{}).dataset ?"
                       "   document.querySelector('#nav a.on').dataset.id : null};")
            # The token proof, run in the page: is the value anywhere it must
            # not be? Booleans only ever leave the browser.
            proof = js(
                "const t = arguments[0];"
                "return {in_dom: document.documentElement.outerHTML.includes(t),"
                " in_url: location.href.includes(t),"
                " in_title: document.title.includes(t),"
                " in_localstorage: JSON.stringify(Object.entries(localStorage)).includes(t),"
                " in_cookie: document.cookie.includes(t),"
                " in_sessionstorage: (sessionStorage.getItem(arguments[1]) === t)};", [tok, STORAGE_KEY])
            path = out / f"{n}-{view}.png"
            size = shot(path)
            entry = {"view": view, "file": str(path), "png_bytes": size,
                     "wall_s": round(time.time() - t0, 2), **ready, "token": proof}
            report["views"].append(entry)
            print(json.dumps(entry))

        # the lock button, and the gate on a fresh tab
        js("sessionStorage.removeItem(arguments[0]);", [STORAGE_KEY])
        go(a.base + "/console/")
        time.sleep(1.0)
        report["gate_after_lock"] = js(
            "return !document.getElementById('gate').classList.contains('hidden');")
        shot(out / "0-token-gate.png")
    finally:
        if session:
            try:
                rq("DELETE", f"{base_wd}/session/{session}")
            except SystemExit:
                pass
        gecko.terminate()
        try:
            gecko.wait(timeout=15)
        except subprocess.TimeoutExpired:
            gecko.kill()
    print(json.dumps(report, indent=1))
    (out.parent / "shots-report.json").write_text(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
