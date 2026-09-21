# Why Marlin appeared in the task 58 boot — and why "GB10 lacks FP4" is wrong

Ryan asked: GB10 is Blackwell, it has FP4 tensor cores, so why the Marlin line?

He is right, and **my earlier statement was wrong.** I wrote "GB10 has no native
FP4, so these NVFP4 weights run through Marlin". I had repeated the warning's own
wording as if it were a hardware fact, and then generalised it to the whole model.
Both halves fail. This file is the correction, with the lines.

## 1. This box reports capability 121, and vLLM's FP4 gate says SUPPORTED

Queried directly inside the pinned image on this GPU:

    device_capability tuple : DeviceCapability(major=12, minor=1)
    .to_int()               : 121
    device name             : NVIDIA GB10
    cutlass_scaled_mm_supports_fp4(121) = True
    cutlass_fp4_supported()             = True

The engine's own log agrees on the arch — its FlashInfer autotune cache is keyed
by it:

    kernel_warmup.py:260  Using FlashInfer autotune cache file:
      /root/.cache/vllm/flashinfer_autotune_cache/0.6.17/121a/...

`121a` is sm_121a. So **there is no capability gate excluding this GPU from
CUTLASS NVFP4.** The gate passes.

`nvfp4_utils.py:56` is the whole test:

    def cutlass_fp4_supported() -> bool:
        if not current_platform.is_cuda():
            return False
        capability_tuple = current_platform.get_device_capability()
        capability = -1 if capability_tuple is None else capability_tuple.to_int()
        return cutlass_scaled_mm_supports_fp4(capability)

## 2. The model did NOT all run through Marlin. The MoE used a real FP4 path.

From the serving boot's own log, both engine processes:

    __init__.py:1060  Using MarlinNvFp4LinearKernel for NVFP4 GEMM
    nvfp4.py:291      Using 'FLASHINFER_CUTLASS' NvFp4 MoE backend out of
                      potential backends: ['FLASHINFER_TRTLLM',
                      'FLASHINFER_CUTEDSL', 'FLASHINFER_CUTEDSL_BATCHED', ...]

The MoE experts — where nearly all the weight of this model lives — were served
by **FLASHINFER_CUTLASS**, a genuine FP4 kernel. Only the **dense linear** NVFP4
GEMM went to Marlin. "Any throughput figure is a Marlin figure" was overreach.

## 3. Marlin was chosen for WEIGHT-ONLY quantisation, not for lack of hardware

`model_executor/kernels/linear/__init__.py:1047-1049`:

    elif linear_backend == "auto" and use_a16:
        # Force a16 (Marlin) when running weight-only quantization.
        force_kernel = MarlinNvFp4LinearKernel

and :1066-1067, which removes CUTLASS from consideration entirely:

    if use_a16:
        possible = [kernel for kernel in possible if kernel in a16_kernels]

with `a16_kernels = (MarlinNvFp4LinearKernel, HummingNvFp4LinearKernel)` at :1011.

The two kernels' own tests, for contrast:

    cutlass.py:24-29   def is_supported(cls, compute_capability=None):
                           if cutlass_fp4_supported():   # True here
                               return True, None
                           return False, "CUTLASS FP4 kernels not available"

    marlin.py:22-27    def is_supported(cls, compute_capability=None):
                           ... return True, None
                           return False, "Marlin FP4 not available"

CUTLASS **would** have reported supported. It was never asked: `use_a16` filtered
it out first. These linear layers are W4A16 — FP4 weights, 16-bit activations —
and CUTLASS's NVFP4 GEMM is a W4A4 path that needs FP4 activations on both sides.
Weight-only is Marlin's job by design, on any GPU.

## 4. So the warning text is simply inaccurate here

    marlin_utils_fp4.py:342-359
    def prepare_nvfp4_moe_layer_for_marlin(
        layer, w13, w13_scale, w13_scale_2, w2, w2_scale, w2_scale_2,
        is_act_and_mul,
    ) -> tuple[...]:
        logger.warning_once(
            "Your GPU does not have native support for FP4 computation but "
            "FP4 quantization is being used. Weight-only FP4 compression will "
            "be used leveraging the Marlin kernel. This may degrade "
            "performance for compute-heavy workloads."
        )

Note what is NOT there: any condition. The warning is unconditional on entry to
the Marlin preparation path. It tests nothing about the device. It was written
for GPUs that genuinely lack FP4, and it fires verbatim on a Blackwell part that
has FP4 but is being asked for a weight-only kernel. The same text appears from
`marlin.py:34` for the linear path.

Reading it as a hardware statement is exactly the error this task keeps
producing: **a message correct about what it does (Marlin is in use) and wrong
about what it was taken to mean (the hardware can't do FP4).**

## 5. The one place sm_121 IS named — and it is not this

`fused_moe/oracle/nvfp4.py:176-179`:

    # NOTE: the kernels are selected in the following order.
    # FLASHINFER_B12X is intentionally excluded from auto-selection until
    # the upstream CUTLASS SM121 MMA op guard is resolved; use
    # moe_backend="flashinfer_b12x" to opt in explicitly.

This is a real SM121-specific exclusion, and the only one in the selection path.
It withholds **one** backend (FLASHINFER_B12X) from *auto* selection pending an
upstream CUTLASS SM121 MMA op guard — and it is opt-in via
`moe_backend="flashinfer_b12x"`. It did not cost us the FP4 path: auto-selection
still landed on FLASHINFER_CUTLASS. The file names no vLLM version or PR number.

## What the record should say

> This build's CUTLASS NVFP4 GEMM is supported at capability 121 and this GB10
> reports 121, so nothing gated it out. The MoE layers ran FLASHINFER_CUTLASS, a
> real FP4 path. The dense linear layers are weight-only (W4A16), and vLLM forces
> Marlin for weight-only NVFP4 regardless of device — `__init__.py:1047-1049`.
> The "your GPU does not have native support for FP4" warning is emitted
> unconditionally by the Marlin prep path and is not a statement about this
> hardware.

Not measured: what any of this costs. No throughput was taken in task 58 — it was
a boot test, and I should not have implied otherwise.

## Provenance

Every quoted line was read out of the pinned image
`vllm/vllm-openai:qwen38-flash-next`
(`sha256:fc120ece0a388cc0aa1caad4a9f1cd92113484ab7ec2fd0efadd62585be05bf8`) via
the throwaway pattern — extracted to a single file under /dev/shm, read, not kept.
The capability figures come from running the image on this GPU. The selection
lines come from the serving boot's own archived log, not from reasoning about
what it would do.
