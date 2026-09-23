#!/usr/bin/env python3
"""Task 78 Part C (the lock under concurrency) + task 80's corpus, one window.

Part C: two requests in flight at once, with _model_lock held as upstream holds
it ("whole") and with it not taken at all ("none"). Per-chunk scoping is NOT an
arm -- see the wrapper's comment: the GPU work is inside the engine's generator,
so anything this wrapper could bracket is the handoff, not the compute.

The replication rule applies: the first arm on a fresh container is run twice
before it is reported (task 78 B.1's 12/12 was one anomalous first arm).

Task 80: a 42-clause corpus at chunk_size 8, PCM kept, head measured as B.7b did.
"""
import array, hashlib, json, math, pathlib, sys, threading, time, urllib.request, wave
sys.path.insert(0, str(pathlib.Path("bench/78/gx10-2").resolve()))
from b1_context_frames import start as _start, speak, loglen, newlines, analyse, sh  # noqa

OUT78 = pathlib.Path("bench/78/gx10-2")
OUT80 = pathlib.Path("bench/80/gx10-2")
ARC80 = pathlib.Path.home() / "bench-archive/80"
URL = "http://127.0.0.1:8014/v1/audio/speech"
SR = 24000
REPO = "/home/ryan/repos/Hexapod"
IMAGE = "faster-qwen3-tts-dgx-spark:local-u026"
SNAP = ("/hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/"
        "fd4b254389122332181a7c3db7f27e918eec64e3")


def start(lock_mode, chunk_size):
    cfg = json.loads((pathlib.Path(REPO) / "deploy/tts-standin/voices.json").read_text())
    cfg["ref_voice"]["chunk_size"] = chunk_size
    (pathlib.Path(REPO) / "deploy/tts-standin/voices.json").write_text(
        json.dumps(cfg, indent=2) + "\n")
    sh("/usr/bin/docker rm -f qwen3-tts-standin")
    cmd = (f"/usr/bin/docker run -d --rm --name qwen3-tts-standin "
           f"--device nvidia.com/gpu=all -p 127.0.0.1:8014:8000 "
           f"-e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 "
           f"-e TTS_LOCK_MODE={lock_mode} -e TTS_T78_STAMPS=1 "
           f"-v /home/ryan/.cache/huggingface:/hf:ro "
           f"-v {REPO}/deploy/tts-standin:/voices:ro "
           f"-v {REPO}/deploy/tts-standin:/config:rw "
           f"-v {REPO}/deploy/tts-standin/model_patched.py:/app/faster_qwen3_tts/model.py:ro "
           f"{IMAGE} python3 /config/run_server.py --model {SNAP} "
           f"--voices /config/voices.json --port 8000 --max-seq-len 4096")
    r = sh(cmd)
    if r.returncode:
        print("  start failed:", r.stderr.strip()[:300]); return False
    for _ in range(120):
        try:
            with urllib.request.urlopen("http://127.0.0.1:8014/health", timeout=3) as h:
                if h.status == 200: return True
        except Exception: pass
        time.sleep(5)
    return False


