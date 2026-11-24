"""BRIEF 620: three DuckDuckGo requests from gx10-2, 15 s apart, each body kept.

(1) as ddgs asks (the 202 path): POST html.duckduckgo.com/html/ q, b, l;
(2) one unhurried lite GET; (3) one html POST with a browser form's headers.

  python bench/620/ddg_probe.py <out-dir>
"""

import datetime
import json
import sys
import time

import primp

OUT = sys.argv[1]
Q = "Deerhunter new album"
HTML = "https://html.duckduckgo.com/html/"
LITE = "https://lite.duckduckgo.com/lite/"
FORM = {"Referer": "https://html.duckduckgo.com/", "Origin": "https://html.duckduckgo.com",
        "Content-Type": "application/x-www-form-urlencoded"}


def client() -> primp.Client:
    return primp.Client(impersonate="random", impersonate_os="random", timeout=10)


def rec(name: str, ask) -> None:
    t0 = time.time()
    resp = ask()
    row = {"at": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
           "name": name, "status": resp.status_code, "url": resp.url,
           "bytes": len(resp.content), "ms": int((time.time() - t0) * 1000),
           "headers": {k: v for k, v in resp.headers.items() if k.lower() != "set-cookie"}}
    with open(f"{OUT}/{name}.html", "wb") as f:
        f.write(resp.content)
    print(json.dumps(row), flush=True)


rec("ddg1_ddgs_html_post",
    lambda: client().request("POST", HTML, data={"q": Q, "b": "", "l": "us-en"}))
time.sleep(15)
rec("ddg2_lite_get", lambda: client().request("GET", LITE, params={"q": Q}))
time.sleep(15)
rec("ddg3_html_form_post",
    lambda: client().request("POST", HTML, data={"q": Q, "b": "", "kl": "us-en"},
                             headers=FORM))
