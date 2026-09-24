#!/usr/bin/env python3
"""Task 87: the stand-in STT on 127.0.0.1:18802. Start / stop / status.

Same binary, same model revision and same venv-free tarball as the live unit on
:18801; only the port, the bind address and the arm's overrides differ. The
live service is never touched.

THE KEY IS NEVER HANDLED HERE. The unit passes `--config <yaml>` and the server
reads the key out of that file itself; this does exactly the same, so the key
never reaches an argv, a log or this process's memory.

THE ARMS, and they were verified to be real CLI keys BEFORE anything was
started -- by running `serve` against a nonexistent model path, where an unknown
key exits 2 at argument parsing and a valid key gets through to model validation
and exits 3:

    --asr.streaming.chunk_size            ACCEPTED   (default 0.16)
    --asr.streaming.rnnt_right_context    ACCEPTED   (default 1)
    --asr.endpointing.enable              ACCEPTED   (false in the live unit)

`asr.chunk_size`, `asr.right_context`, `asr.rnnt.right_context`,
`asr.encoder.*` and six other spellings are REJECTED as unknown options, so
`asr.streaming.*` is the namespace and those two are its only reachable keys.
"""
import argparse, json, subprocess, sys, time, urllib.request

BIN = ("/home/ryan/build/nemo-speech/nemo-speech-0.1.0-linux-aarch64-cuda13"
       "/bin/nemo-speech")
DIAR = ("/home/ryan/build/nemo-speech/models/nvidia/"
        "diar_streaming_sortformer_4spk-v2/"
        "5240a64075176943f677d30fa2171c780229f341/"
        "diar_streaming_sortformer_4spk-v2.q8_0.gguf")
MODEL = ("/home/ryan/build/nemo-speech/models/nvidia/"
         "nemotron-speech-streaming-en-0.6b/"
         "ebe59e5a817142986528bbbee5dba8db7b38ed50/"
         "nemotron-speech-streaming-en-0.6b.q8_0.gguf")
CONFIG = "/home/ryan/.config/hexapod/stt-api-key.yaml"
PORT = 18802
LOG = "/tmp/claude-1000/-home-ryan/e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad/t87-standin.log"


def gpu():
    try:
        return [l.strip() for l in subprocess.run(
            ["nvidia-smi", "--query-compute-apps=pid,used_memory",
             "--format=csv,noheader"], capture_output=True, text=True,
            timeout=10).stdout.splitlines() if l.strip()]
    except Exception:
        return []


def start(overrides):
    cmd = [BIN, "serve", "--host", "127.0.0.1", "--port", str(PORT),
           "--config", CONFIG, "--no-ui", "--asr-model", MODEL,
           "--device", "cuda:0", "--diar-model", DIAR,
           "--asr.batching.enabled=false"] + list(overrides)
    # --diar-model MATTERS: the brain's session.update carries
    # speaker_diarization=true, and a server started without a diarizer never
    # answers session.updated, so the client blocks forever. The first attempt
    # at this arm hung exactly there for two minutes because this flag was
    # dropped while copying the live unit's ASR flags.
    print("  argv:", " ".join(cmd[1:]))          # no key: --config names a FILE
    fh = open(LOG, "wb")
    p = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT)
    for _ in range(120):
        if p.poll() is not None:
            print(f"  exited early, code {p.returncode}; last log lines:")
            for l in open(LOG, errors="replace").read().splitlines()[-12:]:
                print("   ", l[:160])
            return None
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=3) as h:
                if h.status == 200:
                    print(f"  up on 127.0.0.1:{PORT}, pid {p.pid}")
                    return p
        except Exception:
            pass
        time.sleep(2)
    print("  never became healthy")
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["start", "stop", "gpu"])
    ap.add_argument("--chunk-size"); ap.add_argument("--right-context")
    ap.add_argument("--endpointing")
    ap.add_argument("--pid", type=int)
    a = ap.parse_args()
    if a.action == "gpu":
        print("  " + "; ".join(gpu())); return 0
    if a.action == "stop":
        if not a.pid:
            print("  --pid required; stop by PID, never by pattern"); return 2
        subprocess.run(["kill", str(a.pid)])
        print(f"  sent TERM to {a.pid}"); return 0
    ov = []
    if a.chunk_size: ov.append(f"--asr.streaming.chunk_size={a.chunk_size}")
    if a.right_context: ov.append(f"--asr.streaming.rnnt_right_context={a.right_context}")
    if a.endpointing: ov.append(f"--asr.endpointing.enable={a.endpointing}")
    print("  GPU before: " + "; ".join(gpu()))
    p = start(ov)
    print("  GPU after:  " + "; ".join(gpu()))
    if p: print(f"  STANDIN_PID={p.pid}")
    return 0 if p else 1


if __name__ == "__main__":
    sys.exit(main())