def render(text):
    req = urllib.request.Request(
        URL, data=json.dumps({"model": "tts-1", "input": text, "voice": "ref_voice",
                              "response_format": "pcm"}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    buf = bytearray(); t0 = time.perf_counter(); first = None
    with urllib.request.urlopen(req, timeout=300) as r:
        while True:
            b = r.read(4096)
            if not b: break
            if first is None: first = time.perf_counter()
            buf += b
    return {"first_byte_ms": round((first - t0) * 1000, 1),
            "last_byte_ms": round((time.perf_counter() - t0) * 1000, 1),
            "t_start": t0}, bytes(buf)


def pair_concurrent(a, b):
    res = {}
    def go(k, t):
        n = loglen()
        cli, pcm = render(t)
        res[k] = (cli, pcm, analyse(newlines(n)))
    ta = threading.Thread(target=go, args=("a", a)); tb = threading.Thread(target=go, args=("b", b))
    t0 = time.perf_counter(); ta.start(); tb.start(); ta.join(); tb.join()
    return res, round((time.perf_counter() - t0) * 1000, 1)


def frames_db(a):
    n = SR * 10 // 1000; out = []
    for i in range(0, len(a) - n + 1, n):
        seg = a[i:i + n]
        r = math.sqrt(sum(float(s) * s for s in seg) / len(seg))
        out.append(-120.0 if r <= 0 else 20 * math.log10(r / 32768.0))
    return out


def lead(fr, thr):
    k = 0
    for d in fr:
        if d < thr: k += 1
        else: break
    return k * 10


def main():
    pairs = [c for c in pathlib.Path("bench/72/clauses.txt").read_text().splitlines() if c.strip()][:12]
    clause_pairs = [(pairs[i], pairs[i + 1]) for i in range(0, 12, 2)]     # six pairs
    rows, audio = [], {}

    for mode in ("whole", "none"):
        for rep in (1, 2):                      # the replication rule
            print(f"\n  === lock={mode} chunk_size=4, replicate {rep} ===", flush=True)
            if not start(mode, 4):
                print("  START FAILED"); break
            for pi, (a, b) in enumerate(clause_pairs):
                res, wall = pair_concurrent(a, b)
                for k in ("a", "b"):
                    if k not in res: continue
                    cli, pcm, an = res[k]
                    rows.append({"lock_mode": mode, "replicate": rep, "pair": pi + 1,
                                 "which": k, "chars": len(a if k == "a" else b),
                                 "pair_wall_ms": wall,
                                 "first_byte_ms": cli["first_byte_ms"],
                                 "cumulative_min_ms": an.get("cumulative_min_ms"),
                                 "first_chunk_ms": an.get("first_chunk_ms"),
                                 "sha256": hashlib.sha256(pcm).hexdigest(),
                                 "bytes": len(pcm)})
                    if rep == 1:
                        audio.setdefault(mode, {})[(pi, k)] = pcm
                r = rows[-1]
                print(f"    pair {pi+1}/6 wall {wall:>7} | a first {res['a'][0]['first_byte_ms']:>7} "
                      f"cum {res['a'][2].get('cumulative_min_ms')} | b first {res['b'][0]['first_byte_ms']:>7} "
                      f"cum {res['b'][2].get('cumulative_min_ms')}", flush=True)
    (OUT78 / "C-rows.json").write_text(json.dumps(rows, indent=2) + "\n")

    # serial baseline under "whole" for the audio comparison
    print("\n  === serial baseline (lock=whole), for the byte comparison ===", flush=True)
    serial = {}
    if start("whole", 4):
        for pi, (a, b) in enumerate(clause_pairs):
            for k, t in (("a", a), ("b", b)):
                _, pcm = render(t)
                serial[(pi, k)] = pcm
        cmp_rows = []
        for mode in ("whole", "none"):
            same = diff = 0
            for key, pcm in audio.get(mode, {}).items():
                s = serial.get(key)
                if s is None: continue
                (same := same + 1) if s == pcm else (diff := diff + 1)
            cmp_rows.append({"lock_mode": mode, "identical_to_serial": same, "differing": diff})
            print(f"    {mode}: identical to serial {same}, differing {diff}")
        (OUT78 / "C-audio-comparison.json").write_text(json.dumps(cmp_rows, indent=2) + "\n")

    # --- task 80 corpus, chunk_size 8, lock as upstream
    print("\n  === task 80 corpus, chunk_size 8, lock=whole ===", flush=True)
    ARC80.mkdir(parents=True, exist_ok=True)
    idx = []
    if start("whole", 8):
        corpus = [c for c in (OUT80 / "clauses.txt").read_text().splitlines() if c.strip()]
        for i, c in enumerate(corpus):
            _, pcm = render(c)
            a = array.array('h'); a.frombytes(pcm)
            fr = frames_db(a)
            l50, l40 = lead(fr, -50.0), lead(fr, -40.0)
            k = l40 // 10
            first_word = c.split()[0].lower().rstrip(',:.')
            cls = ("filler-dash" if "—" in c else
                   "soft" if first_word[:2] in ("th", "sh", "wh") or first_word[:1] in "hfsw"
                   else "plain")
            p = ARC80 / f"t80-{i+1:03d}-{len(c):03d}chars.wav"
            with wave.open(str(p), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm)
            idx.append({"i": i + 1, "chars": len(c), "opening_class": cls,
                        "first_word": first_word, "path": str(p),
                        "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                        "seconds": round(len(a) / SR, 3),
                        "lead_ms_50": l50, "lead_ms_40": l40,
                        "first_frame_above_-40_ms": l40,
                        "onset_first50ms_db": [round(d, 1) for d in fr[k:k + 5]]})
            if (i + 1) % 10 == 0:
                print(f"    {i+1}/{len(corpus)} rendered", flush=True)
        (OUT80 / "index.json").write_text(json.dumps(idx, indent=2) + "\n")
        print(f"    corpus done: {len(idx)} files")

    sh("/usr/bin/docker rm -f qwen3-tts-standin")
    print("\n  stand-in removed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
