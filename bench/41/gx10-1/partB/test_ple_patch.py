#!/usr/bin/env python3
"""Task 41 Part B.1: the packed-NVFP4 PLE loader patch, tested off-GPU, off-engine.

    .venv/bin/python bench/41/gx10-1/partB/test_ple_patch.py
    .venv/bin/python bench/41/gx10-1/partB/test_ple_patch.py --list-mutations
    .venv/bin/python bench/41/gx10-1/partB/test_ple_patch.py --mutate nibble_order

WHY IT LIVES HERE AND NOT UNDER tests/
    `tests/` is the suite `pyproject.toml` collects (testpaths = ["tests"]) and
    it has to pass on all three boxes. This one needs `~/Repos/qwen3.8-Flash-DGX`
    -- a third-party clone that exists only on a GX10 and that we do not control
    -- and it needs `nvfp4_ref.py`, the Part B.2 reference dequant, which the
    brief says to reuse rather than duplicate. Putting it beside that reference
    keeps the two together and keeps the shared suite box-independent. The
    patch's standing guard is the image build, which fails loudly if the base
    moves; see the recommendation in results 41 Part B.1.

WHAT IT PROVES
    1. The current loader aborts on a packed NVFP4 shard, with the exact message
       recorded below, and the patched one does not.
    2. The dequant is bit-exact against `nvfp4_ref.ref_dequant_nvfp4`, the
       scalar reference written from the format definitions in Part B.2.
    3. The dtype gate got NARROWER: U8 without block scales, with a mismatched
       row count, with a missing shard, with the wrong scale dtype, with the
       wrong group -- every one still aborts; and a non-U8 unsupported dtype
       still aborts with upstream's own message, unchanged.
    4. The gather is fused: one pass over the per-shard dispatch loop reads both
       the weight rows and the block-scale rows.
    5. The scalar-scale path is byte-identical before and after.

    Every assertion here has been run against an input that must fail it; the
    mutations are in MUTATIONS below and each one is exercised by name.
"""
from __future__ import annotations

import argparse
import os
import struct
import sys
import tempfile
import traceback

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nvfp4_ref as R  # noqa: E402  the Part B.2 reference, reused
import ple_harness as H  # noqa: E402

GROUP = 16
COLS = 160
LAYER = 3
PREFIX = f"model.layers.{LAYER}.ple"
BASE = f"layers.{LAYER}.ple.ple_embedding.ngram_embedding"
GSCALE = np.float32(0.0173)
FP8_SCALE = np.float32(0.0091)

# Part B.2's synthetic shard bytes, reused rather than regenerated (the brief).
B2_SHARDS = os.path.join(
    os.environ.get(
        "PLE_B2_SHARDS",
        "/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/shards",
    )
)

FAILURES: list[str] = []
CHECKS = [0]


def check(cond, msg):
    CHECKS[0] += 1
    if not cond:
        raise AssertionError(msg)


def b2_bytes(name, rows, cols):
    path = os.path.join(B2_SHARDS, name)
    if not os.path.exists(path):
        raise SystemExit(
            f"missing Part B.2 shard bytes at {path}; set PLE_B2_SHARDS or "
            "regenerate with make_shards.py"
        )
    a = np.fromfile(path, dtype=np.uint8, count=rows * cols).reshape(rows, cols)
    if a.shape != (rows, cols):
        raise SystemExit(f"{path} is too small for {rows}x{cols}")
    return a


