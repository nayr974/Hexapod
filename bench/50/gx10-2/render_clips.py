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
import argparse, base64, hashlib, json, os, re, sys, time, datetime, subprocess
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
ap.add_argument("--bodies", help="directory of READY request bodies (*.json), each "
                "complete with its clip's base64 already embedded. Each is POSTed "
                "BYTE FOR BYTE with nothing substituted and nothing re-encoded. "
                "This is the production path; --set and --clips are not used with it.")
ap.add_argument("--clips", help="directory of .mp4 clips (used with --frames)")
ap.add_argument("--set", action="append", default=[], metavar="FRAMES=DIR",
                help="a directory of clips ALREADY MUXED at that frame count, e.g. "
                     "--set 8=clips8 --set 5=clips5. Use this when the frame count "
                     "is a property of the file (SEV muxes N frames before "
                     "encoding), which is the production shape. Repeatable.")
ap.add_argument("--frames", default="8,5")
ap.add_argument("--out", required=True, help="directory for payloads")
ap.add_argument("--container", default="t50-render")
ap.add_argument("--prompt", default="Describe what happens in this video.")
ap.add_argument("--kwargs-mode", choices=["media_io", "mm_processor"], default="media_io")
ap.add_argument("--body", action="append", default=[], metavar="FRAMES=FILE",
                help="send gx10-1's request body VERBATIM for that frame count, e.g. "
                     "--body 8=bodies/render_8.json --body 5=bodies/render_5.json. "
                     "The clip's data URI is substituted into every video_url part "
                     "and nothing else is touched. Overrides --kwargs-mode.")
ap.add_argument("--timeout", type=float, default=300.0)
a = ap.parse_args()

os.makedirs(a.out, exist_ok=True)

# WORK LIST. Two shapes, because the frame count can live in either place:
#   --set 8=dirA --set 5=dirB   the count is a property of the FILE (production)
#   --clips dir --frames 8,5    the count is a request kwarg (not production)
# Never both, and never inferred -- an empty directory is a hard error, not an
# empty run, because a silent zero here would read as "rendered nothing" rather
# than "found nothing".
work = []
BODIES = []
if a.bodies:
    if a.set or a.clips: sys.exit("--bodies is exclusive with --set/--clips")
    BODIES = sorted(f for f in os.listdir(a.bodies) if f.lower().endswith(".json"))
    if not BODIES: sys.exit("no *.json bodies in %s" % a.bodies)
    print("# %d ready bodies queued, sent verbatim" % len(BODIES), file=sys.stderr)
elif a.set:
    if a.clips: sys.exit("use --set OR --clips, not both")
    for spec in a.set:
        k, _, d = spec.partition("=")
        n = int(k)
        fs = sorted(f for f in os.listdir(d) if f.lower().endswith(".mp4"))
        if not fs: sys.exit("no .mp4 in %s (declared as the %d-frame set)" % (d, n))
        for f in fs: work.append((os.path.join(d, f), f, n))
elif a.clips:
    fs = sorted(f for f in os.listdir(a.clips) if f.lower().endswith(".mp4"))
    if not fs: sys.exit("no .mp4 clips in %s" % a.clips)
    for n in (int(x) for x in a.frames.split(",")):
        for f in fs: work.append((os.path.join(a.clips, f), f, n))
else:
    sys.exit("need --set or --clips")
if not BODIES: print("# %d renders queued: %s" % (len(work),
      ", ".join("%dx%df" % (sum(1 for w in work if w[2] == n), n)
                for n in sorted({w[2] for w in work}))), file=sys.stderr)

# gx10-1 publishes the two request bodies in production's own clip shape; we send
# them verbatim rather than choosing among media_io_kwargs / mm_processor_kwargs /
# a pre-built mp4. The ONLY edit is the clip bytes.
TEMPLATES = {}
for spec in a.body:
    k, _, fn = spec.partition("=")
    TEMPLATES[int(k)] = json.load(open(fn))

def inject(node, uri, counter):
    """Replace every video_url part's url with this clip's data URI, in place."""
    if isinstance(node, dict):
        if node.get("type") == "video_url" and isinstance(node.get("video_url"), dict):
            node["video_url"]["url"] = uri; counter[0] += 1
        for v in node.values(): inject(v, uri, counter)
    elif isinstance(node, list):
        for v in node: inject(v, uri, counter)

print("utc\tclip\tframes\tstatus\twall_s\treq_bytes\treq_sha256\tpayload_bytes\t"
      "rss_mb_before\trss_mb_after\tsha256\tfile", flush=True)
for path, clip, n in (
        [(os.path.join(a.bodies, f), f,
          int(m.group(1)) if (m := re.search(r"[._-](\d+)f\b", f)) else -1)
         for f in BODIES] if BODIES else work):
    if BODIES:
        # VERBATIM: the bytes on disk are the bytes on the wire. No parse, no
        # re-serialise, no substitution -- re-serialising JSON can reorder keys
        # and change whitespace, and then "byte for byte" would be a claim
        # rather than a fact.
        data = open(path, "rb").read()
    else:
        raw = open(path, "rb").read()
        b64 = base64.b64encode(raw).decode()
        uri = "data:video/mp4;base64," + b64
        if n in TEMPLATES:
            body = json.loads(json.dumps(TEMPLATES[n]))   # deep copy per render
            c = [0]; inject(body, uri, c)
            if c[0] == 0:
                sys.exit("body template for %d frames has no video_url part to "
                         "substitute -- refusing to guess where the clip goes" % n)
        else:
            body = {
                "model": a.model,
                "messages": [{"role": "user", "content": [
                    {"type": "video_url", "video_url": {"url": uri}},
                    {"type": "text", "text": a.prompt},
                ]}],
                "max_tokens": 1,
            }
            if a.kwargs_mode == "media_io":
                body["media_io_kwargs"] = {"video": {"num_frames": n}}
            else:
                body["mm_processor_kwargs"] = {"num_frames": n}
        data = json.dumps(body).encode()
    if True:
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
        fn = ("%s.payload.json" % os.path.splitext(clip)[0]) if BODIES \
             else ("%s.f%d.json" % (os.path.splitext(clip)[0], n))
        # Only a 200 produces a payload file. A failed render used to write a
        # 0-byte file whose sha256 is the empty-string hash
        # (e3b0c44298fc1c14...), which would be served to gx10-1 looking exactly
        # like a result. An absent file cannot be mistaken for an empty one.
        if status == "200" and payload:
            open(os.path.join(a.out, fn), "wb").write(payload)
        else:
            fn = "(no file: status %s, %d bytes)" % (status, len(payload))
            if payload:
                open(os.path.join(a.out, fn.replace("/", "_") + ".error"), "wb").write(payload)
        print("%s\t%s\t%s\t%s\t%.3f\t%d\t%s\t%d\t%s\t%s\t%s\t%s" % (
            ts(t0), clip, ("" if n < 0 else n), status, (t1 - t0).total_seconds(),
            len(data), hashlib.sha256(data).hexdigest(), len(payload),
            "" if rss0 is None else "%.1f" % rss0,
            "" if rss1 is None else "%.1f" % rss1, h, fn), flush=True)
