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
* after `accept()`, the STT session is opened; failure is
  `{"type":"error","error":"engine_unavailable",...}` then close `4502`.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from . import protocol
from .config import VoiceConfig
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
    default_session_id: str = "reachy",
    vad_factory: Any = None,
    clock: Any = None,
) -> None:
    """Add `config.path` to `app`. Idempotent per app by route path."""
    if any(getattr(route, "path", None) == config.path for route in app.routes):
        return
    build_vad = vad_factory or make_vad_factory(config)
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
        drive = _drive_flag(params.get("drive"), config.drive_turns)
        session = VoiceSession(
            send_json=websocket.send_json,
            send_bytes=websocket.send_bytes,
            config=config,
            stt_engine=stt_engine,
            tts_engine=tts_engine,
            engine=engine,
            hub=hub,
            session_id=session_id,
            drive=drive,
            clock=clock,
            vad=build_vad(),
        )
        app.state.voice_sessions.add(session)
        log.info(
            "voice: socket open on session %s (drive=%s, vad=%s)",
            session_id,
            drive,
            session.endpointer.vad is not None,
        )
        try:
            await session.start()
        except Exception as exc:  # noqa: BLE001 - contract 1 and 3.1
            log.warning("voice: STT engine not reachable: %s", exc)
            await session.send_error(
                protocol.ERROR_ENGINE_UNAVAILABLE, "STT engine not reachable"
            )
            app.state.voice_sessions.discard(session)
            await session.aclose()
            await websocket.close(code=protocol.ENGINE_UNAVAILABLE_CLOSE_CODE)
            return
        try:
            while True:
                message = await websocket.receive()
                kind = message.get("type")
                if kind == "websocket.disconnect":
                    break
                if message.get("bytes") is not None:
                    await session.on_binary(message["bytes"])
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
        except WebSocketDisconnect:
            pass
        finally:
            app.state.voice_sessions.discard(session)
            await session.aclose()
            log.info("voice: socket closed on session %s", session_id)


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


def _drive_flag(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() not in ("0", "false", "off", "no", "")
