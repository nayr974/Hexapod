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
import hashlib
import io
import logging
import os
import socket
import threading
import time

import torch
from pydantic import BaseModel
from transformers.video_utils import VideoMetadata
from vllm.model_executor.models.qwen3_vl import Qwen3VLProcessingInfo

logger = logging.getLogger("video-tower")

#: How many /encode calls are inside the tower at this moment. `/encode` is a
#: sync def, so FastAPI serves it from a threadpool and concurrent callers really
#: do run concurrently through one nn.Module on one GPU. Correctness is
#: unaffected -- four concurrent encodes return byte-identical tensors to the
#: same four run serially (results 53 E) -- but `encode_seconds` times the GPU
#: work from inside the request, so under contention it measures the contention
#: and not the clip: 0.193 s serial became 0.689 s at four-way.
#:
#: So the count is REPORTED BESIDE THE TIMING rather than documented as a
#: caveat. A caveat in prose is what "for one f8 clip at a time" was, and it was
#: read as a description of how the number happened to be taken rather than as
#: the condition under which it is true. A reader of one response can now see
#: whether that response's timing is trustworthy without knowing this file.
_inflight = 0
_inflight_lock = threading.Lock()


class EncodeRequest(BaseModel):
    """Defined at module level ON PURPOSE.

    `from __future__ import annotations` turns every annotation into a string,
    and FastAPI resolves a route's annotations against the *module* globals. A
    model defined inside build_app() is not there, so FastAPI cannot see that the
    parameter is a BaseModel and quietly treats it as a query field -- the route
    then answers every POST with `{'loc': ['query', 'req'], 'msg': 'Field
    required'}` and never reads the body. Observed, not anticipated.

    EXACTLY ONE OF `path` OR `video_b64`.

    `video_b64` exists because `path` is a path on THIS box's filesystem, which
    makes the route useless to any caller whose clips live somewhere else -- the
    case gx10-1 hit on its first attempt to use this tower for Part F. Sending
    the bytes removes a transfer, a shared directory and a whole class of "which
    file did it actually open" question.

    `path` is kept for local use and is CONFINED to --allow-path-prefix. This
    service has no authentication, so without that confinement any caller on the
    overlay could name any file this user can read and get it decoded. The
    confinement is not hypothetical politeness: it is the difference between a
    clip encoder and a file-reading oracle.
    """

    path: str | None = None
    video_b64: str | None = None
    num_frames: int = 8


