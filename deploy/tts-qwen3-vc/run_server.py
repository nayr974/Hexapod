"""
Wrapper around faster-qwen3-tts's openai_server.py that injects additional
API endpoints for compatibility with OpenWebUI and SillyTavern.

Endpoints added:
  GET /v1/models        - Lists available voices (OpenWebUI primary discovery)
  GET /v1/audio/voices  - Lists available voices (OpenWebUI fallback)
  GET /v1/audio/models  - Lists available voices (OpenWebUI fallback)
  GET /speakers         - Lists speaker IDs (SillyTavern)
  OPTIONS /{path}       - Pre-flight CORS handler
  POST /voices          - Register a cloned voice (task 119)
  GET /voices           - The store as it is on disk, with `clip` and `orphans`

SYNTHESIS DOES NOT VALIDATE THE VOICE ID. `/v1/audio/speech` is upstream's route
and this wrapper does not touch it: an unknown voice id, and an EMPTY one, render
BYTE-IDENTICALLY TO THE DEFAULT VOICE with a 200. Measured on the box (results
119): `ref_voice`, `no_such_voice_xyz` and `""` all returned 103,724 bytes,
sha256 prefix 97da70623d66, for the same text. So a failed clone sounds exactly
like a working robot, and **a clone is verified only by comparing bytes against a
known render**, never by a 200 and a plausible length.

`GET /voices` and `GET /v1/models` are therefore the contract for which ids
exist, and the caller resolves against them. The validation is NOT done here: a
middleware able to 404 it would have to read request bodies on the synthesis
path task 19 measured at 20 ms, and the failure mode of getting that wrong is
every request hanging -- on the robot's voice. It lands on the brain's TTS
client, the only consumer, which refuses an unresolvable id with a ledger row so
a failed clone is a counted row rather than a normal-sounding reply.

A SEPARATE, LESSER CASE, noted and not fixed: a voice whose entry has been
REMOVED while upstream still holds it cached renders a 44-byte 200 -- a WAV
header and no audio. That is upstream's cache, not this file's.

Startup:
  CUDA graphs are warmed up on server start so the first real request
  does not pay the 7-8s graph-compilation penalty.
"""

import asyncio
import logging
import sys
import os
import json
import secrets
import threading
import time
import queue
from datetime import datetime, timezone
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

# Point Python to the app directory inside the container
sys.path.append("/app/examples")
import openai_server

logger = logging.getLogger(__name__)


def _do_warmup():
    """Run one short generation to compile CUDA graphs before serving requests."""
    model = openai_server.tts_model
    voices = openai_server.voices
    default_voice = openai_server.default_voice

    # 748: the precision is applied here, before this first generation captures
    # the CUDA graphs, and a failure refuses to start (it is not the warmup's).
    if PRECISION == "int8":
        _apply_int8(model)

    if model is None or not voices or default_voice is None:
        logger.warning("Warmup skipped: model or voices not ready")
        return

    voice_cfg = voices.get(default_voice, {})
    ref_audio = voice_cfg.get("ref_audio")
    if not ref_audio:
        logger.warning("Warmup skipped: no ref_audio on default voice")
        return

    logger.info("Warming up CUDA graphs (first request will be fast)...")
    warm_t0 = time.monotonic()
    try:
        for _ in model.generate_voice_clone_streaming(
            text="Warmup.",
            language=voice_cfg.get("language", "Auto"),
            ref_audio=ref_audio,
            ref_text=voice_cfg.get("ref_text", ""),
            chunk_size=12,
            non_streaming_mode=True,
        ):
            pass
        if PRECISION == "int8":
            _log_int8_kernels(time.monotonic() - warm_t0)
        logger.info("CUDA warmup complete — server ready.")
    except Exception as exc:
        logger.warning("Warmup failed (non-fatal): %s", exc)


def _precompute_all_embeddings():
    """Background task to precompute all missing embeddings to avoid lazy-load delay."""
    model = openai_server.tts_model
    voices = openai_server.voices
    if not model or not voices:
        return
        
    for voice_name, voice_cfg in list(voices.items()):
        # skip if already precomputed
        spk_emb_path = voice_cfg.get("speaker_embeddings") or voice_cfg.get("speaker embeddings")
        if spk_emb_path and os.path.isfile(spk_emb_path):
            continue

        if not voice_cfg.get("ref_text"):
            logger.warning("Skipping embedding precompute for %r: no ref_text (add a transcript to voices.json)", voice_name)
            continue

        logger.info("Background precomputing embedding for %r...", voice_name)
        # We must lock the model to prevent concurrent generation with incoming requests
        with openai_server._model_lock:
            try:
                # _load_voice_clone_prompt updates voice_cfg in place and saves the .pt
                openai_server._load_voice_clone_prompt(voice_cfg, voice_name, model)
            except Exception as e:
                logger.error("Failed to background precompute for %r: %s", voice_name, e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, _do_warmup)
    loop.run_in_executor(None, _precompute_all_embeddings)
    yield


# Attach lifespan to the existing FastAPI app
openai_server.app.router.lifespan_context = lifespan


# ---------------------------------------------------------------- the key
#
# Task 22 Part A.3. gx10-2 is the robot's speech path since task 19, and this
# engine synthesises in Ryan's cloned voice on a LAN address that anything on
# the home Wi-Fi can reach. The upstream package has no auth of its own, but
# this wrapper already holds `openai_server.app` before `main()` runs it, so
# the check goes here and no proxy is needed -- which matters, because a proxy
# would add a hop to a path task 19 measured at 20 ms.
#
# The shape is deliberately vLLM's, so all three engines refuse alike:
# `Authorization: Bearer <key>`, 401 with a JSON body, and everything outside
# the guarded prefix left open. `/health` MUST stay open -- the STT unit's
# ExecStartPre and gx10-1's readiness barriers both poll it without a key.
#
# TTS_API_KEY empty or unset means NO CHECK, so this file is inert until the
# key is set. That is what makes it safe to land while the engine is serving
# the robot: nothing changes until the unit is restarted with the key, and
# that restart is scheduled by the planning session.

