#!/usr/bin/env python3
"""Candidate 3 smoke runner: ONNX Runtime CUDA EP + sherpa-onnx.

Usage (venv /home/ryan/venvs/onnx):
    /home/ryan/venvs/onnx/bin/python bench/04/engines/onnx/run.py ep
    /home/ryan/venvs/onnx/bin/python bench/04/engines/onnx/run.py sherpa [--provider cpu|cuda] [--wav PATH]

Sub-commands
  ep      build a tiny ONNX graph in-process and report whether
          CUDAExecutionProvider actually loads on this box (sm_121).
  sherpa  run the sherpa-onnx streaming recogniser over one WAV at
          wall-clock pace, 80 ms chunks, and report which provider ran,
          partial latencies, final latency and endpoint events.
"""
import argparse, json, os, sys, time, wave

NEMOTRON_160MS = "/home/ryan/build/sherpa-models/sherpa-onnx-nemotron-speech-streaming-en-0.6b-160ms-int8-2026-04-25"
PARAKEET_TDT_V3 = "/home/ryan/build/sherpa-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"
DEFAULT_WAV = "/home/ryan/corpora/librispeech/wav/1089-134686-0006.wav"


# --------------------------------------------------------------- ep test
def cmd_ep(args):
    import numpy as np
    import onnx
    from onnx import helper, TensorProto
    import onnxruntime as ort

    print("onnxruntime:", ort.__version__)
    print("onnx       :", onnx.__version__)
    print("ort.get_device():", ort.get_device())
    print("available providers:", ort.get_available_providers())

    d = 64
    rs = np.random.RandomState(0)
    W = rs.randn(d, d).astype(np.float32)
    B = rs.randn(d).astype(np.float32)
    g = helper.make_graph(
        [helper.make_node("MatMul", ["X", "W"], ["M"]),
         helper.make_node("Add", ["M", "B"], ["Y"])],
        "tiny",
        [helper.make_tensor_value_info("X", TensorProto.FLOAT, [1, d])],
        [helper.make_tensor_value_info("Y", TensorProto.FLOAT, [1, d])],
        initializer=[helper.make_tensor("W", TensorProto.FLOAT, [d, d], W.flatten().tolist()),
                     helper.make_tensor("B", TensorProto.FLOAT, [d], B.tolist())],
    )
    m = helper.make_model(g, opset_imports=[helper.make_opsetid("", 17)])
    m.ir_version = 10
    path = os.path.join(args.out_dir, "tiny.onnx")
    os.makedirs(args.out_dir, exist_ok=True)
    onnx.save(m, path)
    print("wrote", path)

    try:
        ort.preload_dlls()
        print("ort.preload_dlls(): ok")
    except Exception as e:                                     # pragma: no cover
        print("ort.preload_dlls() failed:", type(e).__name__, e)

    for prov in (["CUDAExecutionProvider"], ["CPUExecutionProvider"]):
        print("\n=== providers=%s ===" % prov)
        try:
            t0 = time.perf_counter()
            s = ort.InferenceSession(path, providers=prov)
            print("session created in %.3f s" % (time.perf_counter() - t0))
            print("session.get_providers() ->", s.get_providers())
            x = np.random.rand(1, d).astype(np.float32)
            out = s.run(None, {"X": x})
            print("run ok, shape", out[0].shape)
        except Exception as e:
            print("FAILED:", type(e).__name__)
            print(repr(e))


# ------------------------------------------------------------ sherpa test
def read_wav(path):
    with wave.open(path, "rb") as w:
        assert w.getnchannels() == 1, "expected mono"
        assert w.getsampwidth() == 2, "expected PCM16"
        sr = w.getframerate()
        raw = w.readframes(w.getnframes())
    import numpy as np
    return np.frombuffer(raw, dtype="<i2").astype("float32") / 32768.0, sr


