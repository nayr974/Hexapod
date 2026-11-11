"""434 (2) BUILD arm E (engine DOWN: bulk NVMe write). The live checkpoint, hard-linked, with its
NVFP4 engram replaced by a per-tensor FP8 e4m3 cast of the original BF16 engram:
  q = fp8_e4m3fn(x / s), s = scan.json's scale_bf16 (amax/448 rounded UP to bf16; one global
  `ngram_embedding.weight_scale`, F32 [1], the layout build_ple_packed_table.py and the runtime's
  Qwen3_8FlashNextPLEFp8EmbeddingMethod accept); config text_config.ple_embedding_dtype -> "fp8".
Usage: venv/bin/python -I build.py <orig_hf_dir> <live_snapshot> <scan.json> <out_ckpt>
Streams row chunks (memmap), never a whole tensor in RAM; fdatasync + DONTNEED per file."""
import json, os, struct, sys, time
from multiprocessing import Pool
import numpy as np, ml_dtypes

ORIG, LIVE, SCAN, OUT = sys.argv[1:5]
P = "model.language_model.layers.1.ple.ple_embedding.ngram_embedding"
ROWS, DIM, NSH, PER_FILE, CH = int(os.environ.get("B434_ROWS", 2500012)), 160, 128, 8, 131072
NF = NSH // PER_FILE
FP8 = ml_dtypes.float8_e4m3fn
scale = np.float32(json.load(open(SCAN))["scale_bf16"])
# x/scale -> fp8 is a pure function of the 16 BF16 bits: one 65,536-entry table computed by the same
# float32 divide + ml_dtypes round-to-nearest-even cast (verify.py re-derives it the slow way).
with np.errstate(all="ignore"):  # NaN/inf/over-range bit patterns never occur (scan: 0 nonfinite; amax/scale <= 448)
    LUT = ((np.arange(65536, dtype=np.uint32) << 16).view(np.float32) / scale).astype(FP8).view(np.uint8)

def header(path):
    with open(path, "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        return json.loads(f.read(n)), 8 + n

def hdr_bytes(h):
    b = json.dumps(h, separators=(",", ":")).encode()
    return b + b" " * ((-len(b)) % 8)

def done_file(path):
    fd = os.open(path, os.O_RDONLY)
    try: os.fdatasync(fd); os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    finally: os.close(fd)

OIDX = json.load(open(os.path.join(ORIG, "model.safetensors.index.json")))["weight_map"]
LIDX_FULL = json.load(open(os.path.join(LIVE, "model.safetensors.index.json")))
LIDX = LIDX_FULL["weight_map"]

def fp8_file(j):
    shards = list(range(j * PER_FILE, (j + 1) * PER_FILE))
    name = f"model-ngramfp8-{j + 1:05d}-of-{NF:05d}.safetensors"
    h, off = {"__metadata__": {"format": "pt"}}, 0
    if j == 0:
        h[f"{P}.weight_scale"] = {"dtype": "F32", "shape": [1], "data_offsets": [0, 4]}; off = 4
    for i in shards:
        h[f"{P}.shard_{i}.weight"] = {"dtype": "F8_E4M3", "shape": [ROWS, DIM], "data_offsets": [off, off + ROWS * DIM]}
        off += ROWS * DIM
    hb = hdr_bytes(h); path = os.path.join(OUT, name); t0 = time.time()
    with open(path + ".tmp", "wb") as f:
        f.write(struct.pack("<Q", len(hb))); f.write(hb)
        if j == 0: f.write(np.array([scale], np.float32).tobytes())
        for i in shards:
            on = f"{P}.shard_{i}.weight"; fn = os.path.join(ORIG, OIDX[on]); oh, ob = header(fn); m = oh[on]
            assert m["dtype"] == "BF16" and m["shape"] == [ROWS, DIM], (on, m)
            mm = np.memmap(fn, dtype=np.uint16, mode="r", offset=ob + m["data_offsets"][0], shape=(ROWS, DIM))
            for c in range(0, ROWS, CH):
                q = LUT[np.asarray(mm[c:c + CH])]
                assert not ((q & 0x7F) == 0x7F).any(), (i, c)  # e4m3fn NaN = S.1111.111
                f.write(q.tobytes())
            fd = os.open(fn, os.O_RDONLY); os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED); os.close(fd)
    assert os.path.getsize(path + ".tmp") == 8 + len(hb) + off
    os.rename(path + ".tmp", path); done_file(path)
    return name, [k for k in h if k != "__metadata__"], os.path.getsize(path), round(time.time() - t0, 1)

