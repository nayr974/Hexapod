#!/usr/bin/env python3
"""Render task 50 clips through a GPU-less vLLM render server on gx10-2.

POSTs each clip to /v1/chat/completions/render at N frames and records, per
render: wall time, response payload bytes, the container's RSS, and the
payload's sha256. Payloads are written out so gx10-1 can fetch them.

FRAME COUNT: this build's render route takes an ordinary ChatCompletionRequest
(returning a GenerateRequest), and that model accepts `media_io_kwargs` and
`mm_processor_kwargs` but carries NO frame field on the video part itself --
VideoURL has only url and uuid. So the count is passed as
media_io_kwargs={"video": {"num_frames": N}} by default; --kwargs-mode
mm_processor selects mm_processor_kwargs={"num_frames": N} instead. Which one
gx10-1's engine will consume is gx10-1's call, not this script's guess.

TIMING: wall time is send -> last byte of the response, on this box's clock.
The TTS comparison is run separately (tts_probe.py) so a synthesis is never
inside a render's own timing.
"""
import argparse, base64, hashlib, json, os, sys, time, datetime, subprocess
import urllib.request

def now(): return datetime.datetime.now(datetime.timezone.utc)
def ts(t): return t.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

def container_rss_mb(name):
    """RSS of the container, from docker stats. Returns None if unreadable --
    never 0, because 0 would read as 'no memory' rather than 'cannot see'."""
    try:
        r = subprocess.run(["docker", "stats", "--no-stream", "--format",
                            "{{.MemUsage}}", name],
                           capture_output=True, text=True, timeout=15)
        s = r.stdout.strip().split("/")[0].strip()
        if not s: return None
        v = float(s[:-3]) if s[-3:] in ("MiB", "GiB") else float(s.rstrip("B"))
        return v * 1024 if s.endswith("GiB") else v
    except Exception:
        return None

ap = argparse.ArgumentParser()
ap.add_argument("--url", required=True)
ap.add_argument("--model", required=True)
ap.add_argument("--clips", required=True, help="directory of .mp4 clips")
ap.add_argument("--frames", default="8,5")
ap.add_argument("--out", required=True, help="directory for payloads")
ap.add_argument("--container", default="t50-render")
ap.add_argument("--prompt", default="Describe what happens in this video.")
ap.add_argument("--kwargs-mode", choices=["media_io", "mm_processor"], default="media_io")
ap.add_argument("--timeout", type=float, default=300.0)
a = ap.parse_args()

os.makedirs(a.out, exist_ok=True)
clips = sorted(f for f in os.listdir(a.clips) if f.lower().endswith(".mp4"))
if not clips:
    sys.exit("no .mp4 clips in %s" % a.clips)
frames = [int(x) for x in a.frames.split(",")]

print("utc\tclip\tframes\tstatus\twall_s\tpayload_bytes\trss_mb_before\trss_mb_after\tsha256\tfile",
      flush=True)
for clip in clips:
    raw = open(os.path.join(a.clips, clip), "rb").read()
    b64 = base64.b64encode(raw).decode()
    for n in frames:
        body = {
            "model": a.model,
            "messages": [{"role": "user", "content": [
                {"type": "video_url",
                 "video_url": {"url": "data:video/mp4;base64," + b64}},
                {"type": "text", "text": a.prompt},
            ]}],
            "max_tokens": 1,
        }
        if a.kwargs_mode == "media_io":
            body["media_io_kwargs"] = {"video": {"num_frames": n}}
        else:
            body["mm_processor_kwargs"] = {"num_frames": n}
        data = json.dumps(body).encode()
        rss0 = container_rss_mb(a.container)
        req = urllib.request.Request(a.url, data=data,
                                     headers={"Content-Type": "application/json"})
        t0 = now(); status = "200"; payload = b""
        try:
            with urllib.request.urlopen(req, timeout=a.timeout) as r:
                payload = r.read()
        except urllib.error.HTTPError as e:
            status = str(e.code); payload = e.read()
        except Exception as e:
            status = "ERR:" + type(e).__name__
        t1 = now()
        rss1 = container_rss_mb(a.container)
        h = hashlib.sha256(payload).hexdigest()
        fn = "%s.f%d.json" % (os.path.splitext(clip)[0], n)
        open(os.path.join(a.out, fn), "wb").write(payload)
        print("%s\t%s\t%d\t%s\t%.3f\t%d\t%s\t%s\t%s\t%s" % (
            ts(t0), clip, n, status, (t1 - t0).total_seconds(), len(payload),
            "" if rss0 is None else "%.1f" % rss0,
            "" if rss1 is None else "%.1f" % rss1, h, fn), flush=True)
