# Task 71, gx10-2: does the TTS service serialise, or does gx10-1's client?

**The service serialises, by an explicit global lock held across the whole
stream.** gx10-1's client is not the cause, and there is direct evidence it uses
two connections rather than one.

Read-only throughout. The service was not touched, restarted, or sent a request.

---

## The answer to the either/or

`openai_server.py` inside the pinned image
`faster-qwen3-tts-dgx-spark:local-u026`
(`sha256:85d459f30d60f2e2ab553289500dafd3ec380a08a10ed6eafc754841dda44d16`,
pinned at unit line 273) defines, at **line 76**:

```python
_model_lock = threading.Lock()  # prevent concurrent GPU inference
```

and the streaming path — the one the brain uses for PCM — takes it at **line
373** and holds it around the **entire generation and streaming loop**, not just
model setup:

```python
try:
    with _model_lock:
        _seed_rng(voice_cfg.get("seed", _voice_seed(voice_name)))
        segments = _split_text_for_generation(text, _max_chars_per_segment())
        for seg in segments:
            for chunk, _sr, _timing in tts_model.generate_voice_clone_streaming(
                ...
            ):
                raw = _to_pcm16(chunk)
                ...
                q.put(raw)
```

The mp3/zip path takes the same lock at **line 459**.

So clause N+1 can arrive as early as it likes and still produce no audio until
clause N's stream has finished. That is exactly the shape gx10-1 measured: the
request 1.5-2.7 s early, the first byte ~560 ms **after N's stream ends**. The
~560 ms is N+1's own first-chunk latency, measured from the moment the lock is
released, not from the moment the request arrived.

### Why the request being early does not help

`_stream_chunks` (line 338) is an async generator that starts a **producer
thread** (line 407) and then drains a queue. The producer is what blocks on
`_model_lock`. Starlette sends `http.response.start` when the StreamingResponse
begins, before the first chunk is pulled — so N+1's headers go out immediately
while its producer sits on the lock.

---

## (1) The request log: THIS QUESTION CANNOT BE ANSWERED FROM IT

Asked for the arrival stamp of each request against the previous response's
completion. **The service's log carries no timestamps at all.**

    lines with a timestamp: 0
    total lines:            9669

Every request line is uvicorn's default access format, which has no time field:

    INFO:     172.17.0.1:42188 - "POST /v1/audio/speech HTTP/1.1" 200 OK
    INFO:     172.17.0.1:42200 - "POST /v1/audio/speech HTTP/1.1" 200 OK
    INFO:     172.17.0.1:42188 - "POST /v1/audio/speech HTTP/1.1" 200 OK
    INFO:     172.17.0.1:42200 - "POST /v1/audio/speech HTTP/1.1" 200 OK

I cannot quote an arrival stamp, because none was ever written. Saying the
service serialises "because the log shows the second arriving mid-stream" would
be an invention; the finding above rests on the code, not on these lines.

**What the lines DO show, and it is still useful:** requests alternate between
**two distinct source ports** (42188/42200, 45924/36104, 55090/55104). Two TCP
connections, both with requests in flight. So gx10-1's client is **not**
serialising on a single connection — which removes the second branch of the
either/or independently of any timing.

**One thing I checked rather than assumed**, because it changes what the line
ORDER means: uvicorn emits the access line at `http.response.start`, not at
completion — `httptools_impl.py:470-492`, inside `if not self.response_started`.
Combined with the producer-thread structure above, each line marks roughly when
that request was accepted, not when its audio finished. Had it logged at
completion, the same interleaving would have meant something quite different.

## (2) Concurrency

| what | value | source |
|---|---|---|
| uvicorn workers | **1** (default; no `workers=` passed) | `openai_server.py:620` `uvicorn.run(app, host=args.host, port=args.port)` |
| processes in container | **1** | `docker exec ... ps`: only PID 1, `python3 /config/run_server.py` |
| launch flags | `--model ... --voices ... --port 8000 --max-seq-len 4096` | unit line 392-396 |
| concurrency flag | **none exists** | no worker/batch/queue/parallel option in the launch |
| request lock | **global `threading.Lock`, held across the whole stream** | `openai_server.py:76`, taken at `:373` (stream) and `:459` (mp3/zip) |
| can it synthesise two streams at once | **no** | the lock above |

There is no request queue of its own: concurrent callers simply block inside the
producer thread on `_model_lock`, in whatever order the OS grants it. There is
no fairness guarantee and no depth limit.

**The unit already warned about this**, at line 493, about seed stability:

    #   - Seed stability across a server RESTART, across --max-seq-len, across
    #     chunk_size, and under concurrent load was NOT tested

Concurrent load was never a tested configuration for this service.

### The GPU it shares with Tier B

One GB10, index 0, shared by everything:

    pid       process                              used_gpu_memory
    4037165   VLLM::EngineCore                     21354 MiB     <- Tier B
    4037754   python3                               5959 MiB     <- this TTS
    3048135   nemo-speech                           1305 MiB     <- STT
    395003    gnome-remote-desktop-daemon            459 MiB

