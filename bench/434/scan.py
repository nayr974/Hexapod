"""434 scan (engine UP, read-only): per-tensor amax of the original BF16 engram, the FP8 scale,
and a sampled error read of FP8-per-tensor vs the live NVFP4 against the BF16 original.
Usage: venv/bin/python -I scan.py <orig_hf_dir> <live_snapshot> <out_json>
Streams by memmap in row chunks; posix_fadvise(DONTNEED) after each chunk keeps the page cache
from being flooded. Peak anonymous memory ~ workers x a few hundred MB."""
import json, os, struct, sys, time
from multiprocessing import Pool
import numpy as np, ml_dtypes

ORIG, LIVE, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
P = "model.language_model.layers.1.ple.ple_embedding.ngram_embedding"
CH = 131072
FP8 = ml_dtypes.float8_e4m3fn

def header(path):
    with open(path, "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        return json.loads(f.read(n)), 8 + n

def tview(snap, idx, name):
    fn = os.path.join(snap, idx[name]); h, base = header(fn); m = h[name]
    s, e = m["data_offsets"]
    return fn, base + s, m["dtype"], m["shape"]

def drop(fn, off, ln):
    fd = os.open(fn, os.O_RDONLY)
    try: os.posix_fadvise(fd, off, ln, os.POSIX_FADV_DONTNEED)
    finally: os.close(fd)

def bf16_to_f32(u16):
    return (u16.astype(np.uint32) << 16).view(np.float32)

OIDX = json.load(open(os.path.join(ORIG, "model.safetensors.index.json")))["weight_map"]
LIDX = json.load(open(os.path.join(LIVE, "model.safetensors.index.json")))["weight_map"]

def amax_shard(i):
    fn, off, dt, shape = tview(ORIG, OIDX, f"{P}.shard_{i}.weight")
    assert dt == "BF16" and shape[1] == 160, (i, dt, shape)
    rows = shape[0]
    mm = np.memmap(fn, dtype=np.uint16, mode="r", offset=off, shape=(rows, 160))
    mx, nonfinite, zeros = 0, 0, 0
    for c in range(0, rows, CH):
        a = np.asarray(mm[c:c + CH]) & 0x7FFF
        nonfinite += int(np.count_nonzero(a >= 0x7F80)); zeros += int(np.count_nonzero(a == 0))
        mx = max(mx, int(a[a < 0x7F80].max(initial=0)))
        drop(fn, off + c * 320, min(CH, rows - c) * 320)
    return i, rows, mx, nonfinite, zeros

def err_shard(args):
    i, scale = args
    fn, off, _, shape = tview(ORIG, OIDX, f"{P}.shard_{i}.weight"); rows = shape[0]
    x_mm = np.memmap(fn, dtype=np.uint16, mode="r", offset=off, shape=(rows, 160))
    cfn, coff, cdt, cshape = tview(LIVE, LIDX, f"{P}.shard_{i}.weight")
    sfn, soff, sdt, sshape = tview(LIVE, LIDX, f"{P}.shard_{i}.weight_scale")
    assert cdt == "U8" and cshape == [rows, 80] and sdt == "F8_E4M3" and sshape == [rows, 10]
    c_mm = np.memmap(cfn, dtype=np.uint8, mode="r", offset=coff, shape=(rows, 80))
    s_mm = np.memmap(sfn, dtype=np.uint8, mode="r", offset=soff, shape=(rows, 10))
    s2fn, s2off, _, _ = tview(LIVE, LIDX, f"{P}.weight_scale_2")
    s2 = np.fromfile(s2fn, dtype=np.float32, count=1, offset=s2off)[0]
    lut = np.array([0, .5, 1, 1.5, 2, 3, 4, 6, -0., -.5, -1, -1.5, -2, -3, -4, -6], np.float32)
    acc = dict(sx2=0.0, e8=0.0, e4=0.0, nz=0, z8=0, z4=0, cos8=0.0, cos4=0.0, n=0, maxe8=0.0, maxe4=0.0)
    for c in range(0, rows, CH):
        x = bf16_to_f32(np.asarray(x_mm[c:c + CH]))
        q8 = (x / np.float32(scale)).astype(FP8).astype(np.float32) * np.float32(scale)
        cc = np.asarray(c_mm[c:c + CH]); codes = np.stack([cc & 0xF, cc >> 4], -1).reshape(len(cc), 160)
        sc = np.asarray(s_mm[c:c + CH]).view(FP8).astype(np.float32)
        q4 = (lut[codes].reshape(len(cc), 10, 16) * sc[:, :, None] * s2).reshape(len(cc), 160)
        nzm = x != 0
        acc["sx2"] += float((x.astype(np.float64) ** 2).sum())
        acc["e8"] += float(((q8 - x).astype(np.float64) ** 2).sum()); acc["e4"] += float(((q4 - x).astype(np.float64) ** 2).sum())
        acc["maxe8"] = max(acc["maxe8"], float(np.abs(q8 - x).max())); acc["maxe4"] = max(acc["maxe4"], float(np.abs(q4 - x).max()))
        acc["nz"] += int(nzm.sum()); acc["z8"] += int((nzm & (q8 == 0)).sum()); acc["z4"] += int((nzm & (q4 == 0)).sum())
        nx = np.linalg.norm(x, axis=1); ok = nx > 0
        for k, q in (("cos8", q8), ("cos4", q4)):
            nq = np.linalg.norm(q, axis=1); d = (q * x).sum(1)
            acc[k] += float(np.where(ok & (nq > 0), d / np.maximum(nx * nq, 1e-30), 0).sum())
        acc["n"] += int(ok.sum())
        drop(fn, off + c * 320, min(CH, rows - c) * 320)
        drop(cfn, coff + c * 80, min(CH, rows - c) * 80); drop(sfn, soff + c * 10, min(CH, rows - c) * 10)
    return i, acc

if __name__ == "__main__":
    t0 = time.time(); R = {"orig": ORIG, "live": LIVE, "start_utc": time.strftime("%FT%TZ", time.gmtime())}
    with Pool(8) as pool:
        am = sorted(pool.map(amax_shard, range(128)))
    R["shards"] = len(am); R["rows_per_shard"] = sorted({a[1] for a in am})
    R["nonfinite"] = sum(a[3] for a in am); R["zeros"] = sum(a[4] for a in am)
    mxbits = max(a[2] for a in am)
    amax = float(bf16_to_f32(np.array([mxbits], np.uint16))[0])
    s = np.float32(amax / 448.0)
    sb = s.astype(ml_dtypes.bfloat16).astype(np.float32)
    if sb * 448.0 < amax:  # round the bf16 scale UP so amax/scale <= 448 (no saturation)
        sb = (np.array([sb], np.float32).view(np.uint32) + (1 << 16)).view(np.float32)[0]
    R["amax"] = amax; R["amax_shard"] = max(am, key=lambda a: a[2])[0]
    R["scale_f32_exact"] = float(s); R["scale_bf16"] = float(sb); R["amax_over_scale"] = amax / float(sb)
    R["per_shard_amax"] = [float(bf16_to_f32(np.array([a[2]], np.uint16))[0]) for a in am]
    R["amax_s"] = round(time.time() - t0, 1)
    with Pool(3) as pool:
        er = pool.map(err_shard, [(i, float(sb)) for i in (0, 64, 127)])
    R["error_sample"] = {}
    for i, a in er:
        R["error_sample"][i] = {"rel_rms_fp8": (a["e8"] / a["sx2"]) ** .5, "rel_rms_nvfp4_live": (a["e4"] / a["sx2"]) ** .5,
            "nonzero_flushed_to_0_fp8": a["z8"] / a["nz"], "nonzero_flushed_to_0_nvfp4": a["z4"] / a["nz"],
            "mean_row_cos_fp8": a["cos8"] / a["n"], "mean_row_cos_nvfp4": a["cos4"] / a["n"],
            "max_abs_err_fp8": a["maxe8"], "max_abs_err_nvfp4": a["maxe4"], "values": a["nz"]}
    R["total_s"] = round(time.time() - t0, 1); R["end_utc"] = time.strftime("%FT%TZ", time.gmtime())
    json.dump(R, open(OUT, "w"), indent=1)
    print(json.dumps({k: v for k, v in R.items() if k != "per_shard_amax"}, indent=1))
