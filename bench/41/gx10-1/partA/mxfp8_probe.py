# Task 41 Part A.4 -- synthetic MXFP8 probe against the installed vLLM in
# image qwen38-flash-dgx. CPU only, no GPU, no model, no weights.
# Run:  docker run --rm --entrypoint /bin/bash qwen38-flash-dgx:latest \
#         -c 'python3 /probe/mxfp8_probe.py'
import json, sys, traceback
import torch

def head(t): print("\n=== " + t + " ===", flush=True)

head("0. versions")
import importlib.metadata as md
print("vllm      ", md.version("vllm"))
print("torch     ", torch.__version__, "| torch.version.cuda", torch.version.cuda)
for p in ("flashinfer-python", "humming-kernels", "triton", "transformers"):
    try: print(f"{p:18s}", md.version(p))
    except Exception as e: print(f"{p:18s} NOT INSTALLED")

head("1. quantization registry: is MXFP8 / MIXED_PRECISION registered?")
from vllm.model_executor.layers.quantization import (
    QuantizationMethods, get_quantization_config)
import typing
print("registered methods containing 'modelopt':",
      [m for m in typing.get_args(QuantizationMethods) if "modelopt" in m])
for name in ("modelopt_mxfp8", "modelopt_mixed"):
    cls = get_quantization_config(name)
    print(f"  {name:16s} -> {cls.__module__}.{cls.__qualname__}"
          f"  min_capability={cls.get_min_capability()}")

head("2. QUANT_ALGOS table in modelopt.py")
from vllm.model_executor.layers.quantization import modelopt as mo
print(mo.QUANT_ALGOS)
from vllm.model_executor.layers.quantization.utils.mxfp8_utils import (
    MXFP8_BLOCK_SIZE, MXFP8_SCALE_DTYPE, MXFP8_VALUE_DTYPE,
    mxfp8_e4m3_quantize, dequant_mxfp8_to_bf16,
    _mxfp8_e4m3_quantize_torch)
print("MXFP8_VALUE_DTYPE", MXFP8_VALUE_DTYPE,
      "| MXFP8_SCALE_DTYPE", MXFP8_SCALE_DTYPE,
      "| MXFP8_BLOCK_SIZE", MXFP8_BLOCK_SIZE)

head("3. dispatch: a synthetic MIXED_PRECISION hf_quant_config shaped like the "
     "proposed checkpoint (routed experts NVFP4, shared experts / attention / "
     "vision MXFP8)")
hf_quant_cfg = {
    "quant_method": "modelopt",
    "quantization": {
        "quant_algo": "MIXED_PRECISION",
        "kv_cache_quant_algo": None,
        "exclude_modules": ["lm_head"],
        "quantized_layers": {
            "model.layers.0.mlp.experts.gate_proj": {"quant_algo": "NVFP4",
                                                     "group_size": 16},
            "model.layers.0.mlp.shared_experts.gate_proj": {"quant_algo": "MXFP8"},
            "model.layers.0.self_attn.q_proj": {"quant_algo": "MXFP8"},
            "visual.blocks.0.attn.qkv": {"quant_algo": "MXFP8"},
        },
    }
}
MP = mo.ModelOptMixedPrecisionConfig
print("override_quantization_method(...) ->",
      MP.override_quantization_method(hf_quant_cfg, None))
cfg = MP.from_config(hf_quant_cfg)
print("config built:", type(cfg).__name__, "| get_name()", cfg.get_name())
print("  .mxfp8_config ->", type(cfg.mxfp8_config).__name__,
      "| is_checkpoint_mxfp8_serialized =",
      cfg.mxfp8_config.is_checkpoint_mxfp8_serialized)
print("  resolve('model.layers.0.self_attn.q_proj')      ->",
      cfg._resolve_quant_algo("model.layers.0.self_attn.q_proj"))
print("  resolve('model.layers.0.mlp.shared_experts.gate_proj') ->",
      cfg._resolve_quant_algo("model.layers.0.mlp.shared_experts.gate_proj"))
print("  resolve('visual.blocks.0.attn.qkv')            ->",
      cfg._resolve_quant_algo("visual.blocks.0.attn.qkv"))
print("  resolve('model.layers.0.mlp.experts')          ->",
      cfg._resolve_quant_algo("model.layers.0.mlp.experts"))

head("4. kernel selection, with the platform reported as GB10 sm_121")
from vllm.platforms import current_platform
from vllm.platforms.interface import DeviceCapability, PlatformEnum
T = type(current_platform)
print("real platform in this (CPU-only) container:", T.__name__)
T.get_device_capability = classmethod(lambda cls, device_id=0:
                                      DeviceCapability(major=12, minor=1))
T.has_device_capability = classmethod(
    lambda cls, capability, device_id=0:
        DeviceCapability(12, 1).to_int() >= (capability if capability >= 10
                                             else capability * 10))
T.is_cuda = classmethod(lambda cls: True)
T.is_rocm = classmethod(lambda cls: False)
T.is_xpu = classmethod(lambda cls: False)
try: current_platform._enum = PlatformEnum.CUDA
except Exception: T._enum = PlatformEnum.CUDA
print("patched to: capability", current_platform.get_device_capability(),
      "| family(120)?", current_platform.is_device_capability_family(120),
      "| family(100)?", current_platform.is_device_capability_family(100))

