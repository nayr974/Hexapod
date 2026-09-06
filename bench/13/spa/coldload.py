#!/usr/bin/env python3
"""How many requests a cold load of the console makes, and how long they take.

Same headless-Firefox-through-geckodriver harness as shots.py. The token is
seeded into sessionStorage from inside the page (never a URL), then the browser
is navigated away and back so the document really reloads, and the resource
timings are read 1.5 s later -- before the Overview's 5 s poll fires a second
round, which is what would otherwise inflate the count.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from shots import GECKO, STORAGE_KEY, rq, token  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:18792")
    ap.add_argument("--port", type=int, default=4489)
    ap.add_argument("--view", default="overview")
    a = ap.parse_args()

    tok = token()
    gecko = subprocess.Popen([GECKO, "--host", "127.0.0.1", "--port", str(a.port), "--log", "error"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base_wd = f"http://127.0.0.1:{a.port}"
    session = None
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(base_wd + "/status", timeout=2)
                break
            except Exception:
                time.sleep(0.25)
        caps = {"capabilities": {"alwaysMatch": {
            "browserName": "firefox",
            "moz:firefoxOptions": {"args": ["-headless", "-width", "1400", "-height", "900"]}}}}
        session = rq("POST", base_wd + "/session", caps)["value"]["sessionId"]
        s = f"{base_wd}/session/{session}"
        go = lambda u: rq("POST", s + "/url", {"url": u})  # noqa: E731
        js = lambda script, args=None: rq(  # noqa: E731
            "POST", s + "/execute/sync", {"script": script, "args": args or []})["value"]

        go(a.base + "/console/")
        js("sessionStorage.setItem(arguments[0], arguments[1]);", [STORAGE_KEY, tok])
        go("about:blank")
        t0 = time.time()
        go(f"{a.base}/console/#/{a.view}")
        time.sleep(1.5)
        out = js(
            "const nav = performance.getEntriesByType('navigation')[0] || {};"
            "return {view: location.hash,"
            " document: {name: location.pathname, ms: Math.round(nav.duration||0),"
            "   transfer_bytes: nav.transferSize, decoded_bytes: nav.decodedBodySize,"
            "   encoded_bytes: nav.encodedBodySize},"
            " dom_content_loaded_ms: Math.round(nav.domContentLoadedEventEnd||0),"
            " load_event_ms: Math.round(nav.loadEventEnd||0),"
            " resources: performance.getEntriesByType('resource').map(r => ({"
            "   name: r.name.split('?')[0], kind: r.initiatorType,"
            "   ms: Math.round(r.duration*10)/10, transfer_bytes: r.transferSize})),"
            " gate_up: !document.getElementById('gate').classList.contains('hidden'),"
            " chars: document.getElementById('view').textContent.length};")
        out["requests_total"] = 1 + len(out["resources"])
        out["wall_to_measure_s"] = round(time.time() - t0, 2)
        print(json.dumps(out, indent=1))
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
