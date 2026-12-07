"""881 arm A client: each kept clip POSTed to a bench nemo-speech (Parakeet v2) on lo,
the multipart body `second_pass._post` builds (model field "parakeet-tdt", file
utterance.wav). The clip file IS `_wav(pcm)` of the bytes the live second pass got
(clip_ring.py), so its 0.65 s pre-roll is already in it. Usage: arm_a_client.py <clips> <out.jsonl>"""
import json, os, sys, time, urllib.request
CL, OUT = sys.argv[1], sys.argv[2]
URL = "http://127.0.0.1:18895/v1/audio/transcriptions"
KEY = "bench881"
for i in range(240):
    try:
        urllib.request.urlopen("http://127.0.0.1:18895/health", timeout=2).read(); break
    except Exception:
        time.sleep(1)
open("/work/mark-loop", "w").close()
def post(wav):
    b = "----hexapod-second-pass"
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\nparakeet-tdt\r\n").encode()
    body += (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; "
             f"filename=\"utterance.wav\"\r\nContent-Type: audio/wav\r\n\r\n").encode()
    body += wav + b"\r\n" + f"--{b}--\r\n".encode()
    req = urllib.request.Request(URL, data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={b}")
    req.add_header("Authorization", f"Bearer {KEY}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return str(json.loads(r.read().decode()).get("text") or "")
with open(OUT, "w") as o:
    for f in sorted(os.listdir(CL)):
        wav = open(os.path.join(CL, f), "rb").read()
        t0 = time.perf_counter()
        try:
            text, err = post(wav), None
        except Exception as e:
            text, err = "", f"{type(e).__name__}: {e}"[:200]
        ms = (time.perf_counter() - t0) * 1000
        o.write(json.dumps({"file": f, "text": text, "ms": round(ms, 2), "err": err}) + "\n")
open("/work/mark-done", "w").close()
