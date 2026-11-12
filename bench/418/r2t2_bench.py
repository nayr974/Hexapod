# Brief 418: R2T2 streamed in 160 ms chunks, U=1 and U=0, over the 60-clip set.
# Runs INSIDE the bench container (vllm/vllm-openai:v0.33.0, --network none), started by run_bench.sh.
# python3 -I: no PYTHONPATH, no script dir; the three code roots below are added explicitly.
# The streaming loop is example.py's run_streaming (R2T2 72b81be7) with a clock around each call.
import json, os, sys, time, types, wave
sys.path[:0] = ["/w/site", "/w/src", "/b"]   # qwen_asr 0.0.6 wheel (extracted), R2T2 checkout, this dir
T_START = time.time()
BUDGET_S = float(os.environ.get("BENCH_BUDGET_S", "600"))

# --- shims (no network, no extra installs) ---------------------------------------------------
# librosa / soundfile / nagisa are imported at module top by qwen_asr but unused on this path
# (audio is handed over as float32 arrays at 16 kHz; no forced aligner). Empty modules: any use
# would raise AttributeError loudly. They exist only while qwen_asr imports and are removed after,
# so transformers/vLLM availability probes never see them.
_STUBS = ("librosa", "soundfile", "nagisa")
# qwen_asr.core.transformers_backend targets transformers 4.57 and fails on 5.20; transformers
# 5.20 carries Qwen3-ASR natively, so the backend module is pointed at the native classes and the
# Auto* re-registration (already registered natively) is made tolerant.
import transformers
from transformers.models import qwen3_asr as _native
tb = types.ModuleType("qwen_asr.core.transformers_backend")
tb.Qwen3ASRConfig = _native.Qwen3ASRConfig
tb.Qwen3ASRForConditionalGeneration = _native.Qwen3ASRForConditionalGeneration
tb.Qwen3ASRProcessor = _native.Qwen3ASRProcessor
sys.modules["qwen_asr.core.transformers_backend"] = tb
for _auto in (transformers.AutoConfig, transformers.AutoModel, transformers.AutoProcessor):
    _orig = _auto.register
    def _reg(*a, _orig=_orig, **k):
        k["exist_ok"] = True
        try:
            return _orig(*a, **k)
        except Exception as e:  # noqa: BLE001
            print("shim: register skipped:", type(e).__name__, e, flush=True)
    _auto.register = _reg

import numpy as np
for name in _STUBS:
    sys.modules[name] = types.ModuleType(name)
from r2t2 import R2T2ASRModel
for name in _STUBS:
    del sys.modules[name]
from example_loop import is_last_token_chinese  # copied verbatim from R2T2 example.py

def load(path):
    with wave.open(path, "rb") as w:
        assert w.getframerate() == 16000 and w.getnchannels() == 1 and w.getsampwidth() == 2
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    return x.astype(np.float32) / 32768.0

