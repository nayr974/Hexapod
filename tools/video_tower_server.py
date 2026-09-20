#!/usr/bin/env python3
"""Encoder-only vision tower for Qwen3.5-4B: task 53 C.2, on gx10-2.

What this is. V's sender side needs the *encoder half* of a VL model and nothing
else: take a clip, return the tensor the language model would have been handed,
so the receiver can skip the tower. Task 53 A2 established that no vLLM server
exposes such a route -- `--mm-encoder-only` has no HTTP surface that returns
encoder output -- so the tower has to be a program of ours. This is that program.

What it is built from. It is not a reimplementation. It instantiates vLLM's own
`Qwen3_VisionTransformer` (`model_executor/models/qwen3_vl.py:554`) with the same
four arguments the full model passes it (`qwen3_5.py:495-500`), loads the
`model.visual.*` subtree of the checkpoint into it, and calls it. So the numbers
it returns are the numbers the engine's own tower would have produced, not a
lookalike; that is the whole point, and C.3 checks it against the engine.

Three things worth knowing before reading the code:

* `quant_config` is None. Qwen3.5-4B is served BF16 and unquantized, and
  `_mark_tower_model` in the full model does not change that. gx10-1's A1 traced
  the same conclusion on its shard: quantization does not apply to `visual.*`.

* The tower needs vLLM's distributed state initialised even at world size 1,
  because its constructor asks `get_tensor_model_parallel_world_size()`
  (`qwen3_vl.py:586-590`). That is the only runtime coupling; there is no engine,
  no KV cache, no scheduler in this process.

* The tower's output width is `out_hidden_size * (1 + len(deepstack_visual_indexes))`
  (`qwen3_vl.py:593-596`), because `forward` concatenates the deepstack features
  onto the merger output. On Qwen3.5-4B `deepstack_visual_indexes` is `[]`, so the
  width is 2560 and equals the text hidden size. On a model with deepstack levels
  it would not, and the receiver splits it back apart at
  `qwen3_vl.py:2873-2879`. The /encode response reports the width and the level
  count so the receiver never has to assume.

Timestamps are computed here, the same way the engine computes them for a pixel
input (`qwen3_vl.py:1019-1032`): frame index over fps, then averaged in pairs of
`temporal_patch_size`. They are carried in the response because the receiver's
prompt update indexes them unconditionally and asserts their length against
grid T (`qwen3_vl.py:1507-1509`) -- an embeds request without them is a 400 at
the API server and would have been a KeyError inside the engine.

Bound to 127.0.0.1 by default: for C this is a local experiment, not a LAN
service, and nothing outside this box has any business calling it yet.
"""

from __future__ import annotations

import argparse
import base64
import io
import logging
import os
import socket
import time

import torch

logger = logging.getLogger("video-tower")


# --------------------------------------------------------------------------
# construction
# --------------------------------------------------------------------------
def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def init_distributed(device: str) -> None:
    """World size 1, purely so the tower's constructor can ask for it."""
    from vllm.distributed import (
        ensure_model_parallel_initialized,
        init_distributed_environment,
    )

    if torch.distributed.is_initialized():
        return
    init_distributed_environment(
        world_size=1,
        rank=0,
        local_rank=0,
        distributed_init_method=f"tcp://127.0.0.1:{_free_port()}",
        backend="gloo" if device == "cpu" else "nccl",
    )
    ensure_model_parallel_initialized(1, 1)


def load_tower(model_path: str, device: str, dtype: torch.dtype):
    """Instantiate vLLM's Qwen3_VisionTransformer and load `model.visual.*`."""
    import glob
    import json

    from safetensors.torch import safe_open
    from transformers import AutoConfig

    from vllm.model_executor.models.qwen3_vl import Qwen3_VisionTransformer

    hf_config = AutoConfig.from_pretrained(model_path)
    vision_config = hf_config.vision_config

    # The attention backend is chosen from the *default* dtype at construction
    # time (qwen3_vl.py:645-648), not from a parameter, so it has to be set
    # around the constructor rather than by a later .to().
    prev = torch.get_default_dtype()
    torch.set_default_dtype(dtype)
    try:
        tower = Qwen3_VisionTransformer(
            vision_config,
            norm_eps=getattr(hf_config, "rms_norm_eps", 1e-6),
            quant_config=None,
            prefix="visual",
        )
    finally:
        torch.set_default_dtype(prev)

    tower = tower.to(device=device, dtype=dtype).eval()

    # The checkpoint prefixes the tower as `model.visual.`; the module expects
    # its own names. Anything outside that subtree is the language model and is
    # not loaded here -- that is what makes this encoder-only.
    index = os.path.join(model_path, "model.safetensors.index.json")
    if os.path.exists(index):
        weight_map = json.load(open(index))["weight_map"]
        files = sorted({weight_map[k] for k in weight_map if ".visual." in k})
    else:  # single-shard checkpoint
        files = [os.path.basename(f) for f in glob.glob(f"{model_path}/*.safetensors")]

    def _visual_weights():
        for fname in files:
            with safe_open(os.path.join(model_path, fname), framework="pt") as f:
                for key in f.keys():
                    if ".visual." not in key:
                        continue
                    yield key.split(".visual.", 1)[1], f.get_tensor(key)

    loaded = tower.load_weights(_visual_weights())
    logger.info("loaded %d visual parameters from %s", len(loaded), files)

    missing = [n for n, _ in tower.named_parameters() if n not in loaded]
    if missing:
        raise RuntimeError(
            f"{len(missing)} tower parameters were not loaded, first few: "
            f"{missing[:5]}. Refusing to serve a partially initialised tower."
        )
    return tower, hf_config


