#!/usr/bin/env python3
"""Task 78 Part C follow-up: MEASURE the shared-graph interleaving.

Part C left one 262 s pair unexplained and this session inferred a mechanism
from a code read: there is one PredictorGraph and one TalkerGraph per process
(model.py:146/:156, stored :40), both carrying mutable state every request
writes, and TalkerGraph.prefill_kv (talker_graph.py:158) wipes the shared
talker KV cache -- called by streaming.py:92 at the START of every request.

An inference is not a measurement. This script runs ONE concurrent pair with
TTS_GRAPH_TRACE=1 and asks one falsifiable question:

    does request B's talker-cache wipe fall between request A's first and
    last predictor-graph step?

The test uses the trace's process-wide `seq` counter, not wall clocks: seq is
a single itertools.count shared by both threads, so it is a true total order
over the shared object's mutations and needs no clock alignment.

Expectation registered BEFORE the run (results 78's rule):
  1. obj= ids are IDENTICAL across the two rids for both graphs. If they
     differ, the whole structural claim is wrong and the read was bad.
  2. At least one rid's talker_wipe seq falls strictly inside the other rid's
     pred_run seq range. If NEITHER does, the pair did not actually overlap
     and the run proves nothing -- that is a null, not a refutation.
  3. A wiped request may still terminate normally; corruption need not run
     away. Termination is reported, not predicted.

Stand-in on 127.0.0.1:8014, loopback only, lock=none, removed at the end.
"""
import json, pathlib, subprocess, sys, threading, time, urllib.request, hashlib, re

REPO = "/home/ryan/repos/Hexapod"
IMAGE = "faster-qwen3-tts-dgx-spark:local-u026"
SNAP = "/hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots"
URL = "http://127.0.0.1:8014/v1/audio/speech"
OUT = pathlib.Path(REPO) / "bench/78/gx10-2"

A = "The hexapod steadied itself on the uneven ground before taking another step."
B = "Battery levels are holding near sixty percent, which should be enough for the return trip."


def sh(c, **k):
    return subprocess.run(c, shell=True, capture_output=True, text=True, **k)


def snapshot_dir():
    base = pathlib.Path("/home/ryan/.cache/huggingface/hub/"
                        "models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots")
    return "/hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/" + sorted(
        p.name for p in base.iterdir())[0]


def start(chunk_size=4):
    cfgp = pathlib.Path(REPO) / "deploy/tts-standin/voices.json"
    cfg = json.loads(cfgp.read_text())
    cfg["ref_voice"]["chunk_size"] = chunk_size
    cfgp.write_text(json.dumps(cfg, indent=2) + "\n")
    sh("/usr/bin/docker rm -f qwen3-tts-standin")
    cmd = (f"/usr/bin/docker run -d --rm --name qwen3-tts-standin "
           f"--device nvidia.com/gpu=all -p 127.0.0.1:8014:8000 "
           f"-e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 "
           f"-e TTS_LOCK_MODE=none -e TTS_GRAPH_TRACE=1 -e TTS_T78_STAMPS=1 "
           f"-v /home/ryan/.cache/huggingface:/hf:ro "
           f"-v {REPO}/deploy/tts-standin:/voices:ro "
           f"-v {REPO}/deploy/tts-standin:/config:rw "
           f"-v {REPO}/deploy/tts-standin/model_patched.py:/app/faster_qwen3_tts/model.py:ro "
           f"{IMAGE} python3 /config/run_server.py --model {snapshot_dir()} "
           f"--voices /config/voices.json --port 8000 --max-seq-len 4096")
    r = sh(cmd)
    if r.returncode:
        print("  start failed:", r.stderr.strip()[:300]); return False
    for _ in range(120):
        # The first attempt at this arm polled for ten minutes against a
        # container that had already died on a NameError, because health
        # polling alone cannot tell "still loading" from "gone". Check.
        if not sh("/usr/bin/docker ps -q -f name=qwen3-tts-standin").stdout.strip():
            print("  container is not running -- last log lines:")
            for ln in sh("/usr/bin/docker logs qwen3-tts-standin 2>&1").stdout.splitlines()[-12:]:
                print("   ", ln[:160])
            return False
        try:
            with urllib.request.urlopen("http://127.0.0.1:8014/health", timeout=3) as h:
                if h.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(5)
    return False


def render(text, out):
    req = urllib.request.Request(
        URL, data=json.dumps({"model": "tts-1", "input": text, "voice": "ref_voice",
                              "response_format": "pcm"}).encode(),
        headers={"Content-Type": "application/json"})
    t0 = time.time()
    first = None
    buf = bytearray()
    with urllib.request.urlopen(req, timeout=600) as r:
        while True:
            b = r.read(8192)
            if not b:
                break
            if first is None:
                first = (time.time() - t0) * 1000
            buf += b
    out.update(dict(ms=round((time.time() - t0) * 1000, 1),
                    first=round(first or -1, 1), nbytes=len(buf),
                    sha=hashlib.sha256(bytes(buf)).hexdigest()[:12]))


