"""Write the synthetic PLE shards for task 41 Part B.2 (scratchpad, never bench/).

Shape is the real one: 2,500,012 rows x 160 logical columns per shard
(400,001,920 B at fp8 = the 47.68 GiB table / 128 shards).

Three files:
  fp8.bin     uint8 [2500012,160]   the current path's row format
  nvfp4_w.bin uint8 [2500012, 80]   the proposed path's packed E2M1 row
  nvfp4_s.bin uint8 [2500012, 10]   the proposed path's per-row block scales

In the real checkpoint the [n,10] block-scale tensor is a separate tensor inside
the same safetensors file, i.e. a distant region: a row's scale bytes never share
a page with its weight bytes. Separate files reproduce that (and, with
MADV_RANDOM set on both, the readahead behaviour too).

NaN byte patterns are excluded from both the fp8 rows and the E4M3 scales so the
assertions can compare exactly.
"""
import numpy as np, os, sys, time

ROWS = 2_500_012
COLS = 160
GROUP = 16
out_dir = sys.argv[1]
rows = int(sys.argv[2]) if len(sys.argv) > 2 else ROWS
os.makedirs(out_dir, exist_ok=True)
rng = np.random.default_rng(41_002)

def write(name, ncols, kind):
    path = os.path.join(out_dir, name)
    t0 = time.perf_counter()
    chunk = 1 << 21  # rows per chunk
    with open(path, "wb", buffering=1 << 22) as f:
        done = 0
        while done < rows:
            n = min(chunk, rows - done)
            b = rng.integers(0, 256, size=(n, ncols), dtype=np.uint8)
            if kind in ("e4m3", "scale"):
                # exclude the single NaN pattern s.1111.111
                b[(b & 0x7F) == 0x7F] = 0x38  # -> 1.0
            f.write(b.tobytes())
            done += n
    sz = os.path.getsize(path)
    print(f"{path}  {sz} B  {sz/2**20:.1f} MiB  {time.perf_counter()-t0:.1f}s")
    return sz

total = 0
total += write("fp8.bin", COLS, "e4m3")
total += write("nvfp4_w.bin", COLS // 2, "packed")
total += write("nvfp4_s.bin", COLS // GROUP, "scale")
print(f"rows={rows} total={total} B ({total/2**20:.1f} MiB)")
