#!/usr/bin/env python3
"""Task 53 B.2 -- what a large embeds body costs a concurrent probe on Tier B.

Keep rule: bench/53/gx10-2/B-keep-rule.txt, committed BEFORE this ran.
Every request is kept, including failures: a rejected POST still parsed, and the
parse is the cost being measured.

The probe is a small streaming chat completion. Two numbers per probe:
  send_first_byte_s  send -> first byte of the HTTP response
  ttft_s             send -> first CONTENT token (not the first byte, which is
                     headers; the read(n)-vs-read1 defect of 2026-09-19 is why
                     these are separate columns and why neither is called TTFB)
"""
import argparse, base64, json, os, sys, time, datetime, threading, urllib.request, urllib.error

def now(): return datetime.datetime.now(datetime.timezone.utc)
def ts(t): return t.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

BASE = "http://192.168.200.2:8004"
MODEL = "tier-b"
# Tier B is keyed. The key is read from the environment this program is given and
# is NEVER printed, logged or written to any output file.
_K = os.environ.get("TIERB_KEY", "")
HDRS = {"Content-Type": "application/json"}
if _K: HDRS["Authorization"] = "Bearer " + _K

def probe(tag, out, lock):
    body = json.dumps({"model": MODEL, "stream": True, "max_tokens": 24,
                       "messages": [{"role": "user", "content": "Count from one to five."}]}).encode()
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=body,
                                 headers=dict(HDRS))
    t0 = now(); fb = None; ttft = None; chunks = []; status = "200"
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            while True:
                c = r.readline()
                if not c: break
                if fb is None: fb = now()
                s = c.decode("utf-8", "replace").strip()
                if not s.startswith("data: "): continue
                if s == "data: [DONE]": break
                try: d = json.loads(s[6:])
                except Exception: continue
                # Tier B runs --reasoning-parser qwen3: the stream's deltas carry
                # "reasoning", and the FIRST delta carries content:"" (empty).
                # TTFT is the first NON-EMPTY token of either field; taking
                # "content" alone measured nothing at all on the first run.
                dl = (d.get("choices") or [{}])[0].get("delta", {}) or {}
                tok = dl.get("content") or dl.get("reasoning") or dl.get("reasoning_content")
                if tok:
                    if ttft is None: ttft = now()
                    chunks.append(tok)
    except urllib.error.HTTPError as e:
        fb = now(); status = str(e.code); e.read()
    except Exception as e:
        status = "ERR:" + type(e).__name__
    t1 = now()
    row = dict(kind="probe", tag=tag, send_utc=ts(t0), status=status,
               send_first_byte_s=None if fb is None else round((fb-t0).total_seconds(), 4),
               ttft_s=None if ttft is None else round((ttft-t0).total_seconds(), 4),
               total_s=round((t1-t0).total_seconds(), 4), n_chunks=len(chunks),
               chunks="".join(chunks)[:120])
    with lock: out.append(row)

def big_post(tag, payload_b64, out, lock):
    body = json.dumps({"model": MODEL, "max_tokens": 1,
        "messages": [{"role": "user", "content": [
            {"type": "image_embeds", "image_embeds": payload_b64},
            {"type": "text", "text": "describe"}]}]}).encode()
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=body,
                                 headers=dict(HDRS))
    t0 = now(); fb = None; status = "200"; n = 0
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            d = r.read(); fb = now(); n = len(d)
    except urllib.error.HTTPError as e:
        fb = now(); d = e.read(); n = len(d); status = str(e.code)
    except Exception as e:
        status = "ERR:" + type(e).__name__
    t1 = now()
    row = dict(kind="post", tag=tag, send_utc=ts(t0), status=status,
               req_bytes=len(body),
               send_first_byte_s=None if fb is None else round((fb-t0).total_seconds(), 4),
               total_s=round((t1-t0).total_seconds(), 4), resp_bytes=n)
    with lock: out.append(row)

ap = argparse.ArgumentParser()
ap.add_argument("--arm", required=True, choices=["R0", "R1", "R2", "R3"])
ap.add_argument("--n", type=int, default=12)
ap.add_argument("--bytes", type=int, default=0, help="raw bytes to base64 into the body")
ap.add_argument("--payload-file", help="base64 of a REAL torch-serialised tensor. Zero bytes "
                "base64d are NOT a measurement of the parse: vLLM image_embeds runs torch.load "
                "on the decoded bytes and a raw-zero body fails there in ~38 ms, measuring the "
                "base64 decode alone. Verified on Tier B 2026-09-20T09:05Z.")
ap.add_argument("--out", required=True)
a = ap.parse_args()

rows = []; lock = threading.Lock()
if a.payload_file:
    payload = open(a.payload_file).read()
elif a.bytes:
    payload = base64.b64encode(b"\0" * a.bytes).decode()
else:
    payload = ""
if payload:
    print("# %s payload: %d base64 B" % (a.arm, len(payload)), file=sys.stderr)

if a.arm == "R0":
    for i in range(a.n):
        probe("R0", rows, lock); time.sleep(0.4)
elif a.arm in ("R1", "R2"):
    for off in (0.0, 0.020, 0.050):
        for i in range(a.n):
            t = threading.Thread(target=big_post, args=("%s+%dms" % (a.arm, int(off*1000)), payload, rows, lock))
            t.start(); time.sleep(off)
            probe("%s+%dms" % (a.arm, int(off*1000)), rows, lock)
            t.join(); time.sleep(0.5)
elif a.arm == "R3":
    # R3 needs a TRUE 20 Hz stream, so its probe must be cheap. A full streaming
    # completion takes ~1.2 s, which made the first R3 an 0.8 Hz stream of
    # completions and could not have shown a gap shorter than 1.2 s. GET /health
    # is the right instrument here: the question is whether the server STALLS
    # while parsing, and a blocked event loop stalls /health too.
    def ping(tag):
        t0 = now(); status = "200"
        try:
            req = urllib.request.Request(BASE + "/health", headers=dict(HDRS))
            with urllib.request.urlopen(req, timeout=30) as r: r.read()
        except urllib.error.HTTPError as e:
            status = str(e.code); e.read()
        except Exception as e:
            status = "ERR:" + type(e).__name__
        t1 = now()
        with lock:
            rows.append(dict(kind="ping", tag=tag, send_utc=ts(t0), status=status,
                             rtt_s=round((t1-t0).total_seconds(), 4)))
    stop = threading.Event()
    def stream():
        nxt = time.time()
        while not stop.is_set():
            ping("R3"); nxt += 0.05
            d = nxt - time.time()
            if d > 0: time.sleep(d)
    th = threading.Thread(target=stream); th.start()
    time.sleep(2.0)
    big_post("R3-body", payload, rows, lock)
    time.sleep(2.0)
    stop.set(); th.join()

with open(a.out, "w") as f:
    for r in rows: f.write(json.dumps(r) + "\n")
print("# %s: %d rows -> %s" % (a.arm, len(rows), a.out), file=sys.stderr)
