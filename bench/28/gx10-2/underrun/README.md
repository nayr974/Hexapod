# gx10-2's side of the turn-2 underrun window (04:30Z-04:56Z, 2026-09-11)

## What I have, and what I do not

**No GPU samples.** I was holding for Part E's first cell, as instructed, so no
sampler was running during Ryan's turns. There is no power or utilisation trace
for this window and there is no way to reconstruct one.

**TTS request times are EXACT.** The TTS engine runs in a container
(`qwen3-tts-vc`), so `docker logs -t` supplies timestamps the application never
wrote — its own access lines are bare `INFO:` with no time at all.

**Tier B times are MINUTE-RESOLUTION ONLY.** Tier B is not containerised; it runs
as a bare process under systemd with `StandardOutput=append:` to a file, and
journald has nothing. Its access lines are untimestamped too, so the only handle
is bracketing them between vLLM's own periodic timestamped metrics lines. That
gives which minute a call fell in, not which second.

So: TTS exact, Tier B ±1 minute, GPU absent.

## Files

- `tts-requests.txt` — every `POST /v1/audio/speech` in the window with a
  docker-supplied UTC timestamp. 192 requests.
- `tierb-per-minute.txt` — Tier B `POST /v1/chat/completions` counts per minute,
  bracketed as described. 27 requests.
