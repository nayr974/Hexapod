"""The runtime seam: TensorRT first, the ONNX Runtime CUDA EP behind it.

Task 31 Part B.1: "run on **TensorRT** and on the **CUDA EP**, **both from
zero** ... Time **both** ... **Keep the faster and record the other**".

WHICH WON, MEASURED ON THIS BOX. `bench/31/gx10-1/bench_faces.py`, 2026-09-12,
100 iterations after 10 warm-up, device-resident input and output, GB10 idle:

    SCRFD-10GF  1920x1088   CUDA EP 26.98 ms p50   TensorRT  9.86 ms p50
    SCRFD-10GF   960x544    CUDA EP  6.11 ms p50   TensorRT  3.09 ms p50
    AdaFace IR-101 b2       CUDA EP  6.90 ms p50   TensorRT  5.73 ms p50

TensorRT is faster at every size and for both models, so TensorRT is kept and
the CUDA EP is the recorded runner-up -- and it stays in the code as the
fallback, because a `.plan` is tied to this driver, this TensorRT version and
this GPU architecture, and the second box (Part C.4) will build its own.
Versions and the full tables are in `docs/results/31-head-perception-slice-1.md`.

NO ENGINE IS EVER BUILT INSIDE THE TICK. A TensorRT build of SCRFD at 1080p took
12.4 s on this box; paying that on the first tick would put 12 s into Part C's
p95 and max columns and stall the loop while the brain is live. `TensorRTRunner`
loads a serialized plan and nothing else. Building is an explicit, offline step
(`build_engine`, which `bench/31/gx10-1/bench_faces.py` calls); a missing plan is
a recorded miss that falls through to the CUDA EP, exactly as
`ingest_head.probe_decoders` treats a missing decoder binding.

NOTHING HERE IS A DEPENDENCY OF THE PACKAGE. `perception/pyproject.toml` declares
no runtime dependencies on purpose -- the workspace `.venv` is the live brain's,
and `brain/pyproject.toml:15` already puts **CPU** `onnxruntime` in it for Silero
VAD and bge-small. `onnxruntime-gpu` installs over that same package directory,
so putting it in the workspace would break the live brain's VAD at its next
start. Every import here is inside a function, the unit supplies the wheels as a
`uv run --with` overlay, and a box with neither runtime still imports this
module and says which attempts failed.

THE INPUT IS HOST MEMORY TODAY, AND THAT IS A RECORDED COST, NOT AN OVERSIGHT.
Part A's nvJPEG decode leaves the frame on the device, but the letterbox and the
mean/scale in `detect_faces.preprocess` are OpenCV on the host, so the frame
comes back across the bus before inference and the result goes back. The gap the
bench measured between device-resident and host-in/host-out is 0.9 ms at 1080p
(9.86 -> 10.77 TensorRT) and 0.2 ms at 540p. Closing it needs a device-side
resize (CV-CUDA or cupy), which is a dependency decision and a later slice's.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

log = logging.getLogger(__name__)

#: Where exported models and built engines live. NOT under `bench/`: CLAUDE.md,
#: "No file over 5 MB goes under `bench/`" -- SCRFD's ONNX is 17 MB and
#: AdaFace's is 249 MB. `bench/31/gx10-1/` keeps the scripts and the tables and
#: the results file records each path with its sha256.
DEFAULT_MODEL_DIR = os.environ.get(
    "PERCEPTION_MODEL_DIR", os.path.expanduser("~/models/hexapod/31"))

#: Set to build a TensorRT engine on the spot when the plan is missing. OFF by
#: default; see the module docstring. The bench script sets it.
BUILD_ENV = "PERCEPTION_TRT_BUILD"

#: TensorRT's workspace pool. 2 GiB is well clear of what these two graphs need
#: and well clear of the 85 GiB Tier A's engine holds on this box.
DEFAULT_WORKSPACE_GIB = 2.0


@dataclass(frozen=True)
class RunnerInfo:
    """Which runtime built, and what it is. Recorded, never guessed."""

    name: str        # "tensorrt" | "cuda-ep" | "cpu-ep"
    device: str      # "gpu" | "cpu"
    version: str
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "device": self.device,
                "version": self.version, "detail": self.detail}


class Runner(Protocol):
    info: RunnerInfo
    output_names: list[str]

    def run(self, feed: dict[str, Any]) -> list[Any]: ...

    def close(self) -> None: ...


# --------------------------------------------------------------- TensorRT


def engine_path_for(onnx_path: str | Path) -> Path:
    """The plan that belongs to one ONNX graph. One file, beside it."""
    p = Path(onnx_path)
    return p.with_suffix(".plan")


def build_engine(onnx_path: str | Path, *, workspace_gib: float = DEFAULT_WORKSPACE_GIB,
                 out: str | Path | None = None) -> Path:
    """Parse an ONNX graph and serialize a TensorRT engine beside it.

    OFFLINE ONLY. Called by `bench/31/gx10-1/bench_faces.py` and by a deploy
    step, never by the tick.

    On precision: TensorRT 11.3 has **no `BuilderFlag.FP16`** -- the flag was
    removed when networks became strongly typed, and precision now comes from
    the dtypes in the ONNX graph itself. So this builds exactly what the graph
    says, which for both of ours is FP32, and an FP16 engine would need an FP16
    export. That is recorded in the results file rather than worked around; the
    FP32 engine already beats the CUDA EP by 2.7x at 1080p.
    """
    import tensorrt as trt

    onnx_path = Path(onnx_path)
    out = Path(out) if out is not None else engine_path_for(onnx_path)
    logger = trt.Logger(trt.Logger.ERROR)
    builder = trt.Builder(logger)
    network = builder.create_network()
    parser = trt.OnnxParser(network, logger)
    if not parser.parse(onnx_path.read_bytes()):
        errors = "; ".join(str(parser.get_error(i)) for i in range(parser.num_errors))
        raise RuntimeError(f"TensorRT could not parse {onnx_path}: {errors}")
    config = builder.create_builder_config()
    config.set_memory_pool_limit(trt.MemoryPoolType.WORKSPACE, int(workspace_gib * (1 << 30)))
    plan = builder.build_serialized_network(network, config)
    if plan is None:
        raise RuntimeError(f"TensorRT build returned no engine for {onnx_path}")
    out.write_bytes(bytes(plan))
    return out


class TensorRTRunner:
    """A serialized plan, device buffers allocated once, `execute_async_v3`.

    Buffers are allocated at construction and reused for the life of the runner,
    because the shapes are fixed by the plan: allocating per call would put a
    `cudaMalloc` in the tick for no reason.
    """

    def __init__(self, onnx_path: str | Path, *, plan_path: str | Path | None = None,
                 workspace_gib: float = DEFAULT_WORKSPACE_GIB) -> None:
        import numpy as np
        import tensorrt as trt
        from cuda.bindings import runtime as cudart

        self._np = np
        self._trt = trt
        self._cudart = cudart

        onnx_path = Path(onnx_path)
        plan = Path(plan_path) if plan_path is not None else engine_path_for(onnx_path)
        built = False
        if not plan.exists():
            if os.environ.get(BUILD_ENV, "").strip() not in ("", "0", "false", "no"):
                plan = build_engine(onnx_path, workspace_gib=workspace_gib, out=plan)
                built = True
            else:
                raise FileNotFoundError(
                    f"no TensorRT engine at {plan}. Engines are built offline "
                    f"(perception.onnx_runtimes.build_engine, or "
                    f"{BUILD_ENV}=1); the tick never builds one."
                )

        logger = trt.Logger(trt.Logger.ERROR)
        self._runtime = trt.Runtime(logger)
        self._engine = self._runtime.deserialize_cuda_engine(plan.read_bytes())
        if self._engine is None:
            raise RuntimeError(f"TensorRT could not deserialize {plan} (built for "
                               "another GPU, driver or TensorRT version?)")
        self._context = self._engine.create_execution_context()
        err, self._stream = cudart.cudaStreamCreate()
        self._check(err)

        self._inputs: dict[str, Any] = {}
        self._outputs: dict[str, Any] = {}
        self._ptrs: dict[str, int] = {}
        for i in range(self._engine.num_io_tensors):
            name = self._engine.get_tensor_name(i)
            dtype = trt.nptype(self._engine.get_tensor_dtype(name))
            shape = tuple(self._engine.get_tensor_shape(name))
            if self._engine.get_tensor_mode(name) == trt.TensorIOMode.INPUT:
                self._context.set_input_shape(name, shape)
        for i in range(self._engine.num_io_tensors):
            name = self._engine.get_tensor_name(i)
            dtype = trt.nptype(self._engine.get_tensor_dtype(name))
            is_input = self._engine.get_tensor_mode(name) == trt.TensorIOMode.INPUT
            shape = tuple(self._context.get_tensor_shape(name))
            host = np.empty(shape, dtype=dtype)
            err, ptr = cudart.cudaMalloc(max(1, host.nbytes))
            self._check(err)
            self._ptrs[name] = int(ptr)
            self._context.set_tensor_address(name, int(ptr))
            (self._inputs if is_input else self._outputs)[name] = host

        self.output_names = list(self._outputs)
        self.input_names = list(self._inputs)
        self.info = RunnerInfo(
            name="tensorrt", device="gpu", version=trt.__version__,
            detail=f"plan {plan.name}, {plan.stat().st_size} B"
                   + (" (built now)" if built else " (prebuilt)"),
        )

    def _check(self, err) -> None:
        if int(err) != 0:
            raise RuntimeError(f"CUDA runtime error {int(err)}")

    def run(self, feed: dict[str, Any]) -> list[Any]:
        cudart = self._cudart
        np = self._np
        for name, host in self._inputs.items():
            arr = np.ascontiguousarray(feed[name], dtype=host.dtype)
            if arr.shape != host.shape:
                raise ValueError(f"{name}: engine wants {host.shape}, got {arr.shape}")
            self._check(cudart.cudaMemcpyAsync(
                self._ptrs[name], arr.ctypes.data, arr.nbytes,
                cudart.cudaMemcpyKind.cudaMemcpyHostToDevice, self._stream)[0])
        self._context.execute_async_v3(int(self._stream))
        for name, host in self._outputs.items():
            self._check(cudart.cudaMemcpyAsync(
                host.ctypes.data, self._ptrs[name], max(1, host.nbytes),
                cudart.cudaMemcpyKind.cudaMemcpyDeviceToHost, self._stream)[0])
        self._check(cudart.cudaStreamSynchronize(self._stream)[0])
        return [self._outputs[n].copy() for n in self.output_names]

    def close(self) -> None:
        for ptr in self._ptrs.values():
            self._cudart.cudaFree(ptr)
        self._ptrs.clear()
        if getattr(self, "_stream", None) is not None:
            self._cudart.cudaStreamDestroy(self._stream)
            self._stream = None


# ------------------------------------------------------------- ONNX Runtime


class OrtRunner:
    """`onnxruntime` on the CUDA EP, or on the CPU EP when asked.

    Kept even though TensorRT won: a plan does not travel between boxes or
    survive a driver change, and Part C.4's second arm on gx10-2 needs a runtime
    that runs from the ONNX alone.
    """

    def __init__(self, onnx_path: str | Path, *, provider: str = "cuda") -> None:
        from perception.ort_quiet import load_onnxruntime

        ort = load_onnxruntime()  # 857: its telemetry off, set before the import

        providers = ([("CUDAExecutionProvider", {"device_id": 0}), "CPUExecutionProvider"]
                     if provider == "cuda" else ["CPUExecutionProvider"])
        options = ort.SessionOptions()
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._sess = ort.InferenceSession(str(onnx_path), options, providers=providers)
        active = self._sess.get_providers()
        if provider == "cuda" and "CUDAExecutionProvider" not in active:
            raise RuntimeError(f"CUDA EP did not load (providers: {active}); "
                               "onnxruntime-gpu needs libcudnn.so on the loader path")
        self.output_names = [o.name for o in self._sess.get_outputs()]
        self.input_names = [i.name for i in self._sess.get_inputs()]
        name = "cuda-ep" if provider == "cuda" else "cpu-ep"
        self.info = RunnerInfo(
            name=name, device="gpu" if provider == "cuda" else "cpu",
            version=ort.__version__, detail=", ".join(active),
        )

    def run(self, feed: dict[str, Any]) -> list[Any]:
        return self._sess.run(self.output_names, feed)

    def close(self) -> None:
        self._sess = None


# ---------------------------------------------------------------- the probe

#: Tried in this order, and the order IS the measurement: TensorRT beat the
#: CUDA EP at every size on this box (see the module docstring).
#: `PERCEPTION_FACE_RUNTIME` forces one.
RUNTIME_ORDER = ("tensorrt", "cuda", "cpu")


def build_runner(onnx_path: str | Path, *, prefer: str = "auto",
                 plan_path: str | Path | None = None) -> tuple[Runner, list[str]]:
    """The first runtime that builds, and the log of everything tried.

    Same shape as `ingest_head.probe_decoders`, and for the same reason: "no
    runtime built" is a result the brief asks to be recorded with what was
    tried, not a crash and not a silence.
    """
    prefer = (prefer or "auto").strip().lower()
    if prefer == "auto":
        prefer = os.environ.get("PERCEPTION_FACE_RUNTIME", "auto").strip().lower() or "auto"
    tried: list[str] = []
    for name in RUNTIME_ORDER:
        if prefer not in ("auto", name):
            continue
        try:
            if name == "tensorrt":
                runner: Runner = TensorRTRunner(onnx_path, plan_path=plan_path)
            else:
                runner = OrtRunner(onnx_path, provider=name)
        except Exception as exc:  # noqa: BLE001 -- a runtime that will not build IS the record
            tried.append(f"{name}: {type(exc).__name__}: {exc}")
            continue
        tried.append(f"{name}: ok ({runner.info.version})")
        return runner, tried
    raise RuntimeError("no inference runtime built for "
                       f"{onnx_path}: " + "; ".join(tried))


__all__ = [
    "BUILD_ENV", "DEFAULT_MODEL_DIR", "DEFAULT_WORKSPACE_GIB", "RUNTIME_ORDER",
    "OrtRunner", "Runner", "RunnerInfo", "TensorRTRunner", "build_engine",
    "build_runner", "engine_path_for",
]
