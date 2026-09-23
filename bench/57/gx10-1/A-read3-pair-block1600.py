#!/usr/bin/env python3
"""read3-pair: does a voice TURN's request shape change vLLM's prefill rate,
at an identical uncached token count?  Stdlib only.

Arms (all streaming, max_tokens 8, temperature 0, thinking off):
  A baseline                [system P, user U]
  B + thinking_token_budget=21
  C + assistant prefix, continue_final_message=true, add_generation_prompt=false
P ~16,000 tokens, cached after warm-up.  U ~1,200 tokens, unique per request.
TTFT = wall time from send to the first streamed chunk whose delta carries a
role OR non-empty content (vLLM emits the role chunk with the first token).
"""
import argparse, json, random, statistics as st, sys, time, urllib.request

BASE = "http://127.0.0.1:18300"
URL = BASE + "/v1/chat/completions"
MODEL = "qwen3.8-flash-next"
BLOCK = 1600
P_TOKENS, U_TOKENS = 16000, 1200
WARM_MIN_CACHED = 15000
EST_TPW = 1.5            # tokens/word guess for --dry-run only; a real run calibrates
NATO = ("alpha bravo charlie delta echo foxtrot golf hotel india juliett kilo lima mike "
        "november oscar papa quebec romeo sierra tango uniform victor whiskey xray yankee zulu").split()
PREFIX_TEXT = ("Sure, here is the short answer you asked for, kept brief and plain "
               "so that it reads well when spoken aloud")          # ~20 words
ARMS = {"A": "baseline", "B": "+thinking_token_budget=21",
        "C": "+assistant prefix, continue_final_message, no gen prompt"}
RUN = time.time_ns()     # per-run nonce: U never matches a previous run's cache either
THINK_OFF = {"enable_thinking": False}


def words(n, rng=None):
    """Deterministic NATO filler (cycling), or a seeded random draw when rng is given."""
    if rng is None:
        return " ".join(NATO[i % len(NATO)] for i in range(n))
    return " ".join(rng.choice(NATO) for _ in range(n))


