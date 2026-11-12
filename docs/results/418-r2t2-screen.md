# 418: the R2T2 screen (a measurement)

Box gx10-2, bench only, 2026-11-12. Brief `docs/tasks/418-the-r2t2-screen.md`; the planning
ruling of 2026-11-12 16:36Z ran it on the 200 clips the ring held (15.5 h), not on a day.
Raw in `bench/418/raw/`. Every number below names the file and the command it came from.
This replaces the 2026-11-10 stop at part 1 (a9fa3043, no audio kept; its raw
`bench/418/audio-kept-check.txt` stays); brief 428's clip ring unblocked it.

## Verdict

On 60 of his voice turns, R2T2 streamed at 160 ms with U=1 scores **WER 7.89 %** against the
corrected second-pass reference (9.46 % against the verbatim one), U=0 scores **11.36 %**
(12.62 %). On the 47 turns where the live first pass's text survives on a row, the first pass
scores **8.52 %** and R2T2 U=1 **6.67 %**. So R2T2 U=1 is about as good as the first pass and
**not shown to be as good as the second pass** on his audio. Its first committed word lands with
the live first pass's first (revisable) partial at U=1 (p50 1069 vs 1050 ms from the clip's
start) and about 170 ms earlier at U=0 (880 ms). The reference is the second pass itself, so
arm 2 cannot lose here (see Limits).

## Versions

- R2T2 checkpoint `netease-youdao/Confucius4-R2T2` @ `d07b4a593610c16074cfc941fba052a7a12eeda3`,
  `model.safetensors` sha256 `cc4d5324…4610dc` (4,076,191,640 B), matching HF's LFS oid
  (`bench-archive/418/checkpoint.sha256`). In `~/bench-archive/418/Confucius4-R2T2/`.
- R2T2 code: github `netease-youdao/Confucius4-R2T2` @ `72b81be7` (2026-11-06), the functions this
  run calls in `r2t2/r2t2_asr.py` and `example.py` read before it ran, and the file grepped for
  network, subprocess and eval calls (none). `qwen_asr` 0.0.6 wheel
  (sha256 `b9c55a38…c2dfd3`) unpacked in `~/bench-archive/418/site/`, never pip-installed.
- Runtime: image `vllm/vllm-openai:v0.33.0` (`sha256:d825baf9…`, already on the box, nothing
  pulled): vllm 0.33.0, torch 2.14.0+cu130, transformers 5.20.2, Python 3.12.3
  (`raw/r2t2_runs.jsonl` line 1). No venv was made; the live venv was not touched.
- Live arms as the rows name them: first pass nemo-speech 0.1.0 with
  `nemotron-speech-streaming-en-0.6b.q8_0` (`deploy/gx10-2/stt-nemo-speech.service`); second
  pass `parakeet-tdt` (`second_pass_model` on all 60 rows).

## How it ran

- `bench/418/run_bench.sh 0.08`, under `systemd-run --user --unit=bench418-r2t2 --collect
  -p RuntimeMaxSec=660`: one container `bench418-r2t2`, `--network none` (no listener at all,
  stricter than 127.0.0.1, so no turn can reach any session), `--memory 24g`, the clips read-only.
  `python3 -I /b/r2t2_bench.py`: vLLM in-process, `max_model_len 2048`, `max_num_seqs 1`,
  `language="English"`, no context or hotwords, seed 0.
- The streaming loop is `example.py`'s `run_streaming` (chunk 160 ms, look-ahead 160 ms on the
  first chunk, `unfixed_chunk_num 0`, the adaptive `max_new_tokens`), with a clock around each call.
- Two shims, both in `r2t2_bench.py`: qwen_asr's transformers backend targets transformers 4.57
  and fails on 5.20 (`TypeError` in `check_model_inputs`), so it is pointed at transformers' native
  `Qwen3ASR*` classes; librosa, soundfile and nagisa exist as empty modules only while qwen_asr
  imports (audio is handed over as 16 kHz float arrays; no forced aligner). vLLM serves the
  checkpoint with its native `Qwen3ASRForConditionalGeneration`.
- One warm-up clip outside the set (`20261112T010646.494Z`, overheard) per U, not scored.
- Wall clock (`raw/r2t2_runs.jsonl` `t_wall`): start 16:47:16Z, loaded at +145.7 s (load 142.3 s,
  compile 14.2 s), 120 runs done at +257.1 s, container exited 16:51:33Z. The 600 s budget was
  inside the harness and was not reached; nothing longer was run.

## Memory

