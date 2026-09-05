# What bounds Fish s2-pro's RTF ≈ 2.1 on this box

Task 05 Part D addendum (B), asked for by the planning session. **Observation
only — nothing was tuned, no knob below was turned on, and no Part C or Part D
number was re-measured.** Box `gx10-1` (GB10, sm_121, driver 580.173.02),
2026-09-05 20:16–20:18 UTC. Tier A (`:8000`, PID 4086353, `gmu 0.45`) and
Tier B (`:8004`, PID 1176880) up and untouched; **no ambient load**; Fish was
the only other thing on the box.

Fish was re-served for this after its Part D arms, with the same command:

```bash
GPU_MEM_UTIL=0.145 MAX_MODEL_LEN=4096 DETACH=1 \
  LOG=bench/05/logs/partD/fish-omni-partD-B.log \
  bench/05/engines/fish_omni/serve.sh
# launched 20:13:00, /health 200 at 20:15:37 -- ready in 150 s. PID 363878.
```

## 0. The measurement it explains

One synthesis of manifest item **06** (45 words, the longest neutral item),
through `bench/05/adapters/fish_omni.py` unmodified, streamed:

| run | chunks | audio | TTFA | last audio | `rtf_gen` | `rtf_total` |
|---|---|---|---|---|---|---|
| with the 1 Hz sampler | 50 | 15.325 s | 0.511 s | 32.766 s | **2.105** | 2.138 |
| with the 200 ms sampler | 50 | 15.232 s | 0.508 s | 33.037 s | **2.136** | 2.169 |

`synth-1hz.jsonl`, `synth-200ms.jsonl`. Both reproduce the Part C quiet-box
figure (`rtf_gen` p50 2.020, RTF p50 2.142) on a single long item.

## 1. It is GPU-bound, not waiting

```bash
nvidia-smi --query-gpu=utilization.gpu,power.draw,clocks.sm \
    --format=csv,noheader,nounits -l 1        # -> util.csv
# and, for the same item, a 200 ms poll loop  -> util-200ms.csv
```

Over the synthesis window only (`sent` → `done` from the JSONL beside it):

| sampler | samples in window | GPU util | power | SM clock |
|---|---|---|---|---|
| 1 Hz | 34 | **mean 95.3 %**, p50 95, p90 96, min 94, max 96 | mean 28.23 W, p90 29.14, max 29.35 | **2411 MHz flat** |
| 200 ms | 133 | **mean 95.2 %**, p50 95, p90 96, min 94, max 96 | mean 28.71 W, p90 29.56, max 29.72 | 2411 MHz (one 2405) |

Idle before the request, same files: util p50 **0 %**, power p50 10.6 / 11.3 W.

**Task 04's caveat does not bite here.** The 200 ms poll resolves the same
distribution as the 1 Hz one — 94–96 % throughout, never dipping — so this is
not a burst the slow sampler smeared. The GPU is busy for essentially the whole
32 s, and it still emits only 15 s of audio.

**It is not throttling and not power-limited.** `throttle_reasons` is
`0x0000000000000000` on **all 1 893** samples of every Part D `gpu.csv`, the SM
clock sits at its 2411 MHz ceiling, and 28–29 W is far below the GB10 envelope
(the ambient-load arms of Part D reach 54 W on the same node). Fish is
compute-bound on small kernels at full clock, not stalled and not capped.

## 2. The precision it runs at

Verbatim from `bench/05/logs/partD/fish-omni-partD.log` (the Part D serve log;
the same lines appear in `fish-omni-partD-B.log`):

```
[core.py:122] Initializing a V1 LLM engine (v0.28.0) with config:
  model='fishaudio/s2-pro', ..., dtype=torch.bfloat16, max_seq_len=4096,
  quantization=None, quantization_config=None, kv_cache_dtype=auto,
  enforce_eager=False, ...          <- stage 0, fish_speech_slow_ar

[dac_encoder.py:65] Loaded DAC codec encoder from .../codec.pth
  (cuda:0, dtype=torch.float32)

[core.py:122] Initializing a V1 LLM engine (v0.28.0) with config:
  model='fishaudio/s2-pro', ..., dtype=torch.bfloat16, ...,
  quantization=None, quantization_config=None, kv_cache_dtype=auto,
  enforce_eager=True, ...           <- stage 1, dac_decoder
  compilation_config={'mode': <CompilationMode.NONE: 0>, ...,
                      'cudagraph_mode': <CUDAGraphMode.NONE: 0>, ...}

[fish_speech_dac_decoder.py:230] Fish Speech DAC codec loaded from
  .../codec.pth (device=cuda, dtype=torch.float32, sample_rate=44100)
```

The checkpoint agrees: `config.json` of
`fishaudio/s2-pro@1de9996b6be38b745688de084d87a5633f714e4e` has
`dtype: bfloat16`, `model_type: fish_qwen3_omni`, no `quantization_config`,
and `audio_decoder_config.num_codebooks: 10`.

So:

- **the AR transformer runs bf16, unquantised** — no int8, no fp8, nothing;
- **the DAC codec runs float32** on both the encode and the decode side;
- **stage 1 runs fully eager**: `enforce_eager: true`,
  `CompilationMode.NONE`, `CUDAGraphMode.NONE`, `max_num_seqs: 1`. Stage 0 is
  compiled with CUDA graphs but only at capture sizes `[1, 2, 4, 8]`.

