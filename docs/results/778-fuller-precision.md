# 778: what fuller precision costs on both listens, and boosting once the tokenizer is in

Brief 778 (planning, Ryan's word): "let's test the cost of using the fuller
precision model(s)". It serves `personality.md` 2.5 and moves no audit row, because it is a measurement. Planning's step 0 was added after the
brief: build the streaming model again with its tokenizer embedded and rerun
777's boost arms. This is a measurement only. Nothing live was switched, and the
live units and unit files were not touched.

## 1. The builds

- **Converter:** NeMo-Speech.cpp `convert_model.py` at tag `v0.1.0`, commit
  `4f9676226f667d14608487df744f375db87127f8`, the same route 710b used. It came as
  GitHub's tag tarball, and the tag's sha was read from the GitHub API. It ran in a
  venv in scratch built from the tag's `requirements.txt` (torch 2.6.0+cpu,
  numpy 1.26.4, sentencepiece 0.2.3). Command and output: `bench/778/convert.sh`,
  `convert.log`.
- **Source weights:** each model's `.nemo` was downloaded anonymously from its own
  Hugging Face repo at the pinned revision (`--revision`, `--cache-dir` in scratch,
  telemetry off). Streaming: `nvidia/nemotron-speech-streaming-en-0.6b@ebe59e5a…`.
  Parakeet: `nvidia/parakeet-tdt-0.6b-v2@c00e3877…`. The scratch cache was deleted
  afterwards.
- **Types:** the ASR converter offers `f16, bf16, q8_0, q4_k, q5_k, q6_k, nvfp4,
  mxfp4` (`conversion/registry.py:103`). **Nothing above f16 is offered:** ASR has no
  f32, and bf16 is the same width as f16. In the f16 build the linear weights are
  F16 and the remaining 349 or 397 tensors are F32, exactly as in q8_0
  (`dtype tally`).
- **Tokenizer:** **yes, the converter embeds it.** Every new build carries
  `asr.tokenizer.spm_model`. The live streaming q8 file, which was downloaded
  rather than converted, does not (read with `gguf.GGUFReader`). That is why
  777's boost was inert.
- New files sit beside the q8 files, and no live file was overwritten:
  - `.../nemotron-speech-streaming-en-0.6b/ebe59e5a…/nemotron-speech-streaming-en-0.6b.q8_0.spm.gguf`,
    700,207,744 B, sha256 `94a0d24d…3817`;
  - `.../nemotron-speech-streaming-en-0.6b/ebe59e5a…/nemotron-speech-streaming-en-0.6b.f16.gguf`,
    1,278,374,080 B, sha256 `1961e3c6…7f7d`;
  - `.../parakeet-tdt-0.6b-v2/c00e3877…/parakeet-tdt-0.6b-v2.f16.gguf`,
    1,278,057,440 B, sha256 `b15e5909…74bc`.
- Disk before: 343 GB free (`df -h /home`). The conversions took 5 to 23 s each
  with a peak RSS of 3.5 to 5.0 GB. MemAvailable never went below 45.4 GiB
  (`convert.log`, `drive.log`).

## 2. The run

- One stand-in at a time on 127.0.0.1:18878 (`systemd-run --user
  --unit=stt778-standin --collect`), using the live argv with no key and, for the
  streaming builds, `--asr.batching.enabled=false`. Every phase ran under the
  bench guard (`origin/review/benchguard`). His last turn was 04:53:32Z and no
  phase was stopped. Driver: `bench/778/drive.sh`, log `drive.log`.
- **Clips:** the 149 clips of 777's sets (a), (b) and trim
  (`origin/review/777:bench/777/clip_sets.json`), copied from gx10-1 and deleted by
  exact path afterwards. No audio is committed. The known losses run first.
- **Second listen:** `bench778.py second`, one warm-up request and then every clip
  once through `/v1/audio/transcriptions`. Return time is measured at the client.
- **Streaming:** `bench778.py stream`, one socket per clip at boost 0, 100 ms
  frames sent at real time. "First partial" is the time from the first frame sent
  to the first `delta`, so it includes the clip's own lead-in (the 1.0 s pre-roll
  plus his onset). It compares the builds with each other, not with the live
  partial. "Commit to final" is the time from `input_audio_buffer.commit` to
  `completed`.
- **GPU memory:** `nvidia-smi --query-compute-apps` for the stand-in's PID, once
  loaded and again after the run.
- Summary: `python3 -I bench/778/analyse778.py <raw> ended.txt`, which writes
  `bench/778/summary.txt`. `ended.txt` is brain.log's `voice: turn ended` lines,
  used for the first listen's text on rows older than 04:43:55Z.

## 3. The table

