"""NOT RUN: the stand-in unit (systemd-run --user --unit=bench662d-tts ... docker run on 127.0.0.1:8015) was refused by the permission classifier on 2026-11-28. Brief 662d (5): clause-0 onset position per arm, on the STAND-IN only.
Usage: python3 -I render_arms.py <dir> <port>"""
import sys, json, time, math, array, urllib.request
D, PORT = sys.argv[1], int(sys.argv[2])
URL = f"http://127.0.0.1:{PORT}/v1/audio/speech"
texts = [t["text"] for t in json.load(open(f"{D}/texts.json"))]
styles = json.load(open(f"{D}/styles.json"))
RATE = 24000

def render(text, voice, instruct=None):
    body = {"model": "tts-1", "input": text, "voice": voice, "response_format": "pcm"}
    if instruct:
        body["instruct"] = instruct
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t0 = time.monotonic(); first = None; buf = bytearray()
    with urllib.request.urlopen(req, timeout=120) as r:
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

arms = [("a_ref_as_is", "ref_voice", None, lambda t: t),
        ("b_ref_tight", "ref_tight", None, lambda t: t),
        ("c_stripped_no_style", "ref_voice", None, lambda t: " ".join(t.split()))]
arms += [(f"d_style:{s}", "ref_voice", s, lambda t: t) for s in styles]
render("Warm up.", "ref_voice"); render("Warm up.", "ref_tight")
with open(f"{D}/out/rows.jsonl", "w") as f:
    for name, voice, instruct, shape in arms:
        for k, text in enumerate(texts):
            pcm, first, total = render(shape(text), voice, instruct)
            L = levels(pcm)
            on50 = next((i * 10 for i, v in enumerate(L) if v > -50), None)
            on70 = next((i * 10 for i, v in enumerate(L) if v > -70), None)
            row = {"arm": name, "k": k, "chars": len(text), "first_byte_ms": round(first or -1, 1),
                   "total_ms": round(total, 1), "audio_ms": round(len(pcm) / 2 / RATE * 1000, 1),
                   "onset50_ms": on50, "rise70_ms": on70, "peak_db": round(max(L), 1) if L else None}
            f.write(json.dumps(row) + "\n"); f.flush()
            if k < 2 and name[0] in "abc" or (k == 0 and name[0] == "d"):
                open(f"{D}/out/{name.replace(':', '_').replace(' ', '_').replace(',', '')[:60]}-{k}.pcm", "wb").write(pcm)
print("done")
