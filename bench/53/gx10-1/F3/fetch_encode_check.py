#!/usr/bin/env python3
"""Task 53 F.3 (step 3) part A: encode the six F.3 reserve clips at gx10-2's tower, SERIALLY,
and run the eight client-side checks on every tensor before any of them is sent.

SERIAL ON PURPOSE.  gx10-2's /encode is a sync def served from a threadpool, so
concurrent calls contend on one GPU and `encode_seconds` then times the
contention rather than the clip (0.193-0.198 s serial vs 0.548-0.689 s at
four-way).  One at a time keeps the tower's own figure usable as a cross-check.

TRANSPORT IS `video_b64`.  `path` is confined to --allow-path-prefix on their
box and would 403 these clips.  `meta.source_sha256` is checked against the
clip we meant to send ON EVERY REQUEST: all six clips have the IDENTICAL shape,
so a mix-up would pass every dimension, grid, token-count and structural check
while attributing one clip's prefill to another.  This field is the only thing
that can catch it.

NOTHING HERE TOUCHES 127.0.0.1:18300.
"""
import base64, hashlib, io, json, os, sys, time, urllib.request
import torch

TOWER = "http://192.168.200.2:8011"
ENGINE_CFG = ("/var/tmp/hf-qwen28/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4/"
              "snapshots/7b719225242aacd3dbd3f9407468c2ee9a9d2594-fp8hybrid/config.json")
_VIDEO_EMBED_DTYPES = ("torch.bfloat16", "torch.float16")

cfg = json.load(open(ENGINE_CFG))
vc = cfg["vision_config"]
visual_dim = vc["out_hidden_size"]
deepstack_levels = len(vc.get("deepstack_visual_indexes") or ())
hidden_size = visual_dim * (1 + deepstack_levels)
merge_size = vc["spatial_merge_size"]
print(f"engine config: hidden {hidden_size} = {visual_dim} x (1+{deepstack_levels}), "
      f"merge {merge_size}")

def decode(b64):
    """ImageEmbeddingMediaIO().load_base64('', b64), verbatim."""
    return torch.load(io.BytesIO(base64.b64decode(b64, validate=True)),
                      weights_only=True).to_dense()

