#!/usr/bin/env python3
"""Task 53 F.0 step 1, part B: the eight client-side checks, BEFORE any send.

Each condition is the one the patched chat_utils.py enforces in
_validate_video_embeds_item (deploy/qwen38-flash-video-embeds-chat-utils.patch,
the '+' block at hunk @@ -509,6 +535,206 @@), read out of the patch and
re-implemented here against the same sources:

  * the decode is the SAME decoder the API server uses -- 
    ImageEmbeddingMediaIO.load_base64 == torch.load(weights_only=True).to_dense()
    over pybase64.b64decode(..., validate=True)  (multimodal/media/image.py).
  * the width and merge_size come from the ENGINE's OWN checkpoint config
    (the snapshot in the container's argv), never from the tower's /health and
    never as a constant.
NOTHING in this file contacts 127.0.0.1:18300.
"""
import base64, io, json, hashlib, sys
import torch

ENGINE_CFG = ("/var/tmp/hf-qwen28/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4/"
              "snapshots/7b719225242aacd3dbd3f9407468c2ee9a9d2594-fp8hybrid/config.json")
_VIDEO_EMBED_DTYPES = ("torch.bfloat16", "torch.float16")

j = json.load(open("/dev/shm/t53f0/encode-response.json"))
cfg = json.load(open(ENGINE_CFG))
vc = cfg["vision_config"]
visual_dim = vc["out_hidden_size"]
deepstack_levels = len(vc.get("deepstack_visual_indexes") or ())
hidden_size = visual_dim * (1 + deepstack_levels)
merge_size = vc["spatial_merge_size"]

def decode(b64):
    """ImageEmbeddingMediaIO().load_base64('', b64), verbatim."""
    data = base64.b64decode(b64, validate=True)
    return torch.load(io.BytesIO(data), weights_only=True).to_dense()

# the caller carries timestamps: the tower returns a JSON list (results 53 A2),
# and every value of the video_embeds object must be a base64'd torch.save
# tensor because the parser calls the connector on EVERY value.
buf = io.BytesIO()
torch.save(torch.tensor(j["timestamps"], dtype=torch.float32), buf)
ts_b64 = base64.b64encode(buf.getvalue()).decode()

part_value = {"video_embeds": j["video_embeds"],
              "video_grid_thw": j["video_grid_thw"],
              "timestamps": ts_b64}

item = {k: decode(v) for k, v in part_value.items()}
embeds, grid, timestamps = item["video_embeds"], item["video_grid_thw"], item["timestamps"]

R = []
def check(n, name, ok, saw, expected):
    R.append({"n": n, "condition": name, "PASS": bool(ok), "saw": saw, "expected": expected})
    print(("PASS " if ok else "FAIL ") + "%d %-34s saw=%-28s expected=%s" % (n, name, saw, expected))

# structural, before the eight: the decoded values are tensors at all.
check(0, "embeds decodes to a tensor", isinstance(embeds, torch.Tensor),
      type(embeds).__name__, "Tensor")

# 1 ndim
check(1, "ndim == 2", embeds.ndim == 2, "%d-D %s" % (embeds.ndim, tuple(embeds.shape)), "2-D")
# 2 hidden width
check(2, "hidden width", embeds.ndim == 2 and embeds.shape[1] == hidden_size,
      embeds.shape[1] if embeds.ndim == 2 else None,
      "%d = out_hidden_size %d x (1 + %d deepstack)" % (hidden_size, visual_dim, deepstack_levels))
# 4 grid present (checked before 3, which needs it)
grid_ok = grid is not None and isinstance(grid, torch.Tensor)
grid_2d = grid.reshape(1, -1) if (grid_ok and grid.ndim == 1) else grid
check(4, "video_grid_thw present, tensor, (1,3)",
      grid_ok and tuple(grid_2d.shape) == (1, 3),
      "%s %s" % (type(grid).__name__, tuple(grid.shape)), "Tensor (1, 3)")
# 3 rows
expected_rows = int(grid_2d.prod(-1).item()) // (merge_size * merge_size)
check(3, "rows == prod(grid)//merge**2", embeds.shape[0] == expected_rows,
      embeds.shape[0], "%d  (prod%s // %d**2)" % (expected_rows, grid_2d.tolist(), merge_size))
# 5 dtype
check(5, "dtype in (bfloat16, float16)", str(embeds.dtype) in _VIDEO_EMBED_DTYPES,
      str(embeds.dtype), str(_VIDEO_EMBED_DTYPES))
# 6 timestamps present
check(6, "timestamps present", timestamps is not None,
      "present (%s)" % type(timestamps).__name__, "present")
# 7 len(timestamps) == grid T
n_t = int(grid_2d[0][0].item())
try:
    n_ts = len(timestamps)
except TypeError:
    n_ts = None
check(7, "len(timestamps) == grid T", n_ts == n_t, n_ts, n_t)
# 8 the dict form itself
check(8, "the content part value is a dict of exactly the three keys",
      isinstance(part_value, dict) and sorted(part_value) == ["timestamps", "video_embeds", "video_grid_thw"]
      and all(isinstance(v, str) for v in part_value.values()),
      "dict %s" % sorted(part_value), "dict of 3 base64 strings")

# --- second look: is this the tensor the record says it is? ---
sha = hashlib.sha256(embeds.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes()).hexdigest()
raw_bytes = embeds.numel() * embeds.element_size()
E_SHA = "6910f67cc15ac713b20769f0a3f5ad73f476f87f1ea45c1f57970b06d736b511"
TIERB_SHA = "8fbe7c338d5c57fd63d3ffad1c17db787db2a5b97f9caab93ba70ab30922c17e"
prov = {
    "sha256_recomputed_here": sha,
    "matches_tower_meta": sha == j["meta"]["sha256"],
    "matches_partE_big_model_record": sha == E_SHA,
    "is_tier_b_tower_tensor": sha == TIERB_SHA,
    "raw_bytes": raw_bytes, "raw_bytes_expected": 2040 * 2560 * 2,
    "grid": grid_2d.tolist(), "grid_dtype": str(grid.dtype),
    "timestamps_values": timestamps.tolist(),
    "video_tokens_implied": expected_rows + 8 * n_t,
    "finite": bool(torch.isfinite(embeds.float()).all()),
    "constant_tensor": bool(embeds.float().std().item() == 0.0),
    "min": float(embeds.float().min()), "max": float(embeds.float().max()),
    "mean": float(embeds.float().mean()), "std": float(embeds.float().std()),
}
print("PROV", json.dumps(prov, indent=1))

allpass = all(r["PASS"] for r in R)
print("ALL EIGHT PASS:", allpass)
json.dump({"checks": R, "all_pass": allpass, "provenance": prov,
           "engine_config_read": ENGINE_CFG,
           "vision_config": vc},
          open("/dev/shm/t53f0/B-checks.json", "w"), indent=1)
# the body-ready part, so the send step constructs nothing new
json.dump(part_value, open("/dev/shm/t53f0/part_value.json", "w"))
sys.exit(0 if allpass else 3)
