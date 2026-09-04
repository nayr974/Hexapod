#!/usr/bin/env python3
"""Task 01 Part D probes for the Tier A vLLM ladder on gx10-1.

One subcommand per ladder step's verification. Stdlib + httpx only (httpx is in
the venv at /home/ryan/venvs/vllm). Never writes to the model cache.

  python probe.py smoke            # step 1: health, /v1/models, 8-token completion
  python probe.py prefix           # step 2: two identical ~16k prompts, cached_tokens + metrics
  python probe.py mtp              # step 4: 10 x 150-token requests, acceptance from /metrics
  python probe.py perf   --tag X   # step 4/5: 1x16k + 4x2k prompts, TTFT + decode tok/s
  python probe.py tools            # step 6: one get_weather tool definition
  python probe.py vision           # step 7: 1 image and 4 images, stdlib-generated PNGs
  python probe.py bigctx           # final: one ~63k-token prompt
  python probe.py metrics [prefix] # dump matching /metrics counters
"""

import argparse, base64, json, os, struct, sys, time, zlib

import httpx

BASE = os.environ.get("VLLM_BASE", "http://127.0.0.1:8000")
MODEL = os.environ.get("SERVED", "tier-a")
# Non-thinking sampling from the model's vLLM recipe (scoping.md 1.6).
SAMPLING = {"temperature": 0.7, "top_p": 0.8, "presence_penalty": 1.5,
            "chat_template_kwargs": {"enable_thinking": False}}


def client(timeout=1800.0):
    return httpx.Client(base_url=BASE, timeout=timeout)


def filler(n_words, seed_word="alpha"):
    """Deterministic long text. ~1 token/word for these short ASCII words."""
    words = []
    for i in range(n_words):
        words.append("%s%04d" % (seed_word, i % 997))
        if i % 12 == 11:
            words.append("\n")
    return " ".join(words)


def ntokens(c, text):
    r = c.post("/tokenize", json={"model": MODEL, "prompt": text})
    r.raise_for_status()
    return r.json()["count"]


def build_prompt(c, target_tokens, seed_word="alpha"):
    """Deterministic filler sized to within +/-2% of target_tokens.

    Scales the word count in BOTH directions: these filler words tokenize to
    several tokens each, so a first guess of one word per token overshoots by ~4x.
    """
    n = max(16, int(target_tokens * 0.30))
    best = None
    for _ in range(14):
        t = filler(n, seed_word)
        got = ntokens(c, t)
        if best is None or abs(got - target_tokens) < abs(best[1] - target_tokens):
            best = (t, got)
        if target_tokens <= got <= target_tokens * 1.02:
            return t, got
        n = max(16, int(n * (target_tokens / max(got, 1))) + 4)
    return best


def get_metrics(c, patterns):
    r = c.get("/metrics")
    r.raise_for_status()
    out = {}
    for line in r.text.splitlines():
        if line.startswith("#"):
            continue
        for p in patterns:
            if line.startswith(p):
                name, _, val = line.rpartition(" ")
                try:
                    out[name.strip()] = float(val)
                except ValueError:
                    pass
    return out


def chat(c, messages, max_tokens=150, stream=False, extra=None, timeout=None):
    body = {"model": MODEL, "messages": messages, "max_tokens": max_tokens}
    body.update(SAMPLING)
    if extra:
        body.update(extra)
    if stream:
        body["stream"] = True
        body["stream_options"] = {"include_usage": True}
        t0 = time.time()
        ttft = None
        ntok = 0
        usage = None
        text = []
        with c.stream("POST", "/v1/chat/completions", json=body) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line.startswith("data: "):
                    continue
                payload = line[6:]
                if payload == "[DONE]":
                    break
                d = json.loads(payload)
                if d.get("usage"):
                    usage = d["usage"]
                for ch in d.get("choices", []):
                    delta = ch.get("delta") or {}
                    piece = delta.get("content") or delta.get("reasoning_content")
                    if piece:
                        if ttft is None:
                            ttft = time.time() - t0
                        ntok += 1
                        text.append(piece)
        total = time.time() - t0
        return {"ttft": ttft, "total": total, "chunks": ntok,
                "decode_tps": (ntok - 1) / (total - ttft) if ttft and total > ttft and ntok > 1 else None,
                "usage": usage, "text": "".join(text)}
    r = c.post("/v1/chat/completions", json=body)
    r.raise_for_status()
    return r.json()