_API_KEY = os.environ.get('TTS_API_KEY', '').strip()

#: Paths that stay open. `/health` for the readiness barriers; the OPTIONS
#: preflight is handled below rather than by prefix, as vLLM does it.
_OPEN_PATHS = ('/health',)


@openai_server.app.middleware('http')
async def _require_bearer(request: Request, call_next):
    #: BRIEF 661b: `/health` gains the disk HERE, in the one middleware this
    #: wrapper already has, so the synthesis path is wrapped no deeper than it
    #: was (a second `BaseHTTPMiddleware` would re-stream every PCM chunk).
    if request.url.path == '/health' and request.method == 'GET':
        return await _with_the_disk(await call_next(request))
    if not _API_KEY:
        return await call_next(request)
    if request.method == 'OPTIONS' or request.url.path in _OPEN_PATHS:
        return await call_next(request)
    header = request.headers.get('authorization', '')
    scheme, _, param = header.partition(' ')
    if scheme.lower() != 'bearer' or not secrets.compare_digest(param, _API_KEY):
        return JSONResponse({'error': 'Unauthorized'}, status_code=401)
    return await call_next(request)


# ---------------------------------------------------------- the box's disk
#
# BRIEF 661b (1): gx10-2's root filled during a gate on 2026-11-27 and the voice
# went down with it, and nothing the brain reads said so. This wrapper is the
# one piece of the speech box's served code that is the project's own (the
# decision engine is llama-server, STT is nemo-speech, Tier B is vLLM), so its
# `/health` carries the root filesystem's free and total bytes for soma's disk
# vital. ONE `statvfs("/")` per request, no cache: the barriers poll this route
# every second at most, and a statvfs is a syscall.
#
# Inside the container `/` is the overlay, whose statfs is that of its upper
# layer's filesystem: Docker's data root, which on gx10-2 is on `/` (one
# `/dev/nvme0n1p2`). Free is `f_bavail` (what a user may still write, the figure
# `df` prints as Avail and `mind/vitals.py:read_disk` judges), total `f_blocks`.
# A failed read adds nothing; upstream's body and status are passed through.

_DISK_FREE = 'disk_root_free_bytes'
_DISK_TOTAL = 'disk_root_total_bytes'


def _root_disk() -> dict:
    try:
        st = os.statvfs('/')
    except OSError:
        return {}
    return {_DISK_FREE: int(st.f_bavail * st.f_frsize),
            _DISK_TOTAL: int(st.f_blocks * st.f_frsize)}


async def _with_the_disk(response):
    raw = b''.join([chunk async for chunk in response.body_iterator])
    headers = {k: v for k, v in response.headers.items()
               if k.lower() not in ('content-length', 'content-type')}
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    if not isinstance(body, dict):
        from fastapi import Response
        return Response(raw, status_code=response.status_code, headers=headers,
                        media_type=response.media_type)
    body.update(_root_disk())
    return JSONResponse(body, status_code=response.status_code, headers=headers)


# Load generated voices
try:
    with open('/config/voices.json', 'r') as f:
        voices_data = json.load(f)
except FileNotFoundError:
    voices_data = {}

# Build reusable response payloads
_voice_list = [{'id': v, 'object': 'model', 'created': 1686935002, 'owned_by': 'qwen'} for v in voices_data.keys()]
_models_response = {'object': 'list', 'data': _voice_list}

# OpenWebUI model discovery (primary)
@openai_server.app.get('/v1/models')
async def list_models():
    return _models_response

# OpenWebUI voice discovery fallbacks
@openai_server.app.get('/v1/audio/voices')
async def list_audio_voices():
    return _models_response

@openai_server.app.get('/v1/audio/models')
async def list_audio_models():
    return _models_response

# SillyTavern speaker endpoint
@openai_server.app.get('/speakers')
async def get_speakers():
    return list(voices_data.keys())

# Pre-flight OPTIONS handler to prevent 404s
@openai_server.app.options('/{path:path}')
async def options_handler(path: str):
    return JSONResponse(content={'status': 'ok'})

_voices_lock = threading.Lock()


@openai_server.app.post('/voice-seed')
async def set_voice_seed(request: Request):
    """Set (or clear) the seed for a voice in voices.json.

    Body: {"voice": "EN_F_NatashaNeural", "seed": 7}
    To remove a seed: {"voice": "EN_F_NatashaNeural", "seed": null}
    """
    data = await request.json()
    voice_name = data.get("voice")
    seed = data.get("seed")

    if not voice_name:
        raise HTTPException(status_code=400, detail="'voice' field is required")

    voices_path = '/config/voices.json'
    with _voices_lock:
        try:
            with open(voices_path, 'r', encoding='utf-8') as f:
                voices = json.load(f)
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="voices.json not found")

        if voice_name not in voices:
            raise HTTPException(status_code=404, detail=f"Voice {voice_name!r} not found")

        if seed is None:
            voices[voice_name].pop("seed", None)
        else:
            try:
                voices[voice_name]["seed"] = int(seed)
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail="'seed' must be an integer or null")

        with open(voices_path, 'w', encoding='utf-8') as f:
            json.dump(voices, f, indent=2, ensure_ascii=False)

    return JSONResponse({"ok": True, "voice": voice_name, "seed": seed})


