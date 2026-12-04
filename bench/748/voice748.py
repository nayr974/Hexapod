"""Brief 748: the 8-bit voice, checked. Uncollected (bench/).

    python3 -I bench/748/voice748.py bench <tag>   # a BENCH server on 127.0.0.1:8015, no key
    python3 -I bench/748/voice748.py before        # the LIVE unit (127.0.0.1:8013), before the restart
    python3 -I bench/748/voice748.py after         # the LIVE unit after it; compares with before

Every phase:
  1. the four sentences (744's three and "I will back you up.") x5 runs: sha256 per
     render (must agree across runs); the four joined as 744's clips were made (each
     sentence's PCM then 400 ms of zeros) against the clip Ryan chose,
     bench/744/clips/A2_int8_both.wav on review/744: BYTE-EQUAL, else the SNR in dB
     and each sentence's length against the clip's;
  2. first byte alone, real-time factor (audio / wall) per render, and the step time
     from the server's own log (`tts.chunk`, full 8-step chunks after a clause's
     first: decode_ms / 8) inside this run's window;
  3. five further sentences, short to long, each with one of the brain's emotion
     instructs (brain/context/emotion_tags.py instruct_for): each must END, i.e.
     its audio is no longer than 0.15 s a character + 3 s (speech here runs about
     0.065 s a character; a voice that never ends runs to the 1,024-position cap,
     about 68 s);
  4. the memory the engine holds: nvidia-smi's used_memory for the container's
     main process.
before/after run under tools/benchguard.py: they REFUSE unless his last voice turn
is at least 10 minutes old (gx10-1's turns, mode=ro), and at his first onset during
the run every request in flight is cut, none more is sent, the phase exits nonzero
"stopped at his onset <ts>" and writes no raw file (rerun, never resumed). They use the live key (the container's TTS_API_KEY,
that one name, never printed). `after` adds the restart's times: systemd's own
stamps (the stop, the start, active), the container's start, the log's 748
line and "server ready", so the start's duration and the outage are read off them.
Raw: bench/748/raw/<phase or bench_tag>.json.
"""
import hashlib
import json
import math
import os
import re
import statistics as st
import subprocess
import sys
import time
import urllib.request
import wave
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
RAW = os.path.join(HERE, "raw")
sys.path.insert(0, os.path.join(REPO, "bench", "747"))
sys.path.insert(0, os.path.join(REPO, "tools"))
import benchguard  # noqa: E402  (the one onset guard)
import proof as p747  # noqa: E402  (747's key read and unit times)