- Read before the start (16:46:56Z, `/proc/meminfo`): MemAvailable 42.07 GiB, MemFree 11.23 GiB,
  MemTotal 121.63 GiB. **The brief says MemFree after Ryan's root drop_caches; this session has
  no root, so MemAvailable stands in for it.**
- Floors (`deploy/gx10-2/`): `tier-b-qwen36-a3b-watchdog.service` `--mem-floor-gib 16
  --pressure-ceil 20`; no other live unit carries a floor (grep of the unit files).
- Headroom = 42.07 − 16 − 8 margin = **18.07 GiB**. Chosen **`gpu_memory_utilization` 0.08**
  = 9.73 GiB of the 121.63 GiB pool, plus about 3 GiB host. vLLM's own line (`raw/bench_journal.txt`):
  free 39.78 GiB at startup, weights + non-torch 4.72 GiB, peak activation 1.05 GiB, KV 3.96 GiB
  (37,056 tokens).
- Peak of the bench process: VmHWM 5.80 GiB (6,081,584 kB), torch max allocated 8.02 GiB,
  container cgroup `memory.peak` 5.99 GiB. Box-level: MemAvailable 42.13 → min **29.28 GiB**
  (−12.85 GiB), 13.3 GiB above the 16 GiB floor; PSI memory `some avg10` max 4.46 against
  the 20 ceiling (`raw/mem.tsv`, 1 Hz, `bench/418/memsample.sh` as unit `bench418-mem`).
- After: the container exited by itself (`--rm`); the sampler was stopped by its unit name.
  MemAvailable **43.15 GiB** at 16:51:53Z (from 42.13 at 16:47:13Z): the memory came back. The
  watchdog log's last line is still its 13:34:04Z start; it never acted.

## The set (60 of his voice turns)

- Clips: the frozen copy `~/bench-archive/418/clips/` (200 .wav, 01:06:46Z to 16:36:04Z), only.
- Rows: `ssh ryan@192.168.88.1 'python3 -I -' < bench/418/query_rows.py` (NAMES filled with
  the 200 file names; sqlite opened `?mode=ro`), clock 16:43:17.964Z → `raw/rows.jsonl`.
- **The join**: the clip's file name equals the basename of `clip_path` on the gateway's
  `turn_marks` ledger row (brief 428 names the file on the row; 200 of 200 matched exactly
  once); `turn_cut.turn_marks_id` = that row's id; the `turns` row is the session's `user` row
  within 250 ms of the `turn_marks` ledger ts (192 of 200 had one; offsets −20 to +231 ms).
- Population: `turns.source IN ('voice','web')` on the live session `reachy` (115 of the 200
  are `overheard`, 8 have no turn): 77; 74 after requiring `len(turns.text) ==
  transcript_chars`; the first 60 by sha1 of the clip name (`python3 -I bench/418/select_set.py
  bench/418/raw` → `raw/set60.json`). 317 reference words, clips 1.0-10.6 s (p50 1.9 s).

## The three arms' texts

- **Arm 2 (second pass)**: `turns.text`, which is parakeet-tdt's text with the brain's name
  fixups (`brain/turn/fixups.py`) applied; `stt_source` is `second_pass` on all 60.
- **Arm 1 (first pass final)**: no row carries it (`second_pass.py`: "No text is ever logged or
  put on a row"). It is recovered where the rows prove it: `texts_differ` false (27, the same
  text up to case), or the `turn_cut.partial` at commit when `streaming_chars` is its length or
  one more, the final's trailing mark (20). For **13 of 60 it is not on any row** (the final grew
  after the commit); arm 1 is scored on the 47, and every arm is also given on the same 47.
- **Reference**: the second pass verbatim, and a corrected copy. Five corrections, none by ear
  (this session cannot listen), listed in `raw/reference_corrections.json`: three spellings of the
  robot's name in a greeting (Regia, Ricky, Reacy → Reachy), "say get back" → "say it back"
  (his previous turn), "a meter" → "a meeting" (the overheard meeting follows).
- Scoring (`python3 -I bench/418/score.py bench/418/raw > raw/score.txt`): corpus WER = word
  edits / reference words, lower-cased, punctuation dropped, favourite/gonna/cause equated; the
  brain's fixup table applied to every hypothesis as the brain applies it to a turn
  (without it, +1 to +3 edits, `no-fixup` columns in `raw/score.txt`). Per clip: `raw/per_clip.tsv`.

## WER

