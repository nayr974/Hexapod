# Task 27: decode and the voice take turns on the GPU

For `gx10-1` (the brain's box; the code is the voice gateway's), with
`gx10-2` sampling the head. Ryan's word on 2026-09-10 after Part E of
task 26: "still obvious underruns sadly ... let's try pausing it, we
still want to prioritize TTFA." Task 26 established that any GPU that is
decoding starves a co-resident TTS engine to about 0.43x real time, that
the pair is no better than the 27B at this, and that the penalty arrives
in full with one concurrent reply. The only lever that changes the shape
is the brain never letting decode and synthesis overlap. The pair makes
that affordable: a 200-token reply decodes in about 2.5 s.

The existing mechanism is the first-clause hold (task 12; 6.1's rule):
the stream is aborted at the first clause boundary, the voice renders
that clause, decode resumes by a re-issued request once the first audio
is out. This task generalises it. Two designs, both measured with task
19 Part B's instrument, and the numbers choose.

## Part A: the cost of a re-issue on the pair

Before any code: the number the designs depend on. On the reachy path,
with the prefix warm, measure the time from a re-issued request (the
sealed prefix plus the reply so far, all cacheable) to its first new
token, ten times, p50 and p95. Task 26's ten turns saw send-to-first-
delta 0.79 s p50 on fresh turns; the re-issue may be cheaper because the
reply-so-far is also in the prefix cache, and it may not. Also measure
the pair's decode rate on a 200-token reply alone (tokens per second,
wall), and the voice's render time for clauses of 1, 2, 3 and 5 s of
audio with the pair idle, which is task 26 cell 1 restated per clause
length. These four numbers give the timeline of both designs on paper
before either is built; put the arithmetic in the results.

## Part B: two-phase (build this first)

1. The first clause as today, under the hold; first audio is the target
   and must not move from task 26's 581 ms idle figure.
2. Once the voice has finished rendering the first clause (not merely
   started), decode resumes and runs to the end of the reply with no
   synthesis in flight: the remainder's text accumulates.
3. When decode ends, the voice renders the remainder clause by clause
   with the GPU idle, streaming to the Pi as now.
4. The knob: the first clause's minimum length in words (today's
   `BRAIN_VOICE_TTS_FIRST_MIN_WORDS` and cut chars), which decides how
   much playback covers the remainder's decode. Start at the value that
   gives about 3 s of audio and record what it does to first audio.
5. Barge-in, cancel and the spoken-outcome recorder behave as before; a
   cancel during phase 2 aborts the decode and marks the row.

## Part C: per-clause alternation (only if B leaves gaps)

Decode a clause, hold while the voice renders it, resume when the render
finishes, repeat. One re-issue per clause; Part A's re-issue cost decides
whether the cycle fits inside the clause's own playback. Clause length as
the knob. Build only if B's trace shows a gap between the first clause's
end and the remainder's first audio that a longer first clause cannot
close.

## Part D: the trace

Task 19 Part B's instrument, unchanged, on the reachy session through
the Pi: three-point per-chunk timestamps and the Pi's `behind`, `slow`,
`max_gap`, `underruns`. Cells, three runs each, on the design(s) built:
the fixed 18.7 s text; a real 200-token reply; a real reply while a
second harness session is decoding (the ambient load the robot always
has). Report first audio, the gap between clause 1's end and the
remainder's first chunk, underruns per 100 chunks, `behind`, and the
reply's total wall against the interleaved path's, all beside task 26's
cells. Then ten harness turns with `run_turns.sh` (give it an `--out`
first; task 26 found it writes into task 15's directory), the task 15
table plus decode rate. GPU power on both boxes.

## Part E: Ryan's turns

Ten or more spoken turns and his verdict, which is the acceptance.

## Part F: the state and the record

If Ryan's verdict is good, the schedule stays on with its knobs in 6.1
and the results; if not, the numbers say what is left (a longer first
clause, per-clause alternation, or the road not taken: the single-box
build of this model on one box with speech on the other, task 19's
layout, at the decode speed's cost and the build's unknown quality).

## Rules

Code in `brain/src/brain/gateway_voice/` and its tests only; `make test`
and `make lint` clean; the brain restarted by its unit, the pair and the
engines untouched; the spoken-outcome recorder's behaviour verified live
after the change (a spoken, a cut, a cancelled reply). The four watchdog
rules and the handshake stand if anything is relaunched. Results
`docs/results/27-clause-serial-speech.md`, raw under `bench/27/`.