from vllm.model_executor.kernels.linear import (
    _POSSIBLE_MXFP8_KERNELS, init_mxfp8_linear_kernel)
print("\ncandidate MXFP8 linear kernels on CUDA, in priority order:")
for k in _POSSIBLE_MXFP8_KERNELS[PlatformEnum.CUDA]:
    try:
        ok, why = k.is_supported()
    except Exception as e:
        ok, why = None, f"raised {type(e).__name__}: {e}"
    print(f"   {k.__name__:36s} is_supported={ok}  {why or ''}")
try:
    sel = init_mxfp8_linear_kernel()
    print("SELECTED ->", type(sel).__name__)
except Exception as e:
    print("init_mxfp8_linear_kernel raised:", type(e).__name__, e)

head("5. a synthetic MXFP8 tensor through the real code path (CPU)")
torch.manual_seed(0)
N, K = 256, 512
w_bf16 = torch.randn(N, K, dtype=torch.bfloat16)
# On CUDA sm>=100 mxfp8_e4m3_quantize dispatches to flashinfer's cute-dsl
# kernel (needs a CUDA tensor); this container has no GPU, so the probe calls
# vLLM's own torch reference path, which is the same maths.
w_q, w_sf = _mxfp8_e4m3_quantize_torch(w_bf16, False)
print(f"quantized weight : {tuple(w_q.shape)} {w_q.dtype}")
print(f"block scales     : {tuple(w_sf.shape)} {w_sf.dtype}"
      f"  (expect [{N}, {K//MXFP8_BLOCK_SIZE}] uint8 E8M0)")
sf = w_sf.view(N, K // MXFP8_BLOCK_SIZE)
uniq = torch.unique(sf).tolist()
print("distinct E8M0 exponents:", len(uniq), "min", min(uniq), "max", max(uniq))
w_deq = dequant_mxfp8_to_bf16(w_q, sf)
err = (w_deq.float() - w_bf16.float()).abs()
rel = err.sum() / w_bf16.float().abs().sum()
print(f"dequant round-trip: max abs err {err.max().item():.5f} | "
      f"mean rel err {rel.item():.5f}")
# power-of-two check: every scale is 2**(e-127)
e = sf.float()
print("scales are powers of two by construction (E8M0):",
      bool(torch.all((e >= 0) & (e <= 255))))

head("6. the same tensor through ModelOptMxFp8LinearMethod.create_weights / "
     "process_weights_after_loading / apply")
import vllm.envs as envs
import vllm.model_executor.parameter as vp
# This container has no GPU, so the GPU-selected kernel (FlashInfer CUTLASS)
# cannot run here: its process_weights_after_loading swizzles the scales with a
# Triton kernel. Disable the three GPU backends so the selection falls to
# EmulationMxfp8LinearKernel, which is pure torch and runs on CPU. This
# exercises ModelOptMxFp8LinearMethod's own create_weights / load / apply, not
# the GB10 GEMM.
envs.VLLM_DISABLED_KERNELS = ["FlashInferCutlassMxfp8LinearKernel",
                              "MarlinMxfp8LinearKernel",
                              "HummingMxfp8LinearKernel"]
# Single-process stand-in for the TP group the parameter classes read.
vp.get_tensor_model_parallel_rank = lambda: 0
vp.get_tensor_model_parallel_world_size = lambda: 1
try:
    method = mo.ModelOptMxFp8LinearMethod(cfg.mxfp8_config)
    print("linear method built, kernel =", type(method.kernel).__name__)
    layer = torch.nn.Module()
    def _wl(param, loaded, **kw): param.data.copy_(loaded)
    method.create_weights(layer, input_size_per_partition=K,
                          output_partition_sizes=[N], input_size=K,
                          output_size=N, params_dtype=torch.bfloat16,
                          weight_loader=_wl)
    print("create_weights ok: weight", tuple(layer.weight.shape), layer.weight.dtype,
          "| weight_scale", tuple(layer.weight_scale.shape), layer.weight_scale.dtype)
    layer.weight.data.copy_(w_q)
    layer.weight_scale.data.copy_(sf)
    method.process_weights_after_loading(layer)
    print("process_weights_after_loading ok: weight now",
          tuple(layer.weight.shape), layer.weight.dtype)
    x = torch.randn(4, K, dtype=torch.bfloat16)
    y = method.apply(layer, x)
    ref = torch.nn.functional.linear(x.float(), w_deq.float())
    d = (y.float() - ref).abs()
    print("apply ok: out", tuple(y.shape), y.dtype,
          f"| max abs diff vs reference dequant-linear {d.max().item():.5f}")
except Exception as e:
    print("FAILED:", type(e).__name__, e)
    traceback.print_exc()

head("7. negative control: the same probe with a bogus algo must NOT dispatch")
bogus = {"quant_method": "modelopt",
         "quantization": {"quant_algo": "NOT_A_REAL_ALGO",
                          "quantized_layers": {"a": {"quant_algo": "MXFP8"}}}}
print("override_quantization_method(bogus) ->",
      MP.override_quantization_method(bogus, None), "(expect None)")
print("MxFp8 override on MIXED_PRECISION-only cfg ->",
      mo.ModelOptMxFp8Config.override_quantization_method(hf_quant_cfg, None),
      "(expect None: 'MXFP8' not in 'MIXED_PRECISION')")
print("\nPROBE COMPLETE")