# ---------------------------------------------------------------- step 1
def cmd_smoke(a):
    with client() as c:
        t0 = time.time()
        print("GET /health ->", c.get("/health").status_code, "in %.2fs" % (time.time() - t0))
        print("GET /v1/models ->", json.dumps(c.get("/v1/models").json())[:600])
        t0 = time.time()
        d = chat(c, [{"role": "user", "content": "Say hello in five words."}], max_tokens=8)
        print("wall %.3fs" % (time.time() - t0))
        m = d["choices"][0]["message"]
        print("content   :", repr(m.get("content")))
        if m.get("reasoning_content"):
            print("reasoning :", repr(m["reasoning_content"])[:200])
        print("usage     :", json.dumps(d.get("usage")))


# ---------------------------------------------------------------- step 2
def cmd_prefix(a):
    with client() as c:
        text, got = build_prompt(c, 16000)
        print("built prompt: %d tokens (tokenizer count)" % got)
        pats = ["vllm:prefix_cache_hits_total", "vllm:prefix_cache_queries_total",
                "vllm:gpu_prefix_cache_hits_total", "vllm:gpu_prefix_cache_queries_total"]
        before = get_metrics(c, pats)
        print("metrics before:", json.dumps(before, indent=2))
        msgs = [{"role": "system", "content": text},
                {"role": "user", "content": "In one sentence: what is the first token of the text above?"}]
        for i in (1, 2):
            t0 = time.time()
            d = chat(c, msgs, max_tokens=16)
            u = d["usage"]
            print("request %d: wall %.2fs prompt_tokens=%s cached_tokens=%s" % (
                i, time.time() - t0, u.get("prompt_tokens"),
                (u.get("prompt_tokens_details") or {}).get("cached_tokens")))
            print("   usage:", json.dumps(u))
        after = get_metrics(c, pats)
        print("metrics after:", json.dumps(after, indent=2))
        print("DELTA:", json.dumps({k: after.get(k, 0) - before.get(k, 0) for k in set(after) | set(before)}, indent=2))


# ---------------------------------------------------------------- step 4
def cmd_mtp(a):
    pats = ["vllm:spec_decode_num_accepted_tokens", "vllm:spec_decode_num_draft_tokens",
            "vllm:spec_decode_num_emitted_tokens", "vllm:spec_decode_"]
    with client() as c:
        before = get_metrics(c, pats)
        print("metrics before:", json.dumps(before, indent=2))
        for i in range(10):
            d = chat(c, [{"role": "user", "content":
                          "Question %d: explain in about 120 words how a hexapod robot walks with a tripod gait." % i}],
                     max_tokens=150)
            print("  req %d done, completion_tokens=%s" % (i, d["usage"]["completion_tokens"]))
        after = get_metrics(c, pats)
        print("metrics after:", json.dumps(after, indent=2))
        delta = {k: after.get(k, 0) - before.get(k, 0) for k in set(after) | set(before)}
        print("DELTA:", json.dumps(delta, indent=2))
        acc = sum(v for k, v in delta.items() if "num_accepted_tokens_total" in k)
        drf = sum(v for k, v in delta.items() if "num_draft_tokens_total" in k)
        if drf:
            print("ACCEPTANCE RATE = %.4f  (%d accepted / %d drafted)" % (acc / drf, acc, drf))
        else:
            print("ACCEPTANCE RATE: no draft tokens counted -> drafter inactive")


# ---------------------------------------------------------------- step 4/5 perf
def cmd_perf(a):
    with client() as c:
        big, bigtok = build_prompt(c, 16000, "delta")
        small, smalltok = build_prompt(c, 2000, "gamma")
        print("prompt sizes: big=%d tok  small=%d tok" % (bigtok, smalltok))
        jobs = [("16k", big)] + [("2k-%d" % i, small) for i in range(4)]
        rows = []
        for name, ctx in jobs:
            msgs = [{"role": "system", "content": ctx},
                    {"role": "user", "content": "Summarize the structure of the text above in about 120 words."}]
            r = chat(c, msgs, max_tokens=150, stream=True)
            rows.append((name, r))
            print("%-7s ttft=%.3fs total=%.3fs chunks=%d decode=%s usage=%s" % (
                name, r["ttft"] or -1, r["total"], r["chunks"],
                ("%.2f tok/s" % r["decode_tps"]) if r["decode_tps"] else "n/a",
                json.dumps(r["usage"])))
        print("\n=== SUMMARY tag=%s ===" % a.tag)
        for name, r in rows:
            ct = (r["usage"] or {}).get("completion_tokens")
            tps = (ct - 1) / (r["total"] - r["ttft"]) if ct and r["ttft"] and r["total"] > r["ttft"] else None
            print("%-7s TTFT %.3f s   decode %s tok/s   completion_tokens=%s" % (
                name, r["ttft"] or -1, ("%.2f" % tps) if tps else "n/a", ct))