Also from the rendered deploy config in use
(`bench/05/logs/fish-deploy-gmu0.145-ctx4096.yaml`, the packaged recipe with
only the two memory fractions and the context changed):
`codec_chunk_frames: 25` **with** `codec_left_context_frames: 25` — the DAC
decoder re-runs 25 frames of left context for every 25 frames it emits, i.e.
about twice the decode work per second of audio — and
`connector_get_sleep_s: 0.01`, a 10 ms poll between the two stages.

## 3. Knobs and smaller variants that exist

**In-tree, documented, and NOT enabled here.** vLLM-Omni 0.28.0 ships a second
Fish recipe, `vllm_omni/deploy/fish_qwen3_omni_high_concurrency_single_gpu.yaml`
("keeps the optimized Fish runtime path explicit instead of changing the
default"). Diffed against the default recipe this task used, it turns on
connector extras the default leaves off — every one of them read by the model
code, so they are real switches, not comments:

| extra | default recipe | high-concurrency recipe | read at |
|---|---|---|---|
| `fish_speech_dac_dtype` | *(absent → `"float32"`)* | **`fp16`** | `models/fish_speech/fish_speech_dac_decoder.py` |
| `fish_speech_tensor_codes` | *(absent → `False`)* | **`true`** | `stage_input_processors/fish_speech.py` |
| `fish_speech_single_initial_chunk` | *(absent)* | **`true`** | `stage_input_processors/fish_speech.py` |
| `fish_speech_backlog_codec_chunk_frames` | *(absent)* | `50` | `stage_input_processors/fish_speech.py` |
| `fish_speech_backlog_load_threshold` | *(absent)* | `0.75` | `stage_input_processors/fish_speech.py` |
| `fish_speech_dac_max_padded_frames` | *(absent)* | `256` | `fish_speech_dac_decoder.py` |
| `fish_speech_dac_max_batch` | *(absent)* | `0` | `fish_speech_dac_decoder.py` |
| `connector_get_sleep_s` | `0.01` | **`0.001`** | connector |
| stage 0 / 1 `max_num_seqs` | `4` / `1` | `64` / `64` | |
| stage 0 / 1 `gpu_memory_utilization` | `0.6` / `0.1` | `0.72` / `0.18` | |
| stage 0 `max_model_len` | 16384 | 16384 | |

`fish_speech_dac_dtype: fp16` is the one that speaks directly to §2: the codec
this box is running in **float32** has a shipped fp16 path. The recipe's
memory fractions (0.72 + 0.18 = 0.90 of the device) are unusable beside Tier A
and Tier B, but the connector `extra:` block is independent of them.

`vllm_omni/deploy/` also ships `fish_qwen3_omni_2gpu.yaml` and
`fish_qwen3_omni_high_concurrency_dual_gpu.yaml` — both two-GPU, not applicable
to a single GB10.

**No smaller s2.** The `fishaudio` HF org
(`GET https://huggingface.co/api/models?author=fishaudio`, 2026-09-05) has
**nine** public repos and no `s2-mini` / `s2-nano`:

| repo | pipeline | `config.model_type` | size | last modified |
|---|---|---|---|---|
| `fishaudio/s2-pro` | text-to-speech | `fish_qwen3_omni` | **10.26 GB** (2 safetensors 4 756 + 3 945 MB, `codec.pth` 1 784 MB) | 2026-03-11 |
| `fishaudio/s1-mini` | text-to-speech | **`dual_ar`** | **3.36 GB** (`model.pth` 1 655 MB + `codec.pth` 1 784 MB) | 2026-02-06 |
| `fishaudio/fish-speech-1.5` | text-to-speech | — | — | 2025-03-25 |
| `fishaudio/fish-speech-1.4` / `1.2-sft` / `1.2` / `1` | text-to-speech | — | — | 2024 |
| `fishaudio/fish-agent-v0.1-3b` | audio-to-audio | — | — | 2024-11-01 |
| `fishaudio/speech-lm-v1` | text-to-speech | — | — | 2024-03-01 |

`s1-mini` is a third the size, **but vLLM-Omni cannot serve it**: its
`model_type` is `dual_ar`, and the only Fish entries in
`vllm_omni/model_executor/models/registry.py:287-297` are
`FishSpeechSlowARForConditionalGeneration` and `FishSpeechDACDecoder`, both
under the `fish_qwen3_omni` key. Running it would mean a different runtime
(fish-speech's own), which is a new engine, not a knob.

**Nothing was downloaded.** Sizes above are from the HF API's blob listing.

## 4. The short version

Fish's ~2.1 RTF here is not contention, not throttling, not a clock or power
cap, and not a sampling artefact: the GPU is pinned at 95 % and the SM clock at
2411 MHz for the whole synthesis. The engine is running its **default,
documented** configuration — bf16 AR, **float32 DAC codec**, an **eager**
stage 1 with `max_num_seqs: 1` and 25 frames of left context re-decoded per
25-frame chunk. vLLM-Omni ships a second Fish recipe that changes exactly those
things (`fish_speech_dac_dtype: fp16`, tensor codes, batched/padded DAC,
1 ms connector poll). Whether any of them moves RTF on GB10 is **untested** —
this task's brief puts tuning beyond the documented standard CUDA configuration
out of scope, and none of them was enabled.

## Files

| file | what |
|---|---|
| `util.csv` | 1 Hz `nvidia-smi` around the item-06 synthesis |
| `util-200ms.csv` | 200 ms poll around a second synthesis of the same item |
| `synth-1hz.jsonl`, `synth-200ms.jsonl` | the two syntheses, sent/done with chunk counts and RTF |
