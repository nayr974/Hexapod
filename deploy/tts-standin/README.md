# The task 78 stand-in

A second TTS container from the **same pinned image**
`faster-qwen3-tts-dgx-spark:local-u026`
(`sha256:85d459f30d60f2e2ab553289500dafd3ec380a08a10ed6eafc754841dda44d16`), so
the levers left in the speech service can be measured without touching the
robot's voice.

    docker run -d --rm --name qwen3-tts-standin \
      --device nvidia.com/gpu=all \
      -p 127.0.0.1:8014:8000 \
      -e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
      [-e TTS_CONTEXT_FRAMES=<n>] [-e TTS_T78_STAMPS=1] \
      -v /home/ryan/.cache/huggingface:/hf:ro \
      -v /home/ryan/repos/Hexapod/deploy/tts-standin:/voices:ro \
      -v /home/ryan/repos/Hexapod/deploy/tts-standin:/config:rw \
      [-v .../model_patched.py:/app/faster_qwen3_tts/model.py:ro] \
      faster-qwen3-tts-dgx-spark:local-u026 \
      python3 /config/run_server.py --model <snapshot> \
      --voices /config/voices.json --port 8000 --max-seq-len 4096

**Loopback only, and no API key.** `run_server.py` treats an unset
`TTS_API_KEY` as no check, so the stand-in needs no credential and none is placed
in a container argv. An earlier attempt to pass the live key was refused by the
permission classifier as credential leakage; that refusal was correct and the
stand-in is better without it.

## What differs from the live service, and where it is recorded

| file | what it is |
|---|---|
| `voices.json` | own copy; `chunk_size` 8, seed 1234 — the stand-in's, never the live one |
| `run_server.py` | the live wrapper plus A.1's setup stamps; diff in `a1-setup-timing.patch` |
| `model_orig.py` | `/app/faster_qwen3_tts/model.py` as extracted from the image, sha256 `8447b40d9ae98991…` — the baseline the patch is against |
| `model_patched.py` | what gets mounted over it; diff in `b1-context-frames-and-stamps.patch` |
| `voice.wav`, `speakers/` | byte copies of the live ones, gitignored rather than duplicated |

The live service's unit, `voices.json` and wrapper are **not touched by any of
this**.

## The Part B patch, and why it is safe to mount by accident

`b1-context-frames-and-stamps.patch` (38 added, 4 removed) does two things, both
driven from the environment so **one file serves every arm** and the default is
byte-identical to the image:

- `TTS_CONTEXT_FRAMES` — the decoder's sliding-window context, **default 25**,
  the image's own value, applied at all three streaming methods
  (`model.py:953`, `:1167`, `:1346` in the original numbering). Results 72 B.7:
  phase 1 re-decodes all codes so far at ~90 ms a chunk and lasts
  `ceil(context_frames / chunk_size)` chunks, so this is what governs how long
  the playback buffer stays shallow.
- `TTS_T78_STAMPS` — when `1`, logs the two spans A.1 left unaccounted:
  `t78.prompt_build_ms` around `_build_talker_inputs_local`, and
  `t78.waveform_decode_ms` around the phase-1 accumulated decode. Together these
  are A.1's 111 ms. **Default off.**

Verified in the image before use: module imports, `context_frames` defaults to
25, stamps default to `False`, and `TTS_CONTEXT_FRAMES=6` is honoured. So a
mount with neither variable set changes nothing about the audio.
