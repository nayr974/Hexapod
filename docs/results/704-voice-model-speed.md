# 704: why the voice model is slow on this box, and a smaller first piece (a measurement)
no-row-moved: a measurement on the bench copy; serves `personality.md` section 9 (the voice turn: text to voice); nothing live changed.

Brief: `docs/tasks/704-why-is-the-voice-model-slow-here.md`. Box: gx10-2, 2026-11-30, box clock (UTC).
**Nothing live was changed.** tts-qwen3-vc, stt-nemo-speech, stt-second-pass and tier-b-qwen36-a3b were not started, stopped, restarted or exec'd. tts-qwen3-vc stayed on MainPID 2414842 with NRestarts=0 and has been active since 2026-11-28 18:18 MST. Nothing was killed by pattern.

## Setup

- **Bench copy.** `bench/704/start.sh.txt` follows 674's stand-in route (`bench/674/start.sh`) under a new unit name: `systemd-run --user --unit=bench704-tts --collect` around `docker run --rm --name bench704-tts` of the live image **by its pinned id** `sha256:85d459f3...44d16`. It runs with `--network none` and publishes no port. Mounts are read-only: the HF cache, a scratch copy of the live `voices.json`, `voice.wav` and `speakers/ref_voice.pt` (the padded reference, as live), and the driver `bench/704/bench704.py.txt`. The only rw mount is a scratch `/out`.
  - The driver loads the model as `openai_server.main` does (bf16, `max_seq_len 4096`), warms up as `run_server._do_warmup` does, then runs job files (`job.py.txt`, `arms.py.txt`); per-request arguments are the live wrapper's (English, `non_streaming_mode=True`, temperature 0.8, top_k 50, top_p 0.9, seed 1234, chunk 8).
  - Its decode loop is the library's `fast_generate_streaming` plus the wrapper's hybrid decode, copied, with a chunk schedule, a reference-context knob and timers. With schedule [8] it gives **byte-identical PCM** to the library's own `generate_voice_clone_streaming` (`raw/01_parity.json`).
- **Two starts.** 12:41:54Z and 13:16:38Z. The first was stopped by me at 13:14Z after a torch.compile hang (see (2)). `systemctl --user stop` left the `--rm` container running, so I stopped it by its name `bench704-tts`. `memwatch.sh.txt` now does both.
- **Memory.** The copy reserves 5.2 GiB of CUDA memory. MemAvailable was 46.7 GiB before the start, and the minimum while it ran was 33.3 GiB (`raw/memwatch.log`). The 24 GiB guard never tripped. Ended 14:47:09Z. The unit is inactive and no `bench704` container is left.
- **Versions** (`raw/00_info.json`): torch 2.14.0+cu130, CUDA 13.0, cuDNN 92400, transformers 4.57.6, qwen-tts 0.1.1, faster-qwen3-tts 0.2.6 at 5ae964a39 (tag 0.2.6), triton 3.8.0, Python 3.12.3.
  - GPU: NVIDIA GB10 (sm_121, 48 SMs); talker, predictor and codec bf16; sdpa (flash and mem-efficient SDP on); StaticCache for both graphs; the reference prompt is 125 codec frames.
- **What ran beside each arm.** The side sampler (`sampler.sh.txt` -> `raw/sampler.csv`, 1 Hz) records MemAvailable, GPU utilisation and clock, and Tier B's `/metrics` (running, waiting, generated tokens). Every render is tagged **idle** or **busy** from it (`summarize.py.txt`).
  - Tier B beside: another subagent's bench (unit `bench697b`, `reflective.py`, Tier B at priority 10, the same as 703 A's bench) ran 12:24Z-12:48Z and 13:16Z-13:46:36Z. I did not start a Tier B load of my own: 697b was exactly that load (`tierb_load.py.txt` is written but was not run). A few renders in the quiet window fell on live Tier B turns and are tagged busy.
  - Land suites, each CPU-only: 697b `pytest tests/rules/` from 12:49:56Z, wt-707 `pytest tests/rules` from 12:57:40Z, and wt-tag `pytest -m "not replay and not live" tests/contract/` from 13:03:36Z. Per-step timings under them match the live log (below), so they did not visibly move them and no arm was re-timed for them. None was running at 14:47Z.
  - STT: **no bench STT exists**, so there is no beside-STT arm. The live STT units were running throughout (idle unless he speaks), along with the decision engine (llama-server, 9.3 GiB).
