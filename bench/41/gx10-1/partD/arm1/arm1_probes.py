#!/usr/bin/env python3
"""Task 41 Part D arm 1 -- two probes against the RUNNING engine, gx10-1.

  matrix   the 2x2 that reconciles results 28's 24.9 tok/s with results 40's
           20.83: thinking off/on x short/12k prompt, both rate formulas
           computed from the same streamed run.
  tenturn  ten streaming turns at the ten-turn arm's prompt size (results 26,
           p50 13,200 prompt tokens), send -> first delta.

Both send `"priority": 1` (inert on this engine: the live argv carries no
--scheduling-policy, so vLLM is on fcfs; sent because the brief asks for it),
temperature 0, and stream with include_usage.

CONTAMINATION.  The brain is live on this same engine and may not be stopped.
Every run's window is checked against brain.log (READ ONLY) with task 28's
three detectors -- first-token lines, turn spans, and the brain's own POSTs to
:18300 -- and a window is judged only once the log carries a line stamped at or
after the window end.  No verdict from emptiness.

Stdlib only.  Nothing is written outside --out-dir.
"""
from __future__ import annotations

import argparse, json, os, re, statistics as st, sys, time, urllib.request
from datetime import datetime, timezone

BASE = "http://127.0.0.1:18300"
MODEL = "qwen3.8-flash-next"
BRAIN_LOG = "/home/ryan/.local/state/hexapod/log/brain.log"
TAIL = 8 << 20

RE_TS = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3})")
RE_HELD = re.compile(r"yield: ambient jobs held \(([^)]*)\)")
RE_RESUMED = re.compile(r"yield: ambient jobs resumed after ([0-9.]+)s \(([^)]*)\)")


def utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond//1000:03d}Z"


def post(path: str, body: dict, timeout: float = 600.0):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def stream(body: dict, timeout: float = 600.0) -> dict:
    """One streaming chat completion.  Returns wall spans and usage."""
    body = dict(body, stream=True, stream_options={"include_usage": True})
    data = json.dumps(body).encode()
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=data,
                                 headers={"Content-Type": "application/json",
                                          "Accept": "text/event-stream"})
    t_send_wall = utc()
    t0 = time.monotonic()
    ttft = None          # first delta of ANY kind (content or reasoning)
    ttfc = None          # first CONTENT delta
    usage = None
    finish = None
    chunks = 0
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for raw in resp:
            off = time.monotonic() - t0
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                continue
            obj = json.loads(payload)
            if obj.get("usage"):
                usage = obj["usage"]
            for ch in obj.get("choices") or []:
                d = ch.get("delta") or {}
                if ch.get("finish_reason"):
                    finish = ch["finish_reason"]
                got = False
                if d.get("reasoning_content"):
                    got = True
                if d.get("content"):
                    got = True
                    if ttfc is None:
                        ttfc = off
                if got:
                    chunks += 1
                    if ttft is None:
                        ttft = off
    total = time.monotonic() - t0
    t_end_wall = utc()
    return {"t_send": iso(t_send_wall), "t_end": iso(t_end_wall),
            "ttft_s": ttft, "ttfc_s": ttfc, "total_s": total,
            "finish_reason": finish, "chunks": chunks, "usage": usage}


# --------------------------------------------------------------------------
# contamination -- task 28's three detectors, over brain.log, read only
# --------------------------------------------------------------------------

def read_log():
    size = os.path.getsize(BRAIN_LOG)
    start = max(0, size - TAIL)
    with open(BRAIN_LOG, "rb") as f:
        f.seek(start)
        blob = f.read().decode("utf-8", "replace")
    if start:
        blob = blob.split("\n", 1)[1] if "\n" in blob else blob
    events = []          # (dt, kind, text)
    last = None
    for line in blob.split("\n"):
        m = RE_TS.match(line)
        if not m:
            continue
        dt = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S,%f").replace(tzinfo=timezone.utc)
        last = dt
        if "127.0.0.1:18300" in line and "HTTP Request" in line:
            events.append((dt, "engine_post", line[:200]))
        elif RE_HELD.search(line):
            events.append((dt, "held", line[:200]))
        elif RE_RESUMED.search(line):
            events.append((dt, "resumed", line[:200]))
    return events, last


