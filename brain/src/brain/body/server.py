"""The `/robot` WebSocket, body protocol v1, on FastAPI.

`docs/contracts/body-protocol-v1.md` sections 1, 2 and 3 are the whole of this
module. What it does, in the contract's own order:

1. **Endpoint and session.** `/robot`, one JSON object per text message, and
   the session from `?session=<id>` with the default `"reachy"`
   (`app.py:33,346`). The default is hard-wired, and carries the contract's
   own note (ambiguity 6): a robot on another session gets the connect-time
   pushes but none of the later ambient ones, because in RRRobot the `rest`,
   `mood`, `mute` and `beeps` pushes were themselves hard-wired to `"reachy"`.
   Here the turn frames follow the socket's session properly; the ambient
   pushes have no producer yet in this slice, so the note stands unchanged.
2. **Auth.** With no token configured every connection is accepted. With one,
   the client must present `Authorization: Bearer` (the Pi's only carrier) or
   `?token=`; otherwise the server accepts the socket and then closes it with
   code `4401`, sending no frame (`app.py:197-201,342-345`). The comparison is
   `hmac.compare_digest`, as on the voice socket.
3. **The converge push**, queued before the pump starts so it precedes
   everything: `mood` (only if enabled and `state.mood` is younger than 35
   minutes), `mute`, `beeps`, `rest` -- in that order, from the `state`
   table (`app.py:349-373`).
4. **The receive loop.** Dispatch on `type`; unknown types fall through with
   no effect and no reply; every field is read with `.get`, so extra fields
   are ignored and missing fields take the per-frame default
   (`app.py:385-433`).
5. **Disconnect.** Unregister (which pushes the close sentinel), cancel the
   pump, join it (`app.py:428-433`).

Frames are validated against `body-protocol-v1.schema.json` at this boundary
when the app is built with `debug_frames=True` -- both directions, and an out
frame that fails is a bug in the brain, so it raises rather than shipping.

TASK 38 PART B: THE TWO V2 THINGS THIS FILE NOW DOES

  **`hello` first, when an identity is given** (contract 2.0). `build_app`
  takes an `identity`; with one, `hello` is queued ahead of the converge push
  on every connection, so the body can verify which brain answered before it
  sends anything. With `identity=None` the push is v1's four frames exactly,
  which is what `tests/contract/test_body_protocol_v1.py` asserts and what
  keeps the deployed app's way back a tested path rather than an assumption.
  The live brain always passes one (`brain/app.py`).

  **`pose`, `touch` and `imu_event` reach the store**, when a `telemetry`
  sink is given (contract 3.5-3.7, `brain/body/telemetry.py`). Without one
  they fall through exactly as they did before -- an unknown `type`, no
  effect, no reply -- which is again the v1 path staying a tested path.

  Both are opt-in for the same reason: this module serves one socket that
  carries two contracts through Phase 5, and the v1 behaviour is the way back
  from every slice.

  A v2 frame is checked against the **v2** schema and a v1 frame against v1
  (`_validate_out`): a `hello` put through the v1 validator fails its root
  `oneOf`, and in debug mode that raise happens inside `send_out`, where the
  pump catches `Exception` and stops -- a silent dead socket.
"""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import inspect
import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from .. import SERVICE_RESTART_CLOSE_CODE
from ..row_keys import MOOD_STATE_KEY
from ..turn import fixups, why
from ..turn.turns import Turn
from . import frames, v2
from .hub import Hub, pump

log = logging.getLogger(__name__)

#: `app.py:33,346`, and the Pi's own local `session_key` (`brain_bridge.py:62`).
DEFAULT_SESSION_ID = "reachy"
#: `app.py:342-345`: accept, then close with this code, sending no frame.
UNAUTHORIZED_CLOSE_CODE = 4401

#: Contract 3.5-3.7 and 3.11: the body-to-brain frames that become store rows,
#: and the `BodyTelemetry` method each one reaches. A dict rather than four
#: `elif` branches so the dispatcher and the sink cannot drift: every name here
#: is asserted to exist on the real class by
#: `tests/rules/test_body_telemetry.py`, which is the same argument the
#: row-keys modules make about a reader naming a key no writer writes.
#:
#: `speaker_report` joined on 2026-09-24 (body 0.8.3, contract 3.11) and it is the
#: FOURTH entry rather than a branch of its own for exactly that reason: the
#: `elif kind in BODY_TELEMETRY_FRAMES` arm below already parses, re-attaches
#: `ts` and calls the sink with `session_id`, and a record frame needs nothing
#: else. A shell that never sends it -- body 0.8.2, the rollback -- falls
#: through every arm of the dispatcher to nothing, which is the behaviour the
#: contract promises and `tests/rules/test_body_telemetry.py` asserts.
BODY_TELEMETRY_FRAMES: dict[str, str] = {
    "pose": "pose",
    "touch": "touch",
    "imu_event": "imu_event",
    "speaker_report": "speaker_report",
    #: Social autonomy A2. Contract 3.9 was parsed by `v2.parse` and fell
    #: through this dispatcher to nothing (the code-grounding review's
    #: finding 5); the DoA it carries is the orient reflex's input.
    "sensors": "sensors",
}