- **Live reference.** From the live log `~/.local/state/hexapod/log/tts-qwen3-vc.log` (read-only, last 3000 `tts.chunk` lines): generation is p50 **54.1 ms/step** (p10 52.9, p90 56.8), and the first chunk arrives p50 578 ms after accept. These match the bench copy alone, so the copy is a faithful stand-in.

## (1) Where a decode step's time goes

Method: 342 warm steps over three listening sentences (674's set, repeated), median ms per step. "sync" puts `cuda.synchronize` around every segment. "events" uses CUDA events with no extra sync, which gives GPU-timeline ms. "none" is the loop's own step wall (`token.item()` already syncs once a step).
Sources: `raw/11_*`, `raw/10_*`, `raw/steps_table.txt`, `an_steps.py.txt`.

| arm (box) | talker | predictor (15 cb) | glue (embed+sample+item) | step wall | step CPU | codec phase 1 / phase 2 |
|---|---|---|---|---|---|---|
| ALONE 12:49-12:50Z, events | 32.1 | 20.9 | 0.5 | 55.6 | 55.6 | 103 / 26 |
| ALONE, sync | 32.4 | 20.8 | 0.6 | 56.5 | 56.5 | 101 / 26 |
| ALONE, none | - | - | - | **54.7** | 54.7 | 101 / 26 |
| beside Tier B (697b) 12:44-12:46Z, events | 60.9 | 37.7 | 2.7 | 100.9 | 100.8 | 179 / 44 |
| beside Tier B, none | - | - | - | **100.2** | 100.2 | 175 / 44 |

- **The step is GPU-bound.** Event (GPU-timeline) times equal the synchronised wall times. The talker and predictor are single graph replays, and the CPU glue between them is about 1 ms. CPU time equals wall only because CUDA's sync spin-waits. Nothing is waiting on the ARM CPU. GPU utilisation is 96% while a clause renders.
- **The codec decode adds about 26 ms per 8-frame chunk** (3.3 ms a frame). But the library's phase 1 (`model.py` hybrid decode) re-decodes **all 125 reference frames plus everything generated so far** on every chunk until 25 frames exist. That is chunks 0-3, at **about 100 ms each**: roughly 300 ms extra per clause, and about 75 ms of every first byte.
  - Codec alone by window (`raw/12_codec_alone.json`): 8 frames 13 ms, 33 frames 24 ms, 133 frames 93 ms, 157 frames 107 ms.
- **First byte alone (567 ms)** = prefill 33 + 8 steps x 54.7 + phase-1 decode about 100.
- **Against the bandwidth floor.** From config: the talker is 28 layers, hidden 2048 and about 1.41 B weights. The predictor is 5 layers, hidden 1024, run 15 times. At GB10's about 273 GB/s, bf16 weights alone set floors of about 10 ms (talker) and about 9 ms (predictor). Measured: 32 and 21 ms.
- **Upstream's own GB10 figure is not far off.** Upstream reports 1.7B at RTF (x real time) 1.66 (BLOG.md) to 1.87 (README) with its default `max_seq_len` 2048, so this box is not anomalous for its class. The 4090/Orin comparison is the wrong yardstick: BLOG.md explains GB10's strong CPU leaves CUDA graphs little to recover (1.7-1.9x).
- **Why 54 ms here rather than upstream's about 45:** mostly the static KV-cache length (see (2)).

## (2) Is the fast path active?

Yes, every piece upstream requires is present and working:
- torch 2.14 (needs >=2.5.1; upstream issue #58 says use CUDA 13.0 + torch 2.10 cu130 on the Spark)
- bf16, sdpa
- predictor and talker CUDA graphs captured (`captured=True`) and replayed
- static KV caches
- the 0.5 s reference silence (the live `.pt` is padded)

Disabling each graph in the bench copy, each 342 steps alone (`raw/21_*`, `23_*`, `25_*`):

| arm | step ms | x real time |
|---|---|---|
| as live (both graphs) | 54.7 | 1.22 |
| predictor graph OFF (its loop run eagerly, same static cache) | 67.0 (+12.4) | 1.01 |
| talker graph OFF | 58.2 (+3.5) | 1.13 |
| both OFF | 71.6 (+17) | 0.97 |

**What this install lacks or sets badly:**
- **`--max-seq-len 4096` (live) against the library default 2048.** The talker's StaticCache attends over the whole static buffer with a mask every step, so the talker step grows with the buffer, not with the text. Per-step median alone, events mode, 12:52:23Z-12:53:54Z, `raw/31_*`:

| max_seq_len | talker ms | step ms | x real time (3 sentences) | first byte |
|---|---|---|---|---|
| 4096 (live) | 31.8 | 54.1 | 1.18-1.27 | 571-613 |
| 2048 (upstream default) | 25.6 | 46.9 | 1.30-1.41 | 512-539 |
| 1024 | 22.3 | 43.6 | 1.39-1.49 | 487-524 |
| 512 | 20.9 | 42.3 | 1.41-1.52 | 475-522 |

  - At 1024 the audio is **byte-identical** to live on the three sentences (`cmp`), so this is a pure speed change.
  - The cost: the wrapper's segment budget becomes 768 characters (`0.6 x 1024 / 12 x 15`, against 3072). Prompt plus generation is capped at 1024 positions, which is about 68 s of speech after the about 200-position prompt. His clauses are at most about 200 characters.
  - The first request after a change rebuilds the mask table (a 1-4 s first render). The live warmup absorbs that.
- **torch.compile on the codec decode** (not upstream's; the streaming fork does it with fixed-size windows):
  - `dynamic=True` did **not finish compiling in 20 min** (12:54-13:14Z), so I stopped the copy.
  - With static shapes (`dynamic=False`) each new window size compiles in about 10 s and decodes 2.5x faster. 33 frames: 23.5 -> 9.3 ms. 28 / 41 / 49 / 57 frames: 8.6 / 10.5 / 12.7 / 14.3 ms (`raw/80_*`, `82_*`, `83_*`).
  - Live window sizes vary (phase-1 sizes and the final partial chunk), so it needs padding to a few fixed sizes before it could ship. That makes it a code change in a bench layer, not a flag.
  - Numerical identity was not checked.
- **The Qwen3-TTS-streaming fork's predictor graph does not apply.** Read from `github.com/dffdeeq/Qwen3-TTS-streaming`, `modeling_qwen3_tts.py` / `qwen3_tts_model.py`:
  - Its predictor fast path is `torch.compile(mode="reduce-overhead")` over a DynamicCache.
  - Its own default is `use_fast_codebook=False  # Disabled: needs debugging, currently slower`.
  - The "12.9 vs 27.9 ms a frame" figure appears nowhere in its README or code text (its README benchmarks are images).
  - This library already captures the **whole 15-codebook loop including sampling in one CUDA graph over a StaticCache**, which is a superset of that.
- **Upstream's later work.** Its issues and PRs after 0.2.6 show no speedup that applies. #112 is "throughput-neutral on GB10". #84 (DGX Spark + vLLM, TTS stutters beside the LLM) was closed without an answer.
- **Found in passing, not a speed matter.** The predictor graph is built with fixed sampling (temperature 0.9, top_k 50, top_p 1.0; `model.py` from_pretrained). The live request's 0.8 / 0.9 therefore apply to codebook 0 only.

## (3) A smaller first piece

**Arms.** The three sentences were rendered 5x each in the quiet window, 14:16-14:27Z, arms interleaved per text, idle-tagged (`raw/52_*`, `64_*`, `65_*`, `arms_table.txt`). "ref25" keeps the last 25 reference frames as phase-1 codec context instead of all 125 (the library's own phase 2 uses 25).

| arm | first byte p50 | x real time after the first piece | audio vs live |
|---|---|---|---|
| live: 8, ref 125, KV 4096 | 567 | 1.24 | - |
| first 2 then 8 | 234 | 1.27 | SNR 25.8 dB (decode boundaries) |
| first 3 then 8 | 289 | 1.26 | differs (1-sample shifts) |
| first 4 then 8 | 347 | 1.25 | SNR 23.5 dB |
| ref25 (8) | 503 | 1.35 | SNR 11.0 dB: **for his ear** |
| ref72 (8) | 536 | 1.29 | - |
| KV 1024 (8) | 481 | 1.47 | **identical** |
| KV 1024 + ref25 (8) | 417 | 1.62 | as ref25 |
| KV 1024 + ref25, 2,3,5,8 | 151 | 1.61 | SNR 41.8 dB vs ref25 |
| KV 1024 + ref25, 3,5,8 | 194 | 1.61 | SNR 41.8 dB vs ref25 |

**His replies.** The texts are his last 50 replies' clause texts: 155 clauses from the `tts_trace` of session reachy, 2026-11-30 00:49Z-08:15Z, read read-only on gx10-1 by `q_clauses.py.txt` (10 texts are the trace's 120-character truncation).
- Each was rendered per arm, interleaved, with PCM kept (`raw/70_*` from 13:34Z).
- The 42 clauses whose render had Tier B beside it were re-rendered in the quiet window 14:10-14:17Z (`raw/71_*`). One of those (live8) fell on a live Tier B turn.
- The KV-1024 arms are all from the quiet window, 14:27-14:44Z (`raw/72_*`; 5 renders tagged busy).
- `replay.py.txt` runs them through the brain's own sender: `ClauseSilenceTrim` (head on every clause, bed rule) then `DryCushion` (694's rules), in `VoiceSession._clause_stream`'s order. The Pi plays at 1x. Clause k's request leaves at clause k-1's last chunk. The owed pause is applied. A dry is a gap over 10 ms ended by a piece that is not its clause's first (694's definition).
- **The engine is measured; the sending is modelled.**

`PYTHONPATH=brain/src python3 bench/704/replay.py.txt clauses.json out <tags>` -> `raw/replay.txt`:

| arm | clause-0 first byte p50 | first audible p50 / p90 | dries (replies with) | total dry | median dry |
|---|---|---|---|---|---|
| live (8) | 567 | 610 / 1170 | 1 (1) | 0.98 s | 976 ms |
| 2 then 8 | 235 | 282 / 1366 | 49 (39) | 13.45 s | 356 ms |
| 3 then 8 | 291 | 346 / 1390 | 51 (39) | 10.05 s | 228 ms |
| 4 then 8 | 348 | 399 / 1460 | 38 (35) | 6.75 s | 205 ms |
| KV 1024 + ref25 (8) | 420 | 467 / 868 | **0 (0)** | 0 | - |
| KV 1024 + ref25, 2,3,5,8 | 151 | 195 / 989 | 22 (17) | 1.35 s | 25 ms |
| KV 1024 + ref25, 3,5,8 | 197 | **244 / 868** | 17 (16) | 0.40 s | 17 ms |

**What this shows:**
- **A small first piece followed straight by 8 frames dries on this box.** The 160-320 ms first piece plays out long before the next 8 frames (about 540 ms, including a 100 ms phase-1 decode) arrive. The cushion sends an untrimmed first piece at once (694), so the gap lands inside clause 0's first words.
- **What works is a ramp, on a faster step and a cheap phase-1 decode.** 3, 5, then 8 frames on KV 1024 + ref25 brings the first sound 366 ms earlier than live (610 -> 244 ms p50) for 17 short dries (median 17 ms, 0.4 s over 50 replies).
- KV 1024 + ref25 alone is 143 ms earlier with no dries.

## (4) What sharing the GPU costs, and what 673's yield recovers

- **Beside Tier B decoding one priority-10 call** (697b), from (1): the step goes 54.7 -> 100.2 ms (+83%) and the codec phase 2 26 -> 44 ms. The voice drops from 1.22x to 0.57x real time (3 sentences) and 0.46x (155 clauses). The first byte goes 567 -> 2364 ms p50 (3 sentences) and 2500 (155 clauses). Every arm suffers alike (`arms_table.txt`, busy rows).
  - Beside Tier B **no arm is real time**. KV 1024 + ref25 reaches 0.86x after the first piece, against 0.67x as live.
- **What 673/675b/694's yield recovers, from the live log** (by day, tts.chunk lines; the yield landed 2026-11-28, f94b8cf3f):
  - Clause 0's first chunk, share over 800 ms after accept: 17.8% on 11-27, then 8.1%, 7.7% and 6.8% on 11-28 to 11-30. The p50 stays 573-579.
  - Mid-clause 8-step chunks slower than 70 ms/step: 10.6% on 11-28, 4.2% on 11-29 and 1.3% on 11-30 (p50 54.0-54.1 throughout).
  - So the yield already returns most clauses to the alone figures above. What sharing still costs is the few percent of clauses that overlap an un-yielded Tier B call. On those clauses the voice runs at about half speed, which no change here makes real time.

## Ranked list of changes to the live voice (none applied)

1. **`--max-seq-len 4096 -> 1024`** in tts-qwen3-vc's ExecStart.
   - Gain: step 54.7 -> 43.6 ms, 1.22 -> 1.43-1.47x real time, first byte -86 ms. Audio is byte-identical. More headroom against dries under sharing (0.67 -> 0.77x busy).
   - Risk: lowest. A clause over 768 characters is split by the wrapper, and a runaway generation stops at about 68 s instead of about 330 s.
   - 2048 gives about two-thirds of the gain (46.9 ms) with 1536-character segments.
2. **Phase-1 codec context 25 reference frames instead of 125** (a rebind in the live wrapper, as run_server.py already rebinds `_stream_chunks`).
   - Gain: first byte -64 ms (-64 again on top of 1), +0.11-0.15x real time, and about 300 ms less engine time per clause.
   - With 1, the replay gives 0 dries and first audible 467 ms p50 (-143).
   - Risk: the audio changes (SNR 11 dB vs live). **His ear: `bench/704/clips/ref25.wav` against `live8.wav`.**
3. **A ramped first piece 3, 5, 8** (needs 1 and 2; same rebind).
   - Gain: first audible 244 ms p50 (-366 vs live), for 17 dries of median 17 ms (0.4 s) in 50 replies.
   - 2, 3, 5, 8 gives 195 ms for 22 dries (1.35 s).
   - Risk: 694's cushion assumes a 640 ms first piece. Those short dries are worth a cushion rule check before landing. Clip: `clips/m1024r25ramp358.wav`.
   - **Not** 2/3/4-then-8 on today's settings: 38-51 dries, 6.8-13.5 s.
4. **torch.compile the codec decode at fixed padded window sizes.**
   - Gain: 14 ms per 8-frame chunk (about 3%) and about 10 ms per phase-1 decode.
   - Risk: a padding layer to write, about 10 s of compile per size at start, numerics unchecked, and dynamic shapes hang.
5. **Do not pursue:**
   - graph or cache work: both graphs and static caches are already active and worth 17 ms a step
   - the streaming fork's predictor graph: a subset of what runs here
   - CPU-side glue: about 1 ms
   - Beyond 1-4 the step is about 2x the GB10 bandwidth floor. Further gains mean another engine, or the 0.6B model, which is out of this brief.

Clips (24 kHz mono, about 714 KB each, 4.2 MB in all): `bench/704/clips/{live8,f2,f3,f4,ref25,m1024r25ramp358}.wav`, each the same three sentences. KV 1024 alone and KV 1024 + ref25 are byte-identical to live8 and ref25, so they have no clip of their own.
Every command: `bench/704/raw/commands.txt`; job specs are inside each raw JSON.
make lint: results only, no personality.md row moved.

## Follow-up: the distortion on "I" (Ryan: options 2 and 3 distort "I will back you up."; "cut the reference clip at an awkward spot?")

Bench copy at KV 1024 (as live since 16:00:57Z), 17:14-17:58Z. Commands are in `raw/commands.txt` (FOLLOW-UP); raw data in `raw2/`.
His clips are reproduced byte-identically: `ref25.wav` and `live8.wav` against the KV-1024 renders.
- **(1) Live does not have it.** "I" is the clause's first word (onset 40 ms), so it is decoded on chunk 0, in phase 1, with the reference as codec context.
  - Live's first 0.4 s against the codec's one-shot decode of (all reference + all codes): SNR 37.3 / 37.6 / 37.3 dB on the three sentences.
  - Log-spectral distance (LSD) on the "I" frames (80 ms codec frames 0-3) is 2.5-4.1 dB.
  - ref25 against live on "I will back you up.": SNR **-1.5 dB** over the first 0.4 s. LSD on frames 1-3 is 10.0 / 10.6 / 8.3 dB (`raw2/compare.txt`, `compare.py.txt`).
- **(2) Where the cut falls.** The 25-frame context starts at reference frame 100. That frame is inside the 0.4 s pause after "...what you'd like to do," (frames 100-104, -61 to -66 dBFS), not mid-word (`raw2/ref_energy.txt`, 80 ms frames of voice.wav + 0.3 s pad).
  - So the context is [pause, "and I'll do my best to help.", 0.32 s of digital silence]. It already ends in the reference's trailing silence.
  - Moving the cut does not help; more context does. Arms, against live over the first 0.4 s (SNR dB / LSD dB) on s0, s1, s2 ("I will..."):

| context (frames of reference) | s0 | s1 | s2 "I" | LSD on "I" frames 1-3 |
|---|---|---|---|---|
| 25 (option 2) | 14.7 / 5.1 | 10.9 / 5.3 | **-1.5 / 8.8** | 10.0 10.6 8.3 |
| snapped to the pause minimum (frame 104, 21 frames) | 15.6 / 4.9 | 11.4 / 5.3 | -0.3 / 7.5 | 9.7 8.3 5.7 |
| 32 | 13.7 / 4.9 | 9.5 / 5.2 | -2.5 / 9.2 | 9.7 10.8 9.8 |
| 25 + 6 frames of encoded silence after | 14.7 / 5.0 | 10.9 / 5.3 | -1.8 / 9.1 | 9.7 10.8 9.6 |
| encoded silence only (25) | 10.5 / 6.1 | 1.6 / 6.2 | -2.7 / 9.2 | 9.7 10.8 9.7 |
| **40** | 22.3 / 3.4 | 18.4 / 3.8 | **14.2 / 4.0** | 3.3 4.0 4.6 |
| **50** | 23.5 / 3.5 | 21.7 / 4.0 | **18.3 / 4.4** | 3.2 4.9 5.3 |
| 72 (the codec decoder's attention window) | 30.0 / 2.8 | 29.8 / 3.3 | 26.4 / 3.7 | 2.6 3.6 5.0 |

- **(3) Timing** beside option 2, three sentences x 5, 17:32-17:38Z, Tier B idle on 14 of 15 per arm (`raw2/arms_table.txt`), first byte p50 / x real time at KV 1024: live (125 frames) 459 / 1.54; 25 (option 2) 400 / 1.71; 40 406 / 1.68; 50 415 / 1.66; 72 430 / 1.62; with the 3,5,8 ramp (option 3) 25 / 40 / 50 give 187 / 194 / 202 and 1.69 / 1.65 / 1.63.
- **Dry replay**, 155 clauses with ramp 3,5,8, 17:38-17:58Z.
  - About 20 renders per arm had Tier B busy beside them (bench697c stayed active; 711 held), so whole-set dries are inflated: 21 / 32 / 38 for 25 / 40 / 50.
  - On the 27 replies whose clauses were idle in all three arms (`raw2/replay2_idle.txt`), dries / total / first audible p50: 25 3 / 1.70 s / 231 ms; 40 5 / 1.91 s / 247 ms; 50 11 (median 12 ms) / 1.48 s / 244 ms.
  - The morning's fully idle run of 25 gave 17 dries (0.4 s) over all 50 replies.
- **Clips** `bench/704/clips2/`: `snap104`, `r32`, `r25sil6`, `silonly`, `r40`, `r50`, `r72` (.wav, the same three sentences).
- **RECOMMEND 50 frames of reference as phase-1 codec context** (r50), in place of option 2's 25. With the ramp it replaces option 3.
  - It takes "I will back you up." from -1.5 to 18.3 dB against live, and its "I" frames to within about 1-2 dB LSD of live's own distance from the one-shot decode.
  - The cost against option 2 is 15 ms of first byte and 0.05x real time. It is still -44 ms and +0.12x against live.
  - With the ramp: first byte 202 ms and first audible 244 ms p50, its dries short (median 12 ms on the idle subset).
  - If his ear still hears it at 50 (`clips2/r50.wav`), 72 is the next step (26.4 dB), at 430 ms and 1.62x.
  - 40 also clears most of it (14.2 dB), at 6 ms less.