clips = json.load(open("/dev/shm/t53f3/clips.json"))
report = {}
allok = True
for name in sorted(clips):
    c = clips[name]
    raw = open(c["path"], "rb").read()
    local_sha = hashlib.sha256(raw).hexdigest()
    assert local_sha == c["sha256"], f"{name}: file changed since build"
    body = json.dumps({"video_b64": base64.b64encode(raw).decode(),
                       "num_frames": 8}).encode()
    req = urllib.request.Request(TOWER + "/encode", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.monotonic()
    try:
        r = urllib.request.urlopen(req, timeout=600)
        j = json.loads(r.read().decode()); status = r.status
    except urllib.error.HTTPError as e:
        print(f"{name}: HTTP {e.code} {e.read().decode()[:300]}"); sys.exit(3)
    wall = time.monotonic() - t0
    m = j["meta"]

    # --- THE SWAP CHECK, before anything else is believed -------------------
    if m.get("source_sha256") != local_sha:
        print(f"{name}: SOURCE MISMATCH server decoded {m.get('source_sha256')} "
              f"but we sent {local_sha}"); sys.exit(3)

    # --- the eight checks ---------------------------------------------------
    buf = io.BytesIO()
    torch.save(torch.tensor(j["timestamps"], dtype=torch.float32), buf)
    part = {"video_embeds": j["video_embeds"], "video_grid_thw": j["video_grid_thw"],
            "timestamps": base64.b64encode(buf.getvalue()).decode()}
    it = {k: decode(v) for k, v in part.items()}
    emb, grid, ts = it["video_embeds"], it["video_grid_thw"], it["timestamps"]
    g2 = grid.reshape(1, -1) if grid.ndim == 1 else grid
    rows = int(g2.prod(-1).item()) // (merge_size * merge_size)
    nT = int(g2[0][0].item())
    C = []
    def ck(n, nm, ok, saw, exp):
        C.append({"n": n, "condition": nm, "PASS": bool(ok), "saw": str(saw), "expected": str(exp)})
        return ok
    ok = True
    ok &= ck(0, "embeds decodes to a tensor", isinstance(emb, torch.Tensor), type(emb).__name__, "Tensor")
    ok &= ck(1, "ndim == 2", emb.ndim == 2, f"{emb.ndim}-D {tuple(emb.shape)}", "2-D")
    ok &= ck(2, "hidden width", emb.ndim == 2 and emb.shape[1] == hidden_size, emb.shape[1], hidden_size)
    ok &= ck(4, "video_grid_thw tensor (1,3)", isinstance(grid, torch.Tensor) and tuple(g2.shape) == (1, 3),
             f"{type(grid).__name__} {tuple(grid.shape)}", "Tensor (1,3)")
    ok &= ck(3, "rows == prod(grid)//merge**2", emb.shape[0] == rows, emb.shape[0], rows)
    ok &= ck(5, "dtype in (bf16, f16)", str(emb.dtype) in _VIDEO_EMBED_DTYPES, emb.dtype, _VIDEO_EMBED_DTYPES)
    ok &= ck(6, "timestamps present", ts is not None, type(ts).__name__, "present")
    ok &= ck(7, "len(timestamps) == grid T", len(ts) == nT, len(ts), nT)
    ok &= ck(8, "dict of exactly three b64 strings",
             sorted(part) == ["timestamps", "video_embeds", "video_grid_thw"]
             and all(isinstance(v, str) for v in part.values()), sorted(part), "3 b64 strings")
    # shape must equal C.4's and gx10-2's or the arms are not comparable
    ok &= ck(9, "shape == C.4 / gx10-2 f8", list(emb.shape) == [2040, 2560]
             and m["grid_thw"] == [[4, 34, 60]] and m["frames_sampled"] == 8,
             f"{list(emb.shape)} grid {m['grid_thw']} n={m['frames_sampled']}",
             "[2040,2560] [[4,34,60]] 8")
    # a constant is a fault until shown otherwise
    ok &= ck(10, "tensor is finite and not constant",
             bool(torch.isfinite(emb.float()).all()) and emb.float().std().item() > 0,
             f"std={emb.float().std().item():.4f}", "finite, std>0")
    allok &= ok
    tsha = hashlib.sha256(emb.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes()).hexdigest()
    json.dump(part, open(f"/dev/shm/t53f3/parts/{name}.json", "w"))
    report[name] = {"clip_sha256": local_sha, "source_sha256": m["source_sha256"],
                    "source_matches": True, "embeds_sha256": tsha,
                    "shape": m["shape"], "grid_thw": m["grid_thw"],
                    "frames_sampled": m["frames_sampled"], "source_fps": m["source_fps"],
                    "timestamps": j["timestamps"],
                    "encode_seconds_serial": m["encode_seconds"],
                    "http_wall_s": round(wall, 3), "all_checks_pass": bool(ok),
                    "checks": C}
    print(f"  {name} src_sha OK {local_sha[:12]} -> embeds {tsha[:12]} {m['shape']} "
          f"grid {m['grid_thw']} ts {j['timestamps']} enc {m['encode_seconds']}s "
          f"wall {wall:.2f}s  checks {'PASS' if ok else 'FAIL'}")

# every tensor must be distinct -- a constant is a fault
shas = {k: v["embeds_sha256"] for k, v in report.items()}
print("distinct embeds tensors:", len(set(shas.values())), "/ 6")
assert len(set(shas.values())) == 6, f"duplicate tensors {shas}"
# and none may equal the f8 tensor already spent by F.0 step 1
# F.0 step 1's spent tensor plus all six of F.2's -- these clips are different
# clips, so a collision here would mean a clip swap the source_sha check missed.
SPENT = {"6910f67cc15ac713b20769f0a3f5ad73f476f87f1ea45c1f57970b06d736b511"}
SPENT |= {v["embeds_sha256"] for v in json.load(open(
    "/home/ryan/Repos/Hexapod/bench/53/gx10-1/F2/A-tower-checks.json")).values()}
assert not (SPENT & set(shas.values())), "collides with an already-spent tensor"
json.dump(report, open("/dev/shm/t53f3/A-tower-checks.json", "w"), indent=1)
print("ALL CHECKS PASS:", allok)
sys.exit(0 if allok else 3)
