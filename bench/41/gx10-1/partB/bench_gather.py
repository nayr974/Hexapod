"""Task 41 Part B.2: rows/s of the current fp8 PLE gather vs the proposed packed
NVFP4 gather + dequant, on gx10-1, off the GPU and off the engine.

Mirrors `~/Repos/qwen3.8-Flash-DGX/src/vllm_ple_mmap.py` (read-only, third-party):

  * `MmapPleTable.__init__`  -- one np.memmap per shard, uint8 [rows, row_bytes],
    opened at the tensor's absolute offset, then MADV_RANDOM (the default
    VLLM_PLE_MMAP_MADVISE=random, and the live container's MADVISE=random).
  * `MmapPleTable._gather`   -- the `ids.size <= fast_rows` (512) inline branch,
    which is the one a decode token takes (16 rows). Bounds check, `shard =
    ids // shard_size`, `local = ids - shard*shard_size`, then one boolean-masked
    fancy index per distinct shard into that shard's memmap.
  * `_MmapNgramEmbedding.forward` -- `np.unique(ids)` before the gather.

Simplifications, and why none of them move the rate:
  * The safetensors header parse (`_find_shards`, `parse_safetensors_header`) and
    `_read_scale` run once at load, not per token; the scalar scale they produce
    is passed in as a constant here.
  * The pinned staging buffer and the H2D copy (`_pinned_buf`, `.to(cuda)`) are
    excluded: no torch on this host outside the engine image, and they are the
    same code on both paths. They are not neutral in *bytes* -- 160 B/row today
    against 90 B/row packed -- which favours the packed path and is called out
    in the results rather than measured here.
  * `torch.ops.vllm.ple_mmap_lookup` dispatch, the output `.view(dtype)` and the
    `[inv]` expansion are GPU-side and identical in shape on both paths.
  * The thread pool never runs for a decode token (16 <= fast_rows = 512), so the
    32 workers and the GIL are out of this measurement by construction, not by
    omission.

The dequant asymmetry is the point of the measurement, so it is reported in two
ways: gather-only (what the CPU does today, since the current path defers the
fp8 scale to the GPU) and gather+dequant (the like-for-like the brief asks for).
"""
import argparse, json, os, statistics, sys, time
import numpy as np
np.seterr(over='ignore')  # the E8M0 variant's random scale bytes overflow f32; rate unaffected
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nvfp4_ref as R

ROW_ID_DTYPE = np.int64
FAST_ROWS = 512          # VLLM_PLE_MMAP_FAST_ROWS default
GROUP = 16
FP8_SCALE = np.float32(0.0091)
GSCALE = np.float32(0.0173)


def madvise_random(mm):
    """`_madvise(mm, 'random')` from the reference loader."""
    import mmap as _mmap
    raw = getattr(mm, "_mmap", None)
    if raw is not None:
        raw.madvise(_mmap.MADV_RANDOM)
        return True
    return False


class Table:
    """`MmapPleTable` for one row format. `nshards` views over one physical file."""

    def __init__(self, path, rows_per_shard, row_bytes, nshards, advise=True):
        self.shard_size = rows_per_shard
        self.row_bytes = row_bytes
        self.mm = []
        self.fd_path = path
        for _ in range(nshards):
            m = np.memmap(path, dtype=np.uint8, mode="r",
                          shape=(rows_per_shard, row_bytes))
            if advise:
                self.advised = madvise_random(m)
            self.mm.append(m)
        self.rows_total = rows_per_shard * nshards

    def gather(self, ids):
        """`_gather`, inline branch, verbatim in shape."""
        ids = np.ascontiguousarray(ids, dtype=np.int64).reshape(-1)
        if ids.min() < 0 or ids.max() >= self.rows_total:
            raise IndexError("PLE row id out of range")
        shard = ids // self.shard_size
        local = ids - shard * self.shard_size
        out = np.empty((ids.size, self.row_bytes), dtype=np.uint8)
        for si in np.unique(shard):
            mask = shard == si
            out[mask] = self.mm[si][local[mask]]
        return out

    def evict(self):
        """Drop this file from the page cache, to measure a cold row.

        `posix_fadvise(DONTNEED)` alone will NOT evict a page that is still mapped
        into a process's page table -- the mapping holds a reference. So the
        mappings are torn down first with `madvise(MADV_DONTNEED)` (which for a
        private/shared file mapping just discards the PTEs; the next touch
        re-faults), and only then is the file advised away. Verified by the jump
        in the measured time, which is the check that the eviction happened.
        Only this session's scratchpad files are ever touched -- never the
        engine's table, never anything in the page cache the brain is using.
        """
        import mmap as _mmap
        for m in self.mm:
            raw = getattr(m, "_mmap", None)
            if raw is not None:
                try:
                    raw.madvise(_mmap.MADV_DONTNEED)
                except Exception:
                    pass
        fd = os.open(self.fd_path, os.O_RDONLY)
        try:
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        finally:
            os.close(fd)


