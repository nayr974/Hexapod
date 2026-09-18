"""Assert the fast dequants against the scalar references (task 41 Part B.2).

Every assertion is run once against input that must fail it (CLAUDE.md: a check
is seen to fail before it is trusted), and the failure is printed beside the pass.
"""
import numpy as np, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nvfp4_ref as R

SHARDS = sys.argv[1]
N = 256                      # rows through the scalar reference
COLS, GROUP = 160, 16
GSCALE = np.float32(0.0173)  # the per-tensor NVFP4 global scale (weight_scale_2)
FP8_SCALE = np.float32(0.0091)

rng = np.random.default_rng(7)
ids = rng.integers(0, 2_500_012, size=N, dtype=np.int64)
ids.sort()

w = np.memmap(os.path.join(SHARDS, "nvfp4_w.bin"), dtype=np.uint8, mode="r").reshape(-1, 80)[ids]
s = np.memmap(os.path.join(SHARDS, "nvfp4_s.bin"), dtype=np.uint8, mode="r").reshape(-1, 10)[ids]
f = np.memmap(os.path.join(SHARDS, "fp8.bin"), dtype=np.uint8, mode="r").reshape(-1, 160)[ids]
w, s, f = np.ascontiguousarray(w), np.ascontiguousarray(s), np.ascontiguousarray(f)

fails = []
def check(name, a, b, must_match=True):
    same = a.shape == b.shape and np.array_equal(a, b)
    ok = same is must_match
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: arrays {'equal' if same else 'differ'}"
          f" (expected {'equal' if must_match else 'differ'})")
    if not ok:
        fails.append(name)
        if same is False:
            d = np.abs(a.astype(np.float64) - b.astype(np.float64))
            print(f"         max abs diff {d.max():.6g} at {np.unravel_index(d.argmax(), d.shape)}")

print(f"NVFP4 dequant, {N} rows x {COLS} cols, group {GROUP}, E4M3 block scales")
ref = R.ref_dequant_nvfp4(w, s, float(GSCALE), GROUP, "e4m3")
fast = R.fast_dequant_nvfp4(w, s, GSCALE, GROUP, R.E4M3_LUT)
check("fast_dequant_nvfp4 == scalar reference", fast, ref)

print("\nNVFP4 dequant with ue8m0/E8M0 block scales (the MX flavour), same bytes")
# random E8M0 bytes mean 2^(b-127) across the whole 2^+-127 range, which overflows
# f32 on the first multiply; real MX scales sit near 1, so the bytes are clamped to
# exponents 2^-17..2^+16. Values do not affect any rate below (same LUT, same shape).
s8 = (114 + (s % 33)).astype(np.uint8)
ref8 = R.ref_dequant_nvfp4(w, s8, float(GSCALE), GROUP, "e8m0")
fast8 = R.fast_dequant_nvfp4(w, s8, GSCALE, GROUP, R.E8M0_LUT)
check("fast_dequant_nvfp4(E8M0) == scalar reference", fast8, ref8)

print(f"\nFP8 (current path) dequant, {N} rows x {COLS} cols, one scalar scale")
reff = R.ref_dequant_fp8(f, float(FP8_SCALE))
fastf = R.fast_dequant_fp8(f, FP8_SCALE)
check("fast_dequant_fp8 == scalar reference", fastf, reff)

print("\nNEGATIVE CONTROLS (each assertion seen to fail on input that must fail it)")
w_bad = w.copy(); w_bad[3, 7] ^= 0x10          # flip one nibble of one row
check("one flipped nibble is caught", R.fast_dequant_nvfp4(w_bad, s, GSCALE), ref, must_match=False)
s_bad = s.copy(); s_bad[5, 2] = (int(s_bad[5, 2]) + 1) % 255
check("one wrong block scale is caught", R.fast_dequant_nvfp4(w, s_bad, GSCALE), ref, must_match=False)
check("swapped nibble order is caught",
      R.fast_dequant_nvfp4(((w << 4) | (w >> 4)).astype(np.uint8), s, GSCALE), ref, must_match=False)
check("wrong group size (32) is caught",
      R.fast_dequant_nvfp4(w, np.repeat(s, 2, axis=1)[:, :5], GSCALE, 32), ref, must_match=False)
check("E8M0 scales decoded as E4M3 is caught", fast8, R.fast_dequant_nvfp4(w, s8, GSCALE, GROUP, R.E4M3_LUT), must_match=False)
check("fp8 reference is not the nvfp4 reference", fastf, ref, must_match=False)

print(f"\nvalue ranges: nvfp4 [{ref.min():.5g}, {ref.max():.5g}]  fp8 [{reff.min():.5g}, {reff.max():.5g}]")
print(f"distinct nvfp4 magnitudes per block: {len(np.unique(np.abs(R.E2M1_LUT)))}  "
      f"(0, .5, 1, 1.5, 2, 3, 4, 6)")
print("\nRESULT:", "ALL CHECKS BEHAVED AS SPECIFIED" if not fails else f"UNEXPECTED: {fails}")
sys.exit(1 if fails else 0)
