"""Brief 744 arm E: ONE bench call to the live Tier B, streamed, its own user
`bench-744` (never session 'reachy'), priority 10 (behind all live Tier B work).
A fresh nonce leads the prompt so no prefix cache serves it. Records the send,
the first token (prefill done), every token's arrival and usage.
The key is read from speech-box.env by a parser and never printed.
usage: python3 -I tierb_call.py <prompt_words> <max_tokens> <out.json> [start_epoch]"""
import json
import random
import sys
import time
import urllib.request

words, max_tokens, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
start = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
key = ""
for line in open("/home/ryan/.config/hexapod/speech-box.env"):
    if line.startswith("BRAIN_TIER_B_KEY="):
        key = line.split("=", 1)[1].strip().strip('"').strip("'")
rng = random.Random()
nonce = f"{rng.getrandbits(64):016x}"
vocab = ("the clock tower river morning engine garden letter window harbour signal "
         "copper lantern meadow orbit pencil thunder valley whistle anchor bridge").split()
filler = " ".join(rng.choice(vocab) for _ in range(words))
body = {"model": "tier-b", "priority": 10, "user": "bench-744", "max_tokens": max_tokens,
        "temperature": 0.7, "stream": True, "stream_options": {"include_usage": True},
        "messages": [{"role": "user", "content": f"[{nonce}] Notes follow. {filler}\n\n"
                      "Summarise the notes above in a long, detailed essay."}],
        "chat_template_kwargs": {"enable_thinking": False}}
req = urllib.request.Request("http://192.168.88.3:8004/v1/chat/completions",
                             data=json.dumps(body).encode(),
                             headers={"Content-Type": "application/json",
                                      "Authorization": f"Bearer {key}"})
while time.time() < start:
    time.sleep(0.001)
t_send = time.time()
toks, usage, err = [], None, None
try:
    with urllib.request.urlopen(req, timeout=600) as r:
        for raw in r:
            line = raw.decode().strip()
            if not line.startswith("data: ") or line == "data: [DONE]":
                continue
            d = json.loads(line[6:])
            if d.get("usage"):
                usage = d["usage"]
            for c in d.get("choices", []):
                if (c.get("delta") or {}).get("content") or (c.get("delta") or {}).get("reasoning_content"):
                    toks.append(time.time())
except Exception as e:  # noqa: BLE001
    err = f"{type(e).__name__}: {e}"[:200]
json.dump({"t_send": t_send, "t_first": toks[0] if toks else None, "t_end": time.time(),
           "tokens": toks, "usage": usage, "err": err, "words": words}, open(out, "w"))
