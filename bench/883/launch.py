"""883: inside the network-less container. Starts deploy/gx10-2/cohere-asr/serve.py
on 127.0.0.1:18897 (loopback: under --network none it is the only interface,
and the consumer's address 192.168.88.3 does not exist in the container), then
POSTs every kept clip with the body `second_pass._post` builds plus the
883 switch's `language=en` field, keyed with a bench key made here (never
printed, never on an argv). Cold start = host `docker run` (BENCH_T0, epoch)
to the first 200 on /health; the first clip after ready is the first timed
request (no untimed warm-up here: the server warms itself before it binds).
Usage: launch.py <serve.py> <model> <clips> <out-dir>"""
import json, os, secrets, subprocess, sys, time, urllib.request
SERVE, MODEL, CL, OUT = sys.argv[1:5]
T0 = float(os.environ["BENCH_T0"])
URL = "http://127.0.0.1:18897"
KEY = secrets.token_hex(16)
env = dict(os.environ, STT_API_KEY=KEY, COHERE_MODEL_DIR=MODEL, COHERE_HOST="127.0.0.1",
           COHERE_PORT="18897", COHERE_LANGUAGE="en")
t_spawn = time.time()
srv = subprocess.Popen([sys.executable, "-s", "-P", SERVE], env=env,
                       stdout=open(os.path.join(OUT, "server.log"), "w"), stderr=subprocess.STDOUT)
ready = None
while ready is None and srv.poll() is None and time.time() - t_spawn < 600:
    try:
        urllib.request.urlopen(URL + "/health", timeout=2).read(); ready = time.time()
    except Exception:
        time.sleep(0.05)
if ready is None:
    print("server never ready", flush=True); srv.terminate(); sys.exit(2)
def get(path, key):
    req = urllib.request.Request(URL + path)
    if key: req.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(req, timeout=5) as r: return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e: return e.code, None
shape = {"health": get("/health", None)[0], "models_unkeyed": get("/v1/models", None)[0]}
st, body = get("/v1/models", KEY); shape["models_keyed"] = st; shape["served_id"] = body["data"][0]["id"]
def post(wav, key=KEY, language="en"):
    b = "----hexapod-second-pass"
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\ncohere-transcribe-2.0\r\n").encode()
    body += (f"--{b}\r\nContent-Disposition: form-data; name=\"language\"\r\n\r\n{language}\r\n").encode()
    body += (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; "
             f"filename=\"utterance.wav\"\r\nContent-Type: audio/wav\r\n\r\n").encode()
    body += wav + b"\r\n" + f"--{b}--\r\n".encode()
    req = urllib.request.Request(URL + "/v1/audio/transcriptions", data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={b}")
    if key: req.add_header("Authorization", f"Bearer {key}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return str(json.loads(r.read().decode()).get("text") or "")
files = sorted(os.listdir(CL))
first = open(os.path.join(CL, files[0]), "rb").read()
try:
    post(first, key=None); shape["post_unkeyed"] = 200
except urllib.error.HTTPError as e:
    shape["post_unkeyed"] = e.code
try:
    post(first, language="xx"); shape["post_bad_language"] = 200
except urllib.error.HTTPError as e:
    shape["post_bad_language"] = e.code
with open(os.path.join(OUT, "out.jsonl"), "w") as o:
    for i, f in enumerate(files):
        wav = open(os.path.join(CL, f), "rb").read()
        t0 = time.perf_counter()
        try:
            text, err = post(wav), None
        except Exception as e:
            text, err = "", f"{type(e).__name__}: {e}"[:200]
        ms = (time.perf_counter() - t0) * 1000
        if i == 0:
            first_ms = ms
        o.write(json.dumps({"file": f, "text": text, "ms": round(ms, 2), "err": err}) + "\n")
json.dump({"cold_start_s": round(ready - T0, 2), "spawn_to_ready_s": round(ready - t_spawn, 2),
           "docker_to_spawn_s": round(t_spawn - T0, 2), "first_timed_ms": round(first_ms, 1),
           "shape": shape}, open(os.path.join(OUT, "launch.json"), "w"), indent=1)
srv.terminate(); srv.wait(30)
open(os.path.join(OUT, "mark-done"), "w").close()