# ---------------------------------------------------------------- task 119 C
#
# A CLONED VOICE ARRIVES HERE. The brain's `POST /api/voice/clone` used to write
# into gx10-1's checkout, where this engine never reads (results 116 section 3);
# it now forwards the clip to this route over the link and the key it already
# uses to speak. The checks and the write live in `voice_store.py` beside this
# file, so tests drive them without the image.
#
# JSON with the clip base64-encoded, not multipart: upstream's FastAPI in the
# image is not known to carry `python-multipart`, and base64 needs nothing.
#
# REFUSED WITHOUT A KEY. The bearer middleware above is off when `TTS_API_KEY`
# is empty, and this route WRITES to the box, on an address the LAN can reach.
# So it checks for itself and answers 403 when no key is configured, rather than
# inheriting the middleware's "no key, no check".
#
# NOT LOGGED: the clip and `ref_text` (a person's voice and words). One line
# carries the id, the byte count and the character count.

import base64
import binascii
from pathlib import Path

import voice_store  # beside this file: /config/voice_store.py in the container

#: The directory mounted as `/voices` and `/config`. An env override for tests
#: and for task 119 Part B's move of the store out of the checkout.
_VOICE_ROOT = Path(os.environ.get('TTS_VOICE_ROOT', '/config'))
#: base64 is 4 bytes per 3, plus padding; checked before the body is decoded.
_MAX_BODY = voice_store.MAX_AUDIO_BYTES * 4 // 3 + 64 * 1024


@openai_server.app.post('/voices')
async def add_voice(request: Request):
    if not _API_KEY:
        return JSONResponse({'error': 'this server has no TTS_API_KEY and refuses writes '
                                      'without one'}, status_code=403)
    length = request.headers.get('content-length', '')
    if length.isdigit() and int(length) > _MAX_BODY:
        return JSONResponse({'error': f'the body is {length} bytes; the cap is {_MAX_BODY}'},
                            status_code=413)
    try:
        data = await request.json()
    except ValueError:
        return JSONResponse({'error': 'the body must be JSON'}, status_code=400)
    if not isinstance(data, dict):
        return JSONResponse({'error': 'the body must be a JSON object'}, status_code=400)
    raw = data.get('audio_b64')
    try:
        audio = base64.b64decode(raw, validate=True) if isinstance(raw, str) else b''
    except (binascii.Error, ValueError):
        return JSONResponse({'error': 'audio_b64 is not valid base64'}, status_code=422)
    loop = asyncio.get_event_loop()
    try:
        result = await loop.run_in_executor(None, lambda: voice_store.register(
            _VOICE_ROOT, data.get('id'), data.get('ref_text'), audio,
            replace=data.get('replace') is True, lock=_voices_lock))
    except voice_store.VoiceError as exc:
        return JSONResponse({'error': str(exc), 'detail': exc.detail}, status_code=exc.status)
    logger.info('voices.registered voice=%s bytes=%d ref_text_chars=%d replaced=%s',
                result['voice'], result['bytes'], result['ref_text_chars'], result['replaced'])
    return JSONResponse(result)


@openai_server.app.get('/voices')
async def get_voices():
    return JSONResponse(voice_store.listing(_VOICE_ROOT))


_SEED_SAMPLES_DIR = '/config/seed_samples'


@openai_server.app.get('/seed-samples/{voice_name}')
async def list_seed_samples(voice_name: str):
    """Return a sorted list of seed numbers for which a pre-generated WAV exists."""
    import re as _re
    voice_dir = os.path.join(_SEED_SAMPLES_DIR, voice_name)
    if not os.path.isdir(voice_dir):
        return JSONResponse({"seeds": []})
    seeds = []
    for fname in os.listdir(voice_dir):
        m = _re.match(r'^seed_(\d+)\.wav$', fname)
        if m:
            seeds.append(int(m.group(1)))
    seeds.sort()
    return JSONResponse({"seeds": seeds})


@openai_server.app.get('/seed-sample/{voice_name}/{seed}')
async def get_seed_sample(voice_name: str, seed: int):
    """Serve a pre-generated seed WAV file."""
    from fastapi.responses import FileResponse
    path = os.path.join(_SEED_SAMPLES_DIR, voice_name, f'seed_{seed:05d}.wav')
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail=f"No sample for seed {seed}")
    return FileResponse(path, media_type='audio/wav')


# ---------------------------------------------------------------- task 72 A.1
#
# THE INSTRUMENT. The service recorded no timing at all: 0 of 9,669 log lines
# carried a timestamp, and the engine's own per-chunk timing dict was unpacked
# and thrown away one frame later -- upstream `openai_server.py:379`,
# `for chunk, _sr, _timing in ...`. So the 560 ms inter-clause gap could only be
# inferred from gx10-1's clock. This makes it a number on this box's own record.
#
# WHY THIS IS HERE AND NOT IN THE IMAGE. The brief allowed either. Rebuilding is
# the wrong move, and not merely the expensive one:
#
#   Dockerfile:19-21  git clone --depth 1 --branch ${FASTER_QWEN3_TTS_REF}
#                     with ARG FASTER_QWEN3_TTS_REF=main
#
# The build clones upstream `main` UNPINNED. The running image was built from
# commit 5ae964a39fadec39141db779f5c5e4768ddd2b22 (2026-04-17), faster-qwen3-tts
# 0.2.6; `main` has moved since. Dockerfile:35-40 installs torch, torchvision,
# torchaudio and the server deps unpinned too. So a rebuild would not reproduce
# the engine under test -- it would silently replace it, and the voice with it,
# in the same step that was supposed to add a log line. A 12.7 GB rebuild that
# changes what it measures is worse than no measurement.
#
# The equivalent in-image change is still written and committed, as the brief
# asks, at deploy/tts-qwen3-vc/openai_server-timing.patch. That file is the
# record of the change; THIS is what actually runs.
#
# WHY A REIMPLEMENTATION RATHER THAN A WRAPPER AROUND THE ORIGINAL. The three
# facts wanted -- accept, lock acquisition, per-chunk timing -- happen in three
# different places, and the lock is taken inside a producer THREAD that the
# original starts itself. Wrapping `_model_lock` alone would time an acquisition
# with no reliable way to say whose it was, because accepts interleave even
# though generation does not. Copying the function lets the request id be a
# closure variable and removes the attribution guess. Copied code normally rots
# against upstream; here it cannot, because the unit pins the image by id
# (tts-qwen3-vc.service:273) and the file this was copied from cannot change
# without that pin changing first.
#
# `openai_server.py:522` calls `_stream_chunks` as a module global inside
# `audio_stream()`, so rebinding the name below is enough; the endpoint, the
# response type and the headers are untouched.
#
# NOT LOGGED: the text. It is Ryan's conversation. Only its length in characters.
# NOT CHANGED: any default, the engine call's arguments, the queue and thread
# structure, or any dependency. CHANGED by 490 (2): the lock is taken in slices
# and given up, and the generation stopped between chunks, once the client has
# gone (see the 490 block at the end of this file).

