#!/usr/bin/env python3
"""Task 103 stage 1(a): the second pass's cost in the shape the live path pays.

Parakeet TDT 0.6b v3 resident BESIDE Tier B (which is serving Ryan's robot
throughout), per-utterance latency COLD and WARM at gx10-1's length
percentiles. Cold is a genuine first request after a model load, so the server
is restarted for each length rather than one cold reading being reused.
"""
import json, pathlib, subprocess, sys, time, urllib.request
sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/82/gx10-2")
from secrets_read import env_value, yaml_api_key

BIN = ("/home/ryan/build/nemo-speech/nemo-speech-0.1.0-linux-aarch64-cuda13"
       "/bin/nemo-speech")
MODEL = ("/home/ryan/build/nemo-speech/models/nvidia/parakeet-tdt-0.6b-v3/"
         "541d1f99c6b0c3cd0b11a95167540bb8edefd82b/parakeet-tdt-0.6b-v3.q8_0.gguf")
CFG = "/home/ryan/.config/hexapod/stt-api-key.yaml"
PORT = 18803
URL = f"http://127.0.0.1:{PORT}/v1/audio/transcriptions"
IDX = pathlib.Path("/home/ryan/repos/Hexapod/bench/103/gx10-2")
LOG = "/tmp/claude-1000/-home-ryan/e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad/t103-pk.log"
WARM = 3


def mem_avail_gib():
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable:"):
            return round(int(line.split()[1]) / 1048576, 2)
    return None


def start():
    p = subprocess.Popen([BIN, "serve", "--host", "127.0.0.1", "--port", str(PORT),
                          "--config", CFG, "--no-ui", "--asr-model", MODEL,
                          "--device", "cuda:0"],
                         stdout=open(LOG, "ab"), stderr=subprocess.STDOUT)
    # READINESS IS PROBED ON /health, NOT /v1/models. `/v1/models` is KEYED,
    # so an unauthenticated probe raises HTTPError 401 -- which a bare
    # `except Exception` swallows, so the loop spun for its full 120 s while
    # the server was up and listening the whole time. Same trap as :8004
    # returning 401 (results 105 B.9): an auth code is the service answering,
    # not the service being absent. /health is unauthenticated here.
    for _ in range(180):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=2) as r:
                if r.status == 200:
                    return p
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                return p
        except Exception:
            pass
        time.sleep(1)
    raise SystemExit("parakeet did not come up")


def stop(p):
    p.terminate()
    try:
        p.wait(timeout=30)
    except Exception:
        p.kill()


def post(path, key):
    data = open(path, "rb").read()
    b = "----b2c"
    body = f"--{b}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\nparakeet-tdt\r\n".encode()
    body += (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.wav\"\r\n"
             f"Content-Type: audio/wav\r\n\r\n").encode() + data + b"\r\n"
    body += f"--{b}--\r\n".encode()
    req = urllib.request.Request(URL, data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={b}")
    req.add_header("Authorization", f"Bearer {key}")
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=300) as r:
        out = json.loads(r.read().decode())
    return out.get("text", ""), (time.monotonic() - t0) * 1000.0


def main():
    key = env_value("BRAIN_VOICE_STT_KEY") or env_value("STT_API_KEY") or yaml_api_key()
    rows = json.loads((IDX / "B2-lengths-index.json").read_text())
    base = mem_avail_gib()
    print(f"  MemAvailable with Tier B serving, no Parakeet : {base} GiB")
    out = []
    print(f"  {'len':6s} {'chars':>5s} {'audio s':>8s} {'COLD ms':>9s} {'WARM ms':>9s} "
          f"{'x realtime':>10s} {'mem GiB':>8s}")
    for r in rows:
        p = start()
        time.sleep(1)
        resident = mem_avail_gib()
        cold_txt, cold = post(r["file"], key)
        warm = []
        for _ in range(WARM):
            _t, ms = post(r["file"], key)
            warm.append(ms)
        stop(p)
        time.sleep(2)
        warm_med = sorted(warm)[len(warm) // 2]
        out.append(dict(id=r["id"], percentile=r["percentile"], chars=r["chars"],
                        duration_s=r["duration_s"], cold_ms=round(cold, 1),
                        warm_ms=[round(x, 1) for x in warm],
                        warm_median_ms=round(warm_med, 1),
                        mem_available_with_parakeet_gib=resident,
                        realtime_factor=round(r["duration_s"] * 1000.0 / warm_med, 1)))
        print(f"  {r['percentile']:6s} {r['chars']:5d} {r['duration_s']:8.2f} "
              f"{cold:9.0f} {warm_med:9.0f} {out[-1]['realtime_factor']:10.1f} "
              f"{resident:8.2f}")
    (IDX / "B2-cost.json").write_text(json.dumps(
        {"mem_available_baseline_gib": base, "rows": out}, indent=2) + "\n")


main()
