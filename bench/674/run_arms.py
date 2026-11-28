"""Brief 674: render the ten 662d clause-0 texts per arm on the STAND-IN (:8015).

Usage: python3 -I run_arms.py <bench674 dir> <scratch dir> [arm ...]
Arms are voice ids in voices.json, optionally `voice|instruct`. Writes
<scratch>/wav/<arm>-<k>.wav (mono 24 kHz int16) and appends <scratch>/out/rows.jsonl.

Onset: the first 10 ms frame within 20 dB of the clip's own peak (662d part 5's
definition). first_byte: request sent -> first PCM byte. xrt: audio seconds per
wall second, request to last byte (upstream's "x real time").
Tier B is OBSERVED, never loaded: vLLM's /metrics on :8004 is read before and
after each render; tierb_busy is true if a request was running at either read
or the success/generation counters moved during the render.
"""
import array
import json
import math
import sys
import time
import urllib.request
import wave

D, S = sys.argv[1], sys.argv[2]
URL = "http://127.0.0.1:8015/v1/audio/speech"
METRICS = "http://192.168.88.3:8004/metrics"
RATE = 24000
texts = [t["text"] for t in json.load(open(f"{D}/texts.json"))]
ARMS = {
    "a": "a_live", "b": "b_ban3", "c0": "c_sil0", "c05": "c_sil05", "c2": "c2_sil01",
    "d": "d_xvec",
    "e0_sad": "a_live|speak sadly, subdued",
    "e_sad": "c_sil05|speak sadly, subdued",
    "e0_thoughtful": "a_live|speak thoughtfully, considered and unhurried",
    "e_thoughtful": "c_sil05|speak thoughtfully, considered and unhurried",
    "e0_curious": "a_live|sound curious and inquisitive",
    "e_curious": "c_sil05|sound curious and inquisitive",
    "b_ctx": "b_ctx3", "b_obs": "b_obs3", "d_ban": "d_ban3",
    "c05_ban": "c05_ban3", "c05_ctx": "c05_ctx3",
    "e_ban_sad": "b_ban3|speak sadly, subdued",
    "c03": "c_sil03", "c10": "c_sil10",
    "e03_sad": "c_sil03|speak sadly, subdued",
    "e03_thoughtful": "c_sil03|speak thoughtfully, considered and unhurried",
    "e03_curious": "c_sil03|sound curious and inquisitive",
    "a_s2": "a_s2", "c03_s2": "c03_s2",
    "a_again": "a_live",
}


def tierb():
    try:
        txt = urllib.request.urlopen(METRICS, timeout=2).read().decode()
    except OSError:
        return None
    run = done = gen = 0.0
    for ln in txt.splitlines():
        if ln.startswith("vllm:num_requests_running"):
            run += float(ln.rsplit(" ", 1)[1])
        elif ln.startswith("vllm:request_success_total"):
            done += float(ln.rsplit(" ", 1)[1])
        elif ln.startswith("vllm:generation_tokens_total"):
            gen += float(ln.rsplit(" ", 1)[1])
    return run, done, gen


def render(text, voice, instruct):
    body = {"model": "tts-1", "input": text, "voice": voice, "response_format": "pcm"}
    if instruct:
        body["instruct"] = instruct
    req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.monotonic(); first = None; buf = bytearray()
    with urllib.request.urlopen(req, timeout=180) as r:
        while True:
            c = r.read(4096)
            if not c:
                break
            if first is None:
                first = (time.monotonic() - t0) * 1000
            buf += c
    return bytes(buf), first, (time.monotonic() - t0) * 1000


def levels(pcm):
    s = array.array("h"); s.frombytes(pcm[: len(pcm) & ~1]); n = RATE // 100; out = []
    for i in range(0, len(s) - n + 1, n):
        t = sum(x * x for x in s[i:i + n]) / n
        out.append(-120.0 if t <= 0 else 10 * math.log10(t / 32768 ** 2))
    return out


def main():
    names = sys.argv[3:] or list(ARMS)
    render("Warm up.", "a_live", None)
    with open(f"{S}/out/rows.jsonl", "a") as f:
        for name in names:
            voice, _, instruct = ARMS[name].partition("|")
            for k, text in enumerate(texts):
                m0 = tierb()
                pcm, first, total = render(text, voice, instruct or None)
                m1 = tierb()
                L = levels(pcm)
                peak = max(L) if L else -120.0
                onset = next((i * 10 for i, v in enumerate(L) if v >= peak - 20), None)
                on50 = next((i * 10 for i, v in enumerate(L) if v > -50), None)
                audio_ms = len(pcm) / 2 / RATE * 1000
                busy = None
                if m0 and m1:
                    busy = m0[0] > 0 or m1[0] > 0 or m1[1] != m0[1] or m1[2] != m0[2]
                row = {"arm": name, "voice": voice, "instruct": instruct or None, "k": k,
                       "at": time.time(), "chars": len(text),
                       "first_byte_ms": round(first or -1, 1), "total_ms": round(total, 1),
                       "audio_ms": round(audio_ms, 1), "xrt": round(audio_ms / total, 3),
                       "onset_ms": onset, "onset50_ms": on50, "peak_db": round(peak, 1),
                       "tierb_busy": busy}
                f.write(json.dumps(row) + "\n"); f.flush()
                with wave.open(f"{S}/wav/{name}-{k}.wav", "wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
                    w.writeframes(pcm)
                print(name, k, row["onset_ms"], row["first_byte_ms"], row["xrt"], flush=True)
    print("done")


if __name__ == "__main__":
    main()