def cmd_sherpa(args):
    import numpy as np
    import sherpa_onnx

    md = args.model_dir
    print("sherpa_onnx:", sherpa_onnx.__version__)
    print("model_dir  :", md)
    print("provider requested:", args.provider)

    t0 = time.perf_counter()
    rec = sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=os.path.join(md, "tokens.txt"),
        encoder=os.path.join(md, "encoder.int8.onnx"),
        decoder=os.path.join(md, "decoder.int8.onnx"),
        joiner=os.path.join(md, "joiner.int8.onnx"),
        num_threads=args.num_threads,
        provider=args.provider,
        decoding_method="greedy_search",
        enable_endpoint_detection=True,
        rule1_min_trailing_silence=2.4,
        rule2_min_trailing_silence=1.2,
        rule3_min_utterance_length=20.0,
    )
    load_s = time.perf_counter() - t0
    print("recogniser loaded in %.2f s" % load_s)

    samples, sr = read_wav(args.wav)
    if args.pad_silence > 0:
        samples = np.concatenate([samples, np.zeros(int(sr * args.pad_silence), dtype="float32")])
    dur = len(samples) / sr
    print("wav: %s  %.2f s @ %d Hz" % (args.wav, dur, sr))

    chunk = int(sr * 0.08)                      # 80 ms, the harness's pace
    stream = rec.create_stream()
    partials, endpoints = [], []
    last_text = ""
    t_start = time.monotonic()
    n = 0
    while n < len(samples):
        blk = samples[n:n + chunk]
        n += chunk
        audio_end = n / sr                      # audio time covered
        # wall-clock pace: do not run ahead of real time
        target = t_start + audio_end
        while time.monotonic() < target:
            time.sleep(0.001)
        stream.accept_waveform(sr, blk)
        while rec.is_ready(stream):
            rec.decode_stream(stream)
        txt = rec.get_result(stream)
        now = time.monotonic()
        if txt and txt != last_text:
            partials.append({"t_rel": now - t_start, "audio_s": audio_end,
                             "lat": (now - t_start) - audio_end, "text": txt})
            last_text = txt
        if rec.is_endpoint(stream):
            endpoints.append({"t_rel": now - t_start, "audio_s": audio_end})
    t_eos = time.monotonic()                    # end of speech
    stream.input_finished()
    while rec.is_ready(stream):
        rec.decode_stream(stream)
    final = rec.get_result(stream)
    t_final = time.monotonic()

    lats = sorted(p["lat"] for p in partials)
    def pct(v, q):
        return v[min(len(v) - 1, int(q * len(v)))] if v else float("nan")

    print("\npartials: %d" % len(partials))
    for p in partials[:5]:
        print("  +%.3f s (audio %.2f s, lat %.3f s) %r" % (p["t_rel"], p["audio_s"], p["lat"], p["text"][:60]))
    if partials:
        print("partial latency p50 %.3f s  p95 %.3f s" % (pct(lats, 0.50), pct(lats, 0.95)))
    print("final latency after end of speech: %.3f s" % (t_final - t_eos))
    print("endpoint events: %d %s" % (len(endpoints), endpoints[:3]))
    print("final: %r" % final)
    print(json.dumps({"load_s": round(load_s, 3),
                      "provider_requested": args.provider,
                      "wav_s": round(dur, 3),
                      "n_partials": len(partials),
                      "partial_p50": round(pct(lats, .50), 4) if partials else None,
                      "partial_p95": round(pct(lats, .95), 4) if partials else None,
                      "final_latency_s": round(t_final - t_eos, 4),
                      "n_endpoints": len(endpoints),
                      "final": final}))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ep"); p.add_argument("--out-dir", default="/home/ryan/build/onnx-test"); p.set_defaults(fn=cmd_ep)
    p = sub.add_parser("sherpa")
    p.add_argument("--model-dir", default=NEMOTRON_160MS)
    p.add_argument("--wav", default=DEFAULT_WAV)
    p.add_argument("--provider", default="cpu", choices=["cpu", "cuda", "trt"])
    p.add_argument("--num-threads", type=int, default=4)
    p.add_argument("--pad-silence", type=float, default=0.0,
                   help="seconds of digital silence appended, to exercise sherpa's silence endpoint rules")
    p.set_defaults(fn=cmd_sherpa)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