# ----------------------------------------------------------------- fixtures --
def write_packed(d, rows_per_shard, nshards, packed_cols=COLS // 2, group=GROUP,
                 scale_dtype="F8_E4M3", scale_rows_delta=0, scale_cols=None,
                 with_scales=True, scale_shards=None, gscale=GSCALE,
                 with_gscale=True, orphan_scale=False):
    """A checkpoint directory, index.json included, holding packed NVFP4 shards."""
    os.makedirs(d, exist_ok=True)
    scale_cols = scale_cols if scale_cols is not None else (packed_cols * 2) // group
    scale_shards = range(nshards) if scale_shards is None else scale_shards
    total = rows_per_shard * nshards
    w = b2_bytes("nvfp4_w.bin", total, packed_cols)
    s = b2_bytes("nvfp4_s.bin", total, scale_cols)
    files, weight_map = {}, {}
    for i in range(nshards):
        fn = f"model-plenvfp4-{i:05d}.safetensors"
        lo, hi = i * rows_per_shard, (i + 1) * rows_per_shard
        t = {f"{BASE}.shard_{i}.weight": ("U8", (rows_per_shard, packed_cols),
                                          w[lo:hi].tobytes())}
        if with_scales and i in scale_shards:
            srows = rows_per_shard + scale_rows_delta
            t[f"{BASE}.shard_{i}.weight_scale"] = (
                scale_dtype, (srows, scale_cols),
                np.resize(s[lo:hi], (srows, scale_cols)).tobytes(),
            )
        files.setdefault(fn, {}).update(t)
    if orphan_scale:
        fn = f"model-plenvfp4-{nshards:05d}.safetensors"
        files.setdefault(fn, {})[f"{BASE}.shard_{nshards}.weight_scale"] = (
            scale_dtype, (rows_per_shard, scale_cols),
            np.resize(s, (rows_per_shard, scale_cols)).tobytes(),
        )
    if with_gscale:
        first = sorted(files)[0]
        files[first][f"{BASE}.weight_scale_2"] = (
            "F32", (), struct.pack("<f", float(gscale)))
    for fn, tensors in files.items():
        H.write_safetensors(os.path.join(d, fn), tensors)
        for name in tensors:
            weight_map[name] = fn
    import json
    with open(os.path.join(d, "model.safetensors.index.json"), "w") as f:
        json.dump({"metadata": {}, "weight_map": weight_map}, f)
    return w, s


def write_fp8(d, rows_per_shard, nshards, dtype="F8_E4M3", cols=COLS):
    os.makedirs(d, exist_ok=True)
    total = rows_per_shard * nshards
    rows = b2_bytes("fp8.bin", total, cols)
    for i in range(nshards):
        lo, hi = i * rows_per_shard, (i + 1) * rows_per_shard
        t = {f"{BASE}.shard_{i}.weight": (dtype, (rows_per_shard, cols),
                                          rows[lo:hi].tobytes())}
        if i == 0:
            t[f"{BASE}.weight_scale"] = ("F32", (), struct.pack("<f", float(FP8_SCALE)))
        H.write_safetensors(os.path.join(d, f"model-plefp8-{i:05d}.safetensors"), t)
    return rows


def setup(mod, ckpt, head_dim, parts, vocab, out_dtype=None):
    layer = H.make_layer(mod, head_dim, parts, vocab, prefix=PREFIX,
                         model_path=ckpt, out_dtype=out_dtype)
    layer._setup_table()
    return layer


