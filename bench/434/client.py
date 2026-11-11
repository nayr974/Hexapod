"""434 bench client: one arm against the bench vLLM on 127.0.0.1 (never the brain, Tier A or the
robot's session). Requests carry what the LIVE brain sends: chat_template_kwargs.enable_thinking
false (brain /health thinking.enabled false) and NO sampling parameters (brain.log: "turn
sampling: nothing sent; the engine decodes at the checkpoint's generation_config"). 424's arms
instead ran at the card's non-thinking values 0.7/0.8/20/presence 1.5.
Usage: client.py <port> <arm> <rawdir> <budget_s>. stdlib only.
Writes measure-<arm>.json, turns-<arm>.jsonl (cold pass), turns-<arm>-warm.jsonl (warm pass)."""
import json, sys, time, urllib.request, uuid
port, arm, raw, budget = int(sys.argv[1]), sys.argv[2], sys.argv[3], float(sys.argv[4])
BASE = f"http://127.0.0.1:{port}"; T0 = time.monotonic()
SEAL = open(f"{raw}/seal.txt", encoding="utf-8").read()
MODEL = json.loads(urllib.request.urlopen(BASE + "/v1/models", timeout=30).read())["data"][0]["id"]
COMMON = {"model": MODEL, "chat_template_kwargs": {"enable_thinking": False}}

def body(user, max_tokens, system=SEAL, tag="bench434", **extra):
    return {**COMMON, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": max_tokens, "user": tag, **extra}

def post(b, timeout=900):
    req = urllib.request.Request(BASE + "/v1/chat/completions", json.dumps(b).encode(), {"Content-Type": "application/json"})
    t = time.monotonic()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = json.loads(r.read())
    return out, time.monotonic() - t

def stream(b, timeout=900):
    b = {**b, "stream": True, "stream_options": {"include_usage": True}}
    req = urllib.request.Request(BASE + "/v1/chat/completions", json.dumps(b).encode(), {"Content-Type": "application/json"})
    t = time.monotonic(); first = last = None; text, reasoning, usage, finish = [], [], None, None
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for line in r:
            line = line.strip()
            if not line.startswith(b"data:") or line == b"data: [DONE]": continue
            ev = json.loads(line[5:])
            if ev.get("usage"): usage = ev["usage"]
            for ch in ev.get("choices") or []:
                d = ch.get("delta") or {}
                piece = d.get("content"); rs = d.get("reasoning_content") or d.get("reasoning")
                if piece or rs:
                    now = time.monotonic(); first = first if first is not None else now; last = now
                    if piece: text.append(piece)
                    if rs: reasoning.append(rs)
                if ch.get("finish_reason"): finish = ch["finish_reason"]
    end = time.monotonic()
    n = (usage or {}).get("completion_tokens", 0)
    dec = (n - 1) / (last - first) if first is not None and last > first and n > 1 else None
    return {"ttft_s": round(first - t, 4) if first is not None else None, "wall_s": round(end - t, 4),
            "completion_tokens": n, "prompt_tokens": (usage or {}).get("prompt_tokens"),
            "cached_tokens": ((usage or {}).get("prompt_tokens_details") or {}).get("cached_tokens"),
            "decode_tps": round(dec, 3) if dec else None, "finish": finish,
            "output": "".join(text), "reasoning": "".join(reasoning) or None}

M = {"arm": arm, "model": MODEL, "start_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "request_fields": sorted(body("x", 1))}
# prefill: the whole seal UNCACHED (a fresh nonce leads the system message, so no prefix hits), 1 token; twice
M["prefill"] = []
for i in range(2):
    sysmsg = f"[bench434 prefill {uuid.uuid4().hex}]\n" + SEAL
    out, wall = post(body("Hello.", 1, system=sysmsg, tag=f"bench434-prefill-{i}"))
    u = out.get("usage") or {}
    M["prefill"].append({"wall_s": round(wall, 3), "prompt_tokens": u.get("prompt_tokens"),
                         "cached_tokens": (u.get("prompt_tokens_details") or {}).get("cached_tokens"),
                         "prefill_tps_wall": round(u.get("prompt_tokens", 0) / wall, 1)})
# seal warm (cached) once so the decode and the replay see the seal cached, as the live brain's prefix warm does
M["seal_warm"] = stream(body("Hello.", 1, tag="bench434-warm"))
M["decode"] = stream(body("Tell me a long story about your day, in detail.", 256, tag="bench434-decode", ignore_eos=True))
M["decode"].pop("output", None)
turns = [json.loads(l) for l in open(f"{raw}/turns-src.jsonl")]
for pas, fname in (("cold", f"turns-{arm}.jsonl"), ("warm", f"turns-{arm}-warm.jsonl")):
    done = 0
    with open(f"{raw}/{fname}", "w") as f:
        for t in turns:
            if time.monotonic() - T0 > budget:
                M[f"{pas}_stopped_by_budget"] = True; break
            try:
                r = stream(body(t["text"], 512, tag=f"bench434-replay-{pas}"))
                rec = {"turn_id": t["id"], "ts": t["ts"], "text": t["text"], "pass": pas, **r,
                       "timings": {"predicted_n": r["completion_tokens"], "predicted_per_second": r["decode_tps"] or 0}}
            except Exception as e:  # noqa: BLE001
                rec = {"turn_id": t["id"], "text": t["text"], "pass": pas, "error": f"{type(e).__name__}: {e}"}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush(); done += 1
    M[f"replay_{pas}_done"] = done
M["runs_s"] = round(time.monotonic() - T0, 1); M["end_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
json.dump(M, open(f"{raw}/measure-{arm}.json", "w"), indent=1)
print(json.dumps({k: M[k] for k in ("arm", "prefill", "replay_cold_done", "replay_warm_done", "runs_s")}))
