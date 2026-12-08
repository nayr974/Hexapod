"""903 run: smart-turn v3.2 (CPU int8 ONNX) on his kept clips, inside `docker run --network none`.
Reads: /in/pop.json, /in/align.json, /in/cutprob.json (numbers), /in/clips/*.wav, /in/model/*.onnx (ro).
Writes: /out/run903.json (numbers only). Sends nothing (no network in the container; strace shows it).
Feature path = the reference's (pipecat-ai/smart-turn inference.py @4e12f2bb): last 8 s, zero-pad at the
front, WhisperFeatureExtractor(chunk_length=8), padding max_length, do_normalize=True; session as reference
(sequential, inter 1, ORT_ENABLE_ALL) plus intra_op_num_threads=1 to stay small beside live units.
Silero (the repo's model file; vad.py SileroVad._prob logic, fresh state per clip, frames on the live grid)
finds his internal pauses: silence runs inside the triggered turn that reach 200/300 ms and resume < 512 ms."""
import json, wave, time, resource, sys
import numpy as np, onnxruntime as ort
from transformers import WhisperFeatureExtractor
SR = 16000; W = 512
P = json.load(open('/in/pop.json')); A = json.load(open('/in/align.json')); CP = json.load(open('/in/cutprob.json'))
fe = WhisperFeatureExtractor(chunk_length=8)
def sess(intra):
    so = ort.SessionOptions(); so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    so.inter_op_num_threads = 1; so.intra_op_num_threads = intra
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return ort.InferenceSession('/in/model/smart-turn-v3.2-cpu.onnx', sess_options=so, providers=['CPUExecutionProvider'])
S = sess(1)
rss_after_load = int(open('/proc/self/status').read().split('VmRSS:')[1].split()[0])
times = []
def turn_end(a):
    t0 = time.perf_counter()
    a = a[-8 * SR:]
    if len(a) < 8 * SR: a = np.pad(a, (8 * SR - len(a), 0))
    f = fe(a, sampling_rate=SR, return_tensors='np', padding='max_length', max_length=8 * SR,
           truncation=True, do_normalize=True).input_features.squeeze(0).astype(np.float32)[None]
    t1 = time.perf_counter()
    p = float(S.run(None, {'input_features': f})[0][0].item())
    t2 = time.perf_counter(); times.append(((t1 - t0) * 1e3, (t2 - t1) * 1e3))
    return round(p, 4)
V = ort.InferenceSession('/in/model/silero_vad.onnx', providers=['CPUExecutionProvider'])
def silero(x, start):
    st = np.zeros((2, 1, 128), np.float32); ctx = np.zeros(64, np.float32); sr = np.array(SR, np.int64); out = []
    for s in range(start, len(x) - W + 1, W):
        w = x[s:s + W]
        o, st = V.run(None, {'input': np.concatenate([ctx, w]).reshape(1, 64 + W).astype(np.float32), 'state': st, 'sr': sr})
        ctx = w[-64:]; out.append(float(np.asarray(o).flatten()[0]))
    return out
res = []
for p in P:
    a = A.get(p['clip']) or {}
    if a.get('err') is None or a['err'] >= 0.05: continue
    with wave.open('/in/clips/' + p['clip'], 'rb') as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype='<i2').astype(np.float32) / 32768.0
    E = len(x) - a['k']; SE = E - 8192                     # commit sample; speech end = 512 ms before it
    r = {'id': p['id'], 'pop': p['pop'], 'why': p['why'], 'gap_s': p['gap_s'], 'E_s': round(E / SR, 3),
         'p_commit': turn_end(x[:E]), 'p_200': turn_end(x[:SE + 3200]) if SE + 3200 > 0 else None,
         'p_300': turn_end(x[:SE + 4800]) if SE + 4800 > 0 else None}
    # Silero on the live frame grid (frames end at E - j*512)
    g0 = E % W; pr = silero(x[:E], g0); nf = len(pr)
    rec = CP.get(str(p['id']))
    if rec and nf >= 32: r['silero_vs_recorded'] = round(float(np.mean(np.abs(np.array(pr[-32:]) - np.array(rec[:32])))), 4)
    trig = False; vrun = srun = 0; pauses = []
    for i, q in enumerate(pr):
        if q >= 0.5:
            if trig and 7 <= srun < 16: pauses.append((i - srun, srun))   # resumed after a 224..480 ms run
            srun = 0; vrun += 1
            if not trig and vrun >= 4: trig = True
        else:
            vrun = 0
            if trig:
                srun += 1
                if srun >= 16: trig = False; srun = 0
    ip = []
    for f0, ln in pauses:
        s0 = g0 + f0 * W
        d = {'run_ms': ln * 32, 'p_200': turn_end(x[:s0 + 3200])}
        if ln >= 10: d['p_300'] = turn_end(x[:s0 + 4800])
        ip.append(d)
    r['internal'] = ip; res.append(r)
ft = sorted(t[0] for t in times); mt = sorted(t[1] for t in times); tot = sorted(a + b for a, b in times)
q = lambda L, f: round(L[min(len(L) - 1, int(f * len(L)))], 2)
S2 = sess(2); t2 = []
f = fe(np.zeros(8 * SR, np.float32), sampling_rate=SR, return_tensors='np', padding='max_length', max_length=8 * SR,
       truncation=True, do_normalize=True).input_features.astype(np.float32)
for _ in range(100):
    t0 = time.perf_counter(); S2.run(None, {'input_features': f}); t2.append((time.perf_counter() - t0) * 1e3)
t2.sort()
meta = {'calls': len(times), 'feat_ms_p50_p90': [q(ft, .5), q(ft, .9)], 'model_ms_p50_p90': [q(mt, .5), q(mt, .9)],
        'total_ms_p50_p90_max': [q(tot, .5), q(tot, .9), round(tot[-1], 2)], 'model_ms_intra2_p50_p90': [q(t2, .5), q(t2, .9)],
        'rss_after_load_kib': rss_after_load, 'maxrss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        'ort': ort.__version__, 'np': np.__version__, 'inputs': [i.name + str(i.shape) for i in S.get_inputs()],
        'outputs': [o.name + str(o.shape) for o in S.get_outputs()]}
json.dump({'meta': meta, 'rows': res}, open('/out/run903.json', 'w'))
print(json.dumps(meta))
