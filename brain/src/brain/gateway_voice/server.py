"""`WS /v1/realtime`, mounted on the app that already serves `/robot`.

`REWRITE-PLAN.md` 6.2: "the gateway is a module inside the brain process".
There is therefore no second server and no second port -- `mount_voice(app,
...)` adds one route to the FastAPI app `brain/body/server.py` built, and the
Pi's `CORTEX_WS_URL` names the brain's port with this path.

Contract 1, in order, is the whole of the handshake:

* the token is read **header first**: `Authorization: Bearer <token>`, else
  the `?token=<token>` query parameter (contract 1, "Auth carrier"). The Pi
  sends both on every connection (`cortex_client.py:67-74`), so the query form
  stays supported and no robot-side change is needed to use the header -- but
  the query form is what uvicorn writes into the log, so
  `brain.app.install_token_masking` masks it there
  (`bench/09/partD/03-verify.txt`, FINDING 1). Both carriers are compared with
  `hmac.compare_digest`.
* the token is checked **before** `accept()` and a bad one is
  `close(code=4401)`. Ambiguity 2 records that a client most likely sees an
  HTTP 403 handshake failure instead of that code; the behaviour is carried
  anyway because it is what the Pi has always met.
* with no token configured the socket is open. Cortex closed 4401 when its
  `AUTH_TOKEN` was unset; `brain/body/server.py` treats an unset token as
  open, and this route follows the brain rather than Cortex so a loopback
  development brain is reachable. Recorded as a difference.
* after `accept()` **the STT session is not opened** -- task 10 Part A.2
  moved it to the first binary frame, because the Pi's per-reply TTS socket
  (contract 2.3) is byte-identical to the microphone socket at the handshake
  and was opening a NeMo-Speech session per reply that nothing read.
  `VoiceSession.start`'s docstring carries the reasoning and the latency
  argument. The contract's answer is unchanged and arrives one frame later:
  `{"type":"error","error":"engine_unavailable",...}` then close `4502`, sent
  by the session and closed here off `session.close_code`.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from .. import SERVICE_RESTART_CLOSE_CODE
from . import protocol
from .config import VoiceConfig
from .driven import RunObservers
from .marks import store_marks_sink
from .presynth import Presynth
from .session import VoiceSession
from .vad import VadVote, load_vad

log = logging.getLogger(__name__)

__all__ = ["make_vad_factory", "mount_voice"]


def make_vad_factory(config: VoiceConfig):
    """One factory for the process; one `SileroVad` per socket.

    The model state is per stream, so each socket needs its own instance. A
    missing model or a missing `onnxruntime` degrades VAD off once, loudly,
    and every later socket takes the same answer without re-logging.
    """
    state: dict[str, Any] = {"ok": None}

    def factory() -> VadVote | None:
        if state["ok"] is False:
            return None
        vad = load_vad(
            config.vad_model,
            threshold=config.vad_threshold,
            strong_threshold=config.vad_strong_threshold,
            min_speech_s=config.vad_min_speech_s,
            min_silence_s=config.min_silence_s,
            max_silence_s=config.max_silence_s,
            max_turn_s=config.max_speech_s,
        )
        state["ok"] = vad is not None
        return vad

    return factory


def mount_voice(
    app: FastAPI,
    *,
    config: VoiceConfig,
    stt_engine: Any,
    tts_engine: Any,
    engine: Any = None,
    hub: Any = None,
    ledger: Any = None,
    default_session_id: str = "reachy",
    vad_factory: Any = None,
    clock: Any = None,
    on_speech: Any = None,
) -> None:
    """Add `config.path` to `app`. Idempotent per app by route path.

    `ledger` is task 10 Part A.2's sink: one callable taking the `turn_marks`
    row. Left unset it is taken from the run engine's store -- the run engine
    is already the store's only other user on this path (`brain/turn/engine.py`
    writes its own `ledger` rows through it), so the gateway needs no second
    wiring and `brain/app.py` is unchanged. Pass it explicitly in a test.

    `on_speech` is task 14 Part D's, with 2026-10-13's third argument:
    `(active: bool, reason: str, run_id: str | None)`, called on the first
    streamed token of a reply and again when its last audio chunk is out, so
    `REWRITE-PLAN.md` 6.1's scheduler hold can be set and cleared -- and so the
    hold knows WHICH RUN it is held for, which is what lets that run's own
    continuation through instead of killing the reply (`driven.py`'s module
    docstring, `scheduler/hold.py`'s). Left unset, nothing about this module
    changes; passed with two parameters, the hold is never taken at all.
    """
    if any(getattr(route, "path", None) == config.path for route in app.routes):
        return
    build_vad = vad_factory or make_vad_factory(config)
    #: Contract v1.1: one run watcher per session, shared by every socket on
    #: it. No hub means nothing to watch, and `driven_speech` off means the
    #: attachment is refused -- both leave `observers` None and the v1 flow
    #: untouched (`driven.py` has the why).
    #: BRIEF 663: and the run watcher may start a driven reply's clause 0 on
    #: the voice model before the Pi's socket attaches, holding the audio for
    #: it (`presynth.py`). The same engine and the same cutter config the
    #: sockets use, so the socket's own cut can be matched.
    presynth = (
        Presynth(tts_engine=tts_engine, config=config, engine=engine)
        if (tts_engine is not None and getattr(config, "tts_presynth", False))
        else None
    )
    observers = (
        RunObservers(hub, on_speech=on_speech, presynth=presynth)
        if (hub is not None and config.driven_speech)
        else None
    )
    app.state.voice_observers = observers
    if ledger is None:
        store = getattr(engine, "store", None)
        ledger = store_marks_sink(store) if store is not None else None
    app.state.voice_config = config
    app.state.voice_sessions = set()

    @app.websocket(config.path)
    async def realtime(websocket: WebSocket) -> None:  # noqa: C901 - one protocol
        if not _authorized(websocket, config.token):
            await websocket.close(code=protocol.UNAUTHORIZED_CLOSE_CODE)
            return
        await websocket.accept()
        params = websocket.query_params
        session_id = params.get("session") or default_session_id
        drive = _query_flag(params.get("drive"), config.drive_turns)
        # Task 10: `?speak=0` submits the turn without speaking it, so a
        # measurement harness driving turns does not become a second speaker
        # beside the Pi's driven socket. Default `1`: the flag off is the
        # behaviour that shipped.
        speak = _query_flag(params.get("speak"), True)
        session = VoiceSession(
            send_json=websocket.send_json,
            send_bytes=websocket.send_bytes,
            config=config,
            stt_engine=stt_engine,
            tts_engine=tts_engine,
            engine=engine,
            hub=hub,
            ledger=ledger,
            observers=observers,
            session_id=session_id,
            drive=drive,
            speak=speak,
            clock=clock,
            vad=build_vad(),
            #: BRIEF 428: only the live session keeps clips.
            live_session_id=default_session_id,
        )
        app.state.voice_sessions.add(session)
        log.info(
            "voice: socket open on session %s (drive=%s, speak=%s, driven_ok=%s, vad=%s)",
            session_id,
            drive,
            speak,
            observers is not None,
            session.endpointer.vad is not None,
        )
        try:
            await session.start()
        except Exception as exc:  # noqa: BLE001 - nothing here dials an engine
            log.warning("voice: session start failed: %s", exc)
            app.state.voice_sessions.discard(session)
            await session.aclose()
            await websocket.close(code=protocol.ENGINE_UNAVAILABLE_CLOSE_CODE)
            return
        close_code: int | None = None
        try:
            while True:
                message = await websocket.receive()
                kind = message.get("type")
                if kind == "websocket.disconnect":
                    # Task 36 Part A.3: the code travels on the message, and
                    # on a stop by the unit it is 1012 -- uvicorn queued it in
                    # the same three statements that wrote the CLOSE frame to
                    # the socket (`websockets_sansio_impl.py:185-189`). Logged
                    # below, so "the Pi's socket saw a close frame" is read
                    # from THIS log and not asked of the Pi.
                    close_code = message.get("code")
                    break
                if message.get("bytes") is not None:
                    await session.on_binary(message["bytes"])
                    if session.close_code is not None:
                        # Contract 3.1, one frame later: the lazy STT open
                        # failed, the error frame is already out.
                        await websocket.close(code=session.close_code)
                        break
                    continue
                text = message.get("text")
                if text is None:
                    continue
                try:
                    frame = json.loads(text)
                except ValueError:
                    continue  # contract 2: text that is not JSON is ignored
                if config.debug_frames and isinstance(frame, dict):
                    try:
                        protocol.validate_in(frame)
                    except protocol.FrameSchemaError as exc:
                        log.warning("voice: inbound frame failed the schema: %s", exc)
                await session.on_json(frame)
        except WebSocketDisconnect as disconnect:
            close_code = getattr(disconnect, "code", None)
        finally:
            app.state.voice_sessions.discard(session)
            await session.aclose()
            log.info(
                "voice: socket closed on session %s (close %s%s)",
                session_id,
                close_code if close_code is not None else "none",
                " service restart" if close_code == SERVICE_RESTART_CLOSE_CODE else "",
            )


def _authorized(websocket: WebSocket, token: str | None) -> bool:
    """Contract 1: `Authorization: Bearer` first, then `?token=`."""
    if not token:
        return True
    header = websocket.headers.get("authorization") or ""
    if header.startswith("Bearer ") and _equal(header[7:].strip(), token):
        return True
    return _equal(websocket.query_params.get("token") or "", token)


def _equal(a: str, b: str) -> bool:
    import hmac

    return hmac.compare_digest(a, b)


def _query_flag(value: str | None, default: bool) -> bool:
    """`?drive=` and `?speak=`: absent is the default, and only the four
    spellings of false (plus an empty value) are false."""
    if value is None:
        return default
    return value.strip().lower() not in ("0", "false", "off", "no", "")
