"""434: value spot-check of the built table before any load: 4096 rows spread over all 128 shards,
read from the PACKED FP8 table, dequantized (x scale) and compared with the original BF16 rows;
each value must equal the round-to-nearest FP8 of x/scale (bit-exact) and |err| <= half an FP8
step. Usage: verify.py <orig_hf_dir> <out_ckpt> <packed_file>"""
import json, os, struct, sys
import numpy as np, ml_dtypes
ORIG, OUT, PK = sys.argv[1:4]
P = "model.language_model.layers.1.ple.ple_embedding.ngram_embedding"; ROWS, DIM = int(os.environ.get("B434_ROWS", 2500012)), 160
oidx = json.load(open(os.path.join(ORIG, "model.safetensors.index.json")))["weight_map"]
widx = json.load(open(os.path.join(OUT, "model.safetensors.index.json")))["weight_map"]
def hdr(p):
    with open(p, "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]; return json.loads(f.read(n)), 8 + n
sf = os.path.join(OUT, widx[P + ".weight_scale"]); h, b = hdr(sf)
scale = np.fromfile(sf, np.float32, 1, offset=b + h[P + ".weight_scale"]["data_offsets"][0])[0]
pk = np.memmap(PK, np.uint8, "r", shape=(128 * ROWS, DIM)); rng = np.random.default_rng(434); bad = 0; n = 0
for i in range(128):
    fn = os.path.join(ORIG, oidx[f"{P}.shard_{i}.weight"]); oh, ob = hdr(fn)
    mm = np.memmap(fn, np.uint16, "r", offset=ob + oh[f"{P}.shard_{i}.weight"]["data_offsets"][0], shape=(ROWS, DIM))
    rows = np.sort(rng.choice(ROWS, 32, replace=False))
    x = (np.asarray(mm[rows]).astype(np.uint32) << 16).view(np.float32)
    q = pk[i * ROWS + rows].view(ml_dtypes.float8_e4m3fn)
    want = (x / scale).astype(ml_dtypes.float8_e4m3fn)
    bad += int((q.view(np.uint8) != want.view(np.uint8)).sum()); n += x.size
print(json.dumps({"scale": float(scale), "values_checked": n, "bit_mismatch": bad, "result": "PASS" if bad == 0 else "FAIL"}))
sys.exit(1 if bad else 0)