# ---------------------------------------------------------------- step 6
def cmd_tools(a):
    tools = [{"type": "function", "function": {
        "name": "get_weather",
        "description": "Get the current weather for a city.",
        "parameters": {"type": "object", "properties": {
            "city": {"type": "string", "description": "City name"},
            "unit": {"type": "string", "enum": ["celsius", "fahrenheit"]}},
            "required": ["city"]}}}]
    with client() as c:
        body = {"model": MODEL, "max_tokens": 256, "tools": tools, "tool_choice": "auto",
                "messages": [{"role": "user", "content": "What is the weather in Calgary right now? Use celsius."}]}
        body.update(SAMPLING)
        r = c.post("/v1/chat/completions", json=body)
        print("HTTP", r.status_code)
        print(json.dumps(r.json(), indent=2)[:4000])


# ---------------------------------------------------------------- step 7 images
def _png(w, h, pixfn):
    """Minimal stdlib PNG encoder. pixfn(x,y) -> (r,g,b)."""
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            raw.extend(pixfn(x, y))
    def chunk(tag, data):
        c = tag + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def images():
    N = 224
    def red(x, y):
        return (220, 30, 30) if 40 <= x < 184 and 40 <= y < 184 else (255, 255, 255)
    def blue(x, y):
        return (30, 60, 220) if (x - 112) ** 2 + (y - 112) ** 2 < 72 ** 2 else (255, 255, 255)
    def green(x, y):
        return (30, 180, 60) if 90 <= y < 134 else (255, 255, 255)
    def yellow(x, y):
        # upward triangle
        return (240, 220, 40) if y > 180 - (x if x < 112 else 224 - x) * 1.4 and y < 190 else (255, 255, 255)
    specs = [("red square on white", red), ("blue circle on white", blue),
             ("green horizontal stripe on white", green), ("yellow triangle on white", yellow)]
    return [(desc, "data:image/png;base64," + base64.b64encode(_png(N, N, fn)).decode())
            for desc, fn in specs]


def cmd_vision(a):
    imgs = images()
    outdir = a.save
    if outdir:
        os.makedirs(outdir, exist_ok=True)
        for i, (desc, url) in enumerate(imgs):
            with open(os.path.join(outdir, "img%d.png" % i), "wb") as f:
                f.write(base64.b64decode(url.split(",", 1)[1]))
        print("saved PNGs to", outdir)
    with client() as c:
        for label, subset in (("ONE IMAGE", imgs[:1]), ("FOUR IMAGES", imgs)):
            content = [{"type": "image_url", "image_url": {"url": u}} for _, u in subset]
            content.append({"type": "text", "text":
                            "Describe each image you were given, in order. One short sentence each: "
                            "name the dominant colour and the shape."})
            print("\n===== %s (ground truth: %s) =====" % (label, "; ".join(d for d, _ in subset)))
            body = {"model": MODEL, "max_tokens": 300,
                    "messages": [{"role": "user", "content": content}]}
            body.update(SAMPLING)
            r = c.post("/v1/chat/completions", json=body)
            print("HTTP", r.status_code)
            j = r.json()
            if "choices" in j:
                print("RESPONSE VERBATIM:\n" + (j["choices"][0]["message"].get("content") or ""))
                print("usage:", json.dumps(j.get("usage")))
            else:
                print(json.dumps(j, indent=2)[:2000])


# ---------------------------------------------------------------- final
def cmd_bigctx(a):
    with client() as c:
        text, got = build_prompt(c, a.tokens, "omega")
        print("built prompt: %d tokens" % got)
        msgs = [{"role": "system", "content": text},
                {"role": "user", "content": "Reply with exactly the word ACK."}]
        t0 = time.time()
        try:
            d = chat(c, msgs, max_tokens=8)
            print("OK in %.2fs" % (time.time() - t0))
            print("content:", repr(d["choices"][0]["message"].get("content")))
            print("usage  :", json.dumps(d.get("usage")))
        except httpx.HTTPStatusError as e:
            print("HTTP ERROR", e.response.status_code)
            print(e.response.text[:2000])


def cmd_metrics(a):
    with client() as c:
        r = c.get("/metrics")
        for line in r.text.splitlines():
            if line.startswith("#"):
                continue
            if not a.pattern or a.pattern in line:
                print(line)


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("smoke")
    sub.add_parser("prefix")
    sub.add_parser("mtp")
    q = sub.add_parser("perf"); q.add_argument("--tag", default="")
    sub.add_parser("tools")
    q = sub.add_parser("vision"); q.add_argument("--save", default="")
    q = sub.add_parser("bigctx"); q.add_argument("--tokens", type=int, default=63000)
    q = sub.add_parser("metrics"); q.add_argument("pattern", nargs="?", default="")
    a = p.parse_args()
    globals()["cmd_" + a.cmd](a)


if __name__ == "__main__":
    main()
