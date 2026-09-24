# Task 85: the head silence at its source (gx10-2)

Box: **gx10-2**, on the stand-in (never the live service until Ryan
picks). Written 2026-09-24 by the planning session.

## Why

Every clause the speech engine renders begins with ~480 ms of true
silence (450 to 1,110 across the task 80 corpus; results 72 B.7 to
B.7d) and ends with ~150 to 165 ms. The brain-side head trim built to
remove it clipped words and is off (results 74 K, task 80). B.7 ruled
out the REFERENCE clip's trailing silence as the source of the head
(voice.wav has 20 ms of trailing silence) but did not read the
reference's LEADING silence or its structure at all, and a voice-clone
engine imitates its reference: if `voice.wav` opens with a pause, or
the reference text is aligned to audio that starts late, the clone may
be reproducing that pause at the head of every clause. If so the head
can be removed at its source for every clause, on every path, with no
trim in the brain.

## Part A: read the reference (no window)

A.1. `deploy/tts-qwen3-vc/voice.wav` (and any `speaker_embeddings`
file the voice config names): sample rate, duration, leading silence
at -50 and -40 dBFS, trailing silence, the first 50 ms of speech's
level, and whether the audio has more than one pause inside it; the
reference text beside it (`voices.json` `ref_text`) and whether its
first word is the first sound. Provenance from `bench/05/ref/
PROVENANCE.md`.

A.2. In the engine (read-only, the image's `model.py` and the
transformers model it wraps, by the throwaway pattern): how the
reference is consumed for voice cloning (a prompt of codec tokens from
the reference audio; ICL text prompt) and whether the reference's
leading frames enter the prompt the clone continues from. File:line.

## Part B: the arm (a window)

B.1. If A finds leading silence in the reference: a trimmed copy of
`voice.wav` (leading silence cut to a stated pre-roll of 30 to 50 ms,
nothing else changed; sha256 of both), the stand-in's `voices.json`
pointing at it, its speaker embedding recomputed by the wrapper's own
startup path (results 72 A.1: `_precompute_all_embeddings` writes it),
and twelve of the task 80 corpus clauses rendered at chunk_size 8 and
the pinned seed: head and tail silence per clause against the
untrimmed reference's renders of the same clauses (B.7b's method), the
first-byte time, and word-level content unchanged (a listening pair for
Ryan, plus a byte comparison, since the clone's voice may move with its
reference). If A finds no leading silence, B.1 is not run and the
result is that the head is the model's own.

B.2. If B.1 moves the head: the same for the tail (a reference whose
end is trimmed to a stated post-roll), one arm.

## Part C: the report

The head and tail per clause, before and after, p50 and range; the
first-byte change; the listening pair's index; what the reference's
structure explains and what it does not (a head that survives a
trimmed reference is the talker's own onset behaviour, and task 80's
trim remains the route). The change to the LIVE voices.json, if any,
is Ryan's pick from the listening pair, then one line and a hot reload
(the service re-reads voices.json per request; the embedding recompute
needs the wrapper's startup, so a restart, announced).

## Hazards

The stand-in only; the live service, its `voices.json`, `voice.wav` and
the speaker embedding untouched; every render inside a window the
planning session calls; the 1 Hz record beside every row; nothing of
Ryan's voice (the reference is the sohee TTS speaker per bench/05).
`bench/85/` under 5 MB; audio under `~/bench-archive/85/`.

## Record

`docs/results/85-head-silence-at-source.md`; findings into
`docs/rules/turn-latency-invariants.md` 8b (the head's origin) in the
same push.
