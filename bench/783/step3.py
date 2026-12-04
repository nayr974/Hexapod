"""Brief 783 step 3: the drop-in checks against the BENCH engine only
(127.0.0.1:18404, no key, served name tier-b). Uncollected bench script.

usage: python -I step3.py <bench_dir> <base_url>
Writes step3.json beside it; prints one line per check.
Nothing here reaches the brain or the robot's session.
"""
import asyncio, json, struct, sys, time, zlib, base64, pathlib
import httpx
import jsonschema

D = pathlib.Path(sys.argv[1]); BASE = sys.argv[2]
FAM = json.loads((D / "families.json").read_text())
LIVE = json.loads((D / "counts_live.json").read_text())
USER = (D / "user_turn.txt").read_text()
OUT: dict = {}


def body(msgs, **kw):
    b = {"model": "tier-b", "messages": msgs, "priority": kw.pop("priority", 1),
         "chat_template_kwargs": {"enable_thinking": False}}
    b.update(kw)
    return b


def reasoning_of(msg):
    return msg.get("reasoning") or msg.get("reasoning_content") or ""


async def ntok(c, text):
    if not text:
        return 0
    r = await c.post(f"{BASE}/tokenize", json={"model": "tier-b", "prompt": text, "add_special_tokens": False})
    return len(r.json()["tokens"])


async def thinking(c):
    msgs = [{"role": "user", "content": "In one sentence: why is the sky blue?"}]
    res = {}
    for name, b in {
        "enable_thinking_false (the brain's field)": body(msgs, max_tokens=200),
        "no field (default)": {"model": "tier-b", "messages": msgs, "max_tokens": 200},
        "reasoning_effort_off kwarg": {"model": "tier-b", "messages": msgs, "max_tokens": 200,
                                       "chat_template_kwargs": {"reasoning_effort": "off"}},
    }.items():
        r = await c.post(f"{BASE}/v1/chat/completions", json=b)
        j = r.json()
        if r.status_code != 200:
            res[name] = {"status": r.status_code, "error": str(j)[:300]}
            continue
        m = j["choices"][0]["message"]
        rt = reasoning_of(m)
        res[name] = {"status": 200, "reasoning_tokens_by_tokenize": await ntok(c, rt),
                     "usage": j.get("usage"), "content": (m.get("content") or "")[:160]}
    OUT["thinking"] = res
    ok = res["enable_thinking_false (the brain's field)"].get("reasoning_tokens_by_tokenize") == 0
    print("THINKING-OFF", "YES" if ok else "NO", json.dumps({k: v.get("reasoning_tokens_by_tokenize", v.get("status")) for k, v in res.items()}))


async def structured(c):
    res = {}
    for fam, v in FAM.items():
        msgs = [{"role": "system", "content": v["system"]}, {"role": "user", "content": USER}]
        rf = {"type": "json_schema", "json_schema": {"name": fam, "schema": v["schema"], "strict": True}}
        row = {}
        # non-streaming: complete_json
        r = await c.post(f"{BASE}/v1/chat/completions", json=body(msgs, max_tokens=400, response_format=rf))
        j = r.json()
        try:
            obj = json.loads(j["choices"][0]["message"]["content"]); jsonschema.validate(obj, v["schema"])
            row["complete_json"] = "valid"
        except Exception as e:
            row["complete_json"] = f"INVALID {type(e).__name__}: {str(e)[:160]} | {str(j)[:200]}"
        # streaming: stream_json
        txt = ""
        async with c.stream("POST", f"{BASE}/v1/chat/completions",
                            json=body(msgs, max_tokens=400, response_format=rf, stream=True,
                                      stream_options={"include_usage": True, "continuous_usage_stats": True})) as s:
            async for line in s.aiter_lines():
                if line.startswith("data: ") and line != "data: [DONE]":
                    ch = json.loads(line[6:])
                    for chc in ch.get("choices", []):
                        txt += chc.get("delta", {}).get("content") or ""
        try:
            jsonschema.validate(json.loads(txt), v["schema"]); row["stream_json"] = "valid"
        except Exception as e:
            row["stream_json"] = f"INVALID {type(e).__name__}: {str(e)[:160]} | {txt[:200]}"
        res[fam] = row
    OUT["structured"] = res
    ok = all(x == "valid" for r in res.values() for x in r.values())
    print("STRUCTURED", "YES" if ok else "NO", json.dumps({k: [x[:7] for x in r.values()] for k, r in res.items()}))


async def one_stream(c, prio, tag, t0, out, max_tokens):
    msgs = [{"role": "user", "content": f"Write a long, detailed story about a lighthouse keeper ({tag})."}]
    first = None
    async with c.stream("POST", f"{BASE}/v1/chat/completions",
                        json=body(msgs, max_tokens=max_tokens, stream=True, priority=prio, ignore_eos=True)) as s:
        async for line in s.aiter_lines():
            if line.startswith("data: ") and line != "data: [DONE]":
                ch = json.loads(line[6:])
                if first is None and any((x.get("delta", {}).get("content")) for x in ch.get("choices", [])):
                    first = time.monotonic() - t0
    out[tag] = {"priority": prio, "first_content_s": round(first, 3) if first else None,
                "done_s": round(time.monotonic() - t0, 3)}


