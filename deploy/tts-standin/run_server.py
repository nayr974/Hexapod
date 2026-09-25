"""
Wrapper around faster-qwen3-tts's openai_server.py that injects additional
API endpoints for compatibility with OpenWebUI and SillyTavern.

Endpoints added:
  GET /v1/models        - Lists available voices (OpenWebUI primary discovery)
  GET /v1/audio/voices  - Lists available voices (OpenWebUI fallback)
  GET /v1/audio/models  - Lists available voices (OpenWebUI fallback)
  GET /speakers         - Lists speaker IDs (SillyTavern)
  OPTIONS /{path}       - Pre-flight CORS handler

Startup:
  CUDA graphs are warmed up on server start so the first real request
  does not pay the 7-8s graph-compilation penalty.
"""

import asyncio
import itertools
import json
import logging
import os
import queue
import secrets
import sys
import threading
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime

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

    if model is None or not voices or default_voice is None:
        logger.warning("Warmup skipped: model or voices not ready")
        return

    voice_cfg = voices.get(default_voice, {})
    ref_audio = voice_cfg.get("ref_audio")
    if not ref_audio:
        logger.warning("Warmup skipped: no ref_audio on default voice")
        return

    logger.info("Warming up CUDA graphs (first request will be fast)...")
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
            logger.warning(
                "Skipping embedding precompute for %r: no ref_text "
                "(add a transcript to voices.json)",
                voice_name,
            )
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
    if not _API_KEY:
        return await call_next(request)
    if request.method == 'OPTIONS' or request.url.path in _OPEN_PATHS:
        return await call_next(request)
    header = request.headers.get('authorization', '')
    scheme, _, param = header.partition(' ')
    if scheme.lower() != 'bearer' or not secrets.compare_digest(param, _API_KEY):
        return JSONResponse({'error': 'Unauthorized'}, status_code=401)
    return await call_next(request)


# Load generated voices
try:
    with open('/config/voices.json') as f:
        voices_data = json.load(f)
except FileNotFoundError:
    voices_data = {}

# Build reusable response payloads
_voice_list = [
    {"id": v, "object": "model", "created": 1686935002, "owned_by": "qwen"}
    for v in voices_data.keys()
]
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
            with open(voices_path, encoding='utf-8') as f:
                voices = json.load(f)
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=404, detail="voices.json not found") from exc

        if voice_name not in voices:
            raise HTTPException(status_code=404, detail=f"Voice {voice_name!r} not found")

        if seed is None:
            voices[voice_name].pop("seed", None)
        else:
            try:
                voices[voice_name]["seed"] = int(seed)
            except (TypeError, ValueError) as exc:
                raise HTTPException(
                    status_code=400,
                    detail="'seed' must be an integer or null") from exc

        with open(voices_path, 'w', encoding='utf-8') as f:
            json.dump(voices, f, indent=2, ensure_ascii=False)

    return JSONResponse({"ok": True, "voice": voice_name, "seed": seed})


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
# NOT CHANGED: the lock, any default, the engine call's arguments, the queue and
# thread structure, or any dependency.

_TIMING = logging.getLogger('tts.timing')


