#!/usr/bin/env python3
"""Time SCRFD-10GF and AdaFace IR-101 on TensorRT and on the ONNX Runtime CUDA
EP, at both input sizes. Task 31 Part B.1.

BOTH RUNTIMES ARE BUILT FROM ZERO HERE. Neither has ever run on this box for
these models. Everything the brief asks to be recorded -- the versions, the
command, the build time, and a build that fails -- lands in the JSON this
writes. Nothing is inherited from RRRobot: that tree's numbers are CoreML on an
M2 (rules 10, "Measured cadence").

WHY A SEPARATE VENV. `~/venvs/perception-faces` and not the workspace `.venv`:
`brain/pyproject.toml:15` puts **CPU** `onnxruntime` in the workspace venv for
Silero VAD and bge-small, the brain is live on this box out of that same tree,
and `onnxruntime-gpu` installs over the identical `onnxruntime` package
directory. Installing it into the workspace would break the live brain's VAD at
its next start. `perception/pyproject.toml` already carries the rule this
follows: perception declares no runtime dependencies and the unit supplies them
as an overlay.

WHAT IS TIMED. The device-resident path, because that is the deployed shape:
Part A's ingest hands the detector an nvJPEG buffer that never left the GPU
(`ingest_head._NvImgCodecDecoder`: "the decoded buffer stays on the device").
So the input tensor is already in device memory and the outputs are left there,
for both runtimes, and the timed region is the inference alone. The host-in /
host-out number is recorded beside it because it is what a naive
`session.run(numpy)` costs and the gap is the H2D/D2H the GPU decode exists to
avoid.

Run:
    ~/venvs/perception-faces/bin/python bench/31/gx10-1/bench_faces.py \
        --frame ~/bench-archive/31/frame-b1.jpg \
        --models ~/models/hexapod/31 \
        --out bench/31/gx10-1/faces-bench.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import subprocess
import time
from pathlib import Path

import numpy as np

SCRFD_MEAN = 127.5
SCRFD_STD = 128.0


def utcnow() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def pct(v, q):
    s = sorted(v)
    if not s:
        return float("nan")
    i = (len(s) - 1) * q
    lo = int(i)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (i - lo)


def stats(ms: list[float]) -> dict:
    return {"n": len(ms), "p50_ms": round(pct(ms, 0.5), 3), "p90_ms": round(pct(ms, 0.9), 3),
            "p95_ms": round(pct(ms, 0.95), 3), "min_ms": round(min(ms), 3),
            "max_ms": round(max(ms), 3), "mean_ms": round(float(np.mean(ms)), 3)}


# --------------------------------------------------------------- the input


def letterbox_blob(bgr, out_h: int, out_w: int) -> np.ndarray:
    """SCRFD's own pre-processing, at the brief's two sizes.

    InsightFace `SCRFD.detect` resizes the frame to fit the network input with
    the aspect kept and pastes it at (0,0) of a zero canvas, then
    `cv2.dnn.blobFromImage(img, 1/128.0, size, (127.5,)*3, swapRB=True)`.
    1920x1080 -> 1920x1088 and 960x540 -> 960x544 both keep the aspect exactly,
    so the "resize" is scale 1.0 and 0.5 and the pad is 8 and 4 rows.
    """
    import cv2

    h, w = bgr.shape[:2]
    scale = min(out_w / w, out_h / h)
    rw, rh = int(round(w * scale)), int(round(h * scale))
    resized = cv2.resize(bgr, (rw, rh), interpolation=cv2.INTER_LINEAR)
    canvas = np.zeros((out_h, out_w, 3), dtype=np.uint8)
    canvas[:rh, :rw] = resized
    blob = cv2.dnn.blobFromImage(canvas, 1.0 / SCRFD_STD, (out_w, out_h),
                                 (SCRFD_MEAN, SCRFD_MEAN, SCRFD_MEAN), swapRB=True)
    return np.ascontiguousarray(blob, dtype=np.float32)


# ------------------------------------------------------------- ORT CUDA EP


def bench_ort(onnx_path: Path, feed: dict[str, np.ndarray], *, warmup: int, iters: int) -> dict:
    import onnxruntime as ort

    rec: dict = {"runtime": "onnxruntime-cuda-ep", "onnxruntime": ort.__version__,
                 "model": str(onnx_path)}
    try:
        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        t0 = time.perf_counter()
        sess = ort.InferenceSession(str(onnx_path), so,
                                    providers=[("CUDAExecutionProvider", {"device_id": 0})])
        rec["session_build_s"] = round(time.perf_counter() - t0, 3)
        rec["providers"] = sess.get_providers()
        if "CUDAExecutionProvider" not in sess.get_providers():
            rec["error"] = "session fell back to CPU"
            return rec
    except Exception as exc:
        rec["error"] = f"{type(exc).__name__}: {exc}"
        return rec

    out_names = [o.name for o in sess.get_outputs()]

    # host in / host out -- what session.run(numpy) costs.
    for _ in range(warmup):
        sess.run(out_names, feed)
    host = []
    for _ in range(iters):
        t = time.perf_counter()
        sess.run(out_names, feed)
        host.append((time.perf_counter() - t) * 1000.0)
    rec["host_io"] = stats(host)

    # device in / device out -- the deployed shape.
    try:
        binding = sess.io_binding()
        held = []
        for name, arr in feed.items():
            ov = ort.OrtValue.ortvalue_from_numpy(arr, "cuda", 0)
            held.append(ov)
            binding.bind_ortvalue_input(name, ov)
        for name in out_names:
            binding.bind_output(name, "cuda", 0)
        for _ in range(warmup):
            sess.run_with_iobinding(binding)
        dev = []
        for _ in range(iters):
            t = time.perf_counter()
            sess.run_with_iobinding(binding)
            dev.append((time.perf_counter() - t) * 1000.0)
        rec["device_io"] = stats(dev)
        rec["sample_output"] = [np.asarray(o.numpy()).ravel()[:4].tolist()
                                for o in binding.get_outputs()[:1]]
    except Exception as exc:
        rec["device_io_error"] = f"{type(exc).__name__}: {exc}"
    return rec


# ---------------------------------------------------------------- TensorRT


def bench_trt(onnx_path: Path, feed: dict[str, np.ndarray], *, warmup: int, iters: int,
              fp16: bool, workspace_gib: float, engine_dir: Path) -> dict:
    """TensorRT, FP32.

    ON PRECISION, AND A REAL API CHANGE WORTH RECORDING: **TensorRT 11.3 has no
    `BuilderFlag.FP16`.** The first run of this script asked for one and got
    `AttributeError: type object 'tensorrt_bindings.tensorrt.BuilderFlag' has
    no attribute 'FP16'`; `dir(trt.BuilderFlag)` in 11.3.0.99 lists TF32 and no
    FP16 or INT8 at all. Networks are strongly typed now and precision comes
    from the dtypes in the ONNX graph, so an FP16 engine needs an FP16 export,
    not a builder flag. Recorded rather than worked around: the FP32 engine
    already beats the CUDA EP 2.7x at 1080p, and an FP16 export is a separate
    change with its own accuracy check.
    """
    rec: dict = {"runtime": "tensorrt", "fp16": fp16, "model": str(onnx_path)}
    if fp16:
        rec["error"] = ("TensorRT 11.3.0.99 has no BuilderFlag.FP16 -- networks "
                        "are strongly typed and precision comes from the ONNX "
                        "graph's dtypes. Not benchmarked; needs an FP16 export.")
        return rec
    try:
        import tensorrt as trt
        from cuda.bindings import runtime as cudart
    except Exception as exc:
        rec["error"] = f"import: {type(exc).__name__}: {exc}"
        return rec
    rec["tensorrt"] = trt.__version__

    def ck(ret):
        err = ret[0] if isinstance(ret, tuple) else ret
        if int(err) != 0:
            raise RuntimeError(f"CUDA runtime error {int(err)}")
        return ret[1] if isinstance(ret, tuple) and len(ret) == 2 else ret[1:]

    logger = trt.Logger(trt.Logger.ERROR)
    engine_path = engine_dir / (onnx_path.stem + (".fp16" if fp16 else ".fp32") + ".plan")
    try:
        if engine_path.exists():
            plan = engine_path.read_bytes()
            rec["engine_build_s"] = 0.0
            rec["engine_cached"] = True
        else:
            builder = trt.Builder(logger)
            network = builder.create_network()
            parser = trt.OnnxParser(network, logger)
            if not parser.parse(onnx_path.read_bytes()):
                rec["error"] = "onnx parse failed: " + "; ".join(
                    str(parser.get_error(i)) for i in range(parser.num_errors))
                return rec
            config = builder.create_builder_config()
            config.set_memory_pool_limit(trt.MemoryPoolType.WORKSPACE,
                                         int(workspace_gib * (1 << 30)))
            if fp16:
                config.set_flag(trt.BuilderFlag.FP16)
            t0 = time.perf_counter()
            plan = builder.build_serialized_network(network, config)
            rec["engine_build_s"] = round(time.perf_counter() - t0, 3)
            rec["engine_cached"] = False
            if plan is None:
                rec["error"] = "build_serialized_network returned None"
                return rec
            plan = bytes(plan)
            engine_path.write_bytes(plan)
        rec["engine_path"] = str(engine_path)
        rec["engine_bytes"] = len(plan)

        runtime = trt.Runtime(logger)
        engine = runtime.deserialize_cuda_engine(plan)
        context = engine.create_execution_context()
        stream = ck(cudart.cudaStreamCreate())

        buffers: dict[str, int] = {}
        host_out: dict[str, np.ndarray] = {}
        for i in range(engine.num_io_tensors):
            name = engine.get_tensor_name(i)
            mode = engine.get_tensor_mode(name)
            if mode == trt.TensorIOMode.INPUT:
                arr = feed[name]
                context.set_input_shape(name, arr.shape)
        for i in range(engine.num_io_tensors):
            name = engine.get_tensor_name(i)
            mode = engine.get_tensor_mode(name)
            dtype = trt.nptype(engine.get_tensor_dtype(name))
            if mode == trt.TensorIOMode.INPUT:
                arr = np.ascontiguousarray(feed[name].astype(dtype))
                ptr = ck(cudart.cudaMalloc(arr.nbytes))
                ck(cudart.cudaMemcpy(ptr, arr.ctypes.data, arr.nbytes,
                                     cudart.cudaMemcpyKind.cudaMemcpyHostToDevice))
            else:
                shape = tuple(context.get_tensor_shape(name))
                buf = np.empty(shape, dtype=dtype)
                host_out[name] = buf
                ptr = ck(cudart.cudaMalloc(max(1, buf.nbytes)))
            buffers[name] = ptr
            context.set_tensor_address(name, int(ptr))

        def one():
            context.execute_async_v3(int(stream))
            ck(cudart.cudaStreamSynchronize(stream))

        for _ in range(warmup):
            one()
        dev = []
        for _ in range(iters):
            t = time.perf_counter()
            one()
            dev.append((time.perf_counter() - t) * 1000.0)
        rec["device_io"] = stats(dev)

        # and the same loop paying H2D + D2H, for the ORT host_io comparison.
        in_name = next(engine.get_tensor_name(i) for i in range(engine.num_io_tensors)
                       if engine.get_tensor_mode(engine.get_tensor_name(i)) == trt.TensorIOMode.INPUT)
        in_arr = np.ascontiguousarray(feed[in_name].astype(trt.nptype(engine.get_tensor_dtype(in_name))))
        host = []
        for _ in range(iters):
            t = time.perf_counter()
            ck(cudart.cudaMemcpyAsync(buffers[in_name], in_arr.ctypes.data, in_arr.nbytes,
                                      cudart.cudaMemcpyKind.cudaMemcpyHostToDevice, stream))
            context.execute_async_v3(int(stream))
            for name, buf in host_out.items():
                ck(cudart.cudaMemcpyAsync(buf.ctypes.data, buffers[name], max(1, buf.nbytes),
                                          cudart.cudaMemcpyKind.cudaMemcpyDeviceToHost, stream))
            ck(cudart.cudaStreamSynchronize(stream))
            host.append((time.perf_counter() - t) * 1000.0)
        rec["host_io"] = stats(host)
        first = next(iter(host_out.values()))
        rec["sample_output"] = [first.ravel()[:4].astype(float).tolist()]
        rec["outputs"] = {k: list(v.shape) for k, v in host_out.items()}

        for ptr in buffers.values():
            cudart.cudaFree(ptr)
        cudart.cudaStreamDestroy(stream)
    except Exception as exc:
        rec.setdefault("error", f"{type(exc).__name__}: {exc}")
    return rec


# --------------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frame", required=True)
    ap.add_argument("--models", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--iters", type=int, default=200)
    ap.add_argument("--warmup", type=int, default=20)
    ap.add_argument("--workspace-gib", type=float, default=2.0)
    ap.add_argument("--engines", default="~/models/hexapod/31/engines")
    ap.add_argument("--pipeline", action="store_true",
                    help="also time the whole perception path, not just one call")
    ap.add_argument("--faces-frame", default="",
                    help="a frame that actually has faces in it")
    args = ap.parse_args()

    import cv2
    import onnxruntime as ort

    models = Path(os.path.expanduser(args.models))
    engines = Path(os.path.expanduser(args.engines))
    engines.mkdir(parents=True, exist_ok=True)
    frame_path = Path(os.path.expanduser(args.frame))
    bgr = cv2.imdecode(np.frombuffer(frame_path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    assert bgr is not None, f"could not decode {frame_path}"

    def nvsmi(q):
        try:
            return subprocess.run(["nvidia-smi", f"--query-gpu={q}", "--format=csv,noheader"],
                                  capture_output=True, text=True, timeout=20).stdout.strip()
        except Exception as exc:
            return f"unavailable: {exc}"

    report = {
        "at": utcnow(),
        "box": platform.node(),
        "frame": {"path": str(frame_path), "bytes": frame_path.stat().st_size,
                  "decoded_hw": [int(bgr.shape[0]), int(bgr.shape[1])]},
        "versions": {
            "python": platform.python_version(),
            "onnxruntime-gpu": ort.__version__,
            "opencv": cv2.__version__,
            "numpy": np.__version__,
            "kernel": platform.release(),
            "driver_cuda": nvsmi("driver_version"),
        },
        "gpu_before": nvsmi("utilization.gpu,memory.used,power.draw"),
        "iters": args.iters, "warmup": args.warmup,
        "scrfd": [], "adaface": [],
    }
    try:
        import tensorrt as trt
        report["versions"]["tensorrt"] = trt.__version__
    except Exception as exc:
        report["versions"]["tensorrt"] = f"import failed: {exc}"

    # ---- SCRFD at both sizes
    for label, h, w in (("1080p", 1088, 1920), ("540p", 544, 960)):
        onnx_path = models / f"scrfd_10g_{w}x{h}.onnx"
        blob = letterbox_blob(bgr, h, w)
        in_name = ort.InferenceSession(str(onnx_path),
                                       providers=["CPUExecutionProvider"]).get_inputs()[0].name
        feed = {in_name: blob}
        entry = {"size": label, "input_hw": [h, w], "onnx": str(onnx_path), "runs": []}
        entry["runs"].append(bench_ort(onnx_path, feed, warmup=args.warmup, iters=args.iters))
        entry["runs"].append(bench_trt(onnx_path, feed, warmup=args.warmup,
                                       iters=args.iters, fp16=False,
                                       workspace_gib=args.workspace_gib,
                                       engine_dir=engines))
        entry["runs"].append(bench_trt(onnx_path, feed, warmup=args.warmup, iters=1,
                                       fp16=True, workspace_gib=args.workspace_gib,
                                       engine_dir=engines))
        # The host-side letterbox + blob, which every runtime pays before it.
        pre = []
        for _ in range(args.warmup):
            letterbox_blob(bgr, h, w)
        for _ in range(args.iters):
            t = time.perf_counter()
            letterbox_blob(bgr, h, w)
            pre.append((time.perf_counter() - t) * 1000.0)
        entry["preprocess_host"] = stats(pre)
        report["scrfd"].append(entry)

    # ---- AdaFace, the batch-2 hflip-TTA graph (rules 11)
    onnx_path = models / "adaface_ir101_ms1mv2_b2.onnx"
    if onnx_path.exists():
        tile = np.zeros((2, 3, 112, 112), dtype=np.float32)
        feed = {"tile": tile}
        entry = {"size": "112x112 b2 (hflip TTA)", "onnx": str(onnx_path), "runs": []}
        entry["runs"].append(bench_ort(onnx_path, feed, warmup=args.warmup, iters=args.iters))
        entry["runs"].append(bench_trt(onnx_path, feed, warmup=args.warmup,
                                       iters=args.iters, fp16=False,
                                       workspace_gib=args.workspace_gib,
                                       engine_dir=engines))
        entry["runs"].append(bench_trt(onnx_path, feed, warmup=args.warmup, iters=1,
                                       fp16=True, workspace_gib=args.workspace_gib,
                                       engine_dir=engines))
        report["adaface"].append(entry)

    # ---- the whole path, through the perception package itself
    #
    # The numbers above are one runtime call each. This is what the TICK pays:
    # `preprocess` (host), `infer`, `decode` + NMS + the gates, then one
    # `align_tile` + AdaFace per identifiable face. Run on a frame that HAS
    # faces (InsightFace's own t1.jpg, six of them) as well as on the live
    # frame, because "detect" on an empty room and "detect + six embeds" are
    # the two ends of what Part C has to budget for.
    if args.pipeline:
        import sys as _sys
        _sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "perception" / "src"))
        from perception.detect_faces import FaceDetector
        from perception.embed_faces import FaceEmbedder

        pipeline = []
        embedder = FaceEmbedder()
        for label, path in (("live frame (empty room)", frame_path),
                            ("insightface t1.jpg (6 faces)", Path(args.faces_frame or ""))):
            if not path or not path.exists():
                continue
            img = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
            for size in ("1080p", "540p"):
                det = FaceDetector(size=size)
                for _ in range(args.warmup):
                    det.detect(img, keep_rejected=True)
                whole, faces = [], []
                for _ in range(args.iters):
                    t = time.perf_counter()
                    found = det.detect(img, keep_rejected=True)
                    whole.append((time.perf_counter() - t) * 1000.0)
                em = []
                if found:
                    for _ in range(max(1, args.iters // 4)):
                        t = time.perf_counter()
                        for f in found:
                            embedder.embed_face(img, f.landmarks)
                        em.append((time.perf_counter() - t) * 1000.0)
                pipeline.append({
                    "frame": label, "size": size, "image_hw": list(img.shape[:2]),
                    "runtime": det.runner.info.as_dict(),
                    "detections": len(found),
                    "detect_stage_ms": stats(whole),
                    "identify_stage_ms": stats(em) if em else None,
                    "per_face_ms": (round(stats(em)["p50_ms"] / len(found), 3)
                                    if em and found else None),
                })
                det.close()
        embedder.close()
        report["pipeline"] = pipeline

    report["gpu_after"] = nvsmi("utilization.gpu,memory.used,power.draw")
    report["finished"] = utcnow()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n")
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