TEXTS = p747.TEXTS
TAGGED = [
    ("Oh!", "excited, energetic"),
    ("That one made me sad, honestly.", "speak sadly, subdued"),
    ("Wait, how does the goose know which way is north when it is cloudy?",
     "sound curious and inquisitive"),
    ("Let me think about that for a moment, because the answer depends on whether you "
     "mean the song we heard yesterday or the one you were humming this morning.",
     "speak thoughtfully, considered and unhurried"),
    ("That is wonderful news! I am so glad the repair worked, and I cannot wait to hear "
     "the whole story of how you found the loose wire behind the panel, the little "
     "screwdriver, and the moment it all finally came back to life.",
     "speak happily, warm and bright"),
]
GAP = b"\0" * (2 * 24000 * 400 // 1000)
RUNS = 5
LOG = os.path.expanduser("~/.local/state/hexapod/log/tts-qwen3-vc.log")
LIVE_URL = "http://127.0.0.1:8013"
#: How a request is opened: plain for the bench server, the guard's for a live phase.
OPEN = urllib.request.urlopen


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def render(url, key, text, instruct=None):
    body = {"model": "tts-1", "input": text, "voice": "ref_voice", "response_format": "pcm"}
    if instruct:
        body["instruct"] = instruct
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(f"{url}/v1/audio/speech", data=json.dumps(body).encode(), headers=headers)
    t0 = time.perf_counter()
    first, pcm = None, b""
    with OPEN(req, timeout=180) as r:
        while True:
            b = r.read(4096)
            if not b:
                break
            if first is None:
                first = (time.perf_counter() - t0) * 1000.0
            pcm += b
    total = (time.perf_counter() - t0) * 1000.0
    audio = len(pcm) / 48000.0
    return {"first_byte_ms": first, "total_ms": total, "audio_s": audio,
            "xrt": audio / (total / 1000.0), "sha256": hashlib.sha256(pcm).hexdigest()}, pcm


def clip_pcm():
    wav = subprocess.run(["git", "-C", REPO, "show", "origin/review/744:bench/744/clips/A2_int8_both.wav"],
                         check=True, capture_output=True).stdout
    i = wav.index(b"data") + 8
    return wav[i:]


def snr_db(a, b):
    import array
    x, y = array.array("h", a), array.array("h", b)
    n = min(len(x), len(y))
    s = sum(float(v) * v for v in x[:n])
    e = sum((float(x[i]) - y[i]) ** 2 for i in range(n))
    return float("inf") if e == 0 else 10 * math.log10(s / max(e, 1e-9))


def split_clip(pcm):
    """The clip's four sentences: runs of audio between the 400 ms zero gaps."""
    out, i = [], 0
    for _ in range(4):
        j = pcm.find(GAP, i)
        j = len(pcm) if j < 0 else j
        out.append(pcm[i:j])
        i = j + len(GAP)
        while i < len(pcm) and pcm[i:i + 2] == b"\0\0" and pcm.find(GAP, i) == i:
            i += 2
    return out


def log_steps(t_from, t_to, log=LOG):
    steps, fbs = [], []
    for line in open(log, errors="replace"):
        if "tts.chunk" not in line:
            continue
        d = dict(re.findall(r"(\w+)=([\w.:\-]+)", line))
        at = d.get("at", "")
        if not (t_from <= at <= t_to):
            continue
        if d.get("idx") == "0":
            fbs.append(float(d["since_accept_ms"]))
        elif d.get("steps") == "8":
            steps.append(float(d["decode_ms"]) / 8)
    return {"step_ms_p50": st.median(steps) if steps else None, "n_steps_chunks": len(steps),
            "engine_first_chunk_ms_p50": st.median(fbs) if fbs else None}


def gpu_mib(container):
    pid = subprocess.run(["sg", "docker", "-c", f"docker inspect {container} --format '{{{{.State.Pid}}}}'"],
                         capture_output=True, text=True).stdout.strip()
    q = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"],
                       capture_output=True, text=True).stdout
    kids = subprocess.run(["pgrep", "-P", pid], capture_output=True, text=True).stdout.split() if pid else []
    for line in q.splitlines():
        a, b = [x.strip() for x in line.split(",")]
        if a == pid or a in kids:
            return int(b)
    return None