def rewrite_minus(fname, drop_names):
    """Copy a live safetensors file without `drop_names` (streamed, 64 MiB at a time)."""
    src = os.path.join(LIVE, fname); h, base = header(src); meta = h.pop("__metadata__", None)
    keep = sorted((k for k in h if k not in drop_names), key=lambda k: h[k]["data_offsets"][0])
    nh, off = ({"__metadata__": meta} if meta else {}), 0
    for k in keep:
        s, e = h[k]["data_offsets"]; nh[k] = {**h[k], "data_offsets": [off, off + e - s]}; off += e - s
    hb = hdr_bytes(nh); dst = os.path.join(OUT, fname)
    with open(src, "rb") as fi, open(dst + ".tmp", "wb") as fo:
        fo.write(struct.pack("<Q", len(hb))); fo.write(hb)
        for k in keep:
            s, e = h[k]["data_offsets"]; fi.seek(base + s); n = e - s
            while n:
                b = fi.read(min(n, 64 << 20)); fo.write(b); n -= len(b)
    os.rename(dst + ".tmp", dst); done_file(dst)
    return keep

if __name__ == "__main__":
    t0 = time.time(); os.makedirs(OUT, exist_ok=False); log = {"start_utc": time.strftime("%FT%TZ", time.gmtime()), "scale": float(scale)}
    ng_files = sorted({v for k, v in LIDX.items() if k.startswith(P + ".")})
    only_ng = [f for f in ng_files if all(k.startswith(P + ".") for k, v in LIDX.items() if v == f)]
    mixed = [f for f in ng_files if f not in only_ng]
    assert len(only_ng) == 16 and mixed == ["model-00034-of-00036.safetensors"], (only_ng, mixed)
    linked = []
    for f in sorted(os.listdir(LIVE)):
        if f in only_ng or f in mixed or f in ("config.json", "model.safetensors.index.json"):
            continue
        os.link(os.path.join(LIVE, f), os.path.join(OUT, f)); linked.append(f)
    cfg = json.load(open(os.path.join(LIVE, "config.json")))
    assert cfg["text_config"]["ple_embedding_dtype"] == "nvfp4"
    cfg["text_config"]["ple_embedding_dtype"] = "fp8"
    json.dump(cfg, open(os.path.join(OUT, "config.json"), "w"), indent=2)
    drop = {f"{P}.weight_scale_2"}
    kept34 = rewrite_minus(mixed[0], drop)
    with Pool(8) as pool:
        made = pool.map(fp8_file, range(NF))
    wm = {k: v for k, v in LIDX.items() if not k.startswith(P + ".")}
    for k in kept34: wm[k] = mixed[0]
    for name, keys, _, _ in made:
        for k in keys: wm[k] = name
    total = sum(os.path.getsize(os.path.join(OUT, f)) for f in set(wm.values()))
    json.dump({"metadata": {"total_size": total}, "weight_map": dict(sorted(wm.items()))},
              open(os.path.join(OUT, "model.safetensors.index.json"), "w"), indent=2)
    log.update(linked=linked, not_linked_ngram_only=only_ng, rewritten=mixed, fp8_files=[m[0] for m in made],
               fp8_file_s=[m[3] for m in made], index_total_size=total, build_s=round(time.time() - t0, 1),
               end_utc=time.strftime("%FT%TZ", time.gmtime()))
    print(json.dumps(log, indent=1))