def verdict(t0: datetime, t1: datetime, settle_max: float = 30.0) -> dict:
    """clean / contaminated / unknown.  The log must have advanced past t1."""
    deadline = time.monotonic() + settle_max
    while True:
        events, last = read_log()
        if last is not None and last >= t1:
            break
        if time.monotonic() > deadline:
            return {"verdict": "unknown", "reason": "brain.log did not advance past the window",
                    "log_last": iso(last) if last else None, "hits": []}
        time.sleep(2.0)
    hits = [{"ts": iso(d), "kind": k, "line": t} for (d, k, t) in events if t0 <= d <= t1]
    # an open turn span that started before t0 and closed after t0
    open_span = False
    started = None
    for d, k, _ in events:
        if k == "held":
            started = d
        elif k == "resumed" and started is not None:
            if started < t0 <= d:
                open_span = True
            started = None
    return {"verdict": "contaminated" if (hits or open_span) else "clean",
            "hits": hits, "open_span": open_span, "log_last": iso(last)}


def parse_iso(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)


# --------------------------------------------------------------------------
# prompts
# --------------------------------------------------------------------------

PARA = (
    "The workshop bench holds a row of small brass fittings, each one turned on "
    "a lathe that has not been oiled since the spring. A coil of tinned wire sits "
    "beside a tin of flux, and the flux has gone the colour of weak tea. Someone "
    "has written a date on the lid in pencil and then rubbed most of it away. "
    "Under the bench there is a box of offcuts, sorted once by length and since "
    "then only by whoever reached for them last. "
)


def count_tokens(messages: list[dict], thinking: bool) -> int:
    r = post("/tokenize", {"model": MODEL, "messages": messages,
                           "add_generation_prompt": True,
                           "chat_template_kwargs": {"enable_thinking": thinking}})
    return int(r["count"])


def filler_for(target: int, user: str, thinking: bool) -> tuple[str, int]:
    """A deterministic system block sized so the whole prompt is ~target tokens."""
    lo, hi = 1, 400   # ~75 tokens per PARA, so 400 blocks is ~30k tokens: plenty
    best = None
    while lo <= hi:
        mid = (lo + hi) // 2
        sysblock = (PARA * mid)[: mid * len(PARA)]
        n = count_tokens([{"role": "system", "content": sysblock},
                          {"role": "user", "content": user}], thinking)
        if best is None or abs(n - target) < abs(best[1] - target):
            best = (sysblock, n)
        if n < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def body_for(messages, thinking, max_tokens):
    return {"model": MODEL, "messages": messages, "temperature": 0,
            "max_tokens": max_tokens, "priority": 1,
            "chat_template_kwargs": {"enable_thinking": thinking}}


def rates(run: dict) -> dict:
    u = run.get("usage") or {}
    comp = u.get("completion_tokens")
    out = {"completion_tokens": comp,
           "prompt_tokens": u.get("prompt_tokens"),
           "cached_tokens": (u.get("prompt_tokens_details") or {}).get("cached_tokens"),
           "reasoning_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens")}
    if comp and run.get("total_s"):
        out["rate_28_wall"] = comp / run["total_s"]
        if run.get("ttft_s") is not None and run["total_s"] > run["ttft_s"]:
            out["rate_40_decode"] = (comp - 1) / (run["total_s"] - run["ttft_s"])
    return out


def run_one(messages, thinking, max_tokens, label, log):
    r = stream(body_for(messages, thinking, max_tokens))
    r.update(rates(r))
    r["label"] = label
    r["thinking"] = thinking
    v = verdict(parse_iso(r["t_send"]), parse_iso(r["t_end"]))
    r["contamination"] = v
    def f(x, d=3):
        return "n/a" if x is None else f"{x:.{d}f}"
    log(f'  {label}: prompt={r.get("prompt_tokens")} cached={r.get("cached_tokens")} '
        f'completion={r.get("completion_tokens")} reasoning={r.get("reasoning_tokens")} '
        f'ttft={f(r.get("ttft_s"))}s total={f(r.get("total_s"))}s '
        f'rate28={f(r.get("rate_28_wall"))} rate40={f(r.get("rate_40_decode"))} '
        f'finish={r["finish_reason"]} verdict={v["verdict"]}')
    return r


