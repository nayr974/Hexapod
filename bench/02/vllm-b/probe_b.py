#!/usr/bin/env python3
"""Task 02 Part B probes for the Tier B vLLM ladder on gx10-1.

The three verifications task 01's bench/01/vllm/probe.py does not cover, because
they are about the robot's own prompts rather than about generic filler:

  python probe_b.py prefix                 # step 2: two IDENTICAL ambient-appraiser
                                           #   prompts, cached_tokens on the second
  python probe_b.py json     [--n 5]       # step 5: the ambient appraiser's JSON
                                           #   verdict, parsed and shape-checked
  python probe_b.py floor    [--n 20]      # step 6: floor-classifier idle latency,
                                           #   TTFT + total, streaming, no deadline

Everything else in the Part B ladder is done with bench/01/vllm/probe.py, which
already honours VLLM_BASE and SERVED:

  VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b python bench/01/vllm/probe.py smoke
  VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b python bench/01/vllm/probe.py vision
  VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b python bench/01/vllm/probe.py tools

`floor` is a parameterised copy of bench/01/floor_probe.py: same prompts, same
sampling, same streaming TTFT measurement, but --base/--model/--n instead of the
hardcoded 127.0.0.1:8000 / tier-a / 10, so the Tier A number it is compared
against can be reproduced from the same code. bench/01/floor_probe.py is left
exactly as task 01 wrote it.

Prompts come from bench/01/loadgen.py's builders, so Part B measures the same
prompt shapes Part D will drive.  stdlib + httpx only.
"""

import argparse
import json
import statistics
import sys
import time

sys.path.insert(0, "/home/ryan/Repos/Hexapod/bench/01")

import httpx  # noqa: E402
import loadgen as L  # noqa: E402

DEF_BASE = "http://127.0.0.1:8004"
DEF_MODEL = "tier-b"

# The contract the ambient appraiser must answer in. Verbatim from
# loadgen.AMBIENT_SCHEMA, which is the last block of AMBIENT_PREFIX.
AMBIENT_KEYS = {
    "salience": int,
    "drive": str,
    "impulse": str,
    "suggest": str,
    "addressed": bool,
}
DRIVES = {"social", "curiosity", "care", "play", "restless", "calm"}
SUGGESTS = {"hold", "feel", "note", "act"}


def body(model, messages, max_tokens, priority, **kw):
    b = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "chat_template_kwargs": {"enable_thinking": False},
        "priority": priority,
    }
    b.update(kw)
    return b


# ------------------------------------------------------------------ step 2
def cmd_prefix(a):
    """Two identical ambient-appraiser prompts. The second must report
    cached_tokens > 0 in usage.prompt_tokens_details."""
    rng = L.Rng(L.stream_seed("ambient", 0))
    msgs = L.build_ambient_messages(rng)
    print("prompt: system=%d words + user=%d words (ambient appraiser shape)"
          % (len(msgs[0]["content"].split()), len(msgs[1]["content"].split())))
    with httpx.Client(timeout=300.0) as c:
        for run in (1, 2):
            t0 = time.monotonic()
            r = c.post(a.base + "/v1/chat/completions",
                       json=body(a.model, msgs, L.MAXTOK_AMBIENT, 1))
            dt = time.monotonic() - t0
            r.raise_for_status()
            u = r.json().get("usage") or {}
            d = u.get("prompt_tokens_details") or {}
            print("run %d: %.3fs prompt_tokens=%s completion_tokens=%s "
                  "cached_tokens=%s" % (run, dt, u.get("prompt_tokens"),
                                        u.get("completion_tokens"),
                                        d.get("cached_tokens")))
        m = c.get(a.base + "/metrics")
        for line in m.text.splitlines():
            if line.startswith(("vllm:prefix_cache_queries_total",
                                "vllm:prefix_cache_hits_total",
                                "vllm:gpu_prefix_cache_queries_total",
                                "vllm:gpu_prefix_cache_hits_total")):
                print("metrics:", line)