_TIMING = logging.getLogger('tts.timing')


async def _stream_chunks_timed(voice_cfg, text, voice_name, speed, instruct=None):
    """`openai_server._stream_chunks`, plus the timing it was discarding.

    Structure is the original's: a producer thread fills a queue, this async
    generator drains it. Only the logging is new.
    """
    rid = secrets.token_hex(4)
    t0 = time.perf_counter()

    def _stamp():
        return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'

    def _ms(since):
        return round((time.perf_counter() - since) * 1000, 3)

    _TIMING.info('tts.accepted rid=%s at=%s voice=%s chars=%d speed=%s',
                 rid, _stamp(), voice_name, len(text or ''), speed)

    q: queue.Queue = queue.Queue()
    _DONE = object()
    # 490 (2): set when this generator is closed or cancelled -- the client hung
    # up (the brain's `tts_cancel`). The producer checks it while it waits for
    # the lock and between chunks, so a barged clause stops holding the engine.
    stop = threading.Event()

    def producer():
        process = None
        if speed != 1.0:
            import subprocess
            cmd = [
                'ffmpeg', '-y', '-loglevel', 'error',
                '-f', 's16le', '-ar', str(openai_server.SAMPLE_RATE), '-ac', '1', '-i', 'pipe:0',
                '-filter:a', f'atempo={speed}',
                '-f', 's16le', '-ar', str(openai_server.SAMPLE_RATE), '-ac', '1', 'pipe:1',
            ]
            process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE)

            def ffmpeg_reader():
                try:
                    while True:
                        out = process.stdout.read(4096)
                        if not out:
                            break
                        q.put(out)
                except Exception as e:
                    q.put(e)
                finally:
                    q.put(_DONE)

            threading.Thread(target=ffmpeg_reader, daemon=True).start()

        t_wait = time.perf_counter()
        locked = False
        try:
            # The lock wait is measured on both sides of this line, so it is a
            # number rather than the inference results 71 had to make.
            # 490 (2): taken in short slices so a request cancelled while it
            # queues never takes the engine at all.
            while not openai_server._model_lock.acquire(timeout=_LOCK_SLICE_S):
                if stop.is_set():
                    _TIMING.info('tts.cancelled rid=%s at=%s where=lock_wait since_accept_ms=%s',
                                 rid, _stamp(), _ms(t0))
                    return
            locked = True
            if stop.is_set():
                _TIMING.info('tts.cancelled rid=%s at=%s where=lock_wait since_accept_ms=%s',
                             rid, _stamp(), _ms(t0))
                return
            _TIMING.info('tts.lock_acquired rid=%s at=%s lock_wait_ms=%s since_accept_ms=%s',
                         rid, _stamp(), _ms(t_wait), _ms(t0))
            openai_server._seed_rng(
                voice_cfg.get('seed', openai_server._voice_seed(voice_name)))
            segments = openai_server._split_text_for_generation(
                text, openai_server._max_chars_per_segment())
            for seg in segments:
                if stop.is_set():
                    break
                # 704b: the codec's context at the clause start, the setting's.
                engine = _with_ref_context(openai_server.tts_model).generate_voice_clone_streaming(
                    text=seg,
                    language=voice_cfg.get('language', 'Auto'),
                    ref_audio=voice_cfg.get('ref_audio'),
                    ref_text=voice_cfg.get('ref_text', ''),
                    chunk_size=voice_cfg.get('chunk_size', 12),
                    instruct=openai_server._merge_instruct(voice_cfg, instruct),
                    voice_clone_prompt=openai_server._load_voice_clone_prompt(
                        voice_cfg, voice_name, openai_server.tts_model),
                    non_streaming_mode=True,
                    temperature=voice_cfg.get('temperature', 0.8),
                    top_k=voice_cfg.get('top_k', 50),
                    top_p=voice_cfg.get('top_p', 0.9),
                )
                for chunk, _sr, _timing in engine:
                    t = _timing or {}
                    raw = openai_server._to_pcm16(chunk)
                    # pcm_bytes and audio_ms are the instrument's own, not the
                    # engine's: task 72 A.3 found one request's 39 steps yielding
                    # 4.680 s, i.e. 960 ms per 8-step chunk, where the brief and
                    # the task 70 ledger both say 640 ms. Steps alone cannot
                    # settle that, and Part B's cadence is defined as wall time
                    # per chunk against THE AUDIO IN IT, so the audio has to be
                    # counted here rather than inferred from a step rate.
                    _TIMING.info(
                        'tts.chunk rid=%s at=%s idx=%s steps=%s prefill_ms=%s '
                        'decode_ms=%s pcm_bytes=%s audio_ms=%s is_final=%s '
                        'since_accept_ms=%s',
                        rid, _stamp(), t.get('chunk_index'), t.get('chunk_steps'),
                        round(float(t.get('prefill_ms') or 0.0), 3),
                        round(float(t.get('decode_ms') or 0.0), 3),
                        len(raw), round(len(raw) / 2 / openai_server.SAMPLE_RATE * 1000, 1),
                        t.get('is_final'), _ms(t0))
                    if process:
                        process.stdin.write(raw)
                        process.stdin.flush()
                    else:
                        q.put(raw)
                    if stop.is_set():
                        # Every generation re-prefills its static caches
                        # (talker_graph.prefill_kv), so stopping here
                        # leaves nothing for the next request to inherit.
                        engine.close()
                        _TIMING.info('tts.cancelled rid=%s at=%s where=chunk idx=%s '
                                     'since_accept_ms=%s', rid, _stamp(),
                                     t.get('chunk_index'), _ms(t0))
                        break
        except Exception as exc:
            _TIMING.info('tts.error rid=%s at=%s type=%s since_accept_ms=%s',
                         rid, _stamp(), type(exc).__name__, _ms(t0))
            q.put(exc)
        finally:
            if locked:
                openai_server._model_lock.release()
            _TIMING.info('tts.finished rid=%s at=%s since_accept_ms=%s', rid, _stamp(), _ms(t0))
            if process:
                try:
                    process.stdin.close()
                except Exception:
                    pass
            else:
                q.put(_DONE)

    thread = threading.Thread(target=producer, daemon=True)
    thread.start()

    loop = asyncio.get_event_loop()
    try:
        while True:
            item = await loop.run_in_executor(None, q.get)
            if item is _DONE:
                break
            if isinstance(item, Exception):
                raise item
            yield item
    finally:
        # Closed at a `yield` (aclose) or cancelled at the `await`: either way
        # nobody reads this stream any more. The producer's own `finally` still
        # puts _DONE, so an executor thread parked on q.get is released.
        stop.set()


