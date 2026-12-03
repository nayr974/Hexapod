"""Brief 744 arm E (1): one TTS render on the bench copy (job render_steps, step
timers stamped with epochs) and one bench call to the live Tier B (tierb_call.py),
the call leaving `lead` seconds before the voice request. Alone arms run either side
alone. ONE Tier B call at a time; its own user bench-744.
usage: python3 -I overlap.py <scratch> <tag> <mode: tts|tb|both> <words> <max_tokens> <lead_s> <text>"""
import json
import os
import subprocess
import sys
import time

S, tag, mode, words, mx, lead, text = sys.argv[1:8]
B = os.path.dirname(os.path.abspath(__file__))
words, mx, lead = int(words), int(mx), float(lead)
out = {"tag": tag, "mode": mode, "words": words, "max_tokens": mx, "lead_s": lead}
tb = None
t0 = time.time() + 0.5
if mode in ("tb", "both"):
    tbf = f"{S}/raw/E/{tag}.tierb.json"
    os.makedirs(os.path.dirname(tbf), exist_ok=True)
    tb = subprocess.Popen([sys.executable, "-I", f"{B}/tierb_call.py", str(words), str(mx), tbf, str(t0)])
if mode in ("tts", "both"):
    while time.time() < t0 + lead:
        time.sleep(0.001)
    name = f"E_{tag}"
    spec = {"job": "render_steps", "text": text, "ref_ctx": 50, "mode": "events"}
    json.dump(spec, open(f"{S}/out/cmd/.{name}.tmp", "w"))
    os.rename(f"{S}/out/cmd/.{name}.tmp", f"{S}/out/cmd/{name}.json")
    res = f"{S}/out/res/{name}.json"
    while not os.path.exists(res):
        time.sleep(0.01)
    r = json.load(open(res))
    out["tts"] = {k: r.get(k) for k in ("t0", "render", "summary", "prep", "mask_ms", "steps", "ok", "error")}
if tb:
    tb.wait()
    out["tierb"] = json.load(open(tbf))
json.dump(out, open(f"{S}/raw/E/{tag}.json", "w"))
tt = out.get("tts", {})
rr = tt.get("render") or {}
tbr = out.get("tierb") or {}
pre = (tbr["t_first"] - tbr["t_send"]) * 1000 if tbr.get("t_first") else None
dec = None
if tbr.get("tokens") and len(tbr["tokens"]) > 2:
    dec = (len(tbr["tokens"]) - 1) / (tbr["tokens"][-1] - tbr["tokens"][0])
print(json.dumps({"tag": tag, "tts_fb_ms": rr.get("first_byte_ms"), "tts_xrt": rr.get("xrt"),
                  "tts_step_ms": (tt.get("summary") or {}).get("wall"), "mask_ms": tt.get("mask_ms"),
                  "tb_prompt_tokens": (tbr.get("usage") or {}).get("prompt_tokens"),
                  "tb_ttft_ms": pre, "tb_decode_tok_s": dec, "tb_err": tbr.get("err")}))