async def priority(c):
    out = {}; t0 = time.monotonic()
    lows = [asyncio.create_task(one_stream(c, 10, f"low{i}", t0, out, 700)) for i in range(6)]
    await asyncio.sleep(2.0)  # 4 running (max-num-seqs 4), 2 waiting
    t_hi = time.monotonic() - t0
    await one_stream(c, 0, "high", t0, out, 40)
    await asyncio.gather(*lows)
    out["high"]["sent_at_s"] = round(t_hi, 3)
    OUT["priority"] = out
    hi = out["high"]["first_content_s"] - t_hi
    waiting = sorted(v["first_content_s"] for k, v in out.items() if k.startswith("low"))[4:]
    ok = all(out["high"]["first_content_s"] < w for w in waiting) and hi < 2.0
    print("PRIORITY", "YES" if ok else "NO", f"high ttft {hi:.3f}s after send; last two lows first content at {waiting}", json.dumps(out))


async def prefix(c):
    v = FAM["subconscious"]
    res = []
    for i in range(2):
        msgs = [{"role": "system", "content": v["system"]}, {"role": "user", "content": USER + f"\n(bench {i})"}]
        r = await c.post(f"{BASE}/v1/chat/completions", json=body(msgs, max_tokens=8))
        u = r.json().get("usage", {})
        res.append({"prompt_tokens": u.get("prompt_tokens"), "cached_tokens": (u.get("prompt_tokens_details") or {}).get("cached_tokens")})
    OUT["prefix_cache"] = res
    ok = (res[1]["cached_tokens"] or 0) > 0
    print("PREFIX-CACHE", "YES" if ok else "NO", json.dumps(res))


def png_solid(w, h, rgb):
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


async def image(c):
    url = "data:image/png;base64," + base64.b64encode(png_solid(64, 64, (220, 20, 20))).decode()
    msgs = [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": url}},
                                         {"type": "text", "text": "What single colour fills this image? One word."}]}]
    r = await c.post(f"{BASE}/v1/chat/completions", json=body(msgs, max_tokens=20))
    j = r.json()
    ans = j["choices"][0]["message"]["content"] if r.status_code == 200 else str(j)[:300]
    OUT["image"] = {"status": r.status_code, "answer": ans, "usage": j.get("usage")}
    ok = r.status_code == 200 and "red" in (ans or "").lower()
    print("IMAGE", "YES" if ok else "NO", json.dumps(OUT["image"]))


async def tool(c):
    tools = [{"type": "function", "function": {"name": "get_weather", "description": "Current weather for a city.",
              "parameters": {"type": "object", "properties": {"city": {"type": "string"}, "unit": {"type": "string", "enum": ["c", "f"]}},
                             "required": ["city"]}}}]
    msgs = [{"role": "user", "content": "What's the weather in Calgary right now, in celsius?"}]
    r = await c.post(f"{BASE}/v1/chat/completions", json=body(msgs, max_tokens=200, tools=tools, tool_choice="auto"))
    j = r.json()
    m = j["choices"][0]["message"] if r.status_code == 200 else {}
    tc = m.get("tool_calls") or []
    OUT["tool_call"] = {"status": r.status_code, "tool_calls": tc, "content": m.get("content"), "finish": (j.get("choices") or [{}])[0].get("finish_reason")}
    ok = len(tc) == 1 and tc[0]["function"]["name"] == "get_weather" and json.loads(tc[0]["function"]["arguments"]).get("city", "").lower().startswith("calgary")
    print("TOOL-CALL", "YES" if ok else "NO", json.dumps(OUT["tool_call"])[:400])


async def counts(c):
    res = {}
    for fam, v in FAM.items():
        msgs = [{"role": "system", "content": v["system"]}, {"role": "user", "content": USER}]
        r = await c.post(f"{BASE}/tokenize", json={"model": "tier-b", "messages": msgs, "add_generation_prompt": True,
                                                    "chat_template_kwargs": {"enable_thinking": False}})
        n = len(r.json()["tokens"]) if r.status_code == 200 else None
        st = await ntok(c, v["system"])
        res[fam] = {"qwen4_prompt": n, "live_prompt": LIVE[fam]["prompt_tokens"], "delta": (n - LIVE[fam]["prompt_tokens"]) if n else None,
                    "qwen4_system_text": st, "live_system_text": LIVE[fam]["system_text_tokens"]}
    OUT["token_counts"] = res
    same_text = all(r["qwen4_system_text"] == r["live_system_text"] for r in res.values())
    print("TOKEN-COUNTS", "SAME-TEXT" if same_text else "TEXT-DIFFERS", json.dumps({k: (r["qwen4_prompt"], r["live_prompt"], r["delta"]) for k, r in res.items()}))


async def main():
    async with httpx.AsyncClient(timeout=300) as c:
        for f in (counts, thinking, tool, image, prefix, structured, priority):
            try:
                await f(c)
            except Exception as e:
                OUT[f.__name__ + "_error"] = repr(e)[:500]
                print(f.__name__.upper(), "ERROR", repr(e)[:300])
    (D / "step3.json").write_text(json.dumps(OUT, indent=1))

asyncio.run(main())
