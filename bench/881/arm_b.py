"""881 arm B: CohereLabs/cohere-transcribe-2.0 @ 48365bd7 (local dir, read-only), transformers
5.28.0.dev0 = git main 4d3c8dcf, bf16 on cuda, language "en", transcript_mode "verbatim",
greedy, one clip per call, the kept clip as written (its 0.65 s pre-roll in it).
Timed per clip: processor + generate + decode + cuda sync. Usage: arm_b.py <model> <clips> <out.jsonl>"""
import json, os, sys, time, wave
import numpy as np, torch
from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor
MD, CL, OUT = sys.argv[1:4]
open("/work/mark-load", "w").close()
t = time.perf_counter()
proc = AutoProcessor.from_pretrained(MD, local_files_only=True)
model = AutoModelForSpeechSeq2Seq.from_pretrained(MD, local_files_only=True, dtype=torch.bfloat16).to("cuda").eval()
print("load_s", round(time.perf_counter() - t, 1), "params", sum(p.numel() for p in model.parameters()), flush=True)
def read(p):
    with wave.open(p) as w:
        assert w.getframerate() == 16000 and w.getnchannels() == 1 and w.getsampwidth() == 2
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
def run(a):
    inp = proc.apply_transcription_request(a, language="en", transcript_mode="verbatim").to("cuda", dtype=torch.bfloat16)
    with torch.inference_mode():
        out = model.generate(**inp)
    txt = proc.decode(out, skip_special_tokens=True, audio_chunk_index=inp["audio_chunk_index"])[0]
    torch.cuda.synchronize()
    return txt
files = sorted(os.listdir(CL))
for f in files[:3]:
    run(read(os.path.join(CL, f)))  # warm-up, untimed
print("peak_alloc_after_warmup_MiB", torch.cuda.max_memory_allocated() // 2**20, flush=True)
open("/work/mark-loop", "w").close()
with open(OUT, "w") as o:
    for f in files:
        a = read(os.path.join(CL, f))
        t0 = time.perf_counter()
        try:
            text, err = run(a), None
        except Exception as e:
            text, err = "", f"{type(e).__name__}: {e}"[:200]
        ms = (time.perf_counter() - t0) * 1000
        o.write(json.dumps({"file": f, "text": text, "ms": round(ms, 2), "err": err}) + "\n")
print("peak_alloc_MiB", torch.cuda.max_memory_allocated() // 2**20,
      "peak_reserved_MiB", torch.cuda.max_memory_reserved() // 2**20, flush=True)
open("/work/mark-done", "w").close()