# ---------------------------------------------------------------- 704b
#
# THE CODEC'S CONTEXT AT A CLAUSE START. Until a clause has 25 frames of its
# own, upstream's streaming decode (`model.py` generate_voice_clone_streaming,
# phase 1) re-decodes the WHOLE reference's codec frames ahead of what has been
# generated, on every chunk -- 125 frames for the live voice, ~100 ms a chunk on
# chunks 0-3 (bench/704, docs/results/704-voice-model-speed.md (1)). Keeping only
# the reference's last TTS_REF_CONTEXT_FRAMES frames as that context makes the
# first byte and the clause's first chunks cheaper. 25 frames distorted the
# clause's first word ("I will back you up.", SNR -1.5 dB against live); 50 does
# not (18.3 dB) and Ryan, on the clip (bench/704/clips2/r50.wav): "r50 no longer
# has the distortion on I, and sounds acceptable for use".
#
# ONE SETTING: `TTS_REF_CONTEXT_FRAMES`, read once at import. Unset, blank,
# unparseable or under 1 is the default, 125, and THE DEFAULT IS THE WAY BACK:
# it leaves upstream's call untouched (every reference frame, whatever the
# voice; the live voice's reference is exactly 125 frames). Any other value N
# keeps the reference's last N frames, and only on this streaming route (the
# non-streaming one decodes whole and is not this file's). The talker's prompt
# is not touched: only what the codec decodes in front of the clause's frames.

REF_CONTEXT_ENV = 'TTS_REF_CONTEXT_FRAMES'
REF_CONTEXT_DEFAULT = 125


def ref_context_frames(env=None) -> int:
    """`TTS_REF_CONTEXT_FRAMES` as an int >= 1; the default for anything else."""
    raw = str((os.environ if env is None else env).get(REF_CONTEXT_ENV, '') or '').strip()
    if not raw:
        return REF_CONTEXT_DEFAULT
    try:
        value = int(raw)
    except ValueError:
        logger.warning('%s=%r is not an integer; using %d', REF_CONTEXT_ENV, raw, REF_CONTEXT_DEFAULT)
        return REF_CONTEXT_DEFAULT
    if value < 1:
        logger.warning('%s=%d is under 1; using %d', REF_CONTEXT_ENV, value, REF_CONTEXT_DEFAULT)
        return REF_CONTEXT_DEFAULT
    return value


REF_CONTEXT_FRAMES = ref_context_frames()


class _RefContext:
    """The engine, with `_prepare_generation`'s reference codes cut to the last
    `frames`. Upstream's `generate_voice_clone_streaming` is called UNBOUND on
    this object, so its `self._prepare_generation` is this one and every other
    attribute is the engine's own (it assigns none of its own)."""

    def __init__(self, model, frames: int) -> None:
        self._model = model
        self._frames = frames

    def __getattr__(self, name):
        return getattr(self._model, name)

    def _prepare_generation(self, *args, **kwargs):
        out = self._model._prepare_generation(*args, **kwargs)
        ref_codes = out[-1]
        if ref_codes is not None:  # a reference shorter than N is kept whole
            out = (*out[:-1], ref_codes[-self._frames:])
        return out

    def generate_voice_clone_streaming(self, **kwargs):
        return type(self._model).generate_voice_clone_streaming(self, **kwargs)


def _with_ref_context(model, frames: int | None = None):
    """The engine to call: itself at the default, else the cut one."""
    frames = REF_CONTEXT_FRAMES if frames is None else frames
    if frames == REF_CONTEXT_DEFAULT:
        return model
    return _RefContext(model, frames)


# ---------------------------------------------------------------- 747
#
# THE SUPPRESS MASK IN TWO WRITES. Upstream's `fast_generate_streaming`
# (faster-qwen3-tts 0.2.6, `streaming.py:49-52` in the live image) builds the
# codec's suppress mask one element at a time on every request: 1,023
# `suppress_mask[i] = True` writes to a CUDA tensor, each a pageable host-to-device
# copy that blocks the host. Alone that is 6 ms. Beside Tier B on gx10-2's
# time-sliced GPU each write waits for the voice's next slice: 1,623-1,783 ms a
# request, which was most of the voice's 2.4-2.6 s first byte beside a Tier B call
# (bench/744, docs/results/744-the-voice-generates-faster.md E). The same mask in
# two fills: first byte 845-931 ms beside Tier B, and the audio byte-identical.
#
# THE COPY is upstream's own function, its source with only the mask loop replaced
# and compiled into its own module's namespace, so every other line is the image's.
# If the image's loop is not the one below, import REFUSES (the image is pinned by
# id in the unit; a new image must be read again before this is trusted).
# `model.py:928` imports `fast_generate_streaming` from `.streaming` inside
# `generate_voice_clone_streaming`, at call time, so rebinding the module
# attribute is the whole installation.
# THE WAY BACK: delete this section (to the rebind line) and restart the voice.

