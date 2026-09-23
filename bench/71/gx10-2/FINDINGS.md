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
