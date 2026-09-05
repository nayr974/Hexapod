#!/usr/bin/env python3
"""Candidate 2 smoke runner: NVIDIA NeMo on arm64 / CUDA 13 / sm_121.

Venv: /home/ryan/venvs/nemo  (uv, Python 3.12, nemo-toolkit 3.0.0, torch 2.14.0+cu130)

Sub-commands
  env       report torch / CUDA / NeMo versions and what the device reports.
  stream    cache-aware streaming with nvidia/nemotron-speech-streaming-en-0.6b,
            fed at wall-clock pace, reporting per-partial latency, final
            latency after end of speech, and whether any EOU/endpoint event
            is emitted by the model itself.
  canary    batch (offline) transcription with nvidia/canary-1b-flash.

Model files are the pinned .nemo checkpoints downloaded by
bench/04/engines/nemo/BUILD.md's recorded command.
"""
import argparse, json, os, time, wave

NEMOTRON = ("nvidia/nemotron-speech-streaming-en-0.6b",
            "ebe59e5a817142986528bbbee5dba8db7b38ed50",
            "nemotron-speech-streaming-en-0.6b.nemo")
CANARY = ("nvidia/canary-1b-flash",
          "2b6e4d2dacb11cc1b1724de31bb48fe68c26c12e",
          "canary-1b-flash.nemo")
DEFAULT_WAV = "/home/ryan/corpora/librispeech/wav/1089-134686-0006.wav"


def local_path(spec):
    repo, rev, fn = spec
    return os.path.join(os.path.expanduser("~/.cache/huggingface/hub"),
                        "models--" + repo.replace("/", "--"), "snapshots", rev, fn)


def touch_cuda(dev):
    """Create the CUDA primary context while this process is still small.

    On GB10 the GPU shares the 121 GiB unified pool with the two vLLM servers.
    If the process has already grown to several GiB of RSS before its first CUDA
    call, cuDevicePrimaryCtxRetain returns CUDA_ERROR_OUT_OF_MEMORY even with
    ~30 GiB reported free. Touching CUDA first makes the load deterministic.
    See bench/04/engines/nemo/BUILD.md, "the context-ordering trap".
    """
    import torch
    if str(dev).startswith("cuda"):
        torch.zeros(1, device=dev)


def rss_mib():
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024.0
    return float("nan")


def free_mib():
    """MemAvailable, the 'free -h' available column, in MiB."""
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1024.0
    return float("nan")


def wav_duration(path):
    with wave.open(path, "rb") as w:
        return w.getnframes() / float(w.getframerate())


def pct(vals, q):
    if not vals:
        return None
    v = sorted(vals)
    return v[min(len(v) - 1, int(q * len(v)))]


# ------------------------------------------------------------------ env
def cmd_env(args):
    import torch
    print("torch:", torch.__version__, "cuda build:", torch.version.cuda)
    print("cuda available:", torch.cuda.is_available())
    print("device:", torch.cuda.get_device_name(0))
    print("capability:", torch.cuda.get_device_capability(0))
    print("compiled arch list:", torch.cuda.get_arch_list())
    free, total = torch.cuda.mem_get_info()
    print("cuda mem free %.2f GiB / total %.2f GiB" % (free / 2 ** 30, total / 2 ** 30))
    t0 = time.time()
    import nemo
    import nemo.collections.asr as nemo_asr  # noqa: F401
    print("nemo:", nemo.__version__, "(collections.asr imported in %.1f s)" % (time.time() - t0))