def post(body, timeout=300):
    req = urllib.request.Request(URL, json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def usage_of(u):
    d = u.get("prompt_tokens_details") or {}
    return u["prompt_tokens"], d.get("cached_tokens") or 0


def once(system, user):
    """Non-streaming 1-token request; returns (prompt_tokens, cached_tokens)."""
    body = {"model": MODEL, "max_tokens": 1, "temperature": 0, "chat_template_kwargs": THINK_OFF,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    with post(body) as r:
        return usage_of(json.load(r)["usage"])


def metrics():
    """One GET /metrics -> (running, waiting), summed over label sets; None if unreadable."""
    try:
        with urllib.request.urlopen(BASE + "/metrics", timeout=5) as r:
            text = r.read().decode()
    except Exception:
        return None, None
    vals = {}
    for line in text.splitlines():
        for k in ("running", "waiting"):
            if line.startswith(f"vllm:num_requests_{k}"):
                vals[k] = vals.get(k, 0.0) + float(line.rsplit(None, 1)[1])
    return tuple(int(vals[k]) if k in vals else None for k in ("running", "waiting"))


def turn(arm, system, user):
    """One streamed request for an arm; returns (ttft_s, prompt_tokens, cached_tokens)."""
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    body = {"model": MODEL, "messages": msgs, "stream": True, "max_tokens": 8, "temperature": 0,
            "stream_options": {"include_usage": True}, "chat_template_kwargs": THINK_OFF}
    if arm == "B":
        body["thinking_token_budget"] = 21
    if arm == "C":
        msgs.append({"role": "assistant", "content": PREFIX_TEXT})
        body.update(continue_final_message=True, add_generation_prompt=False)
    ttft = usage = None
    t0 = time.perf_counter()
    with post(body) as r:
        for raw in r:
            line = raw.decode().strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            chunk = json.loads(data)
            if ttft is None:
                for c in chunk.get("choices") or []:
                    d = c.get("delta") or {}
                    if d.get("role") or d.get("content"):
                        ttft = time.perf_counter() - t0
                        break
            if chunk.get("usage"):
                usage = chunk["usage"]
    if ttft is None or usage is None:
        raise RuntimeError("no first chunk or no usage in stream")
    return (ttft,) + usage_of(usage)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="print the plan and exit (no network)")
    ap.add_argument("--trials", type=int, default=6, help="trials per arm (default 6)")
    a = ap.parse_args()
    order = [(arm, t) for t in range(a.trials) for arm in ARMS]   # round-robin A,B,C,A,B,C...

    if a.dry_run:
        print(f"engine {URL}  model {MODEL}  block {BLOCK}")
        print(f"P ~{P_TOKENS} tok (~{round(P_TOKENS / EST_TPW)} NATO words at a guessed "
              f"{EST_TPW} tok/word; real run calibrates)   U ~{U_TOKENS} tok, unique per request")
        for k, v in ARMS.items():
            print(f"  arm {k}: {v}")
        print(f"trials/arm {a.trials}; order {' '.join(k for k, _ in order[:6])} ...; 2 s pause")
        print(f"requests: 2 calibration + 2 warm-up + {len(order)} measured = {len(order) + 4}")
        print("dry run: no request sent")
        return

    # Calibrate tokens-per-word from the difference of two prompts (template overhead cancels).
    p1, _ = once(words(1000), "x")
    p2, _ = once(words(2000), "x")
    tpw = (p2 - p1) / 1000
    P = words(round(P_TOKENS / tpw))
    u_words = round(U_TOKENS / tpw)
    print(f"calibrated {tpw:.3f} tok/word -> P {round(P_TOKENS / tpw)} words, U {u_words} words")

    # Warm-up: P + two distinct throwaway tails; the second must find P in the cache.
    # A prefix longer than one prefill chunk needs MORE THAN ONE pass to cache in
    # full: under mamba `align` the state is stored only at a chunk's end, so the
    # first pass caches up to the first chunk boundary (measured 2026-09-21 06:53Z:
    # 0 -> 8,800 -> 13,600 of a 13,679-token prompt over three passes). Warm until
    # the cached count stops growing, up to five passes.
    ca, prev = 0, -1
    for w in range(5):
        pt, ca = once(P, f"warm-up {RUN} pass {w}")
        print(f"warm-up pass {w}: prompt {pt}, cached {ca}")
        if ca == prev:
            break
        prev = ca
    if ca < WARM_MIN_CACHED:
        sys.exit(f"ABORT: warm-up cached {ca} < {WARM_MIN_CACHED}; prefix cache is not behaving "
                 "as assumed, so the pair would be meaningless.")

    rows = []
    for i, (arm, t) in enumerate(order):
        if i:
            time.sleep(2)
        running, waiting = metrics()                     # polled once, just before send
        rng = random.Random(f"{RUN}-{arm}-{t}")
        U = f"Trial tag {RUN}-{arm}-{t}. " + words(u_words, rng)   # unique from its first token
        row = dict(arm=arm, t=t, run=running, wait=waiting)
        try:
            ttft, pt, ca = turn(arm, P, U)
            row.update(ttft=ttft, pt=pt, ca=ca, un=pt - ca, rate=(pt - ca) / ttft)
        except Exception as e:
            row["err"] = str(e)
        rows.append(row)
        print(f"  sent {arm}#{t}", "error" if "err" in row else f"ttft {row['ttft']:.3f}s",
              file=sys.stderr)

    # KEEP RULE: equal uncached counts are the whole comparison.
    base = [r for r in rows if r["arm"] == "A" and "err" not in r]
    if not base:
        sys.exit("ABORT: no successful arm-A requests; nothing to compare against.")
    med_ca, med_un = st.median(r["ca"] for r in base), st.median(r["un"] for r in base)
    for r in rows:
        if "err" in r:
            r["drop"] = "error: " + r["err"]
        elif abs(r["ca"] - med_ca) > BLOCK:
            r["drop"] = f"cached {r['ca']} not within {BLOCK} of A median {med_ca:g}"
        elif abs(r["un"] - med_un) > 0.05 * med_un:
            r["drop"] = f"uncached {r['un']} not within 5% of A median {med_un:g}"

    print(f"\n{'arm':<4}{'#':>2} {'ttft_s':>7} {'prompt':>7} {'cached':>7} {'uncach':>7} "
          f"{'tok/s':>8}  run wait  keep")
    for r in rows:
        busy = " BUSY" if (r["run"] or 0) > 0 else ""
        if "err" in r:
            nums = f"{'-':>7} {'-':>7} {'-':>7} {'-':>7} {'-':>8}"
        else:
            nums = f"{r['ttft']:7.3f} {r['pt']:7d} {r['ca']:7d} {r['un']:7d} {r['rate']:8.0f}"
        print(f"{r['arm']:<4}{r['t']:>2} {nums}  {str(r['run']):>3} {str(r['wait']):>4}  "
              f"{'no' if 'drop' in r else 'yes'}{busy}")
    for r in rows:
        if "drop" in r:
            print(f"DROPPED {r['arm']}#{r['t']}: {r['drop']}")

    print(f"\nA median cached {med_ca:g}, A median uncached {med_un:g}")
    med_rate = {}
    for arm in ARMS:
        kept = [r for r in rows if r["arm"] == arm and "drop" not in r]
        if not kept:
            print(f"arm {arm}: n kept 0")
            continue
        rates = [r["rate"] for r in kept]
        med_rate[arm] = st.median(rates)
        print(f"arm {arm}: n kept {len(kept)}  median TTFT {st.median(r['ttft'] for r in kept):.3f}s  "
              f"median uncached {st.median(r['un'] for r in kept):g}  "
              f"median rate {med_rate[arm]:.0f} tok/s  range {min(rates):.0f}-{max(rates):.0f}")
    for arm in ("B", "C"):
        if arm in med_rate and "A" in med_rate:
            print(f"{arm}/A median rate ratio: {med_rate[arm] / med_rate['A']:.3f}")
    print("\nCAUTION: these numbers are only as clean as the 'run' column says; any row marked "
          "BUSY had another consumer on the engine at send.")


if __name__ == "__main__":
    main()
