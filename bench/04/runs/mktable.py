#!/usr/bin/env python3
"""Build bench/04/runs/TABLE.md, the task 04 Part C per-engine table.

Reads every pass directory under bench/04/runs/ that has a summary.json and
emits one row per pass. Stdlib only. Sources, per column:

  load time            summary.json load_s
  partial/final/EOU    summary.json metrics.*  ("n/a" is carried through)
  WER                  wer-full.txt / wer-under8s.txt SUMMARY lines
  host memory          free-before.txt / free-after.txt `free -h` Mem: used,
                       plus the MemAvailable low-water mark from gpu.csv
  GPU power            gpu.csv rows between summary.json started/ended
  errors               utterances.jsonl (counts.error / counts.timed_out)
"""
import csv, datetime, json, math, os, re, sys

R = os.path.dirname(os.path.abspath(__file__))

ORDER = ["parakeet_stream", "parakeet_stream-eou120m", "parakeet_tdt",
         "nemo", "nemo-att70x1", "nemo_canary", "onnx", "onnx_parakeet_tdt",
         "ct2", "nemo_speech_stream", "nemo_speech_stream-eou",
         "nemo_speech_tdt"]

# engine/runtime/model+revision and the notes column, written here because it
# is provenance from the BUILD.md files, not something a run emits.
META = {
 "parakeet_stream": (
   "parakeet.cpp (mudler) @e75de9b6, ggml CUDA sm_121a",
   "nvidia/nemotron-3.5-asr-streaming-0.6b f16 GGUF via mudler/parakeet-cpp-gguf@bf0af9f4",
   "synchronous C-API: partial latency is compute only, it excludes the model's 3-frame (0.24 s) lookahead"),
 "parakeet_stream-eou120m": (
   "parakeet.cpp (mudler) @e75de9b6, ggml CUDA sm_121a",
   "nvidia parakeet_realtime_eou_120m-v1 f16 GGUF via mudler/parakeet-cpp-gguf@bf0af9f4",
   "the only checkpoint here with a learned <EOU> token; EOU arrives on the finalize drain with time_sec=0, so its own timestamp is unavailable"),
 "parakeet_tdt": (
   "parakeet.cpp (mudler) @e75de9b6, ggml CUDA sm_121a",
   "tdt-0.6b-v2 f16 GGUF via mudler/parakeet-cpp-gguf@bf0af9f4",
   "batch-only by construction (att_context [-1,-1] regular); RRRobot's offline rescore path"),
 "nemo": (
   "NeMo 3.0.0 / torch 2.14.0+cu130, CUDA",
   "nvidia/nemotron-speech-streaming-en-0.6b @ebe59e5a (.nemo)",
   "att_context [70,13], the checkpoint default: 1120 ms encoder step, so one partial per 1.12 s of audio"),
 "nemo-att70x1": (
   "NeMo 3.0.0 / torch 2.14.0+cu130, CUDA",
   "nvidia/nemotron-speech-streaming-en-0.6b @ebe59e5a (.nemo)",
   "variant: att_context [70,1], 160 ms encoder step — the latency dial the gateway would turn"),
 "nemo_canary": (
   "NeMo 3.0.0 / torch 2.14.0+cu130, CUDA",
   "nvidia/canary-1b-flash @2b6e4d2d (.nemo)",
   "batch-only multi-task model; needs source_lang/target_lang/task/pnc prompt slots"),
 "onnx": (
   "sherpa-onnx 1.13.7 (PyPI wheel), ONNX Runtime **CPU**",
   "sherpa-onnx-nemotron-speech-streaming-en-0.6b-160ms-int8-2026-04-25 (export of nvidia/nemotron-speech-streaming-en-0.6b)",
   "CPU-only here: the PyPI wheel bundles a non-GPU ORT and k2-fsa's +cuda aarch64 wheel is a JetPack 4 (CUDA 10.2, sm_53/62/72) build. GPU power is the two vLLM tiers' idle draw, not this engine's"),
 "onnx_parakeet_tdt": (
   "sherpa-onnx 1.13.7 (PyPI wheel), ONNX Runtime **CPU**",
   "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8",
   "CPU-only, batch-only. GPU power is the tiers', not this engine's"),
 "ct2": (
   "CTranslate2 4.8.2 @d44d2d06 source build (sm_121) / faster-whisper 1.2.1, CUDA",
   "mobiuslabsgmbh/faster-whisper-large-v3-turbo @0a363e91, float16",
   "batch-only; greedy (beam_size=1), vad_filter off, language=en"),
 "nemo_speech_stream": (
   "NVIDIA NeMo-Speech.cpp 0.1.0 prebuilt linux-aarch64-cuda13, CUDA",
   "nvidia/nemotron-speech-streaming-en-0.6b @ebe59e5a q8_0 GGUF",
   "synchronous C ABI: partial latency is compute only, same caveat as parakeet.cpp. Endpointing off, so no EOU"),
 "nemo_speech_stream-eou": (
   "NVIDIA NeMo-Speech.cpp 0.1.0 prebuilt linux-aarch64-cuda13, CUDA",
   "nvidia/nemotron-speech-streaming-en-0.6b @ebe59e5a q8_0 GGUF",
   "variant: endpointing=1, the rule-based 800 ms token-silence endpointer. It fires at internal pauses, so EOU latency is negative on read speech"),
 "nemo_speech_tdt": (
   "NVIDIA NeMo-Speech.cpp 0.1.0 prebuilt linux-aarch64-cuda13, CUDA",
   "nvidia/parakeet-tdt-0.6b-v3 @541d1f99 q8_0 GGUF",
   "batch-only: the library refuses StreamingRecognize on a TDT encoder"),
}