| arm | all 60, verbatim ref | all 60, corrected ref | 47 with arm 1, either ref |
|---|---|---|---|
| 1 live first pass (final) | not on the rows for 13 | not on the rows for 13 | **8.52 %** (23/270) |
| 2 live second pass | 0.00 % (by construction) | **1.58 %** (5/317) | 0.00 % |
| 3 R2T2 160 ms U=1 | 9.46 % (30/317) | **7.89 %** (25/317) | **6.67 %** (18/270) |
| 3 R2T2 160 ms U=0 | 12.62 % (40/317) | **11.36 %** (36/317) | **9.63 %** (26/270) |

Agreement, no reference involved (47): first pass vs second pass 8.52 %, R2T2 U=1 vs first pass
8.46 %, R2T2 U=0 vs U=1 8.78 % (all 60). Where R2T2 differs it is often plausibly right
("I'll look into it" for the row's "All look into it", "less dumb" for "lost them") and sometimes
plainly wrong ("Arrowbot" for "Hey robot" at U=0, "True" for "Two", an invented "Of all the
things" head on one clip at both U); only listening decides those, which is why the table is
not a verdict on the second pass.

## Latency

R2T2, on the chunk clock (`score.py`): a real-time feed is simulated, chunk k is ready at its
audio end, emit_k = max(audio_end_k, emit_{k−1}) + its measured compute; the finish call follows
the last chunk. The compute is this run's, at max_num_seqs 1 beside the live engines.

| | U=1 | U=0 |
|---|---|---|
| first committed word, ms from the clip's start, p50 / p90 | **1069 / 1393** | **880 / 1031** |
| the same from the VAD open (clip start + 0.5 s pre-roll) | 569 / 893 | 380 / 531 |
| time to final, ms after the clip's last sample, p50 / p90 / max | **68 / 97 / 215** | **38 / 48 / 78** |
| compute per 160 ms call, p50 / p90 ms | 59.8 / 94.6 | 44.4 / 72.5 |
| compute / audio | 0.40 | 0.30 |
| a committed word later changed (of 934 calls) | 3 | 0 |

Live arms, from the 60 `turn_marks` rows (`marks_ms`, relative to the VAD speech end; 59 have a
commit mark, 56 are anchored on speech_end): first pass final **43 ms p50 / 99 p90 after the
commit** (555 / 611 after speech end); second pass lands at final + `second_pass_ms` = **60 /
133 ms after the commit** (571 / 648 after speech end); `turns.ts − anchor_ts` 579 / 675 ms. The
endpointer's wait (commit − speech_end) is 512 ms on all 56. The live first partial (revisable)
is 1050 ms p50 from the clip's start (52 rows). The clip ends at the take, just after the
first-pass final, so R2T2's "after the last sample" compares with "after the commit".

## Limits

- The reference is the second pass, so arm 2's 0 % and 1.58 % say nothing about its own errors.
  A verdict needs references written by ear (Ryan's, or his read of `raw/per_clip.tsv`).
- n is small: 60 turns, 317 words, mostly short greetings (p50 1.9 s, 2 words); one clip with
  35 words is 11 % of the reference.
- Arm 1 is missing on 13 turns, and its "final" on 20 is the commit-time partial plus at most
  one character (a trailing mark), not the engine's final string.
- R2T2 ran English-forced with no hotwords; its `context` hint ("Reachy") was not tried.

## Finding: the bench slowed the live second pass

Not touched, stopped or restarted: every live unit's `ActiveEnterTimestamp` and `NRestarts 0` are
unchanged, all active throughout. But **slowed**, by GPU contention while R2T2 decoded
(`raw/live_during_run.txt`, read-only query of `turn_marks` on gx10-1 at 16:55:07Z; the room
was an overheard meeting, a turn every few seconds): `second_pass_ms` p50 / p90 / max was
19.5 / 38.8 / 193.9 before (n 162, 16:17-16:47Z), 23.6 / 94.5 / 166.4 during the load (n 26),
**65.0 / 115.9 / 212.6 during the 2-minute run** (n 22, 16:49:42-16:51:41Z) and 17.6 / 43.1 /
129.2 after (n 47). The first pass (stt_final − commit) went 38.8 → 61.6 ms p50. No turn missed
its deadline (all 22 `second_pass`). A bench model on this box costs the live speech path
roughly 3x on the second pass while it runs.

## Audit row

No row of `docs/architecture/personality.md` changed: this is a screen, nothing was built or
wired, and the hearing path (the two passes) stays as it is until Ryan decides on a follow-up.

## Nothing deleted

The checkpoint, the code checkout, the wheel, the clips and the run output stay in
`~/bench-archive/418/`; the container was `--rm` and the two units `--collect`.