def _note_playback(playback: Any, session_id: str, frame: dict[str, Any]) -> None:
    """One `playback` frame into the gateway's registry, refusals counted.

    `PlaybackTracker.note` RAISES on a frame that is not a playback frame or
    whose `state` is outside contract 3.8's closed four -- that refusal is how
    `audio.end` is kept out of the position path (`gateway_voice/playback.py`).
    A malformed frame is the BODY's bug and the contract's rule for it is
    "ignore, no reply" (invariant 12), so it is logged and stepped over here
    rather than being allowed to end the socket's read loop.
    """
    try:
        playback.note(session_id, frame)
    except ValueError as exc:
        log.warning("playback frame refused: %s", exc)


def _validate_out(frame: dict[str, Any]) -> None:
    """Check one outbound frame against the contract it was BUILT to.

    The socket carries both documents through Phase 5. `hello`, `gaze`,
    `look_at`, `sfx`, `emotion` and `base_state` exist only in v2's schema
    (`v2.V2_ONLY_ROBOT_FRAMES`, asserted against the two frozen documents by
    `tests/rules/test_body_v2_server.py`); everything else is v1's and stays
    v1's while the deployed app is the way back.
    """
    if frame.get("type") in v2.V2_ONLY_ROBOT_FRAMES:
        v2.validate_out(frame)
    else:
        frames.validate_out(frame)


#: BRIEF 917 (2): an inbound frame's text at or above this many characters is
#: decoded on a worker thread; a smaller one (a `status`, a `vad` edge) is
#: decoded on the loop, where a thread's hop would cost more than the decode.
LARGE_FRAME_CHARS = 64 * 1024


async def _receive_frame(websocket: Any) -> tuple[Any, bool]:
    """BRIEF 917 (2): `websocket.receive_json()`, its decode off the loop
    for a large frame; the frame, and whether it was large. Same frames,
    same errors (`receive_json` is `json.loads` of the text message)."""
    text = await websocket.receive_text()
    if len(text) >= LARGE_FRAME_CHARS:
        return await asyncio.to_thread(json.loads, text), True
    return json.loads(text), False


def _warm_validators() -> None:
    """BRIEF 917 (2): build both documents' checkers once (each is cached),
    so no frame on the loop pays their first use."""
    frames.schema_available()
    frames.schema_available(v2.SCHEMA_PATH)


def _number(value: Any) -> float:
    """`prosody.py:72-76`'s `_num`: a number, or 0.0 for anything else."""
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0