def trace():
    log = sh("/usr/bin/docker logs qwen3-tts-standin 2>&1").stdout
    pred, wipe = {}, {}
    objs, bufs, caches = set(), set(), set()
    for ln in log.splitlines():
        m = re.search(r"graph\.pred_run rid=(\S+) seq=(\d+) obj=(\S+) buf=(\S+) out=(\S+)", ln)
        if m:
            pred.setdefault(m.group(1), []).append(int(m.group(2)))
            objs.add(m.group(3)); bufs.add(m.group(4))
            continue
        m = re.search(r"graph\.talker_wipe rid=(\S+) seq=(\d+) obj=(\S+) cache=(\S+)", ln)
        if m:
            wipe.setdefault(m.group(1), []).append(int(m.group(2)))
            caches.add(m.group(4))
    return pred, wipe, objs, bufs, caches, log


def main():
    print("  T=" + sh("date -u +%Y-%m-%dT%H:%M:%SZ").stdout.strip() + "  C.3 instrumented pair START")
    if not start():
        return 1
    try:
        # serial baselines first, same process, for the byte comparison
        sa, sb = {}, {}
        render(A, sa); render(B, sb)
        print(f"  serial A: {sa['nbytes']} B sha {sa['sha']}  first {sa['first']} ms  {sa['ms']} ms")
        print(f"  serial B: {sb['nbytes']} B sha {sb['sha']}  first {sb['first']} ms  {sb['ms']} ms")

        ca, cb = {}, {}
        ta = threading.Thread(target=render, args=(A, ca))
        tb = threading.Thread(target=render, args=(B, cb))
        t0 = time.time()
        ta.start(); tb.start(); ta.join(); tb.join()
        wall = round((time.time() - t0) * 1000, 1)
        print(f"\n  CONCURRENT pair wall {wall} ms")
        print(f"    A: {ca['nbytes']} B sha {ca['sha']}  first {ca['first']} ms  {ca['ms']} ms"
              f"  reproduced={ca['sha'] == sa['sha']}")
        print(f"    B: {cb['nbytes']} B sha {cb['sha']}  first {cb['first']} ms  {cb['ms']} ms"
              f"  reproduced={cb['sha'] == sb['sha']}")

        pred, wipe, objs, bufs, caches = trace()[:5]
        print(f"\n  distinct PredictorGraph objects seen: {len(objs)}  {sorted(objs)}")
        print(f"  distinct input_buf tensors seen:      {len(bufs)}")
        print(f"  distinct talker StaticCache objects:  {len(caches)}")

        # the four rids: two serial, two concurrent. Take the last two by first seq.
        rids = sorted(pred, key=lambda r: pred[r][0])
        print(f"\n  rids in order of first predictor step: {rids}")
        for r in rids:
            print(f"    {r}: pred_run seq {pred[r][0]}..{pred[r][-1]} "
                  f"({len(pred[r])} steps)  talker_wipe seq {wipe.get(r)}")

        print("\n  === the test: does one rid's wipe fall inside the other's decode? ===")
        hits = []
        for r in rids:
            for other in rids:
                if other == r:
                    continue
                lo, hi = pred[r][0], pred[r][-1]
                for w in wipe.get(other, []):
                    if lo < w < hi:
                        hits.append((other, w, r, lo, hi))
        if hits:
            for other, w, r, lo, hi in hits:
                print(f"    YES: rid {other} wiped the shared talker cache at seq {w}, "
                      f"inside rid {r}'s decode (seq {lo}..{hi})")
        else:
            print("    NO overlap observed -- the pair did not interleave. "
                  "This is a NULL, not a refutation of the structural read.")

        json.dump(dict(serial=dict(a=sa, b=sb), concurrent=dict(a=ca, b=cb, wall_ms=wall),
                       pred={k: [v[0], v[-1], len(v)] for k, v in pred.items()},
                       wipe=wipe, n_objs=len(objs), n_bufs=len(bufs), n_caches=len(caches),
                       overlap_hits=hits),
                  open(OUT / "C3-graph-sharing.json", "w"), indent=2)
        print(f"\n  wrote {OUT/'C3-graph-sharing.json'}")
    finally:
        sh("/usr/bin/docker logs qwen3-tts-standin > /tmp/claude-1000/-home-ryan/"
           "e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad/c3-standin.log 2>&1")
        sh("/usr/bin/docker rm -f qwen3-tts-standin")
        print("  stand-in removed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
