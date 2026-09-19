#!/usr/bin/env python3
"""Task 46 gx10-1 -- three arms on the first-call TTFT question.

arm1   engine direct at :18300, tonight's REAL shape: the brain's own aligned
       prefix (bootstrap sealed at 11,200 with the nine tool specs counted in),
       a prelude-shaped block to the live 12,000, a history region to ~17.6k,
       a DIFFERENT tail per call, the nine real tool specs, priority 0,
       thinking off, max_tokens 512 -- the body `gateway._body` builds
       (gateway.py:1019-1064) with the values `engine._burst_request`
       resolves (engine.py:3017-3040).
arm2   the same messages+tools through the brain gateway's own path, on a
       bench session id the Pi does not speak.
arm3   the engine's own TTFT: vllm:time_to_first_token_seconds, read as a
       histogram DELTA across each arm.

The stream is closed at the first delta: TTFT is recorded by then, and it
keeps the shared engine's decode load near zero.  Sequential, never
concurrent.  Nothing is started, stopped or restarted.
"""
from __future__ import annotations
import argparse, json, os, pathlib, re, statistics as st, sys, time, urllib.request
from datetime import datetime, timezone

BASE = "http://127.0.0.1:18300"
MODEL = "qwen3.8-flash-next"
HERE = pathlib.Path(__file__).parent
BRAIN_LOG = "/home/ryan/.local/state/hexapod/log/brain.log"
RE_TS = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3})")


def utc():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond//1000:03d}Z"


# ---------------------------------------------------------------- arm 3
BUCKETS = None

def metrics():
    """vLLM's own TTFT histogram + the request counters, as one snapshot."""
    with urllib.request.urlopen(BASE + "/metrics", timeout=15) as r:
        text = r.read().decode()
    out = {"buckets": {}, "count": None, "sum": None, "running": None, "waiting": None}
    for line in text.split("\n"):
        if line.startswith("vllm:time_to_first_token_seconds_bucket"):
            le = re.search(r'le="([^"]+)"', line).group(1)
            out["buckets"][le] = float(line.rsplit(" ", 1)[1])
        elif line.startswith("vllm:time_to_first_token_seconds_count"):
            out["count"] = float(line.rsplit(" ", 1)[1])
        elif line.startswith("vllm:time_to_first_token_seconds_sum"):
            out["sum"] = float(line.rsplit(" ", 1)[1])
        elif line.startswith("vllm:num_requests_running"):
            out["running"] = float(line.rsplit(" ", 1)[1])
        elif line.startswith("vllm:num_requests_waiting"):
            out["waiting"] = float(line.rsplit(" ", 1)[1])
    return out


def hist_delta(a, b):
    """The per-bucket delta, and the mean TTFT over exactly the requests that
    landed between the two snapshots.  Trustworthy only when the count delta
    is the number of calls the arm made."""
    d = {le: b["buckets"][le] - a["buckets"][le] for le in b["buckets"]}
    n = b["count"] - a["count"]
    s = b["sum"] - a["sum"]
    edges = sorted((float(k) for k in d if k != "+Inf"))
    # cumulative -> per-bucket
    per, prev = {}, 0.0
    for le in [f"{e:g}" for e in edges] + ["+Inf"]:
        key = le if le in d else next(k for k in d if k not in per and float(k) == float(le))
        per[key] = d[key] - prev
        prev = d[key]
    return {"n": n, "sum_s": s, "mean_s": (s / n) if n else None,
            "per_bucket": {k: v for k, v in per.items() if v}}


# ---------------------------------------------------------------- arm 1
def stream_engine(body, stop_at_first=True, timeout=300.0):
    data = json.dumps(body).encode()
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=data,
                                 headers={"Content-Type": "application/json"})
    t0 = time.monotonic()
    t_send = utc()
    ttft = ttfc = None
    finish = None
    usage = None
    resp = urllib.request.urlopen(req, timeout=timeout)
    t_hdr = time.monotonic() - t0
    try:
        for raw in resp:
            off = time.monotonic() - t0
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                break
            obj = json.loads(payload)
            if obj.get("usage"):
                usage = obj["usage"]
            for ch in obj.get("choices") or []:
                d = ch.get("delta") or {}
                if ch.get("finish_reason"):
                    finish = ch["finish_reason"]
                got = bool(d.get("reasoning_content") or d.get("reasoning") or d.get("content")
                           or d.get("tool_calls"))
                if d.get("content") and ttfc is None:
                    ttfc = off
                if got and ttft is None:
                    ttft = off
                    if stop_at_first:
                        return {"t_send": iso(t_send), "ttft_s": ttft, "ttfc_s": ttfc,
                                "headers_s": t_hdr, "aborted": True,
                                "finish_reason": finish, "usage": usage,
                                "t_end": iso(utc())}
    finally:
        resp.close()
    return {"t_send": iso(t_send), "ttft_s": ttft, "ttfc_s": ttfc, "headers_s": t_hdr,
            "aborted": False, "finish_reason": finish, "usage": usage, "t_end": iso(utc())}


