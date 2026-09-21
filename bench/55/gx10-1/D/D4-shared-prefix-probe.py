#!/usr/bin/env python3
"""Task 55 D.4 -- does this engine reuse a shared prefix between two DIFFERENT
completed requests?  Direct to the engine, its own synthetic prompt, never the
robot's session, never through the brain.

A = P + x   (completed, small max_tokens)      -- fills the cache with P
B = P + y   (completed)                        -- the question: is P reused?
C = P + y   (completed, exact repeat of B)     -- the control that MUST hit
"""
import json, time, urllib.request

URL = "http://127.0.0.1:18300/v1/chat/completions"
MODEL = "qwen3.8-flash-next"

# A deterministic ~20k-token prefix.  One token per word for this tokeniser's
# common-word vocabulary is close enough; the engine reports the real count.
WORDS = ["alpha","bravo","charlie","delta","echo","foxtrot","golf","hotel",
         "india","juliet","kilo","lima","mike","november","oscar","papa"]
P = " ".join(WORDS[i % len(WORDS)] for i in range(20000))

def call(tail, label):
    body = {"model": MODEL,
            "messages": [{"role": "system", "content": P},
                         {"role": "user", "content": tail}],
            "max_tokens": 4, "temperature": 0.0, "stream": False}
    data = json.dumps(body).encode()
    req = urllib.request.Request(URL, data=data,
                                 headers={"Content-Type": "application/json"})
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=300) as r:
        out = json.loads(r.read())
    ms = (time.monotonic() - t0) * 1000.0
    u = out.get("usage", {})
    det = u.get("prompt_tokens_details") or {}
    print(f"{label:2s}  wall {ms:9.1f} ms   prompt {u.get('prompt_tokens')}"
          f"   cached {det.get('cached_tokens')}"
          f"   completion {u.get('completion_tokens')}", flush=True)
    return u.get("prompt_tokens"), det.get("cached_tokens")

print(f"prefix P is {len(P.split())} words; the engine reports the token count")
pa, ca = call("Say ok.", "A")
time.sleep(5)
pb, cb = call("Reply with the word fine.", "B")
time.sleep(2)
pc, cc = call("Reply with the word fine.", "C")
print()
print(f"A cached {ca} of {pa}   (cold: expect 0 or a small shared chunk)")
print(f"B cached {cb} of {pb}   <- THE QUESTION: is P reused across a different tail?")
print(f"C cached {cc} of {pc}   <- THE CONTROL: an exact repeat of B must hit")
if pb:
    print(f"\nB's shared-prefix ceiling is about {pa} minus A's own tail;")
    print(f"3,184-token boundaries near it: {(pb//3184)*3184} and {((pb//3184)+1)*3184}")
