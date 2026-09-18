"""Task 41 Part B.1: a sanity rate check of the SHIPPED gather, not a B.2 re-run.

B.2 measured two prototypes that mirrored `MmapPleTable._gather`. This runs the
real patched `MmapPleTable` -- built straight from the module the patch
produces, over B.2's own synthetic shards -- to check that the code we ship
lands near the prototype's 1.66x and nowhere near the brief's 2x stop.

It is deliberately lighter than B.2's protocol (9 repeats of 3,000 tokens,
unpinned, one session, rotating which path runs first) and does not replace it.

    .venv/bin/python bench/41/gx10-1/partB/rate_patched_gather.py <workdir> <shards_dir>
"""
import os
import statistics
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ple_harness as H  # noqa: E402

ROWS = 2_500_012
NSHARDS = 128
TOKENS = 3000
REPEATS = 9
GSCALE = np.float32(0.0173)
FP8_SCALE = np.float32(0.0091)


def main():
    workdir, shards_dir = sys.argv[1], sys.argv[2]
    H._install_fake_torch()
    os.environ["VLLM_PLE_MMAP"] = "1"
    before, after = H.load_pair(workdir)
    import torch

    fp8 = before.MmapPleTable(
        {i: (os.path.join(shards_dir, "fp8.bin"), 0, ROWS) for i in range(NSHARDS)},
        ROWS, 160, torch.float8_e4m3fn, workers=32,
    )
    pack = after._out_packer(torch.float32)
    nvfp4 = after.MmapPleTable(
        {i: (os.path.join(shards_dir, "nvfp4_w.bin"), 0, ROWS) for i in range(NSHARDS)},
        ROWS, 160 * 4, torch.float32, workers=32,
        scale_shards={
            i: (os.path.join(shards_dir, "nvfp4_s.bin"), 0, ROWS, 10)
            for i in range(NSHARDS)
        },
        dequant=lambda w, s: pack(after.dequant_nvfp4(w, s, GSCALE)),
        src_row_bytes=80,
    )

    def fp8_dequant(rows):
        out = after._E4M3_LUT[rows]
        out *= FP8_SCALE
        return out

    rng = np.random.default_rng(41_201)
    ids = [rng.integers(0, ROWS * NSHARDS, size=16, dtype=np.int64)
           for _ in range(TOKENS)]
    for _ in range(3):  # warm the page cache on the rows about to be touched
        for i in ids[:400]:
            fp8._gather(i)
            nvfp4._gather(i)

    res = {"fp8_only": [], "fp8_deq": [], "nvfp4": []}
    order = ["fp8_only", "fp8_deq", "nvfp4"]
    for rep in range(REPEATS):
        # Rotate which path runs first: B.2 found the first timed block after a
        # mapping switch pays ~11 us of cache/TLB penalty.
        for name in order[rep % 3:] + order[:rep % 3]:
            t0 = time.perf_counter()
            if name == "nvfp4":
                for i in ids:
                    nvfp4._gather(i)
            elif name == "fp8_only":
                for i in ids:
                    fp8._gather(i)
            else:
                for i in ids:
                    fp8_dequant(fp8._gather(i))
            res[name].append((time.perf_counter() - t0) / TOKENS * 1e6)

    med = {}
    for k, v in res.items():
        med[k] = statistics.median(v)
        print(f"{k:10s} median {med[k]:7.2f} us/token  min {min(v):7.2f}  max {max(v):7.2f}")
    print(f"\nlike-for-like (nvfp4 / fp8+dequant): {med['nvfp4'] / med['fp8_deq']:.3f}x")
    print(f"against fp8 gather-only            : {med['nvfp4'] / med['fp8_only']:.3f}x")


if __name__ == "__main__":
    main()