# --------------------------------------------------------------- stream
def cmd_stream(args):
    import torch
    from omegaconf import open_dict
    from nemo.collections.asr.models import ASRModel
    from nemo.collections.asr.parts.utils.streaming_utils import CacheAwareStreamingAudioBuffer

    dev = torch.device(args.device)
    touch_cuda(dev)
    path = local_path(NEMOTRON)
    free0, rss0 = free_mib(), rss_mib()

    t0 = time.time()
    model = ASRModel.restore_from(path, map_location=dev)
    model.eval()
    load_s = time.time() - t0
    print("restore_from: %.2f s  (%s)" % (load_s, path))
    print("model class:", type(model).__name__)

    # lookahead: the model ships four cache-aware right-context options.
    if args.att_context_size is not None:
        acs = [int(x) for x in args.att_context_size.split(",")]
        model.encoder.set_default_att_context_size(acs)
    model.encoder.setup_streaming_params()
    cfg = model.encoder.streaming_cfg
    print("att_context_size:", model.encoder.att_context_size)
    print("streaming_cfg:", cfg)

    # streaming decoding strategy, as NeMo's own cache-aware example sets it
    dcfg = model.cfg.decoding
    with open_dict(dcfg):
        dcfg.strategy = "greedy"
        dcfg.preserve_alignments = False
        if hasattr(model, "joint"):
            dcfg.greedy.max_symbols = 10
            dcfg.fused_batch_size = -1
    model.change_decoding_strategy(dcfg)

    online_norm = model.cfg.preprocessor.normalize == "per_feature"
    buf = CacheAwareStreamingAudioBuffer(model=model, online_normalization=online_norm,
                                         pad_and_drop_preencoded=False)
    buf.append_audio_file(args.wav, stream_id=-1)
    dur = wav_duration(args.wav)

    cache_ch, cache_t, cache_len = model.encoder.get_initial_cache_state(batch_size=1)
    prev_hyp, pred_out = None, None
    partials = []
    t_start = time.monotonic()
    step = 0
    shift = cfg.shift_size[1] if isinstance(cfg.shift_size, list) else cfg.shift_size
    first_shift = cfg.shift_size[0] if isinstance(cfg.shift_size, list) else cfg.shift_size
    audio_s = 0.0
    last_text = ""

    with torch.inference_mode():
        for chunk, chunk_len in buf:
            audio_s += (first_shift if step == 0 else shift) * 0.01   # 10 ms feature frames
            audio_s = min(audio_s, dur)
            if args.realtime:
                target = t_start + audio_s
                while time.monotonic() < target:
                    time.sleep(0.001)
            drop = 0 if step == 0 else cfg.drop_extra_pre_encoded
            (pred_out, transcribed, cache_ch, cache_t, cache_len, prev_hyp) = model.conformer_stream_step(
                processed_signal=chunk.to(dev),
                processed_signal_length=chunk_len.to(dev),
                cache_last_channel=cache_ch, cache_last_time=cache_t, cache_last_channel_len=cache_len,
                keep_all_outputs=buf.is_buffer_empty(),
                previous_hypotheses=prev_hyp, previous_pred_out=pred_out,
                drop_extra_pre_encoded=drop, return_transcription=True,
            )
            now = time.monotonic()
            txt = transcribed[0] if transcribed else ""
            if hasattr(txt, "text"):
                txt = txt.text
            if txt != last_text:
                partials.append({"step": step, "t_rel": now - t_start, "audio_s": audio_s,
                                 "lat": (now - t_start) - audio_s, "text": txt})
                last_text = txt
            step += 1
    t_final = time.monotonic()
    final = last_text
    lats = [p["lat"] for p in partials]

    free1, rss1 = free_mib(), rss_mib()
    if torch.cuda.is_available():
        cfree, ctot = torch.cuda.mem_get_info()
    else:
        cfree = ctot = 0

    print("\nsteps: %d   chunk shift %d frames = %.0f ms of audio" % (step, shift, shift * 10))
    print("partials: %d" % len(partials))
    for p in partials[:5]:
        print("  +%.3f s (audio %.2f s, lat %+.3f s) %r" % (p["t_rel"], p["audio_s"], p["lat"], p["text"][:60]))
    print("partial latency p50 %s  p95 %s" % (
        "%.3f s" % pct(lats, .5) if lats else "n/a", "%.3f s" % pct(lats, .95) if lats else "n/a"))
    print("final latency after end of speech: %.3f s" % (t_final - (t_start + dur)))
    print("EOU / endpoint events from the model: none "
          "(EncDecRNNTBPEModel.conformer_stream_step returns no end-of-utterance signal)")
    print("final: %r" % final)
    print("MemAvailable delta over load+run: %.0f MiB   process RSS %.0f -> %.0f MiB"
          % (free0 - free1, rss0, rss1))
    print(json.dumps({"engine": "nemo_cache_aware", "model": NEMOTRON[0], "revision": NEMOTRON[1],
                      "att_context_size": list(model.encoder.att_context_size),
                      "device": str(dev), "load_s": round(load_s, 2), "wav_s": round(dur, 3),
                      "steps": step, "n_partials": len(partials),
                      "partial_p50": round(pct(lats, .5), 4) if lats else None,
                      "partial_p95": round(pct(lats, .95), 4) if lats else None,
                      "final_latency_s": round(t_final - (t_start + dur), 4),
                      "eou": None, "rss_mib": round(rss1, 1),
                      "mem_available_delta_mib": round(free0 - free1, 1),
                      "cuda_free_gib": round(cfree / 2 ** 30, 2),
                      "final": final}))