async def _stream_chunks_timed(voice_cfg, text, voice_name, speed, instruct=None):
    """`openai_server._stream_chunks`, plus the timing it was discarding.

    Structure is the original's: a producer thread fills a queue, this async
    generator drains it. Only the logging is new.
    """
    rid = secrets.token_hex(4)
    t0 = time.perf_counter()

    def _stamp():
        return datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'

    def _ms(since):
        return round((time.perf_counter() - since) * 1000, 3)

    _TIMING.info('tts.accepted rid=%s at=%s voice=%s chars=%d speed=%s',
                 rid, _stamp(), voice_name, len(text or ''), speed)

    q: queue.Queue = queue.Queue()
    _DONE = object()

    def producer():
        _GRAPH_RID.rid = rid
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
        t_setup_logged = [False]

        # --- task 78 Part C: the lock, measured --------------------------------
        # TTS_LOCK_MODE selects how _model_lock is held. Default "whole" is the
        # upstream behaviour byte for byte; the other two exist only on the
        # stand-in and only inside a called window.
        #
        #   whole  (default)  held across the entire generation, as upstream
        #   none              not taken at all
        #
        # "SCOPED PER CHUNK" IS NOT OFFERED, and the reason is a finding rather
        # than an omission. The GPU work happens INSIDE the engine's generator
        # (`generate_voice_clone_streaming`), which this wrapper drives but
        # cannot re-enter: by the time a chunk is yielded the compute for it is
        # already done. Anything the wrapper brackets is the handoff --
        # `_to_pcm16` and a queue put -- so a "chunk" mode here would serialise
        # microseconds of memcpy while leaving every model step concurrent, and
        # would report a lock that was not doing its job as a lock that was
        # scoped. Real per-chunk scoping needs the lock inside model.py's decode
        # loop, which is a further patch to model_patched.py and is not made.
        #
        # The lock's own comment upstream is "prevent concurrent GPU inference",
        # so "none" is doing exactly the thing it exists to stop. That is the
        # measurement: what concurrency buys, and what it costs.
        _mode = os.environ.get("TTS_LOCK_MODE", "whole")

        class _NoLock:
            def __enter__(self): return self
            def __exit__(self, *a): return False

        _outer = openai_server._model_lock if _mode == "whole" else _NoLock()

        try:
            # The lock wait is measured on both sides of this line, so it is a
            # number rather than the inference results 71 had to make.
            with _outer:
                _TIMING.info('tts.lock_acquired rid=%s at=%s lock_wait_ms=%s since_accept_ms=%s',
                             rid, _stamp(), _ms(t_wait), _ms(t0))
                # --- task 78 A.1: split the ~106 ms "setup before generation" ---
                # Results 72 B.1 measured 105.8-110.4 ms between lock acquisition
                # and the first codec chunk, flat at every chunk_size. These three
                # calls are all of it. Timed in place, with the call sites and
                # call COUNTS unchanged: _load_voice_clone_prompt is evaluated
                # inside the generate() argument list once per segment, and
                # hoisting it to time it would itself be the A.2 change.
                _t = time.perf_counter()
                openai_server._seed_rng(
                    voice_cfg.get('seed', openai_server._voice_seed(voice_name)))
                _seed_ms = round((time.perf_counter() - _t) * 1000, 3)
                _t = time.perf_counter()
                segments = openai_server._split_text_for_generation(
                    text, openai_server._max_chars_per_segment())
                _split_ms = round((time.perf_counter() - _t) * 1000, 3)
                _vcp_ms = [0.0]
                _vcp_calls = [0]

                def _timed_vcp():
                    _s = time.perf_counter()
                    v = openai_server._load_voice_clone_prompt(
                        voice_cfg, voice_name, openai_server.tts_model)
                    _vcp_ms[0] += (time.perf_counter() - _s) * 1000
                    _vcp_calls[0] += 1
                    return v

                for seg in segments:
                    for (
                        chunk,
                        _sr,
                        _timing,
                    ) in openai_server.tts_model.generate_voice_clone_streaming(
                        text=seg,
                        language=voice_cfg.get("language", "Auto"),
                        ref_audio=voice_cfg.get("ref_audio"),
                        ref_text=voice_cfg.get("ref_text", ""),
                        chunk_size=voice_cfg.get("chunk_size", 12),
                        instruct=openai_server._merge_instruct(voice_cfg, instruct),
                        voice_clone_prompt=_timed_vcp(),
                        non_streaming_mode=True,
                        temperature=voice_cfg.get("temperature", 0.8),
                        top_k=voice_cfg.get("top_k", 50),
                        top_p=voice_cfg.get("top_p", 0.9),
                    ):
                        if t_setup_logged[0] is False:
                            t_setup_logged[0] = True
                            _TIMING.info(
                                'tts.setup rid=%s at=%s seed_ms=%s split_ms=%s '
                                'vcp_ms=%s vcp_calls=%s segments=%s total_ms=%s',
                                rid, _stamp(), _seed_ms, _split_ms,
                                round(_vcp_ms[0], 3), _vcp_calls[0], len(segments),
                                round(_seed_ms + _split_ms + _vcp_ms[0], 3))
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
        except Exception as exc:
            _TIMING.info('tts.error rid=%s at=%s type=%s since_accept_ms=%s',
                         rid, _stamp(), type(exc).__name__, _ms(t0))
            q.put(exc)
        finally:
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
    while True:
        item = await loop.run_in_executor(None, q.get)
        if item is _DONE:
            break
        if isinstance(item, Exception):
            raise item
        yield item


# `audio_stream()` looks this name up as a module global at call time
# (openai_server.py:522), so rebinding it is the whole installation.

# --- task 78 Part C follow-up: the graph-sharing probe ----------------------
# Part C left one 262 s pair unexplained. The cause is structural and was read
# from the image on 2026-09-23: there is ONE model per process (openai_server.py
# :69, loaded :608) holding ONE PredictorGraph and ONE TalkerGraph (model.py:146,
# :156, stored :40), and BOTH carry mutable state that every request writes --
# input_buf, static_cache and output_tokens at predictor_graph.py:70, :61, :71,
# and the talker's static_cache at talker_graph.py:43, wiped by prefill_kv at
# :158, which streaming.py:92 calls at the START of every request.
#
# So a second request beginning mid-decode wipes the first request's talker KV
# cache. This hook exists to MEASURE that interleaving rather than infer it from
# a runaway: it tags each shared-graph mutation with the rid that caused it and
# a process-wide sequence number, and records object identity so "same object"
# is shown and not assumed. Every wrapper calls straight through -- it changes
# no behaviour, and is off unless TTS_GRAPH_TRACE=1.
_GRAPH_RID = threading.local()


def _gstamp():
    # _stamp() is nested inside _stream_chunks_timed and not
    # reachable here; same format so both log families sort together.
    return datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'


def _graph_rid():
    return getattr(_GRAPH_RID, 'rid', '-')


def _install_graph_trace():
    from faster_qwen3_tts import predictor_graph as _pg
    from faster_qwen3_tts import talker_graph as _tg

    _seq = itertools.count(1)
    _pg_run = _pg.PredictorGraph.run
    _tg_prefill = _tg.TalkerGraph.prefill_kv

    def run(self, pred_input):
        _TIMING.info('graph.pred_run rid=%s seq=%s obj=%s buf=%s out=%s at=%s',
                     _graph_rid(), next(_seq), hex(id(self)),
                     hex(id(self.input_buf)), hex(id(self.output_tokens)), _gstamp())
        return _pg_run(self, pred_input)

    def prefill_kv(self, past_key_values):
        # This is the wipe. talker_graph.py:158 resets the shared StaticCache.
        _TIMING.info('graph.talker_wipe rid=%s seq=%s obj=%s cache=%s at=%s',
                     _graph_rid(), next(_seq), hex(id(self)),
                     hex(id(self.static_cache)), _gstamp())
        return _tg_prefill(self, past_key_values)

    _pg.PredictorGraph.run = run
    _tg.TalkerGraph.prefill_kv = prefill_kv
    _TIMING.info('graph.trace installed at=%s', _gstamp())


if os.environ.get('TTS_GRAPH_TRACE') == '1':
    _install_graph_trace()

openai_server._stream_chunks = _stream_chunks_timed


if __name__ == '__main__':
    openai_server.main()