class ConvergeState:
    """The connect-time frames, read from the store's `state` table.

    `mute` and `beeps` are always sent and have defaults, because "The Pi
    treats `mute`, `beeps` and `rest` as absolute state on every connect"
    (contract 2.1) -- a brain with an empty store must still push something
    definite. `mood` and `rest` are conditional exactly as the contract says.

    `volume` (v2 4.14, added 2026-09-15) is the fifth step and is NOT in
    `frames()`. It is `volume_frame()`, called by the socket only when there is
    an identity -- which is this file's existing test for "this is a v2
    connection" (see `build_app`'s docstring). Two reasons, and the second is
    the load-bearing one:

      * v1 declares no `volume` frame, so a v1 body would ignore it (invariant
        12) and the push would carry a frame nobody reads;
      * `tests/contract/test_body_protocol_v1.py` asserts the deployed app's
        converge push is exactly `["mute", "beeps"]` on an empty store. That
        test is the way back, and `frames()` is what it calls. Keeping the v2
        step out of `frames()` means the way back is byte-identical rather
        than "identical except for a frame we believe is ignored".
    """

    def __init__(
        self,
        store: Any,
        *,
        mood_push_enabled: bool = True,
        mood_fresh_s: float = frames.MOOD_FRESH_S,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.store = store
        self.mood_push_enabled = mood_push_enabled
        self.mood_fresh_s = mood_fresh_s
        self.clock = clock

    def _state(self, key: str) -> Any:
        try:
            row = self.store.get("state", key)
        except Exception:
            log.exception("converge: state.%s could not be read", key)
            return None
        return None if row is None else row.get("json")

    def frames(self) -> list[frames.Frame]:
        out: list[frames.Frame] = []
        mood = self._mood_frame()
        if mood is not None:
            out.append(mood)
        muted = self._state("mute")
        out.append(frames.mute(bool(muted) if muted is not None else False))
        enabled = self._state("beeps")
        out.append(frames.beeps(bool(enabled) if enabled is not None else True))
        rest = self._state("rest")
        if isinstance(rest, dict):
            # `rest.py:226-233`: the connect push carries `event: null`.
            out.append(
                frames.rest(
                    float(rest.get("depth") or 0.0),
                    bool(rest.get("resting")),
                    None,
                    "",
                )
            )
        return out

    def volume_frame(self) -> frames.Frame:
        """Contract 2.1 step 5 / 4.14. Always a frame, always a definite level.

        The same fail-definite rule `mute` and `beeps` follow: a body that
        reconnects must converge to a level, and a store that has never been
        written must not leave it at whatever the last process set. An
        unreadable or out-of-range row reads as `v2.DEFAULT_VOLUME_LEVEL` (70,
        the console knob's own default) and says so in the log -- never as 100,
        which would make an unreadable store a robot at full volume in a quiet
        house, and never as 0, which would be a robot that has silently lost
        its voice with `/status` reporting audio `ok`.
        """
        level = self._state("volume")
        try:
            return v2.build_volume(level)
        except (TypeError, ValueError):
            if level is not None:
                log.warning(
                    "converge: state.volume is %r, which is not a level 0-100; "
                    "pushing the knob default %d",
                    level,
                    v2.DEFAULT_VOLUME_LEVEL,
                )
            return v2.build_volume(v2.DEFAULT_VOLUME_LEVEL)

    def sfx_levels_frame(self) -> frames.Frame:
        """Contract 2.1 step 6 / 4.16 (brief 536). Always a frame, v2 only.

        `state.sfx_levels` is `{"beep", "chirp", "thinking"}` as the console
        last wrote it. A family missing or unreadable reads as
        `v2.DEFAULT_SFX_LEVEL` (1.0, today's level), so a store that was never
        written converges the body to the level it already plays at, and one
        bad field does not take the other two with it.
        """
        held = self._state("sfx_levels")
        held = held if isinstance(held, dict) else {}
        values: list[float] = []
        for name in v2.SFX_LEVEL_FIELDS:
            got = held.get(name, v2.DEFAULT_SFX_LEVEL)
            try:
                v2.build_sfx_levels(got, v2.DEFAULT_SFX_LEVEL, v2.DEFAULT_SFX_LEVEL)
            except (TypeError, ValueError):
                log.warning(
                    "converge: state.sfx_levels.%s is %r, which is not a level "
                    "0-4; pushing %s", name, got, v2.DEFAULT_SFX_LEVEL,
                )
                got = v2.DEFAULT_SFX_LEVEL
            values.append(got)
        return v2.build_sfx_levels(*values)

    def antennas_frame(self) -> frames.Frame:
        """Contract 2.1 step 7 / 4.17 (brief 894). Always a frame, v2 only.

        `state.antennas_present` is the console's `body.antennas_present` as
        last written; never written or not a bool reads as
        `v2.DEFAULT_ANTENNAS_PRESENT` (False at the 894 landing).
        """
        held = self._state("antennas_present")
        if not isinstance(held, bool):
            if held is not None:
                log.warning(
                    "converge: state.antennas_present is %r, not a bool; "
                    "pushing %s", held, v2.DEFAULT_ANTENNAS_PRESENT,
                )
            held = v2.DEFAULT_ANTENNAS_PRESENT
        return v2.build_antennas(held)

    def _mood_frame(self) -> frames.Frame | None:
        """Contract 2.1 step 1, and TASK 43 PART B.4: the row it reads.

        THE FAULT THIS CLOSES. This read `store.get("state", "mood")` while
        the only writer of a mood row is the mind's mood tick, which writes
        `state.mind.mood` (`mind/src/mind/mood.py:56`, `STATE`). The `state`
        table holds `mind.mood` and has no `mood` row at all, so `isinstance(
        mood, dict)` was False on every connect and the converge push has
        never carried a mood frame. Reader and writer now share ONE constant
        (`brain/row_keys.py`, `MOOD_STATE_KEY`), which is the rule CLAUDE.md
        states after the same fault twice before.

        THE FIELDS, which were wrong in the same way. The old app read
        `state/mood.json` written by its own A1 loop; this brain's mood state
        is a different shape and the names had been carried over from the
        file:

          * freshness is `updated_at` (`mood.py:1250`), not `at`. The old
            app took it from the file's mtime (`prosody.py:38-40`); the row
            carries its own stamp, so the row's stamp is what is used.
          * the tag is `suggested_emotion`, rule 35's own name for
            `mood.dominant(episodes)` (`mood.py:1226`), not `dominant`.
          * `intensity` is not a top-level field at all: it is the intensity
            of that episode (`mood.py:711`), which is exactly what
            `prosody.py:64-71` picked out of `episodes` by hand.

        `valence` and `arousal` were already right.

        The frame is built by `v2.build_mood` -- contract 4.5, and the same
        producer `volume_frame` below uses -- so the one mood frame the brain
        emits is built in the one place the contract tests check
        (`tests/contract/test_body_protocol_v2.py:441`). It carries the
        section 5 `ts` a v1 body ignores (invariant 12; the v1 schema's mood
        is `additionalProperties: true`).
        """
        if not self.mood_push_enabled:
            #: `prosody.py:51-55`'s switch, kept as a constructor argument for
            #: the contract tests; the brain passes none and reads no env for
            #: it (BRIEF 629: `mood_push.wire`).
            return None
        mood = self._state(MOOD_STATE_KEY)
        if not isinstance(mood, dict):
            return None
        at = mood.get("updated_at")
        if at is not None:
            try:
                if self.clock() - float(at) > self.mood_fresh_s:
                    return None  # `prosody.py:29`: older than 35 minutes
            except (TypeError, ValueError):
                return None
        tag = mood.get("suggested_emotion") or None
        intensity = 0.0
        episodes = mood.get("episodes")
        if tag is not None and isinstance(episodes, dict):
            episode = episodes.get(str(tag))
            if isinstance(episode, dict):
                try:
                    intensity = max(0.0, min(1.0, float(episode.get("intensity") or 0.0)))
                except (TypeError, ValueError):
                    intensity = 0.0
        return v2.build_mood(
            str(tag) if tag else None,
            intensity,
            _number(mood.get("valence")),
            _number(mood.get("arousal")),
        )


def build_app(
    *,
    engine: Any,
    hub: Hub,
    converge: ConvergeState,
    token: str | None = None,
    debug_frames: bool = False,
    default_session_id: str = DEFAULT_SESSION_ID,
    health: Callable[[], Any] | None = None,
    lifespan: Any = None,
    identity: Any = None,
    telemetry: Any = None,
    gesture: Any = None,
    playback: Any = None,
) -> FastAPI:
    """The FastAPI app carrying `/robot` and `/health`.

    `identity` is a `brain.body.identity.BrainIdentity` or None. With one,
    contract 2.0's `hello` is the first frame on every connection; with None
    the connection is v1's and the converge push is the only thing queued.

    `telemetry` is a `brain.body.telemetry.BodyTelemetry` or None. With one,
    `pose`, `touch` and `imu_event` reach the store (contract 3.5-3.7); with
    None they fall through with no effect and no reply, as every unknown type
    does.

    `gesture` is a `brain.body.gesture.GestureRecogniser` or None (task 39
    Part E): with one, a double tap on the head toggles the same mute the
    console's button sets. `playback` is a
    `brain.gateway_voice.playback.PlaybackRegistry` or None: with one, contract
    3.8's frames reach the voice gateway's barge-in and echo gates, which is
    what the contract's change log has always said this frame is for. With
    None, each falls through with no effect, exactly as before this part.
    """
    app = FastAPI(title="Hexapod brain", version="1", lifespan=lifespan)
    app.state.engine = engine
    app.state.hub = hub

    def send_out(websocket: WebSocket) -> Callable[[dict[str, Any]], Awaitable[None]]:
        async def send(frame: dict[str, Any]) -> None:
            if debug_frames:
                _validate_out(frame)
            await websocket.send_json(frame)

        return send

    @app.get("/health")
    async def health_route() -> Any:
        if health is None:
            return {"status": "ok"}
        #: BRIEF 526: the brain passes `Brain.health_awaited`, a coroutine, so
        #: its store reads are awaited and the loop is free meanwhile.
        got = health()
        got = await got if inspect.isawaitable(got) else got
        #: BRIEF 798b (2): serialised off the loop, from the copy taken on it.
        return await asyncio.to_thread(lambda: JSONResponse(jsonable_encoder(got)))

    @app.websocket("/robot")
    async def robot(websocket: WebSocket) -> None:
        await websocket.accept()
        if not _authorized(websocket, token):
            # Contract 1: accept, then close 4401; no frame is sent.
            await websocket.close(code=UNAUTHORIZED_CLOSE_CODE)
            return
        session_id = websocket.query_params.get("session") or default_session_id
        client = hub.register(session_id, "robot")
        log.info("robot %s connected to session %s", client.id, session_id)
        if gesture is not None:
            # A BOUND on the body's start, replaced by the first `status`
            # frame's `uptime_s`. `gesture.note_connect` has the argument for
            # why the socket's clock is not the warm-up's clock.
            gesture.note_connect(session_id, now=time.monotonic())
        # 2.1 step 3: queue the converge frames BEFORE the pump starts, so
        # they precede anything a concurrent run might broadcast.
        #
        # Contract 2.0, and `hello` goes in FIRST -- "Before the converge
        # push, before anything". `guaranteed=True` like the rest of the
        # push: the queue is empty here, so it can only matter if it ever
        # stops being, and a `hello` dropped for overflow would leave a body
        # that never learns who answered.
        queued: list[dict[str, Any]] = []
        if identity is not None:
            queued.append(
                v2.build_hello(identity.brain_id, identity.instance_id, session_id)
            )
        queued.extend(converge.frames())
        if identity is not None:
            # 2.1 step 5, v2 only: the level the console last set, so a body
            # that rebooted comes back at it rather than at full scale. See
            # `ConvergeState.volume_frame` for why this is not inside
            # `frames()`.
            queued.append(converge.volume_frame())
            # 2.1 step 6, v2 only (brief 536): the beeps' balance against
            # speech, so a restart on either side keeps his levels.
            queued.append(converge.sfx_levels_frame())
            # 2.1 step 7, v2 only (brief 894): whether the antennas are fitted.
            queued.append(converge.antennas_frame())
        if debug_frames:
            #: BRIEF 917 (2): the checkers' first use (`frames._validators`:
            #: `import jsonschema` and the schema's compile) on a worker; on
            #: the loop it held it 219-1,170 ms at the first frame after a
            #: boot (12-09 06:20:51Z, 06:44:50Z, 08:25:49Z).
            await asyncio.to_thread(_warm_validators)
        for frame in queued:
            if debug_frames:
                _validate_out(frame)
            client.put(frame, guaranteed=True)
        task = asyncio.get_running_loop().create_task(
            pump(client, send_out(websocket)), name=f"pump:{client.id}"
        )
        close_code: int | None = None
        try:
            while True:
                frame, large = await _receive_frame(websocket)
                if debug_frames and isinstance(frame, dict):
                    # An inbound frame that fails the schema is the *body's*
                    # bug, and the contract's rule for it is "ignore, no
                    # reply" (invariant 12; `app.py:412-413` drops a
                    # `chat.bind` with an empty field). So the debug check
                    # logs it and the dispatcher still runs; only an outbound
                    # frame that fails raises, because that one is ours.
                    try:
                        #: BRIEF 917 (2): the check walks the whole frame;
                        #: a large one on a worker, so it costs the loop
                        #: nothing. BRIEF 917b: a small one stays on the loop
                        #: (its checker is built at connect, the walk is
                        #: microseconds), so a received frame reaches
                        #: `dispatch` with no hop between: a hop per frame
                        #: let a close cancel a frame already read (the
                        #: touch lost in `test_body_telemetry`'s socket test).
                        if large:
                            await asyncio.to_thread(frames.validate_in, frame)
                        else:
                            frames.validate_in(frame)
                    except frames.FrameSchemaError as exc:
                        log.warning("inbound frame failed the protocol schema: %s", exc)
                await dispatch(engine, session_id, frame, telemetry=telemetry,
                               gesture=gesture, playback=playback)
        except WebSocketDisconnect as disconnect:
            # Task 36 Part A.3: the close code, so the shutdown's close frame
            # is READABLE FROM THIS PROCESS'S OWN LOG and does not have to be
            # asked of the Pi. On a `systemctl stop` uvicorn's websocket
            # protocol puts a real CLOSE frame on the wire and queues the
            # matching ASGI message in the same three statements --
            # `self.queue.put_nowait({"type": "websocket.disconnect", "code":
            # 1012}); self.conn.send_close(1012); self.transport.write(...)`
            # (`uvicorn/protocols/websockets/websockets_sansio_impl.py:185-189`,
            # and `ws="auto"` selects that implementation on this box because
            # `websockets` is installed -- `websockets/auto.py`). So 1012
            # here is not an inference about what the Pi received: it is the
            # code uvicorn wrote to the socket, read back off the message it
            # queued beside it. 1012 is "service restart", which is what a
            # stop by the unit is.
            close_code = getattr(disconnect, "code", None)
        finally:
            hub.unregister(client)
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
            log.info(
                "robot %s disconnected from session %s (close %s%s)",
                client.id, session_id,
                close_code if close_code is not None else "none",
                " service restart" if close_code == SERVICE_RESTART_CLOSE_CODE else "",
            )

    return app


def _authorized(websocket: WebSocket, token: str | None) -> bool:
    """Contract 1: `Authorization: Bearer` or `?token=`; no token means open.

    Both carriers the contract names are accepted, header first: the header is
    the one the Pi actually sends, and the only one it sends
    (`brain_bridge.py:107-114`, "token via Authorization header, NOT the URL
    query string"), so the common case is decided on the first branch. The
    query form stays for the browser-style client the contract allows and for
    a hand probe; it is also the only form that can reach a log, which is what
    `install_token_masking` covers.

    An empty or unset `token` means every connection is accepted -- contract
    section 1 in as many words, and the deployed state until task 10 Part B.
    That semantic is unchanged here; only the comparison and the carrier order
    are (task 10 Part B.3, `bench/10/partB/00-token-carriers.md` section 7):

    * `hmac.compare_digest`, not `==`, matching the voice path
      (`gateway_voice/server.py:184-197`). Constant time over the value.
    * header first, query second, also matching the voice path.
    * the `Bearer ` scheme is now required on the header rather than stripped
      with `removeprefix`, which was a no-op on a bare token and so accepted
      `Authorization: <token>` -- a shape the contract does not name.

    The refusal shape is deliberately NOT changed: `/robot` accepts the socket
    and then closes it 4401 (the caller above), where the voice path refuses
    before `accept()` and so answers HTTP 403. The cost is real -- a Pi with
    the wrong token sees a successful handshake, so its backoff resets and it
    reconnects once a second forever (`00-token-carriers.md` section 4b) --
    but the shape is the contract's, pinned by
    `tests/contract/test_body_protocol_v1.py`, and changing it is a contract
    decision, not a hygiene fix.
    """
    if not token:
        return True
    header = websocket.headers.get("authorization") or ""
    if header.startswith("Bearer ") and _equal(header[7:].strip(), token):
        return True
    return _equal(websocket.query_params.get("token") or "", token)


def _equal(a: str, b: str) -> bool:
    return hmac.compare_digest(a, b)


async def dispatch(
    engine: Any,
    session_id: str,
    frame: Any,
    *,
    telemetry: Any = None,
    gesture: Any = None,
    playback: Any = None,
) -> None:
    """One inbound frame (`app.py:388-433`).

    `type` is required for dispatch; every other field is read with `.get`
    and takes the per-frame default; an unknown `type` falls through with no
    effect and no reply (the parser has no `else`).

    TASK 38 PART B.2. `pose`, `touch` and `imu_event` are handled at the END,
    after every v1 branch and only when a `telemetry` sink was given. Two
    things about that placement are deliberate:

    * the v1 branches are untouched, so the deployed app's four frames take
      exactly the path they took yesterday;
    * with no sink the three v2 frames fall out of the bottom with no effect
      and no reply, which is what an unknown type does anyway -- so a brain
      built without telemetry is a v1 brain on this point rather than a brain
      that half-handles a frame.

    The fields are read through `v2.parse`, the pure half of the dispatcher
    frozen in task 37 Part A, so the defaults on the wire are applied in one
    place and a consumer test can assert them without a socket.
    """
    if not isinstance(frame, dict):
        return
    kind = frame.get("type")
    if kind == "chat.send":
        turn = Turn(
            text=frame.get("text") or "",
            session_id=session_id,
            speaker=frame.get("speaker"),
            speaker_epoch=frame.get("speaker_epoch"),
            client_msg_id=frame.get("client_msg_id"),
            system_context=frame.get("system_context"),
            supersedes_run_id=frame.get("supersedes_run_id"),
            trigger="voice",
            via="voice",
        )
        # TASK 45, AND THIS IS THE DEPLOYED PATH. The Pi submits over `/robot`
        # and its microphone socket is `drive=0`, so every spoken turn on this
        # box arrives as this frame -- which is why the name fixup is applied
        # HERE, once, on the way in, and not per-consumer. Everything
        # downstream (the gate stack, the model, `turns.text`, the console)
        # then reads the same words, and the words are the robot's own name
        # instead of eleven days of "Richie". `fix_turn` parks the original on
        # `turn.text_raw`; the engine writes it to the ledger.
        fixups.fix_turn(turn)
        # TASK 48 PART B, INSTRUMENT 3. The submitter's own commit time, when
        # it has one. **The Pi does not send this field today**, so on the
        # deployed path this is None and the engine falls back to the
        # gateway's own commit mark (`turn/committed.py`); `commit_source` on
        # the `turn_admitted` row records which of the two answered, and
        # `none` when neither did. Named rather than left silent: a turn row
        # whose `ts` is its admission time is what made 31 of 147 rows
        # unorderable in the first place.
        with contextlib.suppress(TypeError, ValueError):
            committed = frame.get("committed_at")
            turn.committed_at = None if committed is None else float(committed)
        await engine.submit(turn)
    elif kind == "chat.abort":
        # `app.py:420-425`: a missing run id means the session's active run,
        # and the default reason is "user".
        # Task 30 Part B.2: WHO asked, beside what they called it. A
        # `chat.abort` on this socket is the body's, and RRRobot's
        # `brain_bridge.abort` omits `reason` on every caller but the
        # supersede merge -- so `user` here means "the body asked and did not
        # say why", which is what `why.abort_why` records rather than guessing
        # a barge-in.
        #
        # TASK 48 PART B, AND THIS IS THE LINE RYAN'S THIRD CLAIM LANDS ON.
        # Until this task this call passed NO override, so `_finalize`'s
        # `promote=True` default ran: results 48 Part A section 4 found **6 of
        # the 12 barge aborts followed 1 ms later by a `runs` PENDING row for
        # the promoted queued turn**, and one of those replies then spoke for
        # 12,320 ms answering material the person had talked past five seconds
        # earlier. The barge did not merely fail to cancel the queued turn --
        # it started it.
        #
        # The ruling is "the newest utterance wins", so a barge cancels the
        # current reply AND every queued reply to earlier turns, and does not
        # promote. `why.is_body_barge` is the existing test for which reasons
        # on this socket are a person interrupting (`barge`, `barge_in`,
        # `barge-in`, and the bare `user` RRRobot's `brain_bridge.abort` sends
        # with no reason at all) as against the engine naming its own cause --
        # `preempt`, `stall-timeout`, `robot-overflow`, `queue-age-cap`,
        # `shutdown`, `reset`, where nobody spoke and the queue is nobody's to
        # clear.
        abort_reason = frame.get("reason") or "user"
        barge = why.is_body_barge(abort_reason)
        await engine.abort(
            session_id,
            frame.get("run_id"),
            reason=abort_reason,
            promote=not barge,
            drop_queued=barge,
            origin=why.ORIGIN_BODY,
        )
    elif kind == "chat.overheard":
        overheard = Turn(
            text=frame.get("text") or "",
            session_id=session_id,
            speaker=frame.get("speaker"),
            speaker_epoch=frame.get("speaker_epoch"),
            trigger="voice",
            via="voice",
        )
        # Task 45: cross-talk is transcript too, and it is the same
        # microphone. A room that says "ask Richie" while the robot is not
        # being addressed should still read back as "ask Reachy".
        fixups.fix_turn(overheard)
        engine.overheard(overheard)
    elif kind == "chat.bind":
        # `app.py:412-417`: both strings must be non-empty or the frame is
        # ignored; an unparseable confidence becomes 1.0.
        speaker = str(frame.get("speaker") or "")
        label = str(frame.get("label") or "")
        if not speaker or not label:
            return
        try:
            confidence = float(frame.get("confidence", 1.0))
        except (TypeError, ValueError):
            confidence = 1.0
        # Task 34 Part C: `speaker_epoch` is a NEW OPTIONAL field on this
        # frame and the deployed Pi does not send it (contract 3.4's field
        # table; `additionalProperties` is true, so it is an addition and not
        # a break). Read here so a Pi that learns to send it needs no brain
        # change, and resolved from `turns` by `bind_speaker` when it is
        # absent -- which is every vote today.
        engine.bind_speaker(
            str(frame.get("session_id") or session_id),
            speaker,
            label,
            confidence=confidence,
            speaker_epoch=frame.get("speaker_epoch"),
        )
    elif kind == "playback":
        # TASK 39 PART E. Contract 3.8, and the frame the contract's own change
        # log says is "read by the voice gateway". Until this part it was
        # PARSED by `v2.parse` and dropped here -- a writer publishing where
        # nobody reads, which is one of the five faults this slice keeps
        # finding, sitting inside the contract's own claim.
        #
        # It does not go to the ledger. `playback` is lossy by declaration
        # (contract 2.6, invariant 18) and arrives several times a second; the
        # consumer is a live gate, not a record.
        if playback is not None:
            _note_playback(playback, session_id, frame)
        # BRIEF 331. The SECOND reader, and it is a surface rather than a
        # gate: `v2.parse` now carries task 40's three device-side fields
        # (`first_speech_sample`, `buffered_samples_at_start`,
        # `device_rate`), and `/health.body.playback` shows them with the two
        # milliseconds the gateway derives from them. Until this line a
        # reader of `/health.body` could not see the device figures the
        # reply's `eos_to_first_heard_ms` was computed from -- 321 declared
        # all three OWED, dropped by the brain with no decision behind it.
        #
        # `v2.parse` and NOT `frame`, unlike `_note_playback` above: the
        # parse is where an absent field becomes `None` instead of a zero,
        # and the gateway reads the raw frame because its own stamp predates
        # that parse. The registry's behaviour is unchanged.
        #
        # STILL NO ROW. `playback` is lossy by declaration (contract 2.6,
        # invariant 18) and arrives several times a second;
        # `note_playback` replaces five held fields and writes nothing.
        if telemetry is not None:
            parsed = v2.parse(frame)
            if parsed is not None:
                telemetry.note_playback(parsed.data, session_id=session_id)
    elif kind == "status":
        # Contract 3.10. STILL accepted by doing nothing with the frame itself
        # -- slice 2's behaviour is unchanged -- with one read added: the
        # double tap's warm-up needs the BODY's start, and `uptime_s` is
        # "seconds since the body process started, not since the socket
        # opened", which is the only clock that answers it across a reconnect.
        if gesture is not None:
            gesture.note_uptime(session_id, frame.get("uptime_s"),
                                now=time.monotonic())
        # TASK 145. The second read, and the reason this commit exists: the
        # head-speed budget's counters are on this frame
        # (`motion_detail.head_speed`, contract 3.10 CHANGE-LOG 2026-10-06)
        # and until now they reached `v2.parse` and stopped there. Two of the
        # body's one-shot gestures run UNCAPPED under a counted
        # `speed_cap_lease` -- `LookVoice("left")` at 125.75 deg/s,
        # `ConfusedShakeVoice` at 335.43 deg/s, both measured -- and the whole
        # justification for that hole is that `leased_ticks` is counted. A
        # count nobody can read is this project's most-repeated fault:
        # `request_success_total{finished_reason="abort"}` was registered,
        # exported and never incremented.
        #
        # `v2.parse` and not `frame`: the parse is what drops a malformed
        # `motion_detail` whole, and the brain must not keep half of a
        # message it rejected. One parse per 5 s
        # (`body/frames.py:STATUS_PERIOD_S`).
        if telemetry is not None:
            parsed = v2.parse(frame)
            if parsed is not None:
                telemetry.note_status(parsed.data, session_id=session_id)
    elif kind in BODY_TELEMETRY_FRAMES:
        # Contract 3.5, 3.6, 3.7.
        parsed = v2.parse(frame)
        if parsed is None:
            return
        # `ts` is re-attached here, and the reason is worth the line.
        # `v2.parse` carries `ts` on `pose` and NOT on `touch` or `imu_event`
        # -- `tests/contract/test_body_protocol_v2.py` asserts those two data
        # dicts by exact equality, so the field is frozen out of them. But
        # `ts` on these frames is the BODY's edge time, and the `ledger` row's
        # own `ts` column is the brain's receive time; the two differ by the
        # link (18.8 ms p50, 43.3 ms max on this box, results 31 C.5.2), and
        # slice 3's touch gate needs the edge. Taking it from the frame here
        # costs nothing and changes no frozen test. For `pose` this is the
        # same value `parse` already read.
        data = {**parsed.data, "ts": frame.get("ts")}
        if telemetry is not None:
            getattr(telemetry, BODY_TELEMETRY_FRAMES[parsed.kind])(
                data, session_id=session_id
            )
        if parsed.kind == "touch" and gesture is not None:
            # TASK 39 PART E: the double tap, recognised HERE and nowhere on
            # the body. Contract 3.6: "The body reports the raw edge and judges
            # nothing"; `body/gesture.py` carries Ryan's decision and the
            # thresholds, and the mute it throws is the console's own switch.
            gesture.touch(data, session_id=session_id, now=time.monotonic())
