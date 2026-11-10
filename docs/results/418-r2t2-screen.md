# 418: the R2T2 screen -- STOPPED at part 1 (no audio is kept)

Brief: `docs/tasks/418-the-r2t2-screen.md`. Box gx10-2, bench only. Read
2026-11-10T13:15Z (gx10-2 `date -u`). Raw: `bench/418/audio-kept-check.txt`.

## Verdict

The brief's part 1 reads: "the audio the gateway already keeps for the second
pass, or if none is kept the brief stops here and says so". **None is kept.**
The brief stops here. Parts 2-5 (the three arms, the WERs, the latencies, the
ten minutes of runs) were not run; no checkpoint was pulled, no venv or
container built, no vLLM started, nothing loaded.

## Evidence (commands in the raw file)

1. The gateway holds the clip in memory only. `second_pass.UtteranceBuffer`
   (`session.py:662`) collects mic frames; `take()` (`session.py:3500`) joins
   and empties them; the bytes go only into the multipart POST to the second
   pass on :18804. The live tree on gx10-1 is at 0574e500 (this worktree's
   base) and its gateway has no wav writer (`grep ... | wc -l` = 0).
2. The second pass logs the request line with `--access-log` and "NO BODY,
   so no audio" (`deploy/gx10-2/stt-second-pass.service` header).
3. The live store (`hexapod.db`, read `mode=ro`) has no column matching
   audio/wav/pcm/clip/blob/sample in any readable table.
4. No audio file since 2026-10-01 exists on gx10-1 outside `bench/`, caches
   and the TTS reference `deploy/tts-qwen3-vc/voice.wav`; none on gx10-2.
5. Results 297 section 4.2 already said it: "No audio is stored."

## What would unblock it (for the planning session, not done here)

A set of his audio needs a source the brief does not grant: either the
gateway keeps the second pass's clip (a build brief: a bounded on-disk spool
of `take()`'s bytes keyed by turn id), or Ryan records a set. Either is a new
brief; this one substitutes neither.

## Memory and live units

No load was made, so no budget was spent. MemFree 9449728 kB, MemAvailable
40811784 kB from `/proc/meminfo` (no `drop_caches`; it needs Ryan's root).
`systemctl --user is-active stt-nemo-speech stt-second-pass tts-qwen3-vc
tier-b-qwen36-a3b tier-b-qwen36-a3b-watchdog`: all five `active`; none was
touched.

## Audit row

No row in `docs/architecture/personality.md` changed: this brief serves
section 3.3 (hearing: the two passes) as a measurement and stopped before
producing one, so there is nothing for the audit to move.