def main():
    phase = sys.argv[1] if len(sys.argv) > 1 else ""
    if phase not in ("bench", "before", "after"):
        sys.exit(__doc__)
    os.makedirs(RAW, exist_ok=True)
    out = {"phase": phase, "started": utc()}
    guard = None
    if phase == "bench":
        url, key, container = "http://127.0.0.1:8015", "", "bench748-srv"
        name = f"bench_{sys.argv[2]}"
        log = sys.argv[3] if len(sys.argv) > 3 else None
    else:
        global OPEN
        guard = benchguard.start()
        OPEN = guard.urlopen
        out.update(his_last_voice_turn=guard.last_turn, age_s=guard.age_s)
        url, key, container, name, log = LIVE_URL, p747.tts_key(), "qwen3-tts-vc", phase, LOG
        if not key:
            sys.exit("TTS_API_KEY not found in the container")
        if phase == "after":
            out["unit"], out["container_started"] = p747.unit_times()
            out["log_748"] = [ln for ln in open(LOG, errors="replace") if "748: precision" in ln][-1:]
            out["log_ready"] = [ln.strip() for ln in open(LOG, errors="replace")
                                if "server ready" in ln or "Application startup complete" in ln][-2:]
    render(url, key, "Warm up.")
    runs, joined = [], {}
    for run in range(RUNS):
        for i, t in enumerate(TEXTS):
            r, pcm = render(url, key, t)
            r.update(run=run, s=f"s{i}")
            runs.append(r)
            if run == 0:
                joined[i] = pcm
            print(f"run {run} s{i}: first byte {r['first_byte_ms']:.0f} ms, {r['audio_s']:.2f} s, "
                  f"x{r['xrt']:.2f}, {r['sha256'][:16]}", flush=True)
    out["alone"] = runs
    out["sha256"] = {f"s{i}": sorted({r["sha256"] for r in runs if r["s"] == f"s{i}"}) for i in range(4)}
    out["stable_across_runs"] = all(len(v) == 1 for v in out["sha256"].values())
    ours = b"".join(joined[i] + GAP for i in range(4))
    clip = clip_pcm()
    parts = split_clip(clip)
    out["against_clip"] = {
        "byte_equal": ours == clip, "bytes": [len(ours), len(clip)], "snr_db": snr_db(clip, ours),
        "per_sentence": [{"s": f"s{i}", "ours_s": len(joined[i]) / 48000, "clip_s": len(parts[i]) / 48000,
                          "equal": joined[i] == parts[i]} for i in range(4)]}
    tagged = []
    for text, instruct in TAGGED:
        r, _pcm = render(url, key, text, instruct)
        r.update(chars=len(text), instruct=instruct, ended=r["audio_s"] <= 0.15 * len(text) + 3.0)
        tagged.append(r)
        print(f"tagged {len(text)} chars [{instruct}]: {r['audio_s']:.2f} s, ended={r['ended']}", flush=True)
    out["tagged"] = tagged
    out["ended"] = utc()
    if log:
        out["server_log"] = log_steps(out["started"], out["ended"], log)
    out["gpu_mib"] = gpu_mib(container)
    out["summary"] = {
        "first_byte_alone_p50": st.median(r["first_byte_ms"] for r in runs),
        "xrt_p50": st.median(r["xrt"] for r in runs),
        "step_ms_p50": (out.get("server_log") or {}).get("step_ms_p50"),
        "stable_across_runs": out["stable_across_runs"],
        "clip_byte_equal": out["against_clip"]["byte_equal"],
        "clip_snr_db": out["against_clip"]["snr_db"],
        "all_tagged_ended": all(r["ended"] for r in tagged),
        "gpu_mib": out["gpu_mib"]}
    if guard:
        guard.check()  # a phase stopped at his onset writes nothing
    json.dump(out, open(os.path.join(RAW, f"{name}.json"), "w"), indent=1)
    print(json.dumps(out["summary"], indent=1))
    print(json.dumps(out["against_clip"]["per_sentence"]))
    if phase == "after":
        u = out["unit"]

        def epoch(stamp):
            if not stamp:
                return None
            r = subprocess.run(["date", "-d", stamp, "+%s.%N"], capture_output=True, text=True)
            return float(r.stdout) if r.returncode == 0 else None
        stop, active = epoch(u.get("ActiveExitTimestamp")), epoch(u.get("ActiveEnterTimestamp"))
        cstart = epoch(out["container_started"])
        out["restart"] = {
            "outage_s (ActiveExit -> ActiveEnter, /health answered)": None if not (stop and active) else active - stop,
            "start_s (container started -> ActiveEnter)": None if not (cstart and active) else active - cstart}
        out["summary"]["restart"] = out["restart"]
        before = json.load(open(os.path.join(RAW, "before.json")))
        out["summary"]["before"] = before["summary"]
        guard.check()
        json.dump(out, open(os.path.join(RAW, f"{name}.json"), "w"), indent=1)
        print(json.dumps(out["restart"], indent=1))
        print("before:", json.dumps(before["summary"]))
        print("unit:", json.dumps(out["unit"]), "container started:", out["container_started"])
        print("748 line:", out["log_748"] or "MISSING")
    if guard:
        guard.close()


if __name__ == "__main__":
    main()
