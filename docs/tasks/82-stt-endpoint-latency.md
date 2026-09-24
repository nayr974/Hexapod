# Task 82: the transcription's end-of-speech latency (gx10-2)

Box: **gx10-2** (the STT service, nemotron, on :8801). Written
2026-09-24 by the planning session. Runs while Ryan is away; the live
STT is the target because it is the robot's transcriber and a bench
utterance against it costs nothing while nobody speaks; it stops the
moment he is back.

## Why

The turn's latency as Ryan feels it is the time from his last word to
the robot's first sound. Tonight's work measured the brain (TTFT 237.9
ms + 0.4715 ms per uncached token, results 69), the speech engine's
first byte (~0.58 s) and the head silence (~0.5 s). The transcription's
part, from the end of his speech to the final transcript the brain
acts on, has never been measured in this series. Its config is known
(`deploy/gx10-2/stt-nemo-speech.service`: chunk 0.16 s, right context
1) and its end-of-utterance detection is the EOU model on the Pi plus
the server's own finalisation.

## REFRAMED 2026-09-24 01:35Z (gx10-2's read, before any audio was sent)

The STT final answers the brain's `input_audio_buffer.commit` and ONLY
that (`brain/src/brain/gateway_voice/stt.py:18-21`, `:594-599`); server
endpointing is off in the unit and stays off because task 04 Part E
found its 800 ms token-silence rule fires 1.2 to 5.9 s before end of
speech and doubles WER (`stt.py:38-42`); the brain emits no EOU hint;
its own `TurnEndpointer` decides the turn has ended and stamps `commit`
(`session.py:3610-3623`). Task 09 Part B measured the final 0.015 s
after commit and partials 0.136 s behind the audio they cover. So the
transcription's share of the turn is the brain's decision to commit,
already instrumented per turn in `marks.py:95-108` as
`eos_to_commit_ms` and `eos_to_final_ms` anchored on `speech_end`. Part
A is therefore the measurement; Part B is reduced to one pass and
reports the SERVER's share only (commit-to-final, partial lag, the
last-full-text-partial-to-commit gap as the ceiling on what a faster
endpointer could buy, and word error), labelled so. The other settings
and the three passes are dropped.

## Part A: the live number from the brain's side (a read gx10-1 owns)

The planning session asks gx10-1 separately for the ledger's per-turn
stamps on Ryan's turns: the Pi's end-of-speech mark, the STT final
transcript's arrival, and the run's admission; the distribution of
end-of-speech to final. That is the number to explain; this brief
measures its parts on gx10-2.

## Part B: the service's own end-of-speech latency (bench)

B.1. Build a small utterance set that is NOT Ryan's voice: twelve
short recordings (the same voice throughout, a bench speaker or a TTS
render of plain sentences of 5 to 25 words, 16 kHz mono as the Pi
sends), each with a known end-of-speech sample. Store under
`~/bench-archive/82/`, index in `bench/82/gx10-2/`.

B.2. Stream each to the live STT over the same protocol and framing
the brain uses (read the client in `brain/` for the message shape,
chunking and the end-of-stream signal; do not invent one), in real
time (16 ms of audio per 16 ms of wall), and stamp on this box's
clock: the last audio frame sent, each partial transcript's arrival,
the final transcript's arrival, and the end-of-stream acknowledgement.
Twelve utterances, three passes each, at least 20 s apart; the 1 Hz
record beside every row for Tier B's and the TTS's state.

B.3. The table: end-of-speech to final p50 / p90 / max; end-of-speech
to the last partial that already contained the full text (the
"transcript was there before it was final" gap, if any); word error
against the known text; and the same at two other settings if the
service's config exposes them without a restart (a shorter right
context, a shorter chunk); if a setting needs a restart, it is a
stand-in on another port or it waits.

B.4. Read the service's finalisation rule in its source (what ends an
utterance: silence duration, the end-of-stream message, a timer), with
file:line, and whether the Pi's EOU mark or the server's own silence
rule is what the brain waits on.

## Hazards

- Stops the moment Ryan is back at the robot; the planning session
  says when. Each bench utterance holds the STT's decoder as his
  speech would; none is sent while a turn of his is in flight.
- No recording of Ryan's voice is used or copied; the utterance set is
  synthetic or a bench speaker's.
- Reads of the service's source by the throwaway pattern if it is in
  an image; direct reads if it is a venv.
- `bench/82/` under 5 MB; audio under `~/bench-archive/82/`.

## Record

`docs/results/82-stt-endpoint-latency.md`; scripts, index and tables
under `bench/82/`. Every number with its command and the time. If the
end-of-speech to final gap is a material part of the turn (say over
300 ms at p50), the finding goes into
`docs/rules/turn-latency-invariants.md` as the transcription's term.
