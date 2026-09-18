"""Reference and vectorised dequantisers for the PLE shard formats (task 41 Part B.2).

No reference NVFP4 dequant was available on this host outside the engine image
(no torch, no ml_dtypes, no safetensors; the container is out of scope for this
part), so the reference below is written from the format definitions:

  E2M1 (NVFP4 element, 4 bit): 1 sign, 2 exponent (bias 1), 1 mantissa, finite-only.
      e == 0 -> subnormal: (-1)^s * 2^0 * (m/2)          -> {0, 0.5}
      e >  0 -> normal:    (-1)^s * 2^(e-1) * (1 + m/2)  -> {1,1.5,2,3,4,6}
      No inf, no NaN. Magnitudes: 0, .5, 1, 1.5, 2, 3, 4, 6.
  E4M3 (OCP float8_e4m3fn, the dtype of both the current shard rows and the
      proposed [n,10] block-scale tensor): 1 sign, 4 exponent (bias 7), 3 mantissa.
      e == 0  -> (-1)^s * 2^-6 * (m/8)
      e == 15 and m == 7 -> NaN (the only NaN; no inf)
      else    -> (-1)^s * 2^(e-7) * (1 + m/8)
  E8M0 (ue8m0, the MX block scale): unsigned, value = 2^(b-127); b == 255 is NaN.

Block layout assumed for the packed row (stated, not measured -- the real shard
was not pulled): 160 logical columns -> 80 bytes, two elements per byte, the
LOW nibble carrying the even (earlier) column and the HIGH nibble the odd one;
block scales group 16, so 10 scales per row, applied to columns [16k, 16k+16).
Nibble order does not change any rate reported here: both orders are one shift
and one mask over the same array.
"""
import numpy as np

# ---------------------------------------------------------------- references --
def ref_e2m1(nib: int) -> float:
    """Decode one 4-bit E2M1 code from the format definition. Scalar, bitwise."""
    s = (nib >> 3) & 1
    e = (nib >> 1) & 0b11
    m = nib & 1
    v = (m / 2.0) if e == 0 else (2.0 ** (e - 1)) * (1.0 + m / 2.0)
    return -v if s else v

def ref_e4m3(byte: int) -> float:
    """Decode one E4M3 (float8_e4m3fn) byte from the format definition."""
    s = (byte >> 7) & 1
    e = (byte >> 3) & 0b1111
    m = byte & 0b111
    if e == 0:
        v = (2.0 ** -6) * (m / 8.0)
    elif e == 15 and m == 7:
        return float("nan")
    else:
        v = (2.0 ** (e - 7)) * (1.0 + m / 8.0)
    return -v if s else v

def ref_e8m0(byte: int) -> float:
    return float("nan") if byte == 255 else 2.0 ** (byte - 127)

def ref_dequant_nvfp4(w_rows: np.ndarray, s_rows: np.ndarray, gscale: float,
                      group: int = 16, scale_fmt: str = "e4m3") -> np.ndarray:
    """Scalar reference: uint8[R,80] packed + uint8[R,10] block scales -> f32[R,160].

    Deliberately a per-element Python loop. This is the thing the fast path is
    asserted against; it is never timed.
    """
    dec = ref_e4m3 if scale_fmt == "e4m3" else ref_e8m0
    R, B = w_rows.shape
    out = np.zeros((R, B * 2), dtype=np.float64)
    for r in range(R):
        for b in range(B):
            byte = int(w_rows[r, b])
            c0, c1 = 2 * b, 2 * b + 1
            out[r, c0] = ref_e2m1(byte & 0x0F) * dec(int(s_rows[r, c0 // group])) * gscale
            out[r, c1] = ref_e2m1(byte >> 4) * dec(int(s_rows[r, c1 // group])) * gscale
    return out.astype(np.float32)

def ref_dequant_fp8(rows: np.ndarray, scale: float) -> np.ndarray:
    """Scalar reference for the current path's row format: uint8[R,160] -> f32."""
    R, C = rows.shape
    out = np.zeros((R, C), dtype=np.float64)
    for r in range(R):
        for c in range(C):
            out[r, c] = ref_e4m3(int(rows[r, c])) * scale
    return out.astype(np.float32)

# ------------------------------------------------------------------- fast LUTs --
E2M1_LUT = np.array([ref_e2m1(i) for i in range(16)], dtype=np.float32)
E4M3_LUT = np.array([ref_e4m3(i) for i in range(256)], dtype=np.float32)
E8M0_LUT = np.array([ref_e8m0(i) for i in range(256)], dtype=np.float32)

def fast_dequant_fp8(rows: np.ndarray, scale: np.float32,
                     out_dtype=np.float32) -> np.ndarray:
    """The current path's dequant, vectorised: one 256-entry LUT and a scalar mul.

    NOTE (production): this work does NOT happen on the CPU today. The running
    loader gathers uint8 and the *GPU* reinterprets it (`dev.view(torch_dtype)`),
    with `_offload_weight_scale` applied downstream. Measured here only to give
    the packed path a like-for-like CPU comparison, as the brief asks.
    """
    out = E4M3_LUT[rows]
    out *= scale
    return out if out_dtype is np.float32 else out.astype(out_dtype)

def fast_dequant_nvfp4(w_rows: np.ndarray, s_rows: np.ndarray, gscale: np.float32,
                       group: int = 16, scale_lut: np.ndarray = E4M3_LUT,
                       out_dtype=np.float32) -> np.ndarray:
    """The proposed path's dequant, vectorised: nibble unpack, LUT, block scale."""
    R, B = w_rows.shape
    out = np.empty((R, B * 2), dtype=np.float32)
    out[:, 0::2] = E2M1_LUT[w_rows & 0x0F]
    out[:, 1::2] = E2M1_LUT[w_rows >> 4]
    sc = scale_lut[s_rows]                      # [R, C/group] f32
    out.reshape(R, -1, group)[:] *= sc[:, :, None]
    out *= gscale
    return out if out_dtype is np.float32 else out.astype(out_dtype)
