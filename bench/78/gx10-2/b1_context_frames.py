#!/usr/bin/env python3
"""Task 78 B.1: context_frames at 25 (control), 12 and 6, at chunk_size 4.

Results 72 B.5/B.7: chunk_size 4 gives first byte 226 ms sooner than 8 but cannot
build a cushion, because phase 1 re-decodes all codes so far at ~90 ms a chunk
and lasts ceil(context_frames / chunk_size) chunks -- seven at 4. Lowering
context_frames shortens phase 1. This measures whether that buys the cushion back
without giving up the first byte.

Also splits A.1's unaccounted 111 ms, via the same patch's stamps:
t78.prompt_build_ms and t78.waveform_decode_ms.

Stand-in only, 127.0.0.1:8014. One arm per container start, because
context_frames is read from the environment at import.
"""
import json, pathlib, re, subprocess, sys, time, urllib.request
OUT = pathlib.Path("bench/78/gx10-2")
URL = "http://127.0.0.1:8014/v1/audio/speech"
CLAUSES = pathlib.Path("bench/72/clauses.txt")
IMAGE = "faster-qwen3-tts-dgx-spark:local-u026"
SNAP = ("/hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/"
        "fd4b254389122332181a7c3db7f27e918eec64e3")
REPO = "/home/ryan/repos/Hexapod"


def sh(cmd):
    return subprocess.run(["sg", "docker", "-c", cmd], capture_output=True, text=True)


def start(cf, chunk_size):
    """One container per arm: context_frames is read at import."""
    cfg = json.loads((pathlib.Path(REPO) / "deploy/tts-standin/voices.json").read_text())
    cfg["ref_voice"]["chunk_size"] = chunk_size
    (pathlib.Path(REPO) / "deploy/tts-standin/voices.json").write_text(
        json.dumps(cfg, indent=2) + "\n")
    sh("/usr/bin/docker rm -f qwen3-tts-standin")
    cmd = (f"/usr/bin/docker run -d --rm --name qwen3-tts-standin "
           f"--device nvidia.com/gpu=all -p 127.0.0.1:8014:8000 "
           f"-e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 "
           f"-e TTS_CONTEXT_FRAMES={cf} -e TTS_T78_STAMPS=1 "
           f"-v /home/ryan/.cache/huggingface:/hf:ro "
           f"-v {REPO}/deploy/tts-standin:/voices:ro "
           f"-v {REPO}/deploy/tts-standin:/config:rw "
           f"-v {REPO}/deploy/tts-standin/model_patched.py:"
           f"/app/faster_qwen3_tts/model.py:ro "
           f"{IMAGE} python3 /config/run_server.py --model {SNAP} "
           f"--voices /config/voices.json --port 8000 --max-seq-len 4096")
    r = sh(cmd)
    if r.returncode:
        print("  start failed:", r.stderr.strip()[:300]); return False
    for _ in range(120):
        try:
            with urllib.request.urlopen("http://127.0.0.1:8014/health", timeout=3) as h:
                if h.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(5)
    return False