# --------------------------------------------------------------------------
# frames -> pixels -> embeddings
# --------------------------------------------------------------------------
def timestamps_for(indices, fps: float, temporal_patch_size: int) -> list[float]:
    """The engine's own rule, qwen3_vl.py:1019-1032: index/fps, then pair-average.

    Reproduced rather than imported because the engine's copy is a method on
    Qwen3VLProcessingInfo, which needs an InputProcessingContext and therefore a
    model runner. The arithmetic is four lines and is checked against the engine
    in C.3.
    """
    ts = [idx / fps for idx in indices]
    return [
        (ts[i] + ts[min(i + temporal_patch_size - 1, len(ts) - 1)]) / 2
        for i in range(0, len(ts), temporal_patch_size)
    ]


def read_video(path: str, num_frames: int | None):
    """Decode a clip to (frames uint8 THWC, fps, sampled indices)."""
    import av
    import numpy as np

    with av.open(path) as container:
        stream = container.streams.video[0]
        fps = float(stream.average_rate)
        frames = [f.to_ndarray(format="rgb24") for f in container.decode(video=0)]

    total = len(frames)
    if not total:
        raise ValueError(f"{path} decoded to zero frames")

    if num_frames is None or num_frames >= total:
        indices = list(range(total))
    else:
        step = total / num_frames
        indices = [min(int(i * step), total - 1) for i in range(num_frames)]

    return np.stack([frames[i] for i in indices]), fps, indices


def encode(tower, hf_config, video_processor, path, num_frames, device, dtype):
    frames, fps, indices = read_video(path, num_frames)

    # The HF video processor does the resize, the normalisation and the patch
    # layout, and it is the *same* processor class the engine loads
    # (video_preprocessor_config.json names Qwen3VLVideoProcessor). Doing this
    # by hand is exactly the kind of lookalike this program is meant to avoid.
    batch = video_processor(videos=[list(frames)], return_tensors="pt")
    pixel_values = batch["pixel_values_videos"].to(device=device, dtype=dtype)
    grid_thw = batch["video_grid_thw"].to(device)

    tps = hf_config.vision_config.temporal_patch_size
    ts = timestamps_for(indices, fps, tps)

    t0 = time.monotonic()
    with torch.inference_mode():
        embeds = tower(pixel_values, grid_thw=grid_thw)
    if device.startswith("cuda"):
        torch.cuda.synchronize()
    seconds = time.monotonic() - t0

    return embeds, grid_thw, ts, fps, len(indices), seconds


def b64_tensor(t: torch.Tensor) -> str:
    buf = io.BytesIO()
    torch.save(t.cpu(), buf)
    return base64.b64encode(buf.getvalue()).decode()


# --------------------------------------------------------------------------
# service
# --------------------------------------------------------------------------
def build_app(tower, hf_config, video_processor, device, dtype):
    from fastapi import FastAPI, HTTPException
    from pydantic import BaseModel

    vc = hf_config.vision_config
    levels = len(getattr(vc, "deepstack_visual_indexes", None) or ())

    app = FastAPI(title="Hexapod video tower (task 53 C.2)")

    class EncodeRequest(BaseModel):
        path: str
        num_frames: int | None = 8

    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "hidden_size": vc.out_hidden_size * (1 + levels),
            "out_hidden_size": vc.out_hidden_size,
            "deepstack_levels": levels,
            "spatial_merge_size": vc.spatial_merge_size,
            "temporal_patch_size": vc.temporal_patch_size,
            "dtype": str(dtype),
        }

    @app.post("/encode")
    def encode_route(req: EncodeRequest):
        if not os.path.isfile(req.path):
            raise HTTPException(status_code=400, detail=f"not a file: {req.path}")
        try:
            embeds, grid, ts, fps, n, seconds = encode(
                tower, hf_config, video_processor, req.path, req.num_frames,
                device, dtype,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("encode failed for %s", req.path)
            raise HTTPException(status_code=400, detail=f"{type(exc).__name__}: {exc}")

        # Shaped exactly as the receiver's `video_embeds` content part expects,
        # so the caller forwards these three values and adds nothing.
        return {
            "video_embeds": b64_tensor(embeds),
            "video_grid_thw": b64_tensor(grid),
            "timestamps": ts,
            "meta": {
                "shape": list(embeds.shape),
                "dtype": str(embeds.dtype),
                "deepstack_levels": levels,
                "grid_thw": grid.tolist(),
                "frames_sampled": n,
                "source_fps": fps,
                "encode_seconds": round(seconds, 4),
                "bytes_b64": None,
            },
        }

    return app


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", required=True, help="path to the model snapshot")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8010)
    ap.add_argument("--device", default="cuda:0")
    ap.add_argument("--dtype", default="bfloat16")
    args = ap.parse_args()

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    dtype = getattr(torch, args.dtype)

    init_distributed(args.device)
    t0 = time.monotonic()
    tower, hf_config = load_tower(args.model, args.device, dtype)
    logger.info("tower ready in %.1f s", time.monotonic() - t0)

    from transformers import AutoVideoProcessor

    video_processor = AutoVideoProcessor.from_pretrained(args.model)

    import uvicorn

    uvicorn.run(
        build_app(tower, hf_config, video_processor, args.device, dtype),
        host=args.host,
        port=args.port,
        log_level="info",
    )


if __name__ == "__main__":
    main()