# --------------------------------------------------------------------------
# construction
# --------------------------------------------------------------------------
def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def vllm_config_context():
    """A current VllmConfig, which vLLM requires even with no engine running.

    Two things inside the tower reach for it: initialize_model_parallel asks
    get_current_vllm_config() (parallel_state.py:1786), and vLLM's CustomOp
    layers resolve their implementation from it at construction. Neither needs a
    *correct* engine config -- there is no engine here -- so this is the default
    one, entered once and held for the life of the process.
    """
    from vllm.config import VllmConfig
    from vllm.config.vllm import set_current_vllm_config

    return set_current_vllm_config(VllmConfig())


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

    # norm_eps: the full model passes `getattr(config, "rms_norm_eps", 1e-6)`
    # (qwen3_5.py:497), which works when the config is flat. Qwen4Exp's is not --
    # it has no top-level rms_norm_eps at all and carries 1e-06 under
    # text_config -- so the flat read would silently take the 1e-6 default. The
    # two happen to be equal here; reading the real one anyway, because landing
    # on the right number by luck is not the same as reading it.
    norm_eps = getattr(hf_config, "rms_norm_eps", None)
    if norm_eps is None:
        norm_eps = getattr(
            getattr(hf_config, "text_config", None), "rms_norm_eps", 1e-6
        )
    logger.info("norm_eps=%s  vision hidden=%s depth=%s deepstack=%d",
                norm_eps, vision_config.hidden_size, vision_config.depth,
                len(getattr(vision_config, "deepstack_visual_indexes", None) or ()))

    # The attention backend is chosen from the *default* dtype at construction
    # time (qwen3_vl.py:645-648), not from a parameter, so it has to be set
    # around the constructor rather than by a later .to().
    prev = torch.get_default_dtype()
    torch.set_default_dtype(dtype)
    try:
        tower = Qwen3_VisionTransformer(
            vision_config,
            norm_eps=norm_eps,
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
class TimestampInfo:
    """Borrows the engine's own timestamp functions rather than copying them.

    `_get_video_second_idx` and `_calculate_timestamps` are methods on
    Qwen3VLProcessingInfo, which normally needs a full InputProcessingContext --
    but between them they touch `self` for exactly one thing,
    `get_video_processor()`. So they are bound to this two-line shim instead and
    run verbatim. An earlier version of this file reimplemented the four lines of
    arithmetic; that is the kind of lookalike this program exists to avoid, and
    it would have hidden the frame-count bug below rather than exposing it.
    """

    def __init__(self, video_processor):
        self._video_processor = video_processor

    def get_video_processor(self):
        return self._video_processor

    _calculate_timestamps = Qwen3VLProcessingInfo._calculate_timestamps
    _get_video_second_idx = Qwen3VLProcessingInfo._get_video_second_idx


def read_video(data: bytes, num_frames: int):
    """Decode a clip with vLLM's OWN loader, the one the engine uses.

    Not cv2 directly and not PyAV: `VideoMediaIO` is the class the engine calls
    for a video content part, and `VLLM_VIDEO_LOADER_BACKEND` (default "opencv")
    picks the same backend in this process as in Tier B's. That matters because
    C.3 compares this tower's output against the engine's on the same clip, and
    a different frame-sampling rule would make the two disagree for a reason that
    has nothing to do with the tower. The sampled indices and the source fps come
    back in the loader's own metadata rather than being recomputed here.
    """
    from vllm.multimodal.media.image import ImageMediaIO
    from vllm.multimodal.media.video import VideoMediaIO

    loaded = VideoMediaIO(ImageMediaIO(), num_frames=num_frames).load_bytes(data)
    frames, metadata = loaded.media

    indices = metadata["frames_indices"]
    fps = float(metadata["fps"])
    if not len(frames):
        raise ValueError("clip decoded to zero frames")

    return frames, fps, indices, metadata


def encode(tower, info, video_processor, data, num_frames, device, dtype):
    frames, fps, indices, raw_metadata = read_video(data, num_frames)

    # The HF video processor does the resize, the normalisation and the patch
    # layout, and it is the *same* processor class the engine loads
    # (video_preprocessor_config.json names Qwen3VLVideoProcessor). But calling
    # it is not enough -- it has to be called the way qwen3_vl.py:1345-1360 calls
    # it, with the loader's metadata and the nesting it expects:
    #
    #   videos=[[array]]  video_metadata=[[VideoMetadata]]  do_sample_frames=...
    #
    # WITHOUT the metadata, transformers warns that it has none, assumes fps=24,
    # and re-samples the 8 frames this loader already chose down to 4 -- the grid
    # comes back T=2 instead of T=4 and the tower silently encodes half the clip.
    # That happened here on the first run and is why the metadata is threaded
    # through rather than dropped.
    do_sample_frames = raw_metadata.get("do_sample_frames", False)
    metadata = VideoMetadata(
        **{k: raw_metadata[k] for k in raw_metadata if k != "do_sample_frames"}
    )

    batch = video_processor(
        videos=[[frames]],
        video_metadata=[[metadata]],
        do_sample_frames=do_sample_frames,
        return_tensors="pt",
    )
    pixel_values = batch["pixel_values_videos"].to(device=device, dtype=dtype)
    grid_thw = batch["video_grid_thw"].to(device)

    ts = info._get_video_second_idx(
        metadata=metadata,
        do_sample_frames=do_sample_frames,
        sampled_fps=None,
        sampled_num_frames=None,
    )

    t0 = time.monotonic()
    with torch.inference_mode():
        embeds = tower(pixel_values, grid_thw=grid_thw)
    if device.startswith("cuda"):
        torch.cuda.synchronize()
    seconds = time.monotonic() - t0

    return embeds, grid_thw, ts, fps, len(indices), seconds, raw_metadata


def b64_tensor(t: torch.Tensor) -> str:
    buf = io.BytesIO()
    torch.save(t.cpu(), buf)
    return base64.b64encode(buf.getvalue()).decode()


def tensor_sha256(t: torch.Tensor) -> str:
    """sha256 of the tensor's raw bytes, not of the base64 or the pickle.

    torch.save writes a zip whose bytes depend on the torch version and on
    nothing useful, so hashing the serialisation would identify the encoder
    rather than the embedding. This hashes the contiguous buffer, so two runs
    agreeing means the numbers agree.

    DO NOT REMOVE THIS FIELD WITHOUT READING WHAT IT WITNESSES. It is the only
    thing that distinguishes two towers' output for the same clip: results 53 E
    found Qwen3.5-4B and Flash-Next both return [2040, 2560] bfloat16 of
    identical byte length for the same input, so shape, dtype, grid, timestamp
    count and every one of the C.1 validator's conditions pass on either. A
    receiver cannot tell from the tensor which model produced it. This hash is
    how.
    """
    return hashlib.sha256(
        t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes()
    ).hexdigest()


# --------------------------------------------------------------------------
# service
# --------------------------------------------------------------------------
def build_app(tower, hf_config, info, video_processor, device, dtype,
              allow_prefix):
    from fastapi import FastAPI, HTTPException

    vc = hf_config.vision_config
    levels = len(getattr(vc, "deepstack_visual_indexes", None) or ())

    app = FastAPI(title="Hexapod video tower (task 53 C.2)")

    @app.get("/health")
    def health():
        # GB10 is unified memory and `nvidia-smi --query-gpu=memory.used` returns
        # N/A on this box, so the allocator has to be asked from inside the
        # process. RSS is reported alongside because on GB10 the GPU allocation
        # is ADDITIVE to RSS rather than counted inside it -- reading only one of
        # the two understates the tower by whichever it left out.
        mem = {}
        if torch.cuda.is_available():
            mem = {
                "cuda_allocated_MiB": round(torch.cuda.memory_allocated() / 2**20, 2),
                "cuda_max_allocated_MiB": round(
                    torch.cuda.max_memory_allocated() / 2**20, 2
                ),
                "cuda_reserved_MiB": round(torch.cuda.memory_reserved() / 2**20, 2),
            }
        try:
            with open("/proc/self/status") as fh:
                for line in fh:
                    if line.startswith("VmRSS:"):
                        mem["rss_MiB"] = round(int(line.split()[1]) / 1024, 2)
                    elif line.startswith("VmHWM:"):
                        mem["rss_peak_MiB"] = round(int(line.split()[1]) / 1024, 2)
        except OSError:
            pass
        return {
            "status": "ok",
            "memory": mem,
            "pid": os.getpid(),
            "hidden_size": vc.out_hidden_size * (1 + levels),
            "out_hidden_size": vc.out_hidden_size,
            "deepstack_levels": levels,
            "spatial_merge_size": vc.spatial_merge_size,
            "temporal_patch_size": vc.temporal_patch_size,
            "dtype": str(dtype),
        }

    @app.post("/encode")
    def encode_route(req: EncodeRequest):
        if (req.path is None) == (req.video_b64 is None):
            raise HTTPException(
                status_code=400,
                detail="send exactly one of 'path' (a file on the server, under "
                       f"{allow_prefix}) or 'video_b64' (the clip's bytes).",
            )

        if req.video_b64 is not None:
            try:
                data = base64.b64decode(req.video_b64, validate=True)
            except Exception as exc:  # noqa: BLE001
                raise HTTPException(status_code=400,
                                    detail=f"video_b64 is not valid base64: {exc}"
                                    ) from exc
            source = f"<{len(data)} bytes posted>"
        else:
            # realpath BEFORE the prefix test, so "..", a symlink out of the
            # directory, or any other way of spelling a path outside it is
            # resolved first rather than compared as text.
            real = os.path.realpath(req.path)
            if not real.startswith(allow_prefix):
                raise HTTPException(
                    status_code=403,
                    detail=f"path must be under {allow_prefix}; use 'video_b64' "
                           "to send a clip that does not live on this box.",
                )
            if not os.path.isfile(real):
                raise HTTPException(status_code=400, detail=f"not a file: {req.path}")
            with open(real, "rb") as fh:
                data = fh.read()
            source = real

        global _inflight
        with _inflight_lock:
            _inflight += 1
            peak_inflight = _inflight
        try:
            embeds, grid, ts, fps, n, seconds, metadata = encode(
                tower, info, video_processor, data, req.num_frames,
                device, dtype,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("encode failed for %s", source)
            raise HTTPException(
                status_code=400, detail=f"{type(exc).__name__}: {exc}") from exc
        finally:
            with _inflight_lock:
                peak_inflight = max(peak_inflight, _inflight)
                _inflight -= 1

        # Shaped exactly as the receiver's `video_embeds` content part expects,
        # so the caller forwards these three values and adds nothing.
        return {
            "video_embeds": b64_tensor(embeds),
            "video_grid_thw": b64_tensor(grid),
            "timestamps": ts,
            "meta": {
                "shape": list(embeds.shape),
                "dtype": str(embeds.dtype),
                "sha256": tensor_sha256(embeds),
                "bytes_raw": embeds.numel() * embeds.element_size(),
                "deepstack_levels": levels,
                "grid_thw": grid.tolist(),
                "frames_sampled": n,
                "source_fps": fps,
                "encode_seconds": round(seconds, 4),
                # encode_seconds is only a per-clip cost when this is 1. Above
                # that it includes contention with the other encodes in flight.
                "concurrent_encodes": peak_inflight,
                "source": source,
                # THE SOLE WITNESS TO A CLIP SWAP. Every f8 clip in this project
                # has the same shape -- 960x540, 8 frames, grid [[4,34,60]],
                # 2072 video tokens -- so sending clip B while believing it is
                # clip A passes every dimension check, every grid check, the
                # token count and all eight validator conditions, and produces a
                # normal-looking row that attributes one clip's cost to another.
                # Nothing else in this response can catch that. A caller
                # comparing per-clip numbers must check this field per request,
                # not once. (gx10-1, task 53 Part F, 2026-09-20.)
                "source_sha256": hashlib.sha256(data).hexdigest(),
                "video_backend": metadata.get("video_backend"),
                "total_num_frames": metadata.get("total_num_frames"),
                "frames_indices": metadata.get("frames_indices"),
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
    ap.add_argument("--allow-path-prefix", default="/var/tmp/t50-render/clips",
                    help="the only directory `path` may name; anything else is a "
                         "403. Callers elsewhere should send `video_b64`.")
    args = ap.parse_args()

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    dtype = getattr(torch, args.dtype)

    with vllm_config_context():
        init_distributed(args.device)
        t0 = time.monotonic()
        tower, hf_config = load_tower(args.model, args.device, dtype)
        logger.info("tower ready in %.1f s", time.monotonic() - t0)

        from transformers import AutoVideoProcessor

        video_processor = AutoVideoProcessor.from_pretrained(args.model)
        info = TimestampInfo(video_processor)

        import uvicorn

        uvicorn.run(
            build_app(tower, hf_config, info, video_processor, args.device, dtype,
                      os.path.realpath(args.allow_path_prefix)),
            host=args.host,
            port=args.port,
            log_level="info",
        )


if __name__ == "__main__":
    main()