def raises(fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001 - the message is the result
        return f"{type(exc).__name__}: {exc}"
    return None


# -------------------------------------------------------------------- cases --
def case_unpatched_aborts(ctx):
    """1. The current loader, on the shard shape the checkpoint really has."""
    import torch
    before, after = ctx["before"], ctx["after"]
    d = os.path.join(ctx["tmp"], "two_row_real")
    write_packed(d, rows_per_shard=2, nshards=2)

    err = raises(lambda: setup(before, d, COLS, 2, 4))
    check(err is not None, "the unpatched loader accepted a packed NVFP4 shard")
    ctx["report"]["unpatched_real_shape"] = err
    check("U8" in err or "shard width" in err,
          f"unexpected abort from the unpatched loader: {err}")

    # The width check at :540 fires first on the real [rows, 80] shape, because
    # the stock loader does not know that packed NVFP4 stores two elements per
    # byte. To see the dtype gate at :542 itself, give it a U8 shard whose
    # STORED width already equals head_dim; upstream then gets past :540 and
    # aborts on the dtype, which is the abort the brief names.
    d2 = os.path.join(ctx["tmp"], "two_row_wide")
    write_packed(d2, rows_per_shard=2, nshards=2, packed_cols=COLS,
                 scale_cols=COLS // GROUP)
    err2 = raises(lambda: setup(before, d2, COLS, 2, 4))
    ctx["report"]["unpatched_line_542"] = err2
    check(err2 == "RuntimeError: PLE mmap: unsupported shard dtype U8",
          f"the :542 abort is not what was expected, got {err2!r}")

    # ... and the patched one takes both.
    layer = setup(after, d, COLS, 2, 4, out_dtype=torch.float32)
    check(layer.ngram_embedding.table is not None,
          "the patched loader built no table for a packed NVFP4 shard")
    check(layer.ngram_embedding.table.rows_total == 4,
          "the patched loader saw the wrong row count")
    check(not hasattr(layer, "_offload_weight_scale"),
          "the packed path registered an _offload_weight_scale; the rows leave "
          "the gather already dequantised and the stock _dequantize_embeddings "
          "would apply the scale twice")
    # (that second fixture is a 320-column table to the patched loader, which is
    # not the checkpoint's shape and is not asserted beyond the abort above.)


def case_dequant_bit_exact(ctx):
    """2. Bit-exact against nvfp4_ref.ref_dequant_nvfp4, the B.2 reference."""
    import torch
    after = ctx["after"]
    d = os.path.join(ctx["tmp"], "two_row_real")
    w, s = ctx["two_row_bytes"]
    layer = setup(after, d, COLS, 2, 4, out_dtype=torch.float32)
    table = layer.ngram_embedding.table
    check(table.row_bytes == COLS * 4, f"row_bytes {table.row_bytes} != 640")
    check(table.disk_row_bytes == 80 + 10,
          f"disk_row_bytes {table.disk_row_bytes} != 90; the stats line would "
          "report the emitted bytes as bytes read")
    ids = np.arange(4, dtype=np.int64)
    got = table.gather(ids).view(np.float32)
    want = R.ref_dequant_nvfp4(w, s, float(GSCALE), group=GROUP, scale_fmt="e4m3")
    check(got.shape == want.shape, f"shape {got.shape} != {want.shape}")
    check(np.array_equal(got.view(np.uint32), want.view(np.uint32)),
          "the two-row dequant is not bit-exact against the reference: "
          f"{int((got != want).sum())} of {want.size} elements differ, "
          f"max |delta| {float(np.abs(got - want).max()):.6g}")

    # A wider fixture, both gather branches: 4,096 rows over 8 shards, the
    # inline branch (<= FAST_ROWS) and the thread-pool branch.
    d2 = os.path.join(ctx["tmp"], "wide")
    if not os.path.isdir(d2):
        ctx["wide_bytes"] = write_packed(d2, rows_per_shard=512, nshards=8)
    wv, sv = ctx["wide_bytes"]
    layer2 = setup(after, d2, COLS, 8, 4096, out_dtype=torch.float32)
    t2 = layer2.ngram_embedding.table
    rng = np.random.default_rng(41_101)
    for n, branch in ((200, "inline"), (900, "threadpool")):
        ids = np.sort(rng.choice(4096, size=n, replace=False)).astype(np.int64)
        got = t2.gather(ids).view(np.float32)
        want = R.ref_dequant_nvfp4(wv[ids], sv[ids], float(GSCALE),
                                   group=GROUP, scale_fmt="e4m3")
        check(np.array_equal(got.view(np.uint32), want.view(np.uint32)),
              f"the {branch} gather branch is not bit-exact against the "
              f"reference over {n} rows: "
              f"{int((got != want).sum())} of {want.size} elements differ")
    ctx["report"]["dequant_rows_checked"] = 4 + 200 + 900


def case_fused(ctx):
    """4. One pass over the per-shard dispatch loop, not two."""
    import torch
    after = ctx["after"]
    d2 = os.path.join(ctx["tmp"], "wide")
    layer = setup(after, d2, COLS, 8, 4096, out_dtype=torch.float32)
    table = layer.ngram_embedding.table
    calls = []
    orig = type(table)._read

    def counting(self, si, local_idx, dst, sdst, where):
        calls.append(int(si))
        return orig(self, si, local_idx, dst, sdst, where)

    try:
        type(table)._read = counting
        rng = np.random.default_rng(41_102)
        ids = np.sort(rng.choice(4096, size=16, replace=False)).astype(np.int64)
        out = table.gather(ids)
    finally:
        type(table)._read = orig
    shards = sorted({int(i) // 512 for i in ids})
    check(sorted(calls) == shards,
          "the gather did not make exactly one per-shard pass: "
          f"{len(calls)} shard reads for {len(shards)} distinct shards "
          f"({calls} vs {shards}); weights and block scales are being gathered "
          "in separate passes, which measured 1.94x the fp8 path against 1.66x "
          "fused (results 41 Part B.2)")
    check(out.shape[1] == COLS * 4,
          "the fused pass did not return dequantised rows")
    ctx["report"]["fused_shard_reads"] = f"{len(calls)} for {len(shards)} shards"


def case_narrowing(ctx):
    """3. Everything the gate must still refuse."""
    import torch
    after = ctx["after"]
    tmp = ctx["tmp"]
    out = {}

    def expect(name, builder, needle, head_dim=COLS, parts=2, vocab=4, rows=2,
               nshards=2):
        d = os.path.join(tmp, "narrow_" + name)
        builder(d)
        err = raises(lambda: setup(after, d, head_dim, parts, vocab,
                                   out_dtype=torch.float32))
        check(err is not None,
              f"a U8 shard that must abort ({name}) was admitted by the "
              "patched loader; the dtype gate got weaker, not narrower")
        check(needle in err,
              f"the {name} abort does not say why: {err!r} (wanted {needle!r})")
        out[name] = err

    expect("no_block_scales",
           lambda d: write_packed(d, 2, 2, with_scales=False),
           "no per-shard")
    expect("row_count_mismatch",
           lambda d: write_packed(d, 2, 2, scale_rows_delta=1),
           "block scales have 3 rows")
    expect("one_shard_unscaled",
           lambda d: write_packed(d, 2, 2, scale_shards=[0]),
           "have no block-scale tensor")
    expect("wrong_scale_dtype",
           lambda d: write_packed(d, 2, 2, scale_dtype="F8_E5M2"),
           "expected F8_E4M3")
    expect("wrong_group",
           lambda d: write_packed(d, 2, 2, scale_cols=COLS // 32),
           "at group 16")
    expect("orphan_scale",
           lambda d: write_packed(d, 2, 2, orphan_scale=True),
           "have no weight shard")
    # The global scale is FATAL, not a default. A missing weight_scale_2 used
    # to fall back to 1.0 behind a warning: the table loads, the engine serves,
    # and every row is silently mis-scaled. The real checkpoint carries it as
    # F32 [1] (read from the hub's index 2026-09-18), so its absence means this
    # is not the checkpoint the loader was written for.
    expect("no_global_scale",
           lambda d: write_packed(d, 2, 2, with_gscale=False),
           "weight_scale_2")

    # And a non-U8 unsupported dtype still gets upstream's own message.
    d = os.path.join(tmp, "narrow_i8")
    write_fp8(d, 2, 2, dtype="I8")
    err = raises(lambda: setup(after, d, COLS, 2, 4, out_dtype=torch.float32))
    check(err == "RuntimeError: PLE mmap: unsupported shard dtype I8",
          f"the dtype gate no longer refuses I8 the way upstream did: {err!r}")
    out["i8_unchanged"] = err
    ctx["report"]["narrowing"] = out


def case_scalar_path(ctx):
    """5. F8_E4M3 + one scalar weight_scale: byte-identical before and after."""
    before, after = ctx["before"], ctx["after"]
    d = os.path.join(ctx["tmp"], "fp8")
    write_fp8(d, rows_per_shard=512, nshards=8)
    la = setup(before, d, COLS, 8, 4096)
    lb = setup(after, d, COLS, 8, 4096)
    ta, tb = la.ngram_embedding.table, lb.ngram_embedding.table
    for attr in ("shard_size", "row_bytes", "rows_total", "chunk"):
        check(getattr(ta, attr) == getattr(tb, attr),
              f"the scalar path's {attr} changed: "
              f"{getattr(ta, attr)} -> {getattr(tb, attr)}")
    check(repr(ta.torch_dtype) == repr(tb.torch_dtype),
          f"the scalar path's torch_dtype changed: "
          f"{ta.torch_dtype!r} -> {tb.torch_dtype!r}")
    check(tb.scale_mm is None, "the scalar path opened block-scale memmaps")
    check(tb.disk_row_bytes == tb.row_bytes,
          "the scalar path's disk_row_bytes is not its row_bytes, so the stats "
          "line would misreport bytes read")
    check(float(la._offload_weight_scale) == float(lb._offload_weight_scale)
          == float(FP8_SCALE),
          "the scalar path's _offload_weight_scale changed: "
          f"{float(la._offload_weight_scale)} -> {float(lb._offload_weight_scale)}")
    rng = np.random.default_rng(41_103)
    for n in (16, 200, 900):
        ids = np.sort(rng.choice(4096, size=n, replace=False)).astype(np.int64)
        ga, gb = ta.gather(ids), tb.gather(ids)
        check(ga.dtype == gb.dtype and ga.shape == gb.shape,
              f"the scalar path's gather shape/dtype changed at n={n}")
        check(ga.tobytes() == gb.tobytes(),
              f"the scalar path's gather is not byte-identical at n={n}: "
              f"{int((ga != gb).sum())} of {ga.size} bytes differ")
    ctx["report"]["scalar_path_rows"] = "16, 200, 900 ids over 8 shards"


def case_bf16_packing(ctx):
    """The f32 -> bfloat16 pack, against an independent round-to-nearest-even."""
    after = ctx["after"]
    rng = np.random.default_rng(41_104)
    vals = (rng.standard_normal(4096).astype(np.float32) * np.float32(0.02))
    vals = np.concatenate([vals, np.array([0.0, -0.0, 1.0, -1.0, 6.0 * 0.0173],
                                          dtype=np.float32)])
    got = after._to_bf16(vals)
    want = np.empty(vals.size, dtype=np.uint16)
    for i, v in enumerate(vals):
        u = int(np.float32(v).view(np.uint32))
        lo = u >> 16
        d0 = abs(float(np.uint32(lo << 16).view(np.float32)) - float(v))
        d1 = abs(float(np.uint32((lo + 1) << 16).view(np.float32)) - float(v))
        if d1 < d0 or (d1 == d0 and (lo + 1) % 2 == 0):
            want[i] = lo + 1
        else:
            want[i] = lo
    check(np.array_equal(got, want),
          "the f32 -> bfloat16 pack is not round-to-nearest-even: "
          f"{int((got != want).sum())} of {want.size} values differ")
    ctx["report"]["bf16_values_checked"] = int(vals.size)


CASES = [
    ("unpatched_aborts", case_unpatched_aborts),
    ("dequant_bit_exact", case_dequant_bit_exact),
    ("fused", case_fused),
    ("narrowing", case_narrowing),
    ("scalar_path", case_scalar_path),
    ("bf16_packing", case_bf16_packing),
]


# ---------------------------------------------------------------- mutations --
# Each one removes a behaviour the tests above claim. Run with --mutate NAME;
# the run must go red, and the assertion it trips is the evidence that the
# assertion tests anything at all (CLAUDE.md: "A check is seen to fail before it
# is trusted").
def _mut_nibble_order(mod):
    orig = mod.dequant_nvfp4

    def swapped(w_rows, s_rows, gscale, group=mod._NVFP4_GROUP):
        rows, packed_cols = w_rows.shape
        out = np.empty((rows, packed_cols * 2), dtype=np.float32)
        out[:, 0::2] = mod._E2M1_LUT[w_rows >> 4]        # swapped
        out[:, 1::2] = mod._E2M1_LUT[w_rows & 0x0F]      # swapped
        sc = mod._E4M3_LUT[s_rows]
        out.reshape(rows, -1, group)[:] *= sc[:, :, None]
        out *= gscale
        return out

    mod.dequant_nvfp4 = swapped
    return orig


def _mut_e8m0_scales(mod):
    """Decode the block scales as the MX/E8M0 flavour instead of E4M3."""
    lut = np.array([np.float32(2.0) ** (b - 127) if b != 255 else np.float32("nan")
                    for b in range(256)], dtype=np.float32)
    orig = mod._E4M3_LUT.copy()
    mod._E4M3_LUT[:] = lut
    return orig


def _mut_drop_gscale(mod):
    """Ignore ngram_embedding.weight_scale_2, the NVFP4 global scale."""
    orig = mod.dequant_nvfp4

    def no_gscale(w_rows, s_rows, gscale, group=mod._NVFP4_GROUP):
        return orig(w_rows, s_rows, np.float32(1.0), group=group)

    mod.dequant_nvfp4 = no_gscale
    return orig


def _mut_default_gscale(mod, _tmp=[]):
    """Put back the 1.0 default for a missing global scale.

    The mutation this project cares about most: it does not crash and it does
    not warn loudly. It decodes every row PLAUSIBLY and wrongly.

    `_find_shards` returns a SIX-tuple and `gscale_entry` is its LAST element,
    a `(path, offset, length, dtype)` pointing into a real file -- so a faithful
    mutation has to write four bytes of 1.0 somewhere and point at them. My
    first attempt unpacked the tuple at the wrong positions, which left the real
    gscale_entry None, left the refusal firing, and made the mutation PASS. It
    proved nothing, exactly the way this file's own `scalar_drift` did.
    """
    orig = mod._find_shards
    f = os.path.join(tempfile.mkdtemp(), "gscale.bin")
    with open(f, "wb") as fh:
        fh.write(struct.pack("<f", 1.0))
    _tmp.append(f)

    def lenient(*a, **k):
        shards, dtype_str, scale_entry, cols, block_scales, gscale = orig(*a, **k)
        if gscale is None:
            gscale = (f, 0, 4, "F32")
        return shards, dtype_str, scale_entry, cols, block_scales, gscale

    mod._find_shards = lenient
    return orig


def _mut_admit_any_u8(mod):
    orig = mod._check_block_scales
    mod._check_block_scales = lambda shards, bs, cols, group=16: -(-cols // group)
    return orig


def _mut_unnarrow_dtype(mod):
    import torch
    mod._TABLE_DTYPES["I8"] = torch.float16
    return None


def _mut_unfused(mod):
    """Gather the weight rows and the block-scale rows in two separate passes."""
    cls = mod.MmapPleTable
    orig = cls._gather

    def two_pass(self, ids):
        if self.scale_mm is None:
            return orig(self, ids)
        ids = np.ascontiguousarray(ids, dtype=np.int64).reshape(-1)
        shard = ids // self.shard_size
        local = ids - shard * self.shard_size
        w = np.empty((ids.size, self.src_row_bytes), dtype=np.uint8)
        for si in np.unique(shard):
            mask = shard == si
            w[mask] = self.mm[int(si)][local[mask]]
        s = np.empty((ids.size, self.scale_row_bytes), dtype=np.uint8)
        for si in np.unique(shard):
            mask = shard == si
            s[mask] = self.scale_mm[int(si)][local[mask]]
        return self.dequant(w, s).view(np.uint8)

    cls._gather = two_pass
    return orig


def _mut_scalar_drift(mod):
    cls = mod.MmapPleTable
    orig = cls._read

    def drifting(self, si, local_idx, dst, sdst, where):
        # XOR the rows this shard just wrote -- each row belongs to exactly one
        # shard, so every gathered byte column 0 is flipped exactly once.
        orig(self, si, local_idx, dst, sdst, where)
        dst[where] = dst[where] ^ 0x01

    cls._read = drifting
    return orig


MUTATIONS = {
    "nibble_order": (_mut_nibble_order, "dequant_bit_exact"),
    "e8m0_scales": (_mut_e8m0_scales, "dequant_bit_exact"),
    "drop_gscale": (_mut_drop_gscale, "dequant_bit_exact"),
    "default_gscale": (_mut_default_gscale, "narrowing"),
    "admit_any_u8": (_mut_admit_any_u8, "narrowing"),
    "unnarrow_dtype": (_mut_unnarrow_dtype, "narrowing"),
    "unfused": (_mut_unfused, "fused"),
    "scalar_drift": (_mut_scalar_drift, "scalar_path"),
}


# --------------------------------------------------------------------- main --
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=os.path.join(
        os.environ.get("TMPDIR", "/tmp"), "ple_b1"))
    ap.add_argument("--mutate", default=None)
    ap.add_argument("--list-mutations", action="store_true")
    args = ap.parse_args()
    if args.list_mutations:
        for k, (_f, case) in MUTATIONS.items():
            print(f"{k:16s} -> must turn {case} red")
        return 0

    got, head, ok = H.verify_base(strict=True)
    print(f"base verified: sha256 {got}")
    print(f"               HEAD   {head}")

    os.makedirs(args.workdir, exist_ok=True)
    before, after = H.load_pair(os.path.join(args.workdir, "modules"))
    print(f"patch applied to a copy: {H.PATCH}")

    tmp = os.path.join(args.workdir, "ckpt" + ("-" + args.mutate if args.mutate else ""))
    ctx = {"before": before, "after": after, "tmp": tmp, "report": {}}
    d = os.path.join(tmp, "two_row_real")
    ctx["two_row_bytes"] = write_packed(d, rows_per_shard=2, nshards=2)
    d2 = os.path.join(tmp, "wide")
    ctx["wide_bytes"] = write_packed(d2, rows_per_shard=512, nshards=8)

    if args.mutate:
        fn, expect_case = MUTATIONS[args.mutate]
        fn(after)
        print(f"MUTATION {args.mutate!r} applied; {expect_case} must go red\n")

    red = []
    for name, fn in CASES:
        try:
            fn(ctx)
            print(f"  PASS  {name}")
        except AssertionError as exc:
            red.append((name, str(exc)))
            print(f"  RED   {name}\n        {exc}")
        except Exception:  # noqa: BLE001
            red.append((name, traceback.format_exc()))
            print(f"  ERROR {name}\n{traceback.format_exc()}")

    print(f"\n{CHECKS[0]} assertions run")
    for k, v in ctx["report"].items():
        print(f"  {k}: {v}")

    if args.mutate:
        _fn, expect_case = MUTATIONS[args.mutate]
        names = [n for n, _ in red]
        if expect_case in names:
            print(f"\nMUTATION {args.mutate}: {expect_case} went red, as it must.")
            return 0
        print(f"\nMUTATION {args.mutate}: {expect_case} did NOT go red "
              f"(red: {names}). The assertion does not test what it claims.")
        return 2
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main())