def speak(text, keep=False):
    req = urllib.request.Request(
        URL, data=json.dumps({"model": "tts-1", "input": text, "voice": "ref_voice",
                              "response_format": "pcm"}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    buf = bytearray(); t0 = time.perf_counter(); first = None
    with urllib.request.urlopen(req, timeout=180) as r:
        while True:
            b = r.read(4096)
            if not b: break
            if first is None: first = time.perf_counter()
            if keep: buf += b
    return ({"first_byte_ms": round((first - t0) * 1000, 1),
             "last_byte_ms": round((time.perf_counter() - t0) * 1000, 1)},
            bytes(buf))


CH = re.compile(r"tts\.chunk rid=(\w+) .* idx=(\d+) steps=(\d+) prefill_ms=([\d.]+) "
                r"decode_ms=([\d.]+) pcm_bytes=(\d+) audio_ms=([\d.]+) is_final=(\w+) "
                r"since_accept_ms=([\d.]+)")
PB = re.compile(r"t78\.prompt_build_ms=([\d.]+)")
WD = re.compile(r"t78\.waveform_decode_ms=([\d.]+) n_total=(\d+)")
SU = re.compile(r"tts\.setup .* total_ms=([\d.]+)")


def loglen():
    o = sh("/usr/bin/docker logs qwen3-tts-standin")
    return len((o.stdout + o.stderr).splitlines())


def newlines(since):
    o = sh("/usr/bin/docker logs qwen3-tts-standin")
    return (o.stdout + o.stderr).splitlines()[since:]


def analyse(lines):
    chunks, pb, wd, setup = [], [], [], None
    for ln in lines:
        m = CH.search(ln)
        if m: chunks.append({"idx": int(m.group(2)), "decode_ms": float(m.group(5)),
                             "audio_ms": float(m.group(7)),
                             "since_accept_ms": float(m.group(9)),
                             "prefill_ms": float(m.group(4))})
        m = PB.search(ln)
        if m: pb.append(float(m.group(1)))
        m = WD.search(ln)
        if m: wd.append((float(m.group(1)), int(m.group(2))))
        m = SU.search(ln)
        if m: setup = float(m.group(1))
    out = {"n_chunks": len(chunks), "setup_ms": setup,
           "prompt_build_ms": pb[0] if pb else None,
           "waveform_decode_chunk0_ms": wd[0][0] if wd else None,
           "waveform_decode_all": [x[0] for x in wd]}
    if chunks:
        c0 = chunks[0]
        out["first_chunk_ms"] = c0["since_accept_ms"]
        out["prefill_ms"] = c0["prefill_ms"]
        out["chunk0_decode_ms"] = c0["decode_ms"]
        t0 = c0["since_accept_ms"]; worst = None
        oh = []
        for k in range(1, len(chunks)):
            delivered = sum(c["audio_ms"] for c in chunks[:k])
            v = delivered - (chunks[k]["since_accept_ms"] - t0)
            worst = v if worst is None else min(worst, v)
            oh.append(round((chunks[k]["since_accept_ms"] - chunks[k-1]["since_accept_ms"])
                            - chunks[k]["decode_ms"], 1))
        out["cumulative_min_ms"] = None if worst is None else round(worst, 1)
        out["per_chunk_overhead_ms"] = oh
    return out


def main():
    arms = [int(x) for x in (sys.argv[1] if len(sys.argv) > 1 else "25,12,6").split(",")]
    cs = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    clauses = [c for c in CLAUSES.read_text().splitlines() if c.strip()]
    rows, stability = [], []
    import hashlib
    for cf in arms:
        print(f"\n  === context_frames={cf}, chunk_size={cs} ===", flush=True)
        if not start(cf, cs):
            print("  START FAILED, stopping"); break
        for i, c in enumerate(clauses):
            n = loglen()
            cli, _ = speak(c)
            a = analyse(newlines(n))
            rows.append({"context_frames": cf, "chunk_size": cs, "i": i + 1,
                         "chars": len(c), **cli, **a})
            r = rows[-1]
            print(f"    {i+1:>2}/12 first {cli['first_byte_ms']:>7} | prompt_build "
                  f"{r.get('prompt_build_ms')} | wd0 {r.get('waveform_decode_chunk0_ms')} | "
                  f"cum_min {r.get('cumulative_min_ms')}", flush=True)
        digs = []
        for _ in range(3):
            _, pcm = speak(clauses[-1], keep=True)
            digs.append(hashlib.sha256(pcm).hexdigest())
        stability.append({"context_frames": cf, "identical": len(set(digs)) == 1,
                          "sha256": digs})
        print(f"    seed stability: {'IDENTICAL' if len(set(digs))==1 else 'DIFFERS'}")
    sh("/usr/bin/docker rm -f qwen3-tts-standin")
    (OUT / "B1-rows.json").write_text(json.dumps(rows, indent=2) + "\n")
    (OUT / "B1-stability.json").write_text(json.dumps(stability, indent=2) + "\n")
    print(f"\n  wrote {len(rows)} rows; stand-in removed")
    return 0


# A bare sys.exit(main()) here ran the whole benchmark on IMPORT. On 2026-09-23
# b2_control_and_audio.py imported start/speak/analyse from this file and thereby
# re-ran all three arms, overwrote B1-rows.json, and consumed four minutes of a
# called window before its own first line executed. A module another script will
# import needs the guard.
if __name__ == "__main__":
    sys.exit(main())