def run_streaming(asr, wav16k, step_ms, chunk_size_sec, unfixed_token_num, lookahead_ms, language):
    sr = 16000
    step = int(round(step_ms / 1000.0 * sr)); lookhead = int(round(lookahead_ms / 1000.0 * sr))
    state = asr.init_streaming_state(context="", language=language, unfixed_chunk_num=0,
                                     unfixed_token_num=unfixed_token_num, chunk_size_sec=chunk_size_sec)
    pos = 0; last_text_tmp = ""; is_first = True; total_new_asr_tokens = []
    max_new_tokens = max(1, int((step + lookhead) / 1280)); first_max_new_tokens = max_new_tokens
    max_new_tokens_floor = min(32, max(4, 2 * int(step / 1280)))
    calls = []
    while pos < wav16k.shape[0]:
        if is_first:
            seg = wav16k[pos: pos + step + lookhead]; is_first = False
            state.chunk_size_sec = (step + lookhead) / sr
        else:
            seg = wav16k[pos: pos + step]; state.chunk_size_sec = chunk_size_sec
        state.chunk_size_samples = max(1, int(round(float(state.chunk_size_sec) * sr)))
        pos += seg.shape[0]
        t0 = time.perf_counter()
        _, text = asr.streaming_transcribe(seg, state, int(max_new_tokens))
        ms = (time.perf_counter() - t0) * 1000.0
        text = text.split("|")[0]
        calls.append({"audio_end_s": round(pos / sr, 4), "ms": round(ms, 2), "fixed": text, "hyp": state.text})
        if len(text) > len(last_text_tmp):
            last_text_tmp = text; max_new_tokens = max(1, int(step / 1280))
        else:
            if not is_last_token_chinese(total_new_asr_tokens):
                max_new_tokens = max_new_tokens + 1
            else:
                max_new_tokens = max(1, int(step / 1280))
        if is_last_token_chinese(total_new_asr_tokens):
            max_new_tokens = 2 * max_new_tokens
        max_new_tokens = min(max_new_tokens_floor, max_new_tokens)
        if seg.shape[0] / sr < chunk_size_sec:
            break
    t0 = time.perf_counter()
    asr.finish_streaming_transcribe(state, first_max_new_tokens)
    fin_ms = (time.perf_counter() - t0) * 1000.0
    return state.text.split("|")[0], calls, round(fin_ms, 2)

def hwm():
    out = {}
    for line in open("/proc/self/status"):
        if line.startswith(("VmHWM", "VmRSS")):
            k, v = line.split(":"); out[k] = int(v.split()[0])
    return out

if __name__ == "__main__":
    s = json.load(open("/b/raw/set60.json"))
    warm = os.environ["BENCH_WARM_CLIP"]
    util = float(os.environ["BENCH_GPU_UTIL"])
    outp = open("/w/out/r2t2_runs.jsonl", "a")
    def emit(o):
        o["t_wall"] = round(time.time() - T_START, 2); outp.write(json.dumps(o, ensure_ascii=False) + "\n"); outp.flush()
    import vllm, torch
    emit({"event": "versions", "vllm": vllm.__version__, "torch": torch.__version__,
          "transformers": transformers.__version__, "python": sys.version.split()[0], "gpu_memory_utilization": util})
    t0 = time.time()
    asr = R2T2ASRModel.LLM(model="/w/Confucius4-R2T2", gpu_memory_utilization=util, max_model_len=2048,
                           max_num_seqs=1, max_num_batched_tokens=2048, max_new_tokens=4,
                           limit_mm_per_prompt={"audio": 1}, seed=0)
    free, total = torch.cuda.mem_get_info()
    emit({"event": "loaded", "load_s": round(time.time() - t0, 1), "cuda_free_gib": round(free / 2**30, 2),
          "cuda_total_gib": round(total / 2**30, 2), "torch_max_alloc_gib": round(torch.cuda.max_memory_allocated() / 2**30, 2), **hwm()})
    for U in (1, 0):  # warm-up on one clip outside the set, per U, not counted
        run_streaming(asr, load(f"/clips/{warm}"), 160, 0.16, U, 160, "English")
    emit({"event": "warmed", **hwm()})
    done = 0
    for item in s:
        for U in (1, 0):
            if time.time() - T_START > BUDGET_S - 20:
                emit({"event": "budget_stop", "done": done}); outp.close(); sys.exit(0)
            wav = load(f"/clips/{item['clip']}")
            final, calls, fin_ms = run_streaming(asr, wav, 160, 0.16, U, 160, "English")
            emit({"event": "clip", "clip": item["clip"], "U": U, "dur_s": round(wav.shape[0] / 16000, 4),
                  "final": final, "finish_ms": fin_ms, "calls": calls})
            done += 1
    emit({"event": "done", "done": done, "torch_max_alloc_gib": round(torch.cuda.max_memory_allocated() / 2**30, 2), **hwm()})
    outp.close()