def live_body(messages, tools):
    """`gateway._body(stream=True)` with `_burst_request`'s resolved values.

    temperature: absent (the turn path never sets it, types.py:147).
    thinking_token_budget: 21, which IS sent with thinking off (gateway.py:1041).
    """
    return {"model": MODEL, "messages": messages, "priority": 0,
            "chat_template_kwargs": {"enable_thinking": False},
            "max_tokens": 512, "thinking_token_budget": 21,
            "tools": tools, "stream": True,
            "stream_options": {"include_usage": True}}


# ------------------------------------------------------------ brain quiet?
def log_tail_stamp():
    size = os.path.getsize(BRAIN_LOG)
    with open(BRAIN_LOG, "rb") as f:
        f.seek(max(0, size - (1 << 20)))
        blob = f.read().decode("utf-8", "replace")
    last = None
    turns = 0
    for line in blob.split("\n"):
        m = RE_TS.match(line)
        if m:
            last = m.group(1)
        if "yield: ambient jobs held (first token" in line:
            turns += 1
    return last, turns, size


def p50(v):
    return st.median(v) if v else None


def pct(v, q):
    s = sorted(v)
    if not s:
        return None
    k = max(0, min(len(s) - 1, int(round(q * len(s) + 0.5)) - 1))
    return s[k]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", choices=["1", "2"], default="1")
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--gateway-url", default="")
    ap.add_argument("--session", default="bench-46-gx10-1")
    a = ap.parse_args()

    spec = json.load(open(HERE / "prompt.json"))
    tools, prefix, tails = spec["tools"], spec["prefix"], spec["tails"]
    assert len(tools) == 9

    log = []
    def say(s):
        print(s, flush=True)
        log.append(s)

    say(f"# task 46 arm {a.arm}  started {iso(utc())}")
    say(f"# stable region {spec['stable_tokens']} tokens, 9 tool specs, "
        f"priority 0, thinking off, max_tokens 512, stream closed at first delta")

    def call(tail):
        msgs = [{"role": "system", "content": prefix},
                {"role": "user", "content": tail}]
        return stream_engine(live_body(msgs, tools))

    # one discarded warm-up: the stable region is identical across the ten, so
    # this seals it exactly as the live prefix warm seals the live one.
    say("warm-up (discarded) ...")
    w = call(spec["warm_tail"])
    say(f"  warm-up ttft={w['ttft_s']:.3f}s (cold side of the stable region)")

    m0 = metrics()
    before_stamp, before_turns, _ = log_tail_stamp()
    runs = []
    for i, tail in enumerate(tails[:a.runs]):
        r = call(tail)
        r["i"] = i
        runs.append(r)
        say(f"  run {i}: ttft={r['ttft_s']:.3f}s headers={r['headers_s']:.3f}s")
        time.sleep(1.0)     # sequential, and a beat of quiet between calls
    after_stamp, after_turns, _ = log_tail_stamp()
    m1 = metrics()

    vals = [r["ttft_s"] for r in runs if r["ttft_s"] is not None]
    eng = hist_delta(m0, m1)
    out = {
        "arm": a.arm, "n": len(vals), "runs": runs,
        "p50_s": p50(vals), "p90_s": pct(vals, 0.90), "min_s": min(vals), "max_s": max(vals),
        "warmup_ttft_s": w["ttft_s"],
        "engine_metric": eng,
        "metrics_before": m0, "metrics_after": m1,
        "brain_turns_in_window": after_turns - before_turns,
        "log_last_before": before_stamp, "log_last_after": after_stamp,
        "stable_tokens": spec["stable_tokens"],
    }
    say(f"\narm {a.arm}: n={len(vals)}  p50={out['p50_s']*1000:.0f} ms  "
        f"p90={out['p90_s']*1000:.0f}  min={out['min_s']*1000:.0f}  max={out['max_s']*1000:.0f}")
    say(f"engine histogram delta: n={eng['n']} mean={eng['mean_s'] and round(eng['mean_s'],3)} s "
        f"buckets={eng['per_bucket']}")
    say(f"engine queue at snapshots: running {m0['running']}->{m1['running']}, "
        f"waiting {m0['waiting']}->{m1['waiting']}")
    say(f"brain first-token lines inside the window: {after_turns - before_turns}")
    json.dump(out, open(HERE / f"arm{a.arm}.json", "w"), indent=1)
    open(HERE / f"arm{a.arm}.log", "w").write("\n".join(log) + "\n")
    say(f"wrote arm{a.arm}.json")


if __name__ == "__main__":
    main()