import inspect  # noqa: E402

from faster_qwen3_tts import streaming as _fq_streaming  # noqa: E402

UPSTREAM_MASK_LOOP = (
    "    for i in range(suppress_start, vocab_size):\n"
    "        if i != eos_id:\n"
    "            suppress_mask[i] = True\n"
)
TWO_WRITE_MASK = "    _hexapod_two_write_mask(suppress_mask, suppress_start, vocab_size, eos_id)\n"


def two_write_mask(mask, start: int, vocab_size: int, eos_id: int):
    """Upstream's mask (True on [start, vocab_size) except eos_id) in two slice
    fills, neither a host-to-device copy. `mask` arrives all False."""
    if start <= eos_id < vocab_size:
        mask[start:eos_id] = True
        mask[eos_id + 1:vocab_size] = True
    else:
        mask[start:vocab_size] = True
    return mask


def fast_mask_source(fn) -> str:
    """`fn`'s source with upstream's mask loop replaced; refuses any other loop."""
    src = inspect.getsource(fn)
    if src.count(UPSTREAM_MASK_LOOP) != 1:
        raise RuntimeError(
            "747: faster_qwen3_tts.streaming.fast_generate_streaming does not carry the "
            "suppress-mask loop this server replaces; read the image's streaming.py again")
    return src.replace(UPSTREAM_MASK_LOOP, TWO_WRITE_MASK)


# ---------------------------------------------------------------- 704b step 2
#
# THE SHORT FIRST PIECE. Upstream's loop yields a chunk every `chunk_size` steps
# (voices.json: 8 frames, 640 ms of audio), so a clause's first byte waits for 8
# talker steps and the codec's phase-1 decode of them. Starting the clause on
# chunks of 3 and 5 frames, then 8, brings the first byte to ~202 ms at 50
# reference frames (results 704, option 3 and the follow-up; bench704.py's
# `gen_loop` schedule, whose [8] gave PCM identical to the library's). Every
# step and every frame is the same: only where the chunks are cut moves. The
# codec's phase-1 decode emits each chunk's new samples from a decode of all
# the clause's frames so far, so the samples at a cut may differ from today's
# (not measured byte-for-byte; his ear on bench/704/clips/m1024r25ramp358.wav
# was at 25 reference frames, before 312's 50).
#
# ONE SETTING: `TTS_CHUNK_SCHEDULE`, read once at import: comma-separated frame
# counts for a clause's first chunks, the last repeating ("3,5,8" = 3, 5, then 8
# for ever). Unset, blank, or anything but positive integers is THE WAY BACK:
# upstream's line is left as it is and every chunk is voices.json's
# `chunk_size`; "8" is the same chunking through the rebound line. It changes
# only the line in the 747 copy that decides a chunk is full; model.py's
# `min_calibration_frames` still reads voices.json's chunk_size (8), as the
# bench did. If the image's line is not the one below, import REFUSES.
# THE BRAIN IS BROUGHT TO IT FIRST: its cushion reads each chunk's own audio
# (brain/gateway_voice/cushion.py, BRIEF 704b STEP 2); the unit states no value
# until a dry replay passes (brief 704b).

CHUNK_SCHEDULE_ENV = 'TTS_CHUNK_SCHEDULE'
UPSTREAM_CHUNK_FULL = "        if len(chunk_buffer) >= chunk_size:\n"
SCHEDULED_CHUNK_FULL = (
    "        if len(chunk_buffer) >= _hexapod_chunk_target(chunk_count, chunk_size):\n")


def chunk_schedule(env=None) -> tuple:
    """`TTS_CHUNK_SCHEDULE` as a tuple of ints >= 1; `()` (the way back) else."""
    raw = str((os.environ if env is None else env).get(CHUNK_SCHEDULE_ENV, '') or '').strip()
    if not raw:
        return ()
    try:
        values = tuple(int(part.strip()) for part in raw.split(','))
    except ValueError:
        logger.warning('%s=%r is not a list of integers; using voices.json chunk_size',
                       CHUNK_SCHEDULE_ENV, raw)
        return ()
    if any(v < 1 for v in values):
        logger.warning('%s=%r has a count under 1; using voices.json chunk_size',
                       CHUNK_SCHEDULE_ENV, raw)
        return ()
    return values


CHUNK_SCHEDULE = chunk_schedule()


def chunk_target(chunk_count: int, chunk_size: int, schedule: tuple = None) -> int:
    """Steps in chunk `chunk_count`: the schedule's, its last repeating; the
    caller's `chunk_size` with no schedule."""
    schedule = CHUNK_SCHEDULE if schedule is None else schedule
    if not schedule:
        return chunk_size
    return schedule[min(chunk_count, len(schedule) - 1)]


def schedule_source(src: str, schedule: tuple) -> str:
    """`src` with upstream's chunk-full line scheduled; unchanged with none.
    Refuses any other line."""
    if not schedule:
        return src
    if src.count(UPSTREAM_CHUNK_FULL) != 1:
        raise RuntimeError(
            "704b: faster_qwen3_tts.streaming.fast_generate_streaming does not carry the "
            "chunk-full line this server schedules; read the image's streaming.py again")
    return src.replace(UPSTREAM_CHUNK_FULL, SCHEDULED_CHUNK_FULL)