# --------------------------------------------------------------- canary
def cmd_canary(args):
    import torch
    from nemo.collections.asr.models import ASRModel
    dev = torch.device(args.device)
    touch_cuda(dev)
    path = local_path(CANARY)
    free0, rss0 = free_mib(), rss_mib()
    t0 = time.time()
    # restore to CPU then move: restore_from(map_location="cuda") on this box
    # trips the context-ordering trap described in touch_cuda().
    model = ASRModel.restore_from(path, map_location="cpu").to(dev)
    model.eval()
    load_s = time.time() - t0
    print("restore_from: %.2f s  (%s)" % (load_s, path))
    print("model class:", type(model).__name__)
    dur = wav_duration(args.wav)
    # warm up once so the reported latency is not first-call CUDA autotune
    model.transcribe([args.wav], batch_size=1, verbose=False)
    t1 = time.monotonic()
    out = model.transcribe([args.wav], batch_size=1, verbose=False)
    t2 = time.monotonic()
    txt = out[0]
    if hasattr(txt, "text"):
        txt = txt.text
    free1, rss1 = free_mib(), rss_mib()
    print("wav %.2f s -> transcribe %.3f s (RTFx %.1f)" % (dur, t2 - t1, dur / (t2 - t1)))
    print("EOU / endpoint events: none (batch-only model, no streaming API)")
    print("final: %r" % txt)
    print("MemAvailable delta: %.0f MiB   process RSS %.0f -> %.0f MiB" % (free0 - free1, rss0, rss1))
    print(json.dumps({"engine": "nemo_canary", "model": CANARY[0], "revision": CANARY[1],
                      "device": str(dev), "load_s": round(load_s, 2), "wav_s": round(dur, 3),
                      "final_latency_s": round(t2 - t1, 4), "eou": None,
                      "rss_mib": round(rss1, 1), "mem_available_delta_mib": round(free0 - free1, 1),
                      "final": txt}))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("env"); p.set_defaults(fn=cmd_env)
    p = sub.add_parser("stream")
    p.add_argument("--wav", default=DEFAULT_WAV)
    p.add_argument("--device", default="cuda")
    p.add_argument("--att-context-size", default=None,
                   help="e.g. '70,1' for 160 ms lookahead; default is the checkpoint's [70,13]")
    p.add_argument("--realtime", action="store_true", default=True)
    p.add_argument("--no-realtime", dest="realtime", action="store_false")
    p.set_defaults(fn=cmd_stream)
    p = sub.add_parser("canary")
    p.add_argument("--wav", default=DEFAULT_WAV)
    p.add_argument("--device", default="cuda")
    p.set_defaults(fn=cmd_canary)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