def p(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    k = max(0, min(len(s) - 1, int(round(q * len(s) + 0.5)) - 1))
    return s[k]


def summarise(name, runs, key):
    clean = [r for r in runs if r["contamination"]["verdict"] == "clean" and r.get(key) is not None]
    vals = [r[key] for r in clean]
    return {"cell": name, "n_clean": len(clean), "n_all": len(runs),
            "p50": st.median(vals) if vals else None,
            "min": min(vals) if vals else None, "max": max(vals) if vals else None,
            "values": vals}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["matrix", "tenturn"])
    ap.add_argument("--out-dir", default=os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--long-tokens", type=int, default=12000)
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    lines = []

    def log(s):
        stamp = f"[{iso(utc())}] {s}"
        print(stamp, flush=True)
        lines.append(stamp)

    log(f"mode={a.mode} base={BASE} model={MODEL} priority=1 temperature=0")

    if a.mode == "matrix":
        short_user = "Count from 1 to 100, one number per line, nothing else."
        long_user = short_user
        sysblock, n = filler_for(a.long_tokens, long_user, False)
        log(f"long prompt built: {n} tokens via /tokenize (target {a.long_tokens}), "
            f"{len(sysblock)} chars of fixed filler, identical across runs")
        cells = [
            ("short-thinkoff", [{"role": "user", "content": short_user}], False, 900, a.runs),
            ("short-thinkon", [{"role": "user", "content": short_user}], True, 1200, a.runs),
            ("long12k-thinkoff", [{"role": "system", "content": sysblock},
                                  {"role": "user", "content": long_user}], False, 900, a.runs),
            ("long12k-thinkon", [{"role": "system", "content": sysblock},
                                 {"role": "user", "content": long_user}], True, 1200, 6),
        ]
        out = {"utc": iso(utc()), "cells": {}, "runs": []}
        for name, msgs, think, mt, nruns in cells:
            log(f"cell {name}: thinking={think} max_tokens={mt} runs={nruns} (+1 discarded warm-up)")
            run_one(msgs, think, mt, f"{name}-warmup", log)
            rs = []
            for i in range(nruns):
                rs.append(run_one(msgs, think, mt, f"{name}-{i+1:02d}", log))
                time.sleep(2.0)
            out["runs"] += rs
            out["cells"][name] = {
                "rate_28_wall": summarise(name, rs, "rate_28_wall"),
                "rate_40_decode": summarise(name, rs, "rate_40_decode"),
                "ttft_s": summarise(name, rs, "ttft_s"),
            }
        json.dump(out, open(os.path.join(a.out_dir, "matrix.json"), "w"), indent=1)
    else:
        users = []
        for line in open("/home/ryan/Repos/Hexapod/bench/10/inputs.tsv"):
            if line.startswith("#") or line.startswith("order\t"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 5:
                users.append(parts[4])
        users = users[:10]
        log(f"ten-turn arm inputs: {len(users)} from bench/10/inputs.tsv (the arm's own texts)")
        sysblock, n = filler_for(13200, users[0], False)
        log(f"prompt built: {n} tokens for turn 1 via /tokenize (target 13,200 = results 26's p50)")
        out = {"utc": iso(utc()), "runs": []}
        log("warm-up (discarded): seals the prefix in the engine's cache")
        run_one([{"role": "system", "content": sysblock},
                 {"role": "user", "content": users[0]}], False, 200, "tenturn-warmup", log)
        for i, u in enumerate(users):
            out["runs"].append(run_one([{"role": "system", "content": sysblock},
                                        {"role": "user", "content": u}], False, 200,
                                       f"tenturn-{i+1:02d}", log))
            time.sleep(2.0)
        out["ttft_s"] = summarise("tenturn", out["runs"], "ttft_s")
        out["prompt_tokens"] = summarise("tenturn", out["runs"], "prompt_tokens")
        out["cached_tokens"] = summarise("tenturn", out["runs"], "cached_tokens")
        json.dump(out, open(os.path.join(a.out_dir, "tenturn.json"), "w"), indent=1)

    with open(os.path.join(a.out_dir, f"{a.mode}.log"), "w") as f:
        f.write("\n".join(lines) + "\n")
    log("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