def _fast_mask_generate_streaming(module):
    namespace = dict(vars(module))
    namespace["_hexapod_two_write_mask"] = two_write_mask
    namespace["_hexapod_chunk_target"] = chunk_target
    src = schedule_source(fast_mask_source(module.fast_generate_streaming), CHUNK_SCHEDULE)
    code = compile(src, getattr(module, "__file__", "<faster_qwen3_tts.streaming>"), "exec")
    exec(code, namespace)  # noqa: S102 -- upstream's own source, two lines replaced
    fn = namespace["fast_generate_streaming"]
    fn.__hexapod_747__ = True
    fn.__hexapod_704b__ = CHUNK_SCHEDULE
    return fn


UPSTREAM_FAST_GENERATE = _fq_streaming.fast_generate_streaming
FAST_GENERATE_STREAMING = _fast_mask_generate_streaming(_fq_streaming)
_fq_streaming.fast_generate_streaming = FAST_GENERATE_STREAMING
logger.info("747: fast_generate_streaming rebound (suppress mask in two writes)")
logger.info("704b: chunk schedule %s", ",".join(map(str, CHUNK_SCHEDULE)) if CHUNK_SCHEDULE
            else "unset (voices.json chunk_size, upstream's line)")


# ---------------------------------------------------------------- 748
#
# THE 8-BIT VOICE. 744's arm A2, which Ryan chose ("A2_int8_both", 2026-12-02):
# every Linear of the talker's 28 layers (196) and of the code predictor's 5
# layers, its 15 heads and its input projection (51) keeps its weights as int8,
# one bf16 scale per output channel (absmax / 127), and is dequantised inside a
# Triton GEMV that torch.compile fuses (`dynamic=False`, coordinate-descent
# tuning), captured in the library's own CUDA graphs. A prefill (more than 2
# rows) dequantises eagerly instead of compiling per prompt length. Nothing is
# installed: torch 2.14 in the pinned image. Bench 744 on gx10-2: a step 43.3 ->
# 25.2 ms, 1.43 -> 2.28x real time, first byte 490 -> 328 ms; beside a busy Tier
# B with 747's mask, 0 dries over his last 20 replies (results 744 A, E).
#
# ONE SETTING: `TTS_PRECISION`, read once at import. `int8` swaps the layers in
# the warmup, before its first generation captures the graphs. `bf16`, blank or
# unset is upstream's model untouched, THE WAY BACK (one restart). Any other value
# refuses to start, as does a model whose graphs are already captured: a swap
# after capture would leave the graphs replaying the old weights.

PRECISION_ENV = 'TTS_PRECISION'
PRECISIONS = ('bf16', 'int8')
PRECISION_DEFAULT = 'bf16'


def precision(env=None) -> str:
    """`TTS_PRECISION`: 'int8' or 'bf16' (blank or unset); anything else refuses."""
    raw = str((os.environ if env is None else env).get(PRECISION_ENV, '') or '').strip()
    if not raw:
        return PRECISION_DEFAULT
    if raw not in PRECISIONS:
        raise RuntimeError(
            f"748: {PRECISION_ENV}={raw!r} is not one of {', '.join(PRECISIONS)}; refusing to start")
    return raw


PRECISION = precision()

#: Inductor's coordinate-descent tuning times candidate kernel configs at each
#: start and keeps the fastest. It is what makes the kernel fast: bench 748 in
#: the image, a step 23.7 ms with it against 44.5 ms without (slower than bf16's
#: 42.9). The price: the chosen config, and with it the sampled codes, can differ
#: from one start to the next (two starts gave different renders of the same
#: sentences; within a start every render repeats byte for byte). Off, two starts
#: were byte-identical. bench/748/raw/bench_int8_*.json.
INT8_COORDINATE_DESCENT = True

_INT8_COMPILED = {}


def _int8_kernel():
    """The weight-only GEMV, compiled once; one specialisation per weight shape."""
    if 'fn' not in _INT8_COMPILED:
        import torch
        import torch._dynamo.config as dynamo_config
        import torch._inductor.config as inductor_config
        import torch.nn.functional as F

        inductor_config.coordinate_descent_tuning = INT8_COORDINATE_DESCENT
        dynamo_config.recompile_limit = 128  # about 12 shapes: talker 4, predictor 7
        dynamo_config.cache_size_limit = 128

        def wo(x, w, s):
            return F.linear(x, w.to(x.dtype)) * s

        _INT8_COMPILED['fn'] = torch.compile(wo, dynamic=False, fullgraph=True)
    return _INT8_COMPILED['fn']


def _int8_linear_class():
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    class Int8Linear(nn.Module):
        """A Linear's weights as int8 per output channel; 744's `QLinear` int8_cc."""

        def __init__(self, lin):
            super().__init__()
            w = lin.weight.data.float()
            self.bias = None if lin.bias is None else lin.bias.data.clone()
            self.out_features, self.in_features = w.shape
            amax = w.abs().amax(dim=1, keepdim=True).clamp(min=1e-8)
            s = amax / 127.0
            self.w = torch.round(w / s).clamp(-127, 127).to(torch.int8).contiguous()
            self.s = s.squeeze(1).to(torch.bfloat16).contiguous()
            del w

        def forward(self, x):
            shp = x.shape
            x2 = x.reshape(-1, shp[-1])
            if x2.shape[0] > 2:
                y = F.linear(x2, self.w.to(x2.dtype)) * self.s
            else:
                y = _int8_kernel()(x2, self.w, self.s)
            if self.bias is not None:
                y = y + self.bias
            return y.reshape(*shp[:-1], self.out_features)

    return Int8Linear


def _swap_linears(root, cls) -> int:
    import torch.nn as nn
    n = 0
    for _name, mod in list(root.named_modules()):
        for child_name, child in list(mod.named_children()):
            if isinstance(child, nn.Linear):
                setattr(mod, child_name, cls(child))
                n += 1
    return n


