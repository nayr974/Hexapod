"""Kokoro ONNX smoke test on gx10-1 (sm_121, CUDA 13).

Order matters: the CUDA primary context is created on a two-node graph BEFORE
the 325 MB Kokoro graph is loaded (task 04's finding, bench/04/engines/onnx/BUILD.md).
"""
import json, os, subprocess, sys, time
import numpy as np

MODEL = "bench/05/engines/kokoro/model/kokoro-v1.0.onnx"
VOICES = "bench/05/engines/kokoro/model/voices-v1.0.npz"
SENT = "The robot turned its head and looked straight at me."   # 10 words
VOICE = os.environ.get("KOKORO_VOICE", "af_heart")

def mem():
    d = {}
    for line in open("/proc/meminfo"):
        k, v = line.split(":", 1)
        if k in ("MemFree", "MemAvailable", "Cached", "SwapFree", "SwapTotal"):
            d[k] = int(v.split()[0]) // 1024      # MiB
    return d

def show(tag):
    m = mem()
    print(f"[mem {tag}] MemFree={m['MemFree']}MiB MemAvailable={m['MemAvailable']}MiB "
          f"Cached={m['Cached']}MiB SwapFree={m['SwapFree']}/{m['SwapTotal']}MiB", flush=True)
    return m

t_all = time.time()
m0 = show("start")

# ---- 1. CUDA context first, on a trivial graph ----------------------------
import onnxruntime as rt
print("onnxruntime", rt.__version__, "device", rt.get_device())
print("available providers:", rt.get_available_providers())
# The CUDA/cuDNN runtime comes from the nvidia-* wheels in the venv, not the
# system; ORT only finds them after preload_dlls().
rt.preload_dlls()
print("ort.preload_dlls(): ok")
import onnx
from onnx import helper, TensorProto
g = helper.make_graph(
    [helper.make_node("Add", ["x", "y"], ["z"])], "ctx",
    [helper.make_tensor_value_info("x", TensorProto.FLOAT, [1, 8]),
     helper.make_tensor_value_info("y", TensorProto.FLOAT, [1, 8])],
    [helper.make_tensor_value_info("z", TensorProto.FLOAT, [1, 8])])
mp = helper.make_model(g, opset_imports=[helper.make_opsetid("", 17)])
mp.ir_version = 10
t = time.time()
try:
    ctx = rt.InferenceSession(mp.SerializeToString(), providers=["CUDAExecutionProvider"])
    ctx.run(None, {"x": np.ones((1, 8), np.float32), "y": np.ones((1, 8), np.float32)})
    print(f"CUDA primary context created on a 1-node graph in {time.time()-t:.3f}s; "
          f"providers={ctx.get_providers()}")
except Exception as e:
    print("CUDA CONTEXT CREATION FAILED, verbatim:")
    print(repr(e))
    show("at-failure")
    print(subprocess.run(["free", "-h"], capture_output=True, text=True).stdout)
    raise
m1 = show("after-cuda-context")

# ---- 2. Load Kokoro ------------------------------------------------------
os.environ.setdefault("ONNX_PROVIDER", "CUDAExecutionProvider")
from kokoro_onnx import Kokoro
t = time.time()
k = Kokoro(MODEL, VOICES)
load_s = time.time() - t
print(f"LOAD_S {load_s:.3f}")
print("session providers:", k.sess.get_providers())
print("model inputs:", {i.name: (i.type, i.shape) for i in k.sess.get_inputs()})
print("model outputs:", [o.name for o in k.sess.get_outputs()])
print("has_timings:", k.has_timings)
voices = k.get_voices()
print(f"VOICES {len(voices)}: {' '.join(voices)}")
m2 = show("after-load")

# ---- 3. Synthesise -------------------------------------------------------
SR = 24000
rows = []
for i in range(6):
    t = time.time()
    audio, sr = k.create(SENT, voice=VOICE, speed=1.0, lang="en-us")
    dt = time.time() - t
    dur = len(audio) / sr
    rows.append((dt, dur))
    print(f"run {i}: wall={dt*1000:.1f}ms audio={dur:.3f}s rtf={dt/dur:.4f} sr={sr}")
m3 = show("after-synth")

warm = rows[1:]
w = sorted(x[0] for x in warm)
print(f"COLD_FIRST_AUDIO_MS {rows[0][0]*1000:.1f}")
print(f"WARM_FIRST_AUDIO_MS_MEDIAN {w[len(w)//2]*1000:.1f}  min {w[0]*1000:.1f} max {w[-1]*1000:.1f}")
print(f"WARM_RTF_MEDIAN {sorted(a/b for a,b in warm)[len(warm)//2]:.4f}")
print(f"SAMPLE_RATE {sr}")
print(f"MEM_DELTA_MiB load={m1['MemFree']-m2['MemFree']} total_process={m0['MemFree']-m3['MemFree']}")
try:
    import resource
    print("MAX_RSS_MiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
except Exception:
    pass

import soundfile as sf
os.makedirs("bench/05/engines/kokoro/smoke", exist_ok=True)
sf.write(f"bench/05/engines/kokoro/smoke/{VOICE}.wav", audio, sr)
print("wrote bench/05/engines/kokoro/smoke/%s.wav" % VOICE)
print(f"TOTAL_S {time.time()-t_all:.1f}")
