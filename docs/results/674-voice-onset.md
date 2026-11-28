# 674: the voice starts on its first word (bench on the stand-in, and a proposal)

no-row-moved: a bench on the stand-in and a proposal; no faculty or output of the robot changed, and nothing on the live TTS unit was edited, restarted or read from inside
`docs/architecture/personality.md` is untouched: section 14's expression row is not affected by a bench whose proposal has not been built.

Brief 674 (from planning, amended on Ryan's word "Nice, let's use that fix if possible"). Raw: `bench/674/raw/`; 240 WAVs (35 MB) stay in scratch, listed with sha256 in `raw/wav-manifest.txt`; the two clips for Ryan are in `bench/674/clips/`.

**Verdict.** The silence-token ban (arm b) does nothing on our path: the vocabulary PR 5048's rule derives (digital silence through the speech tokenizer) is **never sampled** in ICL mode, so (b) is byte-identical to (a) on 10 of 10. The amended live build was therefore **not made**. The arm that does the job is the opposite of the brief's hypothesis (2): our `.pt` voice prompt carries **no** trailing silence, and **padding the reference with 0.3 s of digital silence** (arm c03) takes clause-0 onset from p50 550 [480..900] ms to **45 [40..110] ms, 9 of 10 at or under 100 ms**, with no clipped first word or bleed found by the second listen, and first byte and real-time factor unchanged.

## How it ran

- Stand-in: `bench/674/start.sh <scratch>` = `systemd-run --user --unit=bench662d-tts --collect` around `docker run --rm --name bench674-standin` of the live image `faster-qwen3-tts-dgx-spark:local-u026` (sha256 85d459f3...44d16), `127.0.0.1:8015` only, no API key, `--user 1000:1000`. It runs **the live wrapper** `deploy/tts-qwen3-vc/run_server.py` + `voice_store.py` mounted read-only from `/home/ryan/repos/Hexapod` (identical to origin/main 93efd33a by `diff`), through `bench/674/launcher.py` (the bench layer: three rebound names, no clone edit). Config, voice copy and `.pt` copies in scratch `.../scratchpad/674/config`.
- Three starts (05:39:10Z, 05:45Z, 05:52Z, 2026-11-28, box clock), each after MemAvailable > 40 GiB (51.1, 51.1, 50.9 GiB); guard `bench/674/memwatch.sh` as a background job (bench662d-tts is the only systemd-run name allowed); minimum MemAvailable 42.08 GiB, never tripped. Renders 05:39:55Z to 05:55:24Z, 260 rows. Stopped by unit name; unit gone, no container, nothing on 8015.
- Renders: `python3 -I bench/674/run_arms.py bench/674 <scratch> <arms>`; the ten 662d clause-0 texts (`texts.json`), seed 1234, chunk 8, `response_format=pcm`, sampling defaults of the live wrapper (0.8 / 50 / 0.9), `non_streaming_mode=True`. Onset = first 10 ms frame within 20 dB of the clip's own peak. First byte = request to first PCM byte. xrt = audio s / wall s, request to last byte.
- Second listen: `bench/674/listen.py <scratch> <arms>` (live venv python, the env of the rules): bench 279's route, production's multipart shape to the second pass on `192.168.88.3:18804`, one request at a time, as a client. `head` = first 1.0 s from onset-100 ms; `full` = whole clip. 279's by-path loader of `second_pass.py` no longer imports (`from .turn_end import ...` added since), so the package is imported normally and 279's `post()` reproduced field for field.
- Table: `python3 -I bench/674/summarize.py bench/674 <scratch>` (`raw/table.md`). Token record: `raw/tokens.jsonl` (first 24 codebook-0 tokens of every generation); prompt and silence-set derivation: `raw/prep.json`.

## The arms

| arm | what | onset p50 [min..max] ms | <=100 | first byte p50 | xrt p50 | bed dB | clip | bleed |
|---|---|---|---|---|---|---|---|---|
| a | as live | 550 [480..900] | 0 | 539 | 1.27 | -98 | 0/10 | 0/10 |
| a_again | as live, last | 550 [480..900] | 0 | 531 | 1.28 | -98 | - | - |
| b | ban 3 frames, PR 5048 set (zeros) | 550 [480..900] | 0 | 532 | 1.27 | -98 | =a | =a |
| b_ctx | ban 3, set = zeros encoded after the reference | 545 [230..720] | 0 | 533 | 1.27 | -99 | 0/10 | 0/10 |
| b_obs | ban 3, the five opening ids seen in (a) (oracle) | 485 [220..560] | 0 | 534 | 1.25 | -98 | 0/10 | 0/10 |
| c0 | fresh prompt, no pad (append_silence=False) | 550 [480..900] | 0 | 541 | 1.27 | -98 | =a | =a |
| c2 | pad 0.1 s | 420 [280..1150] | 0 | 539 | 1.28 | -77 | 0/10 | 0/10 |
| **c03** | **pad 0.3 s** | **45 [40..110]** | **9** | 544 | 1.23 | -66 | **0/10** | **0/10** |
| c05 | pad 0.5 s (upstream's default) | 105 [50..570] | 5 | 531 | 1.25 | -72 | 0/10 | 0/10 |
| c05_ban / c05_ctx | c05 + ban (either set) | 105 [50..570] | 5 | 536 | 1.23 | -72 | =c05 | =c05 |
| c10 | pad 1.0 s | 90 [40..380] | 7 | 543 | 1.25 | -96 | 0/10 | 0/10 |
| d | x-vector only | 575 [420..710] | 0 | 460 | 1.46 | -102 | 0/10 | 0/10 |
| d_ban | x-vector only + ban 3 (zeros) | 65 [30..200] | 7 | 466 | 1.46 | -49 | 0/10 | 0/10 |
| e0 sad / thoughtful / curious | as live + style | 750 / 800 / 840 | 0 / 0 / 0 | ~535 | 1.28 | -65 | 0/30 | 0/30 |
| e_ban_sad | ban 3 + sad | 750 [520..1140] | 0 | 539 | 1.28 | -65 | =e0 | =e0 |
| e sad / thoughtful / curious | pad 0.5 s + style | 250 / 175 / 120 | 3 / 4 / 5 | ~545 | 1.24 | -60..-63 | 0/30 | 0/30 |
| e03 sad / thoughtful / curious | pad 0.3 s + style | 315 / 435 / 205 | 4 / 3 / 4 | ~535 | 1.25 | -73..-80 | 0/30 | 0/30 |

"bed" = median level before the onset (clips with onset >= 100 ms). "=a" means byte-identical WAVs (`cmp`, 10 of 10 for b and c0 against a; a_again against a; e_ban_sad against e0_sad; c05 re-rendered after a restart, identical). Clip / bleed: a head transcript not starting with the text's first word and not containing it / with words before it. Full per-clip transcripts are in `raw/listen.jsonl`; every one of 180 listened clips starts with the text's first word.

## What the opening silence is

Every as-live generation opens on the same codebook-0 tokens, `1592, 468, 913, 716, 1362` (then `2` or `1965`), for every text (`raw/tokens.jsonl`): five or six 80 ms frames of digital silence (-98 dB), which is the 480-550 ms. The model is continuing the reference: `voice.wav` (9.68 s) ends on the last syllable of "help" (the last frames at -45..-51 dBFS, then the file ends), so the prompt's last codec frame is speech and the talker first "finishes" with a pause.

- **Our path never appends silence.** The live wrapper passes a precomputed `voice_clone_prompt` (`run_server.py:480`), which bypasses faster-qwen3-tts's `append_silence` entirely (`model.py:224-249`; the 0.5 s is applied only on the from-reference path, `model.py:375`). The `.pt` was built by upstream's `openai_server.py:315`, `create_voice_clone_prompt(ref_audio, [ref_text])` on the unpadded path: its `ref_code` is 121 frames and its tail equals a fresh unpadded encode (`raw/prep.json`), and c0 renders byte-identically to a. So (c) "append_silence=False" **is** the live state, and (c2)'s length knob works in the other direction: pad.
- **Why the ban misses.** Two seconds of zeros encode, on codebook 0, to `212, 215, 462, 619, 706, 1181, 1657, 1995`. None of them occurs in any ICL-mode opening. Encoding the zeros after the reference gives a different set (`58, 164, 898, 913, 1362, 1657, 1687`); banning it, or even the five ids actually observed, only moves the model to other quiet tokens (`1751, 1841`, `1739, 58`; onsets 485-545). In x-vector-only mode the opening **is** the zeros set (`1995, 215, 212, 1181, 462`), which is why the ban works there (d_ban 65 ms): that is PR 5048's case, not ours.
- **The ban is reachable without patching the clone.** Codebook 0 is sampled outside the captured graphs, `faster_qwen3_tts/streaming.py:82` (after the HF prefill) and `:144` (after `talker_graph.run` at `:135`); the predictor graph samples codebooks 1-15 only. `launcher.py` rebinds `streaming.sample_logits` and `streaming.fast_generate_streaming` (imported at call time, `model.py:928`).

## (f) The fast path, and Tier B

- **CUDA graphs are in force on the live unit.** Its log (`~/.local/state/hexapod/log/tts-qwen3-vc.log`, read only) carries `CUDA graphs captured and ready`, `CUDA warmup complete — server ready`, and both `CUDA graph captured!` (predictor) and `Talker CUDA graph captured!` at its last start; the image's torch is `2.14.0+cu130` (`docker run --rm --entrypoint python3 <image> -c 'import torch; ...'`, no GPU), above 2.5.1; the wrapper never passes `parity_mode`, so `fast_generate_streaming` runs (`model.py:959`).
- **The live unit's own rate**, from that log's `tts.chunk` lines dated 2026-11-27/28 (1,420 mid-stream chunks): 640 ms of audio per chunk at p50 **1.48x** real time (p10 1.29, p90 1.51); chunk 0 at p50 582 ms after accept (n 387).
- **The stand-in, Tier B idle against Tier B answering, observed and never loaded** (vLLM `/metrics` on `:8004` read before and after each render): idle, 255 renders, xrt p50 **1.26** [1.17..1.48]; answering, 5 renders that overlapped natural Tier B traffic: **0.62 to 1.00x**, and first byte up to 1,688 / 1,696 / 1,762 ms against ~540 idle (`d` k0-1, `c05_ban` k8, `e03_curious` k4-5). Whether the live TTS was also speaking during those five is not separable from here. Under Tier B load the 1.7B falls below real time on this box, which no onset fix touches.
- Upstream's 1.66-1.87x at chunk 8 is not reached: the stand-in's idle 1.26 includes the ~540 ms to first byte; the live log's mid-stream 1.48 is the closer comparison.

## The proposal (not a change)

**Build the live voice prompt from the reference padded with 0.3 s of digital silence** (arm c03): regenerate `speakers/ref_voice.pt` with `create_voice_clone_prompt((voice.wav + 0.3 s zeros, 24000), ref_text)`, and pad in `voice_store` for a cloned voice the same way. It is data, not code on the synthesis path: the wrapper, sampler, image and request are unchanged, and the way back is the current `ref_voice.pt` (kept). Measured: onset 45 [40..110] ms, 9 of 10 at or under 100; first byte 544 ms against 539; xrt 1.23 against 1.27 (inside the idle spread 1.17-1.48); 0 of 10 clipped or bled; the prefill is three frames longer. With styles the pad helps (sad 750 -> 315, thoughtful 800 -> 435, curious 840 -> 205) but about half of styled clips still open on a bed (-73..-80 dB) for 400-700 ms: the bed does not go.

Why 0.3 and not upstream's 0.5: 0.5 leaves one clip at 570 (k9) and 1.0 one at 380 (k3); 0.1 is erratic (280..1,150). The 0.3 figure is one seed on ten texts; a second seed before landing it is the honest next step.

Not proposed: x-vector-only (d, d_ban). d_ban opens at 65 ms and raises xrt to 1.46 (10-token prefill), but it drops the ICL prompt the clone was chosen on, instruct is unreliable in that mode (upstream's own warning, `model.py:439`), and its opening bed is -49 dB.

**The two clips, one sentence ("I'll back you up. But I'm doing it lying down.", k0):**
- as live: `bench/674/clips/as-live-a-0.wav` (onset 480 ms)
- the proposal: `bench/674/clips/proposal-c03-0.wav` (onset 40 ms)

## The amended part: the live ban, not built

Ryan's amendment made (b) a live change if it met all five conditions on the stand-in. It met none of the onset condition (0 of 10 under ~100 ms; byte-identical to as-live), so no change was made to `deploy/tts-qwen3-vc/run_server.py` and no switch exists. Nothing on the live path would need a new install for such a layer (it uses only torch and the image's own modules, as `launcher.py` does), but there is nothing to build: the ban addresses the x-vector-only case, which the live unit does not run.

## 674b: the second seed, and the padded prompt for the live voice

On Ryan's "yes" to the padded reference. Stand-in started 06:16:40Z (MemAvailable 51.0 GiB; guard as before), the files exactly as benched (no prompt rebuilt on this start; `c_sil03.pt` sha256 `27e01afa...dd47` before and after), seed **4321** in place of 1234 (`bench/674/voices-seed2.json`), same ten texts, same commands:

| arm | onset p50 [min..max] ms | <=100 | <=150 | first byte p50 | xrt p50 | clip | bleed |
|---|---|---|---|---|---|---|---|
| a_s2, as live | 510 [400..940] | 0 | 0 | 532 | 1.29 | 0/10 | 0/10 |
| c03_s2, pad 0.3 s | **110 [40..730]** | 4 | 8 | 552 | 1.24 | 0/10 | 0/10 |

Per clip, c03_s2: 40 40 50 110 730 270 110 130 120 40. The as-live opening is again the same five tokens; c03's openings are speech tokens. **The p50 is 110 ms, against the "under ~100 ms" bar**: within one 80 ms codec frame of it, but over it, with two late clips (k4 730, k5 270) where seed 1234 had none past 110. Over both seeds (20 clips) the p50 is 80 ms and 15 of 20 are at or under 130. Nothing is clipped and nothing bleeds on either seed. The padded prompt is prepared below; whether 110 holds the bar is planning's call before the swap.

The prompt: the live store `~/.local/state/hexapod/tts-voices/` is mounted read-write by the live container (`/config`), so the new file is written in scratch, not beside the live one, and committed as `bench/674/ref_voice-pad03.pt` (sha256 `27e01afa18f103620e73bb6c4db1afa2f38ca72d0fc079570475a2638e3edd47`). It is built by the same step as the live `ref_voice.pt`: an unpadded build this way (`c_sil0.pt`) is tensor-equal to the live file in `ref_code` (121 x 16) and `ref_spk_embedding` (2048, bf16), checked in a `--network none` CPU run of the image (`bench/674/cmp_pt.py`). `deploy/models.md` records the hashes. Cloned voices get the same pad when registered: `voice_store.PAD_S` = 0.3 s (`TTS_REF_PAD_S`, on by default), tests `tests/deploy/test_674_cloned_voice_padded.py` (5, seen red first).