Tier B runs at `--gpu-memory-utilization 0.20`. The TTS container takes
`--device nvidia.com/gpu=all` (unit line 381). So even if the lock were removed,
two concurrent syntheses would contend with Tier B on one device — the lock is
not the only thing in the way, and removing it is not a one-line change.

(Correcting a note carried from task 53: `--query-gpu=memory.total` does read
N/A on GB10, but `--query-compute-apps=used_memory` **does** report per process,
as above.)

## (3) Queue wait per request: NOT RECORDED

No. The service records no timing of any kind — not queue wait, not generation
time, not first-chunk latency. There is no `time.`, `perf_counter`, `elapsed` or
`latency` call anywhere in `openai_server.py`.

It is worse than absent: the engine **returns** a timing and the server throws it
away. `openai_server.py:379`:

```python
for chunk, _sr, _timing in tts_model.generate_voice_clone_streaming(
```

`_timing` is unpacked and discarded. The number gx10-1 wants is produced inside
the engine on every chunk and dropped on the floor one frame later.

---

## What this does and does not establish

Establishes: the service cannot synthesise two requests at once, by explicit
design, and the client is not funnelling requests down one connection.

Does **not** establish: the exact interval between N+1's arrival and N's
completion on this box — no timestamp exists to measure it. If that number is
wanted, it has to come from gx10-1's client side, or from adding timing to this
service, which is a change and not a read.

## Provenance

Image content read via the throwaway pattern — extracted to `/dev/shm`, read,
copied here as `B-openai_server.py.extracted`
(sha256 `92f9208138d47950578a6435a8edd4c97f1586c763bb23122e1b12b68cf9a8ae`),
then removed. Line numbers above are that file's own.
Unit read at `/home/ryan/.config/systemd/user/tts-qwen3-vc.service`.
Log read at `/home/ryan/.local/state/hexapod/log/tts-qwen3-vc.log`, 9669 lines.
No request was sent to the service and no service was restarted.

---

# Addition, 2026-09-23: what `non_streaming_mode=True` actually gates

**Short answer: it is not a streaming switch, and arm (A) of the proposed fix
rests on a false premise. The path is ALREADY streaming.** With the flag `True`
the engine does **not** generate the whole segment's codes before yielding — it
yields every `chunk_size` codec steps as it decodes, exactly as it does with the
flag `False`.

Read read-only from the pinned image by `docker create` + `docker cp` (no
`docker exec` on the serving container), package `/app/faster_qwen3_tts`, 128 KB,
9 Python files, removed from /dev/shm after.

## What the flag gates: text-feeding layout, not output batching

`model.py:775`, the parameter's own docstring:

    non_streaming_mode: Match upstream text-feeding layout.

It is consumed in two places, both of which build the **talker input embedding**
before any decoding starts:

* `model.py:639` — ICL path, passed into `m.generate_icl_prompt(...)`.
* `model.py:653-685` — non-ICL path:

```python
if non_streaming_mode:
    talker_input_embed = talker_input_embed[:, :-1]
    talker_input_embed = torch.cat([...whole text projected up front...,
                                    tts_eos_embed], dim=1) + ...
    trailing_text_hidden = tts_pad_embed
```

With the flag `True` the **entire text** is projected into the prompt up front
and the trailing text hidden becomes a pad. With it `False` the text is fed
progressively as decoding proceeds. Either way the decode loop downstream is the
same loop and yields on the same schedule.

Resolution of `None` is at `model.py:85-91` — `None` means "the method-specific
upstream default", which is `True` for `generate_voice_clone_streaming`
(`model.py:480`) and `False` for other entry points (`model.py:401`). The server
passes `True` explicitly, which is the streaming method's own default anyway.

## The yield is incremental, and here is the loop

`model.py:980` drives the decode:

```python
for codec_chunk, timing in stream_fn(**stream_kwargs):
```

where `stream_fn` is `fast_generate_streaming` (`streaming.py:19`), a generator.
Its own contract, `streaming.py:40-42`:

    Yields (codec_chunk, timing_info) tuples every chunk_size steps.
    The final chunk may be shorter than chunk_size.