def pct(v, q):
    s = sorted(v)
    if not s: return None
    if len(s) == 1: return s[0]
    k = (len(s) - 1) * q; f, c = math.floor(k), math.ceil(k)
    return s[int(k)] if f == c else s[f] * (c - k) + s[c] * (k - f)


def fmt2(m, key, withn=False):
    v = m.get(key)
    if v == "n/a" or v is None: return "n/a"
    if not v.get("n"): return "no samples"
    if withn:
        return "%.3f / %.3f (n=%d)" % (v["p50"], v["p95"], v["n"])
    return "%.3f / %.3f" % (v["p50"], v["p95"])


def wer_line(path):
    if not os.path.exists(path): return None
    for line in open(path):
        if line.startswith("SUMMARY"):
            d = dict(re.findall(r"(\w+)=([\d.%()]+)", line))
            m = re.search(r"WER=([\d.]+) \(([\d.]+)%\)", line)
            return {"utts": d.get("utts"), "N": d.get("N"), "S": d.get("S"),
                    "I": d.get("I"), "D": d.get("D"),
                    "wer": float(m.group(2)) if m else None}
    return None


def free_used(path):
    if not os.path.exists(path): return None
    for line in open(path):
        if line.startswith("Mem:"):
            return line.split()[2]          # `used`, human units
    return None


def to_gib(s):
    if not s: return None
    m = re.match(r"([\d.]+)([GMKTi]*)", s)
    if not m: return None
    v = float(m.group(1)); u = m.group(2)
    return v * (1 / 1024.0 if u.startswith("M") else 1024.0 if u.startswith("T") else 1.0)


def gpu(rundir, t0, t1):
    p = os.path.join(rundir, "gpu.csv")
    if not os.path.exists(p): return None
    pw, ma = [], []
    for r in csv.DictReader(open(p)):
        try:
            ts = datetime.datetime.fromisoformat(r["iso_timestamp"])
        except Exception:
            continue
        if t0 and t1 and not (t0 <= ts <= t1):
            continue
        try: pw.append(float(r["gpu_power_w"]))
        except Exception: pass
        try: ma.append(float(r["mem_available_kb"]) / 1048576.0)
        except Exception: pass
    return {"n": len(pw),
            "mean": sum(pw) / len(pw) if pw else None,
            "p90": pct(pw, 0.90),
            "ma_start": ma[0] if ma else None,
            "ma_min": min(ma) if ma else None}