# ------------------------------------------------------------------ step 5
def cmd_json(a):
    """The ambient appraiser's JSON verdict, parsed and shape-checked.
    --response-format json_object turns on vLLM's guided decoding so the two
    can be compared; the point of the probe is whether it is needed."""
    extra = {}
    if a.response_format:
        extra["response_format"] = {"type": "json_object"}
    ok = 0
    with httpx.Client(timeout=300.0) as c:
        for k in range(a.n):
            rng = L.Rng(L.stream_seed("ambient", k))
            msgs = L.build_ambient_messages(rng)
            t0 = time.monotonic()
            r = c.post(a.base + "/v1/chat/completions",
                       json=body(a.model, msgs, L.MAXTOK_AMBIENT, 1, **extra))
            dt = time.monotonic() - t0
            r.raise_for_status()
            j = r.json()
            msg = j["choices"][0]["message"]
            txt = (msg.get("content") or "").strip()
            rc = msg.get("reasoning_content")
            u = j.get("usage") or {}
            verdict, why = None, ""
            try:
                verdict = json.loads(txt)
            except Exception as e:
                why = "not JSON: %s" % e
            if isinstance(verdict, dict):
                miss = [k2 for k2 in AMBIENT_KEYS if k2 not in verdict]
                bad = [k2 for k2, t in AMBIENT_KEYS.items()
                       if k2 in verdict and not isinstance(verdict[k2], t)]
                if miss:
                    why = "missing keys %s" % miss
                elif bad:
                    why = "wrong types %s" % bad
                elif verdict["drive"] not in DRIVES:
                    why = "drive %r not in enum" % verdict["drive"]
                elif verdict["suggest"] not in SUGGESTS:
                    why = "suggest %r not in enum" % verdict["suggest"]
                elif not 0 <= verdict["salience"] <= 10:
                    why = "salience %r out of 0-10" % verdict["salience"]
                else:
                    ok += 1
            elif verdict is not None:
                why = "top level is %s, not object" % type(verdict).__name__
            print("k=%d %.3fs prompt=%s completion=%s %s"
                  % (k, dt, u.get("prompt_tokens"), u.get("completion_tokens"),
                     "OK" if not why else "FAIL " + why))
            print("   reasoning_content=%r" % (rc if rc is None else rc[:80],))
            print("   content: %s" % txt.replace("\n", "\\n")[:300])
    print("\n%d/%d parsed and matched the contract shape "
          "(response_format=%s)" % (ok, a.n, bool(a.response_format)))
    return 0 if ok == a.n else 1


# ------------------------------------------------------------------ step 6
def cmd_floor(a):
    """Parameterised bench/01/floor_probe.py: floor-shaped TTFT and total on an
    otherwise idle server, streaming, with NO 1 s deadline."""
    ttfts, tots, cts, verdicts = [], [], [], []
    with httpx.Client(timeout=60.0) as c:
        for k in range(a.n):
            rng = L.Rng(L.stream_seed("floor", k))
            msgs = L.build_floor_messages(rng)
            b = body(a.model, msgs, L.MAXTOK_FLOOR, 1, stream=True,
                     stream_options={"include_usage": True})
            t0 = time.monotonic()
            ttft, ct, out = None, None, []
            with c.stream("POST", a.base + "/v1/chat/completions", json=b) as r:
                for line in r.iter_lines():
                    if not line.startswith("data: "):
                        continue
                    d = line[6:]
                    if d.strip() == "[DONE]":
                        break
                    o = json.loads(d)
                    if o.get("usage"):
                        ct = o["usage"].get("completion_tokens")
                    ch = o.get("choices") or []
                    if ch and (ch[0].get("delta") or {}).get("content"):
                        out.append(ch[0]["delta"]["content"])
                        if ttft is None:
                            ttft = time.monotonic() - t0
            tot = time.monotonic() - t0
            ttfts.append(ttft)
            tots.append(tot)
            cts.append(ct)
            verdicts.append("".join(out).strip())
            print("floor k=%d ttft=%s total=%.3fs completion_tokens=%s verdict=%r"
                  % (k, "%.3fs" % ttft if ttft else "None", tot, ct,
                     verdicts[-1][:40]))
    good = [t for t in ttfts if t]
    print("\n%s  model=%s  n=%d" % (a.base, a.model, a.n))
    print("IDLE server, no deadline: floor TTFT mean %.3fs median %.3fs "
          "min %.3fs max %.3fs" % (statistics.mean(good),
                                   statistics.median(good), min(good),
                                   max(good)))
    print("floor total  mean %.3fs median %.3fs min %.3fs max %.3fs"
          % (statistics.mean(tots), statistics.median(tots), min(tots),
             max(tots)))
    print("completion_tokens %s" % (cts,))
    print("\ntask 01 Tier A, same probe, 10 requests "
          "(bench/01/runs/final-60m/floor-probe-idle.txt):")
    print("  TTFT mean 0.402s median 0.417s min 0.289s max 0.426s")
    print("  total mean 0.537s median 0.550s")
    print("  -> this server is %.2fx Tier A on TTFT and %.2fx on total"
          % (statistics.mean(good) / 0.402, statistics.mean(tots) / 0.537))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", default=DEF_BASE)
    p.add_argument("--model", default=DEF_MODEL)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prefix")
    q = sub.add_parser("json")
    q.add_argument("--n", type=int, default=5)
    q.add_argument("--response-format", action="store_true")
    q = sub.add_parser("floor")
    q.add_argument("--n", type=int, default=20)
    a = p.parse_args()
    a.base = a.base.rstrip("/")
    sys.exit(globals()["cmd_" + a.cmd](a) or 0)


if __name__ == "__main__":
    main()