and the yield sits **inside the decode loop** (`streaming.py:99`, "=== DECODE
LOOP — yield chunks ==="), at `streaming.py:157`:

```python
if len(chunk_buffer) >= chunk_size:
    torch.cuda.synchronize()
    chunk_decode_time = time.time() - chunk_start
    yield torch.stack(chunk_buffer), {...}
```

So the first audio leaves the engine after the first `chunk_size` codec steps,
not after the segment.

## What `chunk_size: 12` means

`model.py:893` and `:907`, the engine's own words:

    tuples every chunk_size codec steps (~chunk_size/12 seconds of audio)
    chunk_size: Codec steps per chunk (12 = ~1 second)

So **codec steps**, and the configured 12 is about **one second of audio per
chunk**. `voices.json` does not override it (`voice_cfg.get("chunk_size", 12)`,
`openai_server.py:382`), so 12 is live.

`model.py:953-954` sets `context_frames = 25` and
`min_calibration_frames = max(context_frames, chunk_size)` = 25. That governs
when `samples_per_frame` calibrates and when the decoder switches from
accumulated decode to a 25-frame sliding window — it does **not** delay the first
yield, which happens in both phases at `model.py:1038`.

## What this means for the fix brief

The ~560 ms is not whole-segment generation. It is the cost of producing and
decoding the **first chunk**: one prefill plus 12 codec steps plus that chunk's
codec decode. So:

* **Arm (A) as written has nothing to turn on.** Streaming mode is already in
  effect; setting `non_streaming_mode=False` would change the text-feeding
  layout, which is a voice-output change (the ICL/prompt construction differs),
  not a latency lever, and it is the case the engine's defaults call non-default
  for this entry point.
* **The lever that does exist is `chunk_size`.** First-chunk latency scales with
  it: at 12 the engine buffers ~1 s of audio before the first yield. Lowering it
  (say to 4, ~330 ms) should cut first-chunk latency roughly proportionally, at
  the cost of more codec-decode calls per second and more sliding-window decodes.
  It is a per-voice value in `voices.json` read at `openai_server.py:382`, so it
  is reachable without touching the lock and without a second GPU stream — which
  is the property arm (A) was wanted for.
* It changes audio only by chunk boundary placement, not by prompt construction,
  so it is the cheaper thing to put in front of Ryan's listening set.

**Not measured here.** No request was sent and no timing was taken; the above is
what the code does, not what it costs on this box. The chunk_size claim is a
proportionality argument from the engine's own contract, and it needs the bench
session to become a number.

## The measurement already exists and is being thrown away

The `timing` dict the server discards at `openai_server.py:379` is populated at
`streaming.py:162-169`:

```python
yield torch.stack(chunk_buffer), {
    'chunk_index': chunk_count,
    'chunk_steps': len(chunk_buffer),
    'prefill_ms': t_prefill * 1000 if chunk_count == 0 else 0,
    'decode_ms': chunk_decode_time * 1000,
    'total_steps_so_far': total_steps,
    'is_final': False,
}
```

`prefill_ms` on chunk 0 and `decode_ms` per chunk are exactly the split the
~560 ms needs. Nothing has to be added to the engine to measure it — only the
server has to stop dropping the value it is already handed. That is one line in
the same patch, and it makes both arms measurable from the service side rather
than inferred from gx10-1's clock.

## Provenance

`docker create` + `docker cp` of `/app/faster_qwen3_tts` from
`faster-qwen3-tts-dgx-spark:local-u026`, the stopped helper container removed
immediately; the serving container was not exec'd into, not stopped, and not sent
a request. Package 128 KB, 9 files. `streaming.py` kept here as
`C-engine-streaming.py.extracted`. Line numbers cited are that package's own.

---

# Correction, 2026-09-23: chunk_size is 8, not 12

**The addition above says "voices.json does not override it, so 12 is live."
That is wrong, and I did not check it before writing it.**

`deploy/tts-qwen3-vc/voices.json`, which the unit mounts at `/config/voices.json`
(unit line 390, rw) and the server hot-reloads on mtime, sets:

```json
"ref_voice": {
  ...
  "chunk_size": 8,
  "seed": 1234,
  ...
}
```

So `voice_cfg.get("chunk_size", 12)` at `openai_server.py:382` returns **8**. The
live chunk is 8 codec steps, about **0.67 s** of audio, not 12 steps and ~1 s.

**How the error was made, because the shape of it matters more than the number.**
I read the default in the code and inferred the file from it. The line I wrote —
"voices.json does not override it" — was a claim about a file I had listed but
never opened. It is the same failure as reading a `docker images` SIZE as disk
use, or a warning string as a hardware fact: correct about what I actually read
(the default), wrong about what I took it to describe (the live value).

Planning corrected it with two independent checks I should have made myself:
results 06 Part C chose 8 deliberately (4 gave 0.348 s first audio standalone
against 0.792 s at 12, and 8 was the only value that held cadence under that
day's load), and the task 70 ledger holds 104 cancelled syntheses at exactly
640 ms of audio — one chunk at 8.

**What this does and does not change above.**

Unchanged: `non_streaming_mode` gates text-feeding layout and not output
batching; the yield is incremental at `streaming.py:157`; arm (A) still has
nothing to turn on; the discarded `timing` dict still carries `prefill_ms` and
`decode_ms`.

Changed: the headroom in the chunk_size lever is **smaller than I implied**. I
argued 12 -> 4 as a roughly proportional cut. The real move is 8 -> 4, and
results 06 Part C already measured both ends of it standalone (0.792 s at 12,
0.348 s at 4) and already rejected 4 under load for cadence. So the lever is
real but it is narrower than my note suggested, and it has been tried before
against a constraint my note did not know about. The bench window has to weigh
cadence, not just first-chunk latency.
