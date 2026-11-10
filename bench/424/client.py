"""424 bench client: one arm's measurements against a llama-server on 127.0.0.1.
Usage: client.py <port> <arm> <rawdir> <budget_s>
Writes <rawdir>/measure-<arm>.json and <rawdir>/turns-<arm>.jsonl. stdlib only.
Nothing here talks to the brain, the robot's session or Tier A."""
import json, sys, time, urllib.request
port, arm, raw, budget = int(sys.argv[1]), sys.argv[2], sys.argv[3], float(sys.argv[4])
BASE = f"http://127.0.0.1:{port}"
T0 = time.monotonic()
SEAL = open(f"{raw}/seal.txt", encoding="utf-8").read()
SAMPLING = {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0,
            "presence_penalty": 1.5, "repeat_penalty": 1.0,
            "chat_template_kwargs": {"enable_thinking": False}}

def post(path, body, timeout=900):
    req = urllib.request.Request(BASE + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    t = time.monotonic()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = json.loads(r.read())
    return out, time.monotonic() - t

def chat(user, max_tokens, cache=True, extra=None):
    body = {"messages": [{"role": "system", "content": SEAL}, {"role": "user", "content": user}],
            "max_tokens": max_tokens, "cache_prompt": cache, "stream": False, **SAMPLING, **(extra or {})}
    return post("/v1/chat/completions", body)

M = {"arm": arm, "start_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
M["props"] = json.loads(urllib.request.urlopen(BASE + "/props", timeout=30).read())
M["props"].pop("chat_template", None)
M["seal_tokens"] = len(post("/tokenize", {"content": SEAL})[0]["tokens"])
# prefill: the whole seal, no cache, 1 output token; twice
M["prefill"] = []
for i in range(2):
    out, wall = chat("Hello.", 1, cache=False)
    M["prefill"].append({"wall_s": round(wall, 3), "timings": out.get("timings"), "usage": out.get("usage")})
# decode: 256 tokens forced (ignore_eos), seal cached from the prefill
out, wall = chat("Tell me a long story about your day, in detail.", 256, extra={"ignore_eos": True})
M["decode"] = {"wall_s": round(wall, 3), "timings": out.get("timings"), "usage": out.get("usage")}
# replay: his past turns, the seal plus each turn as one prompt, no tools
turns = [json.loads(l) for l in open(f"{raw}/turns-src.jsonl")]
done = 0
with open(f"{raw}/turns-{arm}.jsonl", "w") as f:
    for t in turns:
        if time.monotonic() - T0 > budget:
            M["replay_stopped_by_budget"] = True
            break
        try:
            out, wall = chat(t["text"], 512)
            msg = out["choices"][0]["message"]
            rec = {"turn_id": t["id"], "ts": t["ts"], "text": t["text"], "output": msg.get("content"),
                   "reasoning": msg.get("reasoning_content"), "finish": out["choices"][0].get("finish_reason"),
                   "wall_s": round(wall, 3), "timings": out.get("timings")}
        except Exception as e:  # noqa: BLE001
            rec = {"turn_id": t["id"], "text": t["text"], "error": f"{type(e).__name__}: {e}"}
        f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush()
        done += 1
M["replay_done"] = done
M["runs_s"] = round(time.monotonic() - T0, 1)
M["end_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
json.dump(M, open(f"{raw}/measure-{arm}.json", "w"), indent=1)
print(json.dumps({k: M[k] for k in ("arm", "seal_tokens", "replay_done", "runs_s")}))