| model | precision | file | GPU held (loaded, after run) | second listen return median / p95 | streaming first partial median / p95 | streaming commit-to-final median / p95 |
|---|---|---|---|---|---|---|
| parakeet-tdt-0.6b-v2 | q8_0 (live file) | 700.1 MB | 898 / 1001 MiB | 14.1 / 27.4 ms | - | - |
| parakeet-tdt-0.6b-v2 | f16 | 1278.1 MB | 1466 / 1584 MiB | 37.6 / 47.7 ms | - | - |
| nemotron-streaming | q8_0 (live file, no tokenizer) | 699.9 MB | 1094 / 1098 MiB | - | 1247 / 1947 ms (n=104) | 14.7 / 56.0 ms |
| nemotron-streaming | q8_0 + tokenizer | 700.2 MB | 1094 / 1098 MiB | - | 1248 / 1948 ms (n=104) | 14.7 / 55.9 ms |
| nemotron-streaming | f16 + tokenizer | 1278.4 MB | 1677 / 1679 MiB | - | 1249 / 1949 ms (n=103) | 20.9 / 62.3 ms |

Each row is n=149. The streaming first partial is missing on 45 or 46 clips
whose words came only with the final. A clip runs 2.18 s at the median and 12.9 s
at most, 480 s in all.

## 4. Every clip whose text differs from q8's (words, case and punctuation ignored)

**Second listen, f16 against q8: 11 of 149** (15 counting punctuation).
None of them is a known-wrong clip.

| clip | first listen | q8 | f16 |
|---|---|---|---|
| 12-02 19:52:25.578Z | And he's having like a separate retro with like Josh and Robert only. | …with like Josh and Robert only. | …with like Joshua Robert only. |
| 12-02 19:56:19.162Z | I don't think either Josh or Robert are either new scope… a process I'd like to see? | …not a process I used for Team? | …not a process I used to see? |
| 12-03 00:03:59.602Z | Like is it worth a thousand items yet? | I'm like, is it over a thousand arguments yet? | …a thousand urgents yet? |
| 12-03 00:57:20.866Z | Well, I like is one of my coworkers… | …testing your voice to recognition… | …testing your voice recognition… |
| 12-03 03:46:12.760Z | Yeah. | Yeah. | Yeah, cardio. |
| 12-03 22:20:27.477Z | Classified informat | Pass the file information. | Pass the power information. |
| 12-03 22:29:47.720Z | Got a M uh live with a measly seventy seven inches? | Got to live with a measly 77 inches. | Gotta live with… |
| 12-03 23:17:18.684Z | Robot. | Romato. | Remote. |
| 12-04 01:22:41.659Z | Robot | Robot. | Yeah. |
| 12-04 02:36:03.254Z | The bisons lay this fire | The Boston Slightest Fire. | The Boston Slay this Fire. |
| 12-04 04:35:09.456Z | What if you named after the vagrants the alley? | …the alley sites. | …the alley signs. |

**Streaming, both rebuilds against the live q8 file: 4 of 149.**

| clip | first listen (live) | q8 (live file) | q8 + tokenizer | f16 + tokenizer |
|---|---|---|---|---|
| 12-04 03:09:57.379Z | Hi Robot | Hi robot | Hi robot | Hi Rob |
| 12-04 03:11:10.206Z | Yeah, he is usually like really tough. | …he is… | …he's… | …he is… |
| 12-04 04:45:20.137Z | Eventually | Ben should be. | Eventually | Then should be |
| 12-04 04:50:15.888Z (said "You need a nap.", stood text) | You need a nap. | You need an app | You need a nap | You need a nap |

**The known-wrong clips under every build:**

| clip | he said | first listen (live) | para q8 | para f16 | stream q8 | stream q8+tok | stream f16 |
|---|---|---|---|---|---|---|---|
| 04:47:55.387Z | Hey Robot | Hey Robot. | A robot? | A robot? | A rob | A rob | A rob |
| 04:49:06.957Z | Sleepy | Sleepy | Slippy. | Slippy. | Sleepy | Sleepy | Sleepy |
| 04:49:36.723Z | You need a nap | You need enough | You need enough. | You need enough. | You need enough | You need enough | You need enough |
| 04:44:20.448Z | (not known) | I don't really wan | But I'll leave a water. | But I'll leave a water. | I don't really | I don't really | I don't really |

**Which precision changed which known-wrong clip: none.** f16 leaves all four
known-wrong clips as q8 has them, on both models. The one "nap" the rebuilds get
right (04:50:15Z) is right in q8 + tokenizer as well, so the conversion did that,
not f16.

## 5. Step 0: boosting with the tokenizer embedded (777's arms over (a) and (b))

Command: `bench778.py boost` (socket fed as fast as it is taken), then
`python3 -I bench/778/analyse777.py bench/778/boost_stream-<build>.jsonl`.
Every invented and changed transcript is listed in `bench/778/boost_q8spm.txt`
and `bench/778/boost_f16.txt`.

| build | boost | (a) names right | (a) "robot" right | (b) clips with a name invented | (b) changed vs 0 |
|---|---|---|---|---|---|
| q8 + tokenizer | 0 | 26/51 | 19/30 | 0 | - |
| q8 + tokenizer | 5, 10, 20 (identical) | 34/51 | 21/30 | 19/49 | 20/49 |
| f16 + tokenizer | 0 | 26/51 | 19/30 | 0 | - |
| f16 + tokenizer | 5, 10, 20 (identical) | 34/51 | 21/30 | 20/49 | 21/49 |

