# Task 75 Part B, gx10-1: why the eight calls got through, and it is not what the brief said

Written 2026-09-23 by the gx10-1 worker doing Part B. Every number here has its
query beside it (`partB-*.py`) and its output in `partB-queries.txt`.

## The brief's premise was half right

The brief said: "`turns` and `speech_outcome` are set at FINAL, which is
*before the audio ends*. A probe keyed on them cannot see the tail of a reply."

The conclusion is right. The mechanism named is not, and the difference
decides the fix. `speech_outcome` is NOT set at FINAL in general: it is set at
`_end_audio`, "after the last `_send_frames` of the reply"
(`gateway_voice/session.py:_end_audio`), which is the correct instant.

It is set at FINAL only on one path, and that path is the robot's.

## What actually happens, in the order it happens

`driven.RunObserver.on_frame`'s terminal branch (`gateway_voice/driven.py:
368-382`) runs `RECORDER.note_run_end(...)` when `not self.audio_open` -- "a
terminal with no audio open is a reply nothing will speak". `_write`
(`mind_loop/speech_outcome.py`) takes its `terminal` arm and writes
`speech_outcome='silent'`.

On the live driven path the reply's **first PCM chunk arrives AFTER the run's
terminal**, so `audio_open` is False at the terminal and that branch fires on
a reply that is about to speak for seconds. Measured on all eight of Part A's
calls (`partB_first_chunk_vs_final.py`), first chunk minus the run's terminal:

    +0.410  +0.586  +0.482  +0.582  +0.515  +0.572  +0.567  +0.471  seconds

Eight of eight. `audio.start` half a second later clears the recorder's
in-memory `marked` flag so `audio.end` will write again -- but the COLUMN is
`'silent'` from the terminal until `audio.end` overwrites it with `'spoken'`,
which on these eight was 0.7 to 9.7 s after the gist call started
(`partB_audio_end_vs_gist.py`, the `tts_trace` row's own `ts`, written in the
same `_maybe_finish_turn` that ends the audio).

So the third leg asked "is `speech_outcome` NULL?", read `'silent'`, and
answered "this reply has been spoken" about a reply that had not yet made a
sound. Every one of the eight.

## What it is not

* Not a deployment gap. `REASON_UNSPOKEN` landed in `3759576f` on 2026-09-13
  and the first `reply_unspoken` skip is 2026-09-14T02:21:14.367Z, 38 minutes
  before the first of the eight (`partB_skip_reasons.py`).
* Not a stamp race between the tick and the worker. `started_at` minus the
  hand-off `ts` over all 13,184 `gist_call` rows is p50 3 ms, p95 6 ms, max
  37 ms, and >1 s on none of them (`partB_handoff_to_post.py`), so the probe
  ran within ~5 ms of the instant on the row.
* Not readable from `turns` after the fact, which is the second half of the
  brief's ask: `set_speech_outcome` is a bare UPDATE and `turns` has no
  `updated_at`, so `partB_replay_probe.py` -- the probe's predicate replayed
  against the rows -- reads `null_outcome_now=0` on all eight and cannot tell
  "the leg failed" from "the outcome was already set". It had to be settled
  from `tts_trace` stamps instead. That is why Part B.2 adds the stamp.

## The fix's shape follows from the mechanism

The signal cannot be a turn annotation at all, whatever its timing is fixed
to: `speech_outcome` answers "what became of this reply" and the gist is
asking "is the TTS engine busy right now". Part B.2 puts the gateway's own
`VoiceSession._speech_pending()` on `state.voice.speaking` and reads that.

**The brain-side bug is left standing and is not this task's to fix.** A reply
is marked `silent` in the corpus for the whole of the time it is being spoken,
and permanently if `audio.end` never arrives -- which is exactly the lie task
18's digest was built to remove (`mind_loop/speech_outcome.py`'s header: "190
of 501 replies in the four worst sessions reached the speaker"). The stamp row
added by B.2 makes it countable; nobody has counted it yet.

## B.1's verification instrument: the one named in the coordination message
## cannot work, and results 54 Part D proves it by measurement

The message naming B.1 as mine said to verify the abort on gx10-2 with
`vllm:request_success_total{finished_reason="abort"}`, "currently 0.0 -- a
clean baseline that only an engine-reached abort moves".

`docs/results/54-no-describe-in-flight.md:459-476` reads vLLM's source for why
it is never incremented (`AsyncLLM.abort` pops the output processor's state at
`async_llm.py:757` BEFORE telling the core at `:758`; `process_outputs` then
finds `req_state is None` and `continue`s at `output_processor.py:631-633`,
ahead of the `IterationStats` update at `:636`), and **lines 1215-1245 confirm
it by measurement**: across an abort the engine demonstrably performed (its own
occupancy poll shows the request dropped 114 ms after the shutdown, and `stop`
moved by 2 in the same window) the counter read **0.0 -> 0.0**. "A zero that
cannot distinguish those two is a check that cannot fail" is that results
file's own sentence about the baseline.

The instrument that does move, from the same section, is the gap between an
iteration-level observation and a finished-request one:

    time_to_first_token_seconds_count - request_queue_time_seconds_count

read with the engine idle (`running=0, waiting=0`) at both scrapes. It moved by
exactly one for that abort and held through eighteen further requests. It needs
no argv change. **It is a lower bound and is blind to any abort that lands
before a first token**, which for a 306-prompt-token gist call fired at voice
onset is a real fraction of the population -- so a zero on it is not a refutation
of the abort, and B.4 must say which regime each abort landed in. The
`gist_call` row's `abort` block carries `started_at` and `abort_at` so each one
can be placed.

Those readings are gx10-1's Tier A engine. gx10-2's Tier B is a different
container and gx10-2's own read puts it at vLLM 0.28.0; the code path they cite
(`async_llm.py:616-624`, `:749-758`) is the same one results 54 read. The two
boxes have not been shown to differ, and until they are the earlier measurement
is the one with a number behind it.