def quantize_int8(model) -> dict:
    """Swap the talker's and the predictor's Linear layers for int8 ones."""
    import torch
    cls = _int8_linear_class()
    talker = model.model.model.talker
    predictor = talker.code_predictor
    before = torch.cuda.memory_allocated()
    out = {"talker": _swap_linears(talker.model.layers, cls),
           "predictor": _swap_linears(predictor.model.layers, cls) + _swap_linears(predictor.lm_head, cls)}
    if isinstance(predictor.small_to_mtp_projection, torch.nn.Linear):
        predictor.small_to_mtp_projection = cls(predictor.small_to_mtp_projection)
        out["predictor"] += 1
    torch.cuda.empty_cache()
    out["cuda_allocated_gib_before"] = round(before / 2**30, 3)
    out["cuda_allocated_gib_after"] = round(torch.cuda.memory_allocated() / 2**30, 3)
    return out


def _inductor_cache_dir() -> str:
    try:
        from torch._inductor.runtime.cache_dir_utils import cache_dir
        return cache_dir()
    except Exception:  # noqa: BLE001 -- an older layout; the env is what sets it
        import tempfile
        return os.environ.get("TORCHINDUCTOR_CACHE_DIR") or os.path.join(
            tempfile.gettempdir(), "torchinductor_" + os.environ.get("USER", ""))


def int8_kernel_identity(root: str | None = None) -> dict:
    """What this start's tuning chose: inductor writes each tuned kernel's chosen
    config beside it as `<kernel>.best_config` (JSON). The identity hashes every
    kernel's name with its config's keys and values, its timings left out, so two
    starts that chose alike hash alike."""
    import glob
    import hashlib
    root = root or _inductor_cache_dir()
    digest = hashlib.sha256()
    configs = []
    for path in sorted(glob.glob(os.path.join(root, "**", "*.best_config"), recursive=True)):
        try:
            cfg = json.loads(open(path, encoding="utf-8").read())
        except (OSError, ValueError):
            continue
        kept = {k: v for k, v in sorted(cfg.items()) if "time" not in k.lower()}
        name = os.path.basename(path)[: -len(".best_config")]
        digest.update(name.encode() + b"\0" + json.dumps(kept, sort_keys=True).encode() + b"\n")
        short = ",".join(f"{k}={v}" for k, v in kept.items()
                         if k.isupper() or k in ("num_warps", "num_stages"))
        configs.append(f"{name[:8]}:{short}")
    return {"kernels": len(configs), "identity": digest.hexdigest()[:16], "configs": configs}


def _log_int8_kernels(warm_s: float) -> None:
    """748: the start log names the kernel configs this start's tuning chose."""
    try:
        ident = int8_kernel_identity()
    except Exception as exc:  # noqa: BLE001 -- a log line never fails a start
        ident = {"kernels": "?", "identity": f"unreadable ({type(exc).__name__})", "configs": []}
    logger.info("748: int8 kernels %s tuned, identity %s, warmup %.1f s (compile and tuning); %s",
                ident["kernels"], ident["identity"], warm_s, " ".join(ident["configs"]))


def _apply_int8(model) -> None:
    if model is None:
        raise RuntimeError("748: TTS_PRECISION=int8 but no model is loaded; refusing to start")
    if getattr(model, "_warmed_up", False):
        raise RuntimeError("748: the CUDA graphs are already captured; int8 must swap before them")
    t0 = time.monotonic()
    swapped = quantize_int8(model)
    logger.info("748: precision int8: %s in %.1f s (compiled at the warmup's capture)",
                swapped, time.monotonic() - t0)


#: 490 (2): how often a queued request looks up from the lock to see whether
#: its client has gone. Short against a first byte (~560 ms cold).
_LOCK_SLICE_S = 0.02

# `audio_stream()` looks this name up as a module global at call time
# (openai_server.py:522), so rebinding it is the whole installation.
openai_server._stream_chunks = _stream_chunks_timed


# ---------------------------------------------------------------- 490 (2)
#
# A BARGED CLAUSE KEPT THE ENGINE. The brain's `tts_cancel` closes its HTTP
# response; nothing here heard it. The producer thread held `_model_lock` until
# the cancelled clause was fully synthesised, and every request behind it --
# the next barged clause, then the reply -- waited its turn. Bench 490 (2),
# 2026-11-15 on this box: cold first byte 558-577 ms; after three cancels in
# ~20 s of long clauses, 8188 and 8267 ms, the service's own log showing
# `lock_acquired ... since_accept_ms=7588` behind the cancelled requests.
#
# The stop is the `stop` event above. This response class makes sure the
# generator is actually told: starlette 1.6 under an ASGI 2.4 server only
# notices a hang-up when the next `send` fails, and then leaves the body
# iterator for the garbage collector. Here the hang-up is heard on `receive`
# the moment it arrives, the stream is cancelled, and the iterator is closed.
# `create_speech` looks `StreamingResponse` up as a module global
# (openai_server.py:525), so rebinding it is the whole installation.

from fastapi.responses import StreamingResponse as _StarletteStreamingResponse  # noqa: E402


class _HangupStreamingResponse(_StarletteStreamingResponse):
    async def __call__(self, scope, receive, send):
        if scope.get('type') != 'http':
            return await super().__call__(scope, receive, send)
        stream = asyncio.ensure_future(self.stream_response(send))
        watch = asyncio.ensure_future(self.listen_for_disconnect(receive))
        try:
            await asyncio.wait({stream, watch}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in (stream, watch):
                task.cancel()
            await asyncio.gather(stream, watch, return_exceptions=True)
            aclose = getattr(self.body_iterator, 'aclose', None)
            if aclose is not None:
                await aclose()
        if not stream.cancelled() and stream.exception() is not None:
            if isinstance(stream.exception(), OSError):
                return  # the client went away mid-send: nothing to answer
            raise stream.exception()
        if self.background is not None and not stream.cancelled():
            await self.background()


openai_server.StreamingResponse = _HangupStreamingResponse


if __name__ == '__main__':
    openai_server.main()