def gather2(tw, ts, ids):
    """Fused gather: the shard/local arithmetic and the per-shard loop done ONCE
    for both the packed weight rows and the block-scale rows. This is what a real
    `MmapPleTable` for a packed shard would do (the two tensors are indexed by the
    same row id); the separate-gather variant above is the naive transcription."""
    ids = np.ascontiguousarray(ids, dtype=np.int64).reshape(-1)
    if ids.min() < 0 or ids.max() >= tw.rows_total:
        raise IndexError("PLE row id out of range")
    shard = ids // tw.shard_size
    local = ids - shard * tw.shard_size
    ow = np.empty((ids.size, tw.row_bytes), dtype=np.uint8)
    os_ = np.empty((ids.size, ts.row_bytes), dtype=np.uint8)
    for si in np.unique(shard):
        mask = shard == si
        loc = local[mask]
        ow[mask] = tw.mm[si][loc]
        os_[mask] = ts.mm[si][loc]
    return ow, os_


def make_paths(shards_dir, nshards, rows):
    fp8 = Table(os.path.join(shards_dir, "fp8.bin"), rows, 160, nshards)
    w = Table(os.path.join(shards_dir, "nvfp4_w.bin"), rows, 80, nshards)
    s = Table(os.path.join(shards_dir, "nvfp4_s.bin"), rows, 10, nshards)
    return fp8, w, s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("shards_dir")
    ap.add_argument("--rows", type=int, default=2_500_012)
    ap.add_argument("--nshards", type=int, default=128)
    ap.add_argument("--rows-per-token", type=int, default=16)
    ap.add_argument("--tokens", type=int, default=20000)
    ap.add_argument("--repeats", type=int, default=7)
    ap.add_argument("--cold", choices=["none", "all", "weights"], default="none")
    ap.add_argument("--out-dtype", choices=["f32", "f16"], default="f32")
    ap.add_argument("--json", default=None)
    a = ap.parse_args()

    out_dtype = np.float32 if a.out_dtype == "f32" else np.float16
    fp8, nw, ns = make_paths(a.shards_dir, a.nshards, a.rows)
    rows_total = fp8.rows_total
    assert fp8.rows_total == nw.rows_total == ns.rows_total

    rng = np.random.default_rng(410_002)
    # ids pre-generated so the RNG is never inside a timed region. Uniform over the
    # whole table: a collision inside a token is possible and realistic (repeated
    # n-grams are the case `np.unique` in forward() exists for), and rare here.
    all_ids = rng.integers(0, rows_total, size=(a.repeats, a.tokens, a.rows_per_token),
                           dtype=ROW_ID_DTYPE)

    def fp8_gather(ids):
        uniq = np.unique(ids)
        return fp8.gather(uniq)

    def fp8_gather_dequant(ids):
        uniq = np.unique(ids)
        return R.fast_dequant_fp8(fp8.gather(uniq), FP8_SCALE, out_dtype)

    def nvfp4_gather(ids):
        uniq = np.unique(ids)
        return nw.gather(uniq), ns.gather(uniq)

    def nvfp4_gather_dequant(ids):
        uniq = np.unique(ids)
        return R.fast_dequant_nvfp4(nw.gather(uniq), ns.gather(uniq), GSCALE,
                                    GROUP, R.E4M3_LUT, out_dtype)

    def nvfp4_fused(ids):
        uniq = np.unique(ids)
        w_, s_ = gather2(nw, ns, uniq)
        return R.fast_dequant_nvfp4(w_, s_, GSCALE, GROUP, R.E4M3_LUT, out_dtype)

    def nvfp4_fused_gather_only(ids):
        return gather2(nw, ns, np.unique(ids))

    def nvfp4_gather_dequant_e8m0(ids):
        uniq = np.unique(ids)
        return R.fast_dequant_nvfp4(nw.gather(uniq), ns.gather(uniq), GSCALE,
                                    GROUP, R.E8M0_LUT, out_dtype)

    paths = [
        ("fp8_gather_only        (what the CPU does today)", fp8_gather, [fp8]),
        ("fp8_gather_dequant     (like-for-like)", fp8_gather_dequant, [fp8]),
        ("nvfp4_gather_only      (90 B/row, two regions)", nvfp4_gather, [nw, ns]),
        ("nvfp4_gather_dequant   (the proposed path)", nvfp4_gather_dequant, [nw, ns]),
        ("nvfp4_fused_gather     (one shard loop, both regions)", nvfp4_fused_gather_only, [nw, ns]),
        ("nvfp4_fused_dequant    (the proposed path, fused)", nvfp4_fused, [nw, ns]),
        ("nvfp4_dequant_e8m0     (MX scale variant)", nvfp4_gather_dequant_e8m0, [nw, ns]),
    ]

    # Paths are interleaved inside each repeat rather than run one after another:
    # on the first draft, run sequentially, `fp8_gather_only` measured SLOWER
    # (54.59 us) than the same gather plus a dequant (49.24 us), which is
    # impossible -- the first path measured was paying page faults and clock ramp
    # for all of them. Interleaving spreads any drift across every path equally,
    # and the per-repeat spread below is the check that it worked.
    results = {name: {"per_repeat_us": []} for name, _, _ in paths}

    # global warm-up: every path, untimed, before any timing starts
    for name, fn, tables in paths:
        for t in range(min(1000, a.tokens)):
            fn(all_ids[0, t])

    for r in range(a.repeats):
        # Rotate which path goes first. Interleaving alone was not enough: the
        # first timed block after switching mappings pays a ~11 us cache/TLB
        # penalty (seen in an A/B: the same gather measured 51.3 us in its first
        # block and 39.5-40.1 us in the eight after), and with a fixed order that
        # penalty landed on the same path every repeat, making gather-only
        # measure SLOWER than gather+dequant. With rotation each path takes the
        # first slot equally often and the median is fair.
        order = paths[r % len(paths):] + paths[:r % len(paths)]
        for name, fn, tables in order:
            if a.cold == "all":
                for tb in tables:
                    tb.evict()
            elif a.cold == "weights":
                tables[0].evict()
            ids_r = all_ids[r]
            t0 = time.perf_counter()
            for t in range(a.tokens):
                fn(ids_r[t])
            dt = time.perf_counter() - t0
            results[name]["per_repeat_us"].append(dt / a.tokens * 1e6)

    for name, _, _ in paths:
        per_repeat = results[name]["per_repeat_us"]
        med = statistics.median(per_repeat)
        results[name].update({
            "us_per_token_median": med,
            "us_per_token_min": min(per_repeat),
            "us_per_token_max": max(per_repeat),
            "us_per_token_stdev": statistics.stdev(per_repeat) if len(per_repeat) > 1 else 0.0,
            "rows_per_s_median": a.rows_per_token / (med * 1e-6),
        })
        print(f"{name:55s} {med:8.2f} us/token  "
              f"[{min(per_repeat):7.2f}, {max(per_repeat):7.2f}]  "
              f"sd {results[name]['us_per_token_stdev']:6.2f}  "
              f"{results[name]['rows_per_s_median']/1e3:8.1f} krows/s", flush=True)

    print()
    def ratio(a_, b_):
        return results[a_]["us_per_token_median"] / results[b_]["us_per_token_median"]
    r_like = ratio("nvfp4_gather_dequant   (the proposed path)",
                   "fp8_gather_dequant     (like-for-like)")
    r_prod = ratio("nvfp4_gather_dequant   (the proposed path)",
                   "fp8_gather_only        (what the CPU does today)")
    r_fuse = ratio("nvfp4_fused_dequant    (the proposed path, fused)",
                   "fp8_gather_only        (what the CPU does today)")
    r_fuse_l = ratio("nvfp4_fused_dequant    (the proposed path, fused)",
                     "fp8_gather_dequant     (like-for-like)")
    r_gath = ratio("nvfp4_gather_only      (90 B/row, two regions)",
                   "fp8_gather_only        (what the CPU does today)")
    print(f"RATIO proposed-dequant / fp8-dequant (like-for-like) = {r_like:.3f}x")
    print(f"RATIO proposed-dequant / fp8-gather-only (production CPU today) = {r_prod:.3f}x")
    print(f"RATIO gather-only, packed / fp8 (bytes-moved effect alone) = {r_gath:.3f}x")
    print(f"RATIO FUSED proposed / fp8-dequant (like-for-like) = {r_fuse_l:.3f}x")
    print(f"RATIO FUSED proposed / fp8-gather-only (production CPU today) = {r_fuse:.3f}x")
    print(f"2x STOP: like-for-like {'BREAKS' if r_like > 2 else 'CLEARS'}; "
          f"against today's CPU work {'BREAKS' if r_prod > 2 else 'CLEARS'}; "
          f"fused {'BREAKS' if r_fuse > 2 else 'CLEARS'} both")

    meta = {
        "argv": sys.argv, "cold": a.cold, "nshards": a.nshards, "rows_per_shard": a.rows,
        "rows_total": int(rows_total), "rows_per_token": a.rows_per_token,
        "tokens_per_repeat": a.tokens, "repeats": a.repeats, "out_dtype": a.out_dtype,
        "numpy": np.__version__, "python": sys.version.split()[0],
        "madvise_random": bool(getattr(fp8, "advised", False)),
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ratios": {"like_for_like": r_like, "vs_production_cpu": r_prod, "gather_only": r_gath,
                   "fused_vs_production_cpu": r_fuse, "fused_like_for_like": r_fuse_l},
        "results": results,
    }
    if a.json:
        with open(a.json, "w") as f:
            json.dump(meta, f, indent=1)
    print(json.dumps({k: v for k, v in meta.items() if k != "results"})[:400])


if __name__ == "__main__":
    main()
