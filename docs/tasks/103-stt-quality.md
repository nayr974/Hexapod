# Task 103: STT quality levers (gx10-2, stand-in; QUEUED, not started)

Box: **gx10-2**. Written 2026-09-24 by the planning session from Ryan's
words: "I'm not entirely happy with the STT, are there any quality levers
there? are we using a quantized version of the model?" and "don't start
anything right now but let's add a STT quality task after the current
performance optimizations are done". Runs after tasks 94, 96, 100, 101 and
102 are closed.

## What is established

The live transcriber is `nvidia/nemotron-speech-streaming-en-0.6b` as an
8-bit GGUF (`nemotron-speech-streaming-en-0.6b.q8_0.gguf`) with the
`diar_streaming_sortformer_4spk-v2` diarizer, also q8_0, on
nemo-speech.cpp 0.1.0 (`deploy/gx10-2/stt-nemo-speech.service:416-423`),
chunk 0.16 s, right context 1, endpointing off. Results 82 and 87: the
service's commit-to-final is a constant ~41 ms; WER 0 on the twelve
clean test utterances at every setting; the last word arrives only with
the final on 4 of 12, a property of the model; right context 2 recovers
one utterance at ~80 ms a step. Ryan's earlier misrecognitions this week
were room noise from another room.

## Part A: what kind of error (Ryan, on his own time)

A.1. Ryan flags a handful of bad transcripts from the console's turns
view with what he actually said, in his own time; the planning session
sorts them by shape (noise, proper names and house words, homophones,
cut-offs, punctuation) without the text leaving the store. The audio for
flagged turns is under `~/bench-archive/` on gx10-2 only if a capture
path exists (say whether it does); otherwise Part B's set is the twelve
plus new invented utterances in the flagged shapes, read by the same
speaker path task 82 used.

## Part B: the levers, on the stand-in STT (task 87's recipe, :18802)

B.1. Quantisation: the same model as f16 (about 1.2 GB) against q8_0 on
the set, WER and commit-to-final; the diarizer likewise if the flagged
shape is speaker attribution.

B.2. A second pass: the committed utterance re-transcribed by a stronger
offline model (Parakeet TDT 0.6B v3, Canary 1B; whichever this box's
runtimes serve) before the reply is generated; WER against the streaming
final, and the added latency per utterance on the second box's GPU, so
the cost is stated in ms per turn beside the gain.

B.3. Lookahead: right context 2 as a standing setting, its 80 ms a step
against the recovered last words, if Part A's shapes include cut-offs.

B.4. Vocabulary biasing: whether nemo-speech.cpp exposes a hotword or
context list; if so, the names and house words from Part A's shapes, and
the WER on utterances carrying them.

B.5. The audio path: the Pi's mic gain and any noise handling, read from
body's audio path and results 40; a room-noise shape is not a model
question.

## Part C: the statement

Which lever moves which error shape, at what cost in ms per turn; a
recommendation per shape; nothing lands without its own gated deploy
brief (the STT unit is the robot's; a swap of its model or a second pass
is a publish on the speech box, with the way back named).

## Hazards

Stand-in only until Part C; the live STT, its key file and its unit
untouched; nothing of Ryan's voice or words leaves the store or the box;
the same key handling as task 87; the 1 Hz record beside every arm;
`bench/103/` under 5 MB.

## Record

`docs/results/103-stt-quality.md`; the transcription term in
`docs/rules/turn-latency-invariants.md` updated with any second-pass cost.
