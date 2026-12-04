# 783: Qwen4-35B-A3B as Tier B (gx10-2)

A MEASUREMENT for Ryan's choice (2026-12-04, lifting decision 345's hold):
"hopefully more or less a drop-in replacement". It gives numbers and answer
pairs. Whether to swap is his call. Raw output is under `bench/783/`.
Timestamps are from gx10-2's clock (UTC).

## Step 0: which checkpoint, and why

| repo @ revision | remote code against Qwen/Qwen4-35B-A3B @849378c | used |
|---|---|---|
| RadixArk/Qwen4-35B-A3B-NVFP4 @7d83fac | `tokenization_qwen4.py` **matches no official revision** (unknown kwargs raise `TypeError` where Qwen's logs and ignores them); `encoding_qwen4.py`, compat `chat_template.jinja` and compat `tokenizer_config.json` are Qwen's superseded init-commit versions; ships 2 extra test .py | **no** |
| primitive-ai/Qwen4-35B-A3B-NVFP4 @5e97d19 | all 7 code, template and tokenizer files sha256-equal | **yes** |
| sambit9238/Qwen4-35B-A3B-NVFP4 | equal, but 66 GB with a 41 GB BF16 table, plus 6 extra scripts | no |

Commands: `bench/783/step0_step1_notes.txt` (HfApi listings, per-revision
blob ids, sha256 of each file fetched alone). Checklist item 1 on the chosen
repo: Qwen4MoeForConditionalGeneration, 40 layers (30 Gated DeltaNet and 10
sparse full attention), 256 experts with top-8 plus 1 shared, context 1,048,576, 1 MTP
layer. Compressed-tensors NVFP4 W4A4 on the routed experts only. The n-gram
table is 128 FP8 E4M3 tensors (20.5 GB) in 5 separate `ple-*` files.
Image: `vllm/vllm-openai@sha256:d835af2c…` (arm64 entry of `:qwen4`,
vLLM 0.1.dev26393+gf247de72b, CUDA 13.2.1; serves on driver 580.173).
Download: 70 files, 46,920,495,249 B, 0 sha256 mismatches
(`bench/783/sha256_files.txt`).

## Step 2: the boot

The unit file is `deploy/gx10-2/tier-b-qwen4-a3b.service`. It is not installed. Its header is the
argv diff from the live unit (item 3): nothing dropped. Changed: image by digest, model and revision,
`--mamba-ssm-cache-dtype float32` (the checkpoint declares it), both parsers to `qwen4`.
Added: `--trust-remote-code`, `--engram-config '{"disk_offload": true}'`, and
`VLLM_HOST_IP=127.0.0.1` with `GLOO_SOCKET_IFNAME=lo`.

**Beside or window.** MemAvailable was 49 GiB. The candidate needs 42.6 GiB at 0.35 plus 24 GiB spare, 66.6 GiB.
So it ran in a **window**. Each window followed the same steps:
1. Armed the restore timer first: `systemd-run --user --on-active=5400 … systemctl --user start tier-b-qwen36-a3b.service`.
2. Started `bench/783/memguard.sh`, which stops the bench if MemAvailable drops under 20 GiB.
3. Stopped the live unit with `systemctl --user stop --job-mode=ignore-dependencies tier-b-qwen36-a3b.service`. TTS has `Requires=` on it, so a plain stop would take TTS down too.
4. Ran the bench on `127.0.0.1:18404` with no key (`bench/783/run_bench.sh`).

TTS, STT and the second pass stayed active in both windows (`bench/783/window.txt`).

| window | Tier B down | live back (`/health` 200 on 192.168.88.3:8004) | MemAvailable low |
|---|---|---|---|
| 1 (steps 2-3) | 16:38:51Z-16:47:04Z (8 min 13 s) | 16:47:04Z, NRestarts 0 | 47.3 GiB |
| 2 (steps 4-5) | 17:06:36Z-17:21:26Z (14 min 50 s) | 17:21:26Z, NRestarts 0 | 46.5 GiB (`memguard-window2.log`) |

Start lines (item 4; `bench/783/startlines*.log`):
- Weights take 23.18 GiB; the table stays on disk. Init took 69-72 s.
- Attention: `QWEN4_EXP_QSA_TRITON [kv_cache=fp8]` on 10 layers, `GDN_ATTN` on 30.
- **Attention block 2112 tokens.**
- KV cache: 591,384-631,954 tokens at MTP 0, 397,803 at MTP 1.
- Listeners on loopback only (`listeners_during.txt`).
- Resident memory (`docker stats`): container cgroup 4.49 GiB at MTP 0 and 8.18 GiB at MTP 1. GPU memory sits outside the cgroup on GB10.

## Step 3: drop-in checks (`bench/783/step3.py`, `priority2.py`)

| check | answer | read |
|---|---|---|
| thinking off by `chat_template_kwargs.enable_thinking:false` (`gateway._body`) | **yes** | 0 reasoning tokens; with no field it thinks (102); `reasoning_effort:"off"` also 0, `"none"` is invalid in the encoder |
| strict `json_schema`, `complete_json` and `stream_json`, 9 Tier B families | **yes** | 18/18 valid against the family's schema (`jsonschema`) |
| `priority` honoured | **yes, queue order only** | see the priority section |
| prefix cache on a repeated prefix | **yes** | 5,954-token prompt, second call 4,224 cached |
| one image in | **yes** | 64×64 red PNG → "red", 64 image tokens |
| tool call through `qwen4` parser | **yes** | `get_weather({"city":"Calgary","unit":"c"})`, finish `tool_calls` |
| token counts of the Tier B prompts (item 2) | **system text identical; +12 per prompt (+13 subconscious)** | `counts_live.json` (live template, offline) against the bench `/tokenize`: the encoder always inserts a `Reasoning effort is set to off.` system turn |

## Step 4: cost

Commands: `python -I bench/783/arms.py <arm> <base> <label> [--key]`, with
arms `frozen`, `decode`, `prio`, `prio1` and `voice`; summary from `python -I bench/783/analyse.py bench/783`
(`analysis.json`). Every arm ran under `tools/benchguard.py`: his last voice turn was
15:52:20Z, 4,250-5,027 s old at each start, and no onset came during any arm. Bench requests
were sent at priority 10 (20 and 5 in the priority arms), one at a time unless noted.
The live arms ran 17:03-17:06Z beside the robot; the Qwen4 arms ran in window 2.

Frozen request set, per family, medians of 12 (TTFT ms / total ms / decode tok/s):

| family | live Qwen3.6 | Qwen4 MTP 0 | Qwen4 MTP 1 |
|---|---|---|---|
| afterthought | 145 / 700 / 71.3 | 170 / 1,167 / 33.5 | 189 / 645 / 54.6 |
| late_context | 123 / 369 / 71.3 | 153 / 588 / 33.4 | 168 / 379 / 51.4 |
| late_context_partial | 134 / 727 / 71.3 | 162 / 1,471 / 33.4 | 182 / 901 / 52.9 |
| thread_note | 173 / 1,791 / 71.5 | 200 / 2,130 / 33.4 | 226 / 1,398 / 55.2 |

Completion tokens (medians, live / Qwen4 MTP 0):
- afterthought: 40 / 34.5
- late_context: 18 / 15.5
- late_context_partial: 43 / 45
- thread_note: 115 / 65.5

0 parse errors on either model.

Decode arm (256 tokens, `ignore_eos`, 5 runs, median):
- live: 72.1 tok/s
- Qwen4 MTP 0: 33.5 tok/s
- Qwen4 MTP 1: 46.5 tok/s, with 2,277 of 3,351 draft tokens accepted (68%, `mtp1-metrics.txt`)

The voice's first byte is the yield case: a TTS request to 127.0.0.1:8013 (`ref_voice`, pcm), first sent alone and then with a
400-token Tier B call started 1 s earlier and still in flight. Medians of 6, in ms:

| Tier B engine | alone | with a Tier B call in flight |
|---|---|---|
| live Qwen3.6 | 314.5 | 607.0 |
| Qwen4 MTP 0 | 307.2 | 658.7 |
| Qwen4 MTP 1 | 306.0 | 631.5 |

## Priority, live against Qwen4

| read | live Qwen3.6 | Qwen4 MTP 0 |
|---|---|---|
| `prio1`: 6 lows (700 tokens, priority 20) fill the 4 slots; high (priority 5) sent at 2 s | high TTFT **13.42 s**, after the running four finish (15.43 s) | high TTFT **21.76 s**, after the four finish (23.78 s) |
| `prio`: slots free one at a time; lows 4-5 queued at 1 s, high at 2 s | high first (3.39 s), then low4 (4.33), low5 (9.96) | high first (5.59 s), then low4 (7.04), low5 (16.12) |

Both engines order the waiting queue by `priority` and neither preempts a
running batch. The difference in how long the high request waits is decode speed. The 21.5 s
read in step 3 is the same behaviour; the live engine waits 13.4 s.

## Step 5: the answers

Frozen set: **the store holds no Tier B request bodies.** The ledger keeps
counts, and turn rows keep digests. So 12 real exchanges were streamed read-only from
gx10-1 (`turns`, session `reachy`, voice turns since 2026-11-01 of 25 or more chars, each
followed within 60 s by a reply; 1,258 candidates, every 104th; query in
`frozen_exchanges.json`). The requests were rebuilt from them with the brain's own builders and the
JUDGING sampling (`temperature 0.2, top_p 0.8, top_k 20`). The script is `build_frozen.py`
and the output is `frozen_requests.json`.

Four families could be rebuilt from turns alone: afterthought, late_context,
late_context_partial and thread_note. Five could not, because they need state the turns do not carry:
exchange_appraisal (store batch), curiosity_answer (question pool), subconscious
(events), ask_worth (holds) and l4 (scene).
The rebuilt requests differ from the brain's real ones in a few ways:
- afterthought is sent with no tool results;
- thread_note is sent with no previous note;
- the `[EMOTION:…]` tags are stripped from the robot's lines.

Agreement on the deciding fields (`analyse.py`; key fields in `disagreements.md`):

| family | live vs Qwen4 MTP 0: key / exact | Qwen4 MTP 0 vs MTP 1 (same model, sampling noise) |
|---|---|---|
| afterthought (kind, agenda_item) | 9/12 / 9/12 | 12/12 / 12/12 |
| late_context (web, memory query present) | 8/12 / 7/12 | 9/12 / 8/12 |
| late_context_partial (+ react present) | 8/12 / 3/12 | 11/12 / 4/12 |
| thread_note (to_me, role, move) | 2/12 / 0/12 | 4/12 / 3/12 |

**All 21 disagreements, with both answers in full: `bench/783/disagreements.md`.**
In all three afterthought disagreements the live model says `correction` and Qwen4 says `none`.
This file gives no verdict on quality.

## What a swap would have to change (a list, not a build)

1. Every Tier B prompt gets **12 tokens longer (13 for subconscious)** because of the
   encoder's `Reasoning effort is set to off.` system turn. Any Tier B token
   budget or prompt-size constant moves by that much.
2. **Attention block 2112 tokens** (with MTP 0 and with MTP 1). Item 5:
   `BRAIN_PREFIX_BLOCK` and `BRAIN_HISTORY_MAX_BLOCKS` are re-resolved from
   the new serve line and the GCD of a day's `cached_tokens`, in
   `~/.config/hexapod/brain.env` and `deploy/brain.env.example`, if those pins apply to Tier B.
3. Item 5's model lock goes to `primitive-ai/Qwen4-35B-A3B-NVFP4` @5e97d19 and
   the image digest (`deploy/gen-models-lock.py`).
4. Seals: any prompt sealed against the live tokenizer's counts is resealed
   (the system text tokenizes identically, but the extra system turn moves the whole-prompt count).
5. The watchdog: `tier-b-qwen36-a3b-watchdog.service` is bound to the live unit
   by name. It needs a counterpart, or a retarget, for `tier-b-qwen4-a3b`.
6. TTS's `Requires=`/`After=` (`tts-qwen3-vc.service`) names the live unit and
   is retargeted, or the old unit is held up.
7. The live unit lacks `VLLM_HOST_IP`/`GLOO_SOCKET_IFNAME`. The new file has them.
8. MTP: item 6 keeps it off until the withheld block is handled. MTP 1 is the
   one measured speedup here (33.5 → 46.5 tok/s).
9. `--mamba-ssm-cache-dtype float32` against the live unit's bfloat16.

`personality.md`: no audit row changed. This is a measurement for his decision; the live Tier B is unchanged, and row 2.x for Tier B moves only if he swaps.
