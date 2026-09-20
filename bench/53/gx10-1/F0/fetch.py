#!/usr/bin/env python3
"""Task 53 F.0 step 1, part A: fetch ONE f8 embeds tensor from gx10-2's tower.

Interface read from tools/video_tower_server.py, not probed:
  GET  /health   -> config of the loaded tower
  POST /encode   {"path": str, "num_frames": int}
                 -> {"video_embeds": b64, "video_grid_thw": b64,
                     "timestamps": [float], "meta": {...}}
Nothing here touches the engine at 127.0.0.1:18300.
"""
import json, time, urllib.request
from datetime import datetime, timezone

TOWER = "http://192.168.200.2:8011"
CLIP  = "/var/tmp/t50-render/clips/scene-1-f8.mp4"   # gx10-2's copy of the
# task-50 Part H payload; sha256 b827cc97... in bench/50/gx10-1/
# render-xfer-MANIFEST.sha256 line 34 -- the SAME clip C.4 sent as pixels.

def utc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'

out = {"step": "53 F.0 step 1 part A: tower fetch", "tower": TOWER, "clip": CLIP}

t0 = time.monotonic()
h = urllib.request.urlopen(TOWER + "/health", timeout=30)
out["health_status"] = h.status
out["health"] = json.loads(h.read().decode())
out["health_seconds"] = round(time.monotonic() - t0, 3)
print("HEALTH", out["health_status"], json.dumps(out["health"]), flush=True)

body = json.dumps({"path": CLIP, "num_frames": 8}).encode()
req = urllib.request.Request(TOWER + "/encode", data=body,
                             headers={"Content-Type": "application/json"})
out["encode_sent_utc"] = utc()
t0 = time.monotonic()
try:
    r = urllib.request.urlopen(req, timeout=600)
    raw = r.read()
    out["encode_status"] = r.status
except urllib.error.HTTPError as e:
    raw = e.read()
    out["encode_status"] = e.code
out["encode_seconds"] = round(time.monotonic() - t0, 3)
out["encode_bytes"] = len(raw)
print("ENCODE", out["encode_status"], out["encode_bytes"], "B in",
      out["encode_seconds"], "s", flush=True)

if out["encode_status"] == 200:
    j = json.loads(raw.decode())
    with open("/dev/shm/t53f0/encode-response.json", "wb") as fh:
        fh.write(raw)
    out["meta"] = j["meta"]
    out["timestamps"] = j["timestamps"]
    out["b64_lens"] = {k: len(j[k]) for k in ("video_embeds", "video_grid_thw")}
    print("META", json.dumps(j["meta"]), flush=True)
    print("TS", j["timestamps"], flush=True)
else:
    out["error_body"] = raw.decode()[:800]
    print(out["error_body"], flush=True)

json.dump(out, open("/dev/shm/t53f0/A-tower.json", "w"), indent=1)
print("wrote /dev/shm/t53f0/A-tower.json")