Boosting now works: it fixes "Richie", "Reggie" and "Rigi" to "Reachy" (5 clips), "Alison" to
"Allison", "Hey. Rob" to "Hey Robot.", and "Rob." to "Robot.". Boosts 5, 10 and 20
give identical text, which is consistent with the server's RNNT clamp
(`boosting_max_boost` 5.0). **Every boost invents names, so by 777's rule no
boost is taken.**

The 20 changed (b) transcripts on q8 + tokenizer (boost 0 → 5), in full in
`boost_q8spm.txt`:
- "Robert" → "Robot" (x5, incl. "Josh nor Robert" → "John Robot")
- "Jerome" → "John" (x2)
- "sprint review" → "someone review"
- "ACOM" / "A.C.O.M." / "Alice" → "Alec"
- "Easily care that much" → "Hey Robot"
- "ask for a minute" → "ask Robot"
- "Heavy rain" → "Hi Robot"
- "The Bisons lay this fire" → "DevOps engineer someone."
- "No, I said sleepy" → "No, I said someone."
- "I'm asking which change the price is." → "Alec Alec"
- "product manager for you" → "product manager ry"

The (a) set also gains wrong names: "measly" → "Alec", "Act Three" → "Alec
Three", "decks" → "DevOps eng", "Just so paltry" → "John's so paltry".

f16 adds one more: 04:49:06Z "Sleepy" → "someone".

04:47:55Z stays "A Rob" at every boost.

Lower boosts (1 to 4) were not in the brief's arms and were not run.

## 6. 778b: right context and low boosts (streaming q8_0 + tokenizer)

Command: `bash bench/778/778b/drive778b.sh`, then `python3 -I bench/778/778b/analyse778b.py <raw> sets.json <arms>`.
The stand-in serves `…q8_0.spm.gguf` with `--asr.streaming.rnnt_right_context=R`. Each arm runs all 149 clips, fed at real time, under the bench guard.
The guard stopped three attempts at his onset (R=6 once, R=1 boost 1 twice) and refused 25 starts; each stopped arm was rerun from the start (`drive.log`).
Supported values for R are {0, 1, 6, 13}. They come from the model card at the pinned revision (README lines 319 and 350–354, `att_context_size` [70,R]), and the GGUF's `asr.encoder.train_right_ctx` is 13.
-1 is logged as `right=13 … step=1120ms` (`serverlog_Rmax.txt`).

| arm | (a) names right | (b) clips with a name invented | 04:47:55 (Hey Robot) | 04:49:06 (Sleepy) | 04:49:36 (You need a nap) | 04:44:20 | first partial ms median / p95 | commit-to-final ms median / p95 |
|---|---|---|---|---|---|---|---|---|
| R=1, boost 0 (live setting) | 26/51 | 0/49 | A rob | Sleepy | You need enough | I don't really | 1247 / 1947 | 14.1 / 55.5 |
| R=6, boost 0 | 33/51 | 1/49 | **Hey Robot.** | Sleepy. | You need enough. | I don't really wanna. | 1647 / 1653 | 13.7 / 58.2 |
| R=-1 (13), boost 0 | 30/51 | 1/49 | Hey R. R.? | Sleepy. | You need enough. | I don't really wanna. | 1253 / 2266 | 20.1 / 62.0 |
| R=1, boost 1 | 28/51 | 1/49 | A rob | Sleepy | You need enough | I don't really | 1248 / 1948 | 14.7 / 56.2 |
| R=1, boost 2 | 30/51 | 2/49 | A rob | Sleepy | You need enough | I don't really | 1248 / 1947 | 15.0 / 56.2 |
| R=1, boost 3 | 35/51 | 9/49 | A rob | Sleepy | You need enough | I don't really | 1248 / 1947 | 14.9 / 56.3 |

Notes on the table:
- **Clips without a first partial:** 45 (R=1), 48 (R=6) and 62 (R=13) clips had no first partial. Partials arrive once per chunk (160, 560 or 1120 ms), so the medians are quantised to that step.
- **The single "invention" at R=6 and R=13** is the same clip at boost 0: 12-03 22:16:02Z, stood text "Alex…", heard "Alec…". Parakeet hears it the same way at boost 0 (777).
- **Boosts 1 and 2** invent "Allison" and "Alec/Reachy/John/someone" on 04:35:09Z and 19:52:25Z.
- **Boost 3** brings back 777's pattern on 9 clips: "Robert" becomes "Robot", "Jerome" becomes "John", plus "ask Robot". Every invented transcript is in `summary778b.txt`.
- **PP_MIN_NS:** the array's `PP_MIN_NS` has been 0.5 since 06:12:33Z (it was 0.15). Every clip here was recorded before that, so no arm is affected.
