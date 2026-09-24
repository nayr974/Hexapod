# Task 87: the last word that only the final carries (gx10-2, STT stand-in)

Box: **gx10-2**. Written 2026-09-24 by the planning session from results
82 (B.2 to B.5).

## Why

Results 82 measured that in 4 of 12 utterances (replicated: the same
four) the transcriber's partials stop one word or fragment short and
the last word arrives only with the final, so no endpointer could
commit earlier on those without truncating the utterance. The live STT
runs chunk 0.16 s with right context 1 (`deploy/gx10-2/
stt-nemo-speech.service`) and endpointing off (task 04 E). Whether the
missing last word is a property of the model's streaming or of those
two settings has not been measured, and both are `ExecStart` flags, so
the arms run on a STAND-IN STT on another loopback port, never the live
service.

## Part A: the stand-in

A.1. A second STT process from the same venv and model on
`127.0.0.1:18802`, its own log, the same API key file handling the unit
uses (the key read by the service itself from its file; never on an
argv, never printed); GPU before and after (the live STT takes ~1.3
GiB). Stopped and removed at the close.

## Part B: the arms

B.1. The twelve results 82 utterances plus the three-word
constructed-silence clip (the ground-truth method of results 82 B.5's
retraction), streamed over the brain client's exact protocol in real
time, one pass per arm, 20 s apart, on the stand-in at: (a) chunk 0.16
right context 1 (the live setting, the control), (b) right context 0,
(c) right context 2, (d) chunk 0.08 right context 1, and (e) any
endpointing-off streaming option the service exposes that changes when
partials are emitted (read its flags; name them). Per arm: the count of
utterances whose partials reach the full text before the final, the
last-full-text-partial-to-commit gap, commit-to-final, WER against the
known text, and on the constructed clip the partial's arrival against
the KNOWN word ends (the only sound lag measurement available). The
1 Hz record beside every row; the live STT untouched.

B.2. The table by arm, and a plain statement of what each setting buys
on the missing-last-word fraction and costs in WER or latency. If no
setting moves the fraction, the last word is the model's, and the
endpointer's floor stands as results 82 states it.

## Hazards

Stand-in only; the live STT, its unit, its key file and its config
untouched; each arm inside a window the planning session calls (the
stand-in shares the GPU; Ryan is around); nothing of Ryan's voice; the
key never leaves its file. `bench/87/` under 5 MB; audio reused from
`~/bench-archive/82/`.

## Record

`docs/results/87-stt-standin-last-word.md`; the finding into
`docs/rules/turn-latency-invariants.md` beside results 82's
transcription term.
