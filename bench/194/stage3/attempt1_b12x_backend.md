# 194 stage 3, attempt 1: the nvfp4 PLE path needs a backend `auto` does not pick

gx10-1, 2026-10-16. **Tier A down 05:33:29Z -> 05:34:44Z, 75 seconds.** The
stand-in died before a single token was served, which is the failure a stand-in
exists to produce, and it named its own cause.

## The refusal, in the loader's own words

    NotImplementedError: PLE format 'nvfp4' requires the b12x execution backend

Raised at `vllm/models/qwen4_exp/nvidia/ngram_embedding.py:163`, reached from
`model.py:226` -> `ple_layer.py:154` -> `ngram_embedding.py:645`. Container exit
1, `OOMKilled=false`.

## The cause, read at the gate rather than guessed

`ngram_embedding.py:157-164`, `Qwen4ExpPLEEmbeddingMethod.from_quant_config`,
accepts a closed set:

    if embedding_dtype not in (None, "bfloat16", "float8_e4m3fn"):
        raise NotImplementedError(...)

Our checkpoint's `ple_embedding_dtype` is **`nvfp4`**, which is not in it. That
branch is only reached on the NON-b12x path. `ple_layer.py:103` sets
`self._use_b12x = uses_b12x(vllm_config)` and `:127` branches on it; the b12x
branch builds `B12xNGramEmbedding` instead, which does handle nvfp4.

`backend.py`, in full -- three lines, and the whole gate:

    def uses_b12x(vllm_config: VllmConfig) -> bool:
        kernel_config = vllm_config.kernel_config
        return kernel_config.linear_backend == "b12x" or kernel_config.moe_backend == "b12x"

Both default to `"auto"` (`config/kernel.py:313` and the `MoEBackend` /
`LinearBackend` Literals at `:126-137` and `:202-210`, which do list `"b12x"`
and `"flashinfer_b12x"`). **`"auto"` did not select b12x on this box**, so the
nvfp4 PLE path was unreachable. The flag that sets it is `--kernel-config`
(`engine/arg_utils.py:1864`), taking a dict like `--compilation-config` does.

Two further requirements sit BEHIND that gate, both of which the model card
sets and this spec had dropped: `ple_layer.py:131` raises
`RuntimeError("b12x PLE requires VLLM_SSM_CONV_STATE_LAYOUT=DS")`, and `:129`
raises `TypeError("b12x PLE requires BF16 activations")`.

## What this says about the spec, and it is my error

The spec listed the card's dozen `B12X_*`/`VLLM_*` exports as "knobs we do not
set", and I relayed that judgement to both boxes. At least two of them are
**load-bearing**: without them the nvfp4 PLE path cannot be entered at all. A
vendor's env list is not decoration to be trimmed to taste.

A direct consequence: **`VLLM_PLE_TABLE_MEMORY=disk` was INERT on attempt 1.**
`_resolve_ple_table_memory` is called only from the b12x branch
(`ple_layer.py:148-152`), so the table-placement decision -- the one the whole
floor arithmetic and the io_uring/seccomp investigation served -- is not even
consulted until b12x is selected. The seccomp grant was necessary and not
sufficient: it unblocked a path the engine was not yet taking.

## The 1 Hz record across the outage

94 samples over 93.014 s, `nominal_samples_at_1Hz=94`, **shortfall 0**,
`max_intersample_gap_s=1.001`, `stop=done_marker_present`. The record brackets
the whole outage. Sample 1 prints `-` for both disk rates by construction rather
than a figure from an uninitialised counter.

## Attempt 2

`standin_create_b.sh`: adds
`--kernel-config '{"linear_backend":"b12x","moe_backend":"b12x"}'` and
`-e VLLM_SSM_CONV_STATE_LAYOUT=DS`, and the token guard was updated 43 -> 45
**deliberately** -- it refused the create at 43 first, which is the guard doing
its job rather than a nuisance.