def row(name):
    d = os.path.join(R, name)
    sp = os.path.join(d, "summary.json")
    if not os.path.exists(sp): return None
    s = json.load(open(sp))
    m, c = s["metrics"], s["counts"]
    t0 = t1 = None
    try:
        t0 = datetime.datetime.fromisoformat(s["started_iso"])
        t1 = datetime.datetime.fromisoformat(s["ended_iso"])
    except Exception:
        pass
    g = gpu(d, t0, t1) or {}
    wf, wu = wer_line(os.path.join(d, "wer-full.txt")), \
             wer_line(os.path.join(d, "wer-under8s.txt"))
    ub, ua = free_used(os.path.join(d, "free-before.txt")), \
             free_used(os.path.join(d, "free-after.txt"))
    gb, ga = to_gib(ub), to_gib(ua)
    meta = META.get(name, ("?", "?", ""))
    wall = None
    pp = os.path.join(d, "post-pass.txt")
    if os.path.exists(pp):
        mm = re.search(r"wall_s=(\d+)", open(pp).read())
        if mm: wall = int(mm.group(1))
    return {
        "name": name, "runtime": meta[0], "model": meta[1], "note": meta[2],
        "streaming": "yes" if s.get("streaming") else "no",
        "eou": (("yes, %d/%d utts" % (m["eou_latency_s"]["n"], c["utterances"]))
                if s.get("eou_seen") and m.get("eou_latency_s") != "n/a"
                else ("declared, none seen" if s.get("emits_eou_declared") else "no")),
        "load": s.get("load_s"),
        "partial": fmt2(m, "partial_latency_s"),
        "final": fmt2(m, "final_latency_s"),
        "eoulat": fmt2(m, "eou_latency_s", withn=True),
        "wer_full": wf, "wer_u8": wu,
        "mem": "%s -> %s (%+.1f GiB)" % (ub, ua, (ga - gb)) if gb and ga else "n/a",
        "ma": "%.1f -> %.1f GiB" % (g["ma_start"], g["ma_min"])
              if g.get("ma_start") is not None else "n/a",
        "pw": "%.1f / %.1f W" % (g["mean"], g["p90"])
              if g.get("mean") is not None else "n/a",
        "err": "%d err, %d timeout, %d/%d ok" % (c["error"], c["timed_out"],
                                                 c["ok"], c["utterances"]),
        "wall": wall, "utts": c["utterances"], "rate": 100.0 * c["error"] / max(c["utterances"], 1),
    }


def w(x):
    if x is None: return "n/a"
    return "%.2f %% (S %s / I %s / D %s / N %s)" % (
        x["wer"], x["S"], x["I"], x["D"], x["N"])


def main():
    rows = [r for r in (row(n) for n in ORDER) if r]
    out = []
    out.append("# Task 04 Part C — the per-engine table\n")
    out.append("Generated by `bench/04/runs/mktable.py` from the pass directories "
               "in this folder. One full 200-utterance manifest pass per row "
               "(1 s gap, 80 ms chunks at wall-clock pace), both vLLM tiers up "
               "throughout (Tier A PID 2167803 :8000 no-speculator, Tier B PID "
               "1176880 :8004). Latencies in seconds, p50 / p95.\n")
    hdr = ("| engine | runtime | model + revision | streaming? | EOU? | load s | "
           "partial p50/p95 | final p50/p95 | EOU p50/p95 | WER full | WER under_8s | "
           "host mem (free -h) | MemAvailable start→min | GPU power mean/p90 | errors | "
           "wall | notes |")
    out.append(hdr)
    out.append("|" + "---|" * 17)
    for r in rows:
        out.append("| `%s` | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            r["name"], r["runtime"], r["model"], r["streaming"], r["eou"],
            ("%.2f" % r["load"]) if r["load"] is not None else "n/a",
            r["partial"], r["final"], r["eoulat"], w(r["wer_full"]), w(r["wer_u8"]),
            r["mem"], r["ma"], r["pw"], r["err"],
            ("%d m %02d s" % (r["wall"] // 60, r["wall"] % 60)) if r["wall"] else "n/a",
            r["note"]))
    out.append("")
    open(os.path.join(R, "TABLE.md"), "w").write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
