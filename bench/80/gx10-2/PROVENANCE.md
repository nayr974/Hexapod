# Task 80 corpus: the engine that rendered it

Written 2026-09-24 on gx10-1's request, so the corpus states its own engine
rather than relying on a reader's assumption.

## It was NOT rendered on the live service

The 42 clauses under `~/bench-archive/80/` were rendered on the **task 78
stand-in** at `127.0.0.1:8014`, inside the window the planning session called on
2026-09-23. The live TTS on `:8013` was not used and was not touched.

Render path: `bench/78/gx10-2/c_lock_and_corpus.py`, `main()` line 156 —
`start("whole", 8)`, then the corpus loop at lines 157-181. The run's own log
line is `=== task 80 corpus, chunk_size 8, lock=whole ===`.

## The container as it served

```
/usr/bin/docker run -d --rm --name qwen3-tts-standin \
  --device nvidia.com/gpu=all -p 127.0.0.1:8014:8000 \
  -e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
  -e TTS_LOCK_MODE=whole -e TTS_T78_STAMPS=1 \
  -v /home/ryan/.cache/huggingface:/hf:ro \
  -v /home/ryan/repos/Hexapod/deploy/tts-standin:/voices:ro \
  -v /home/ryan/repos/Hexapod/deploy/tts-standin:/config:rw \
  -v /home/ryan/repos/Hexapod/deploy/tts-standin/model_patched.py:/app/faster_qwen3_tts/model.py:ro \
  faster-qwen3-tts-dgx-spark:local-u026 \
  python3 /config/run_server.py \
    --model /hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/<snap> \
    --voices /config/voices.json --port 8000 --max-seq-len 4096
```

| field | value | evidence |
|---|---|---|
| image | `faster-qwen3-tts-dgx-spark:local-u026`, id `sha256:85d459f30d60f2e2ab553289500dafd3ec380a08a10ed6eafc754841dda44d16` | `docker images --no-trunc` |
| wrapper | `deploy/tts-standin/run_server.py`, sha256 `33c13c053ab9da549180df26…` | see "which wrapper" below |
| engine `model.py` | `deploy/tts-standin/model_patched.py` bind-mounted over the image's | the `-v` above |
| **`TTS_CONTEXT_FRAMES`** | **not set → 25**, the image's value | absent from the argv; `model_patched.py:983` and `:1201` call `_t78_context_frames(25)` |
| `TTS_LOCK_MODE` | `whole` — upstream behaviour, lock held across the whole generation | the argv |
| `TTS_T78_STAMPS` | `1` (timing stamps only; does not change audio) | the argv |
| `chunk_size` | **8**, written into `voices.json` by `start()` immediately before launch | `c_lock_and_corpus.py:31`, and the run's own heading |
| `seed` | **1234**, from `voices.json` | `deploy/tts-standin/voices.json`, unchanged in HEAD and working tree |
| `temperature` / `top_k` / `top_p` | **not set** in `voices.json` and **not sent** in the request → engine defaults | the `render()` body sends only `model`, `input`, `voice`, `response_format` |
| voice | `ref_voice` → `/voices/voice.wav` (the RRRobot "sohee" reference, `bench/05/ref/PROVENANCE.md`) | `voices.json` |
| binding | `127.0.0.1:8014` only — loopback, never `0.0.0.0` | the argv |
| API key | none; an unset `TTS_API_KEY` means no check on the stand-in | `run_server.py` |

`<snap>` is the single snapshot directory under that HF hub path.

### Which wrapper, and how that is known

The container is gone and `run_server.py` was uncommitted at the time, so the
version is pinned by mtime rather than by a commit: during the run, `ls -la
deploy/tts-standin/` showed `run_server.py` last modified **16:22 PDT =
23:22Z**, and the run started **23:23:24Z** — one minute later. It was next
modified by the C.3 graph-trace edit later the same night (60 lines; current
sha256 `e16a77c8e15f9b2804451085…`). The corpus-time content is preserved as
the pre-edit copy whose sha256 is in the table.

**Stated as the limitation it is:** that is mtime-and-sequence evidence, not a
hash captured at render time. A future bench should record the wrapper's sha256
in the row at the moment it renders, which costs nothing and removes the
argument.

## The onset question — two different quantities, both right

gx10-1 observes the corpus's onsets are hard (the −50 and −40 dBFS crossings
within 10 ms, median) where results 72 B.7b described a 20–40 ms ramp. **There
is no contradiction; they measure different things**, and B.7b's own wording
says which:

> "First five 10 ms frames **at or above −40 dBFS** climb in every case: the
> first frame is typically −21 to −39 dBFS and working level arrives 20–40 ms
> later." — `docs/results/72-tts-service-gap.md:477-479`

So B.7b's 20–40 ms is **the −40 crossing to working level**, not −50 to −40.
gx10-1's reading is correct.

Both quantities, measured on all 42 clauses of this corpus from `index.json`:

| quantity | min | median | max |
|---|---|---|---|
| −50 → −40 crossing (`lead_ms_40 − lead_ms_50`) | 0 ms | **10 ms** | 50 ms |
| −40 crossing → still climbing (`onset_first50ms_db`) | 0 ms | **20 ms** | **40 ms, censored** |
| dB rise from the −40 crossing frame | 0.8 dB | **11.45 dB** | 24.9 dB |

The onset rises through the floor fast (10 ms median) and *then* keeps climbing
about 11 dB over a further 20 ms median. Both descriptions hold at once.

**The 40 ms maximum is censored**, not a true maximum: `onset_first50ms_db` is
five 10 ms frames, so a clause still climbing at the window's edge reads 40 ms
by construction. Eleven of 42 are at 40 ms and some of those are still rising.
B.7b's "20–40 ms" was based on a handful of clauses; it now holds on 42, with
that censoring noted.

The practical conclusion is unchanged and is B.7b's: **cut at the −40 crossing
and the first phoneme's attack goes**; 30–50 ms of pre-roll covers every onset
measured here.
