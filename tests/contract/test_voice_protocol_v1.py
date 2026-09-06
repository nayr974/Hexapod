"""Voice protocol v1, against its own schema, over a real WebSocket.

Task 09 Part C: "`tests/contract/test_voice_protocol_v1.py` with the engines
stubbed"; every emitted frame validated; both sockets; the four error codes;
the audio accounting; `tts_cancel`.

The route under test is the real one -- `brain.gateway_voice.mount_voice` on a
FastAPI app, driven through Starlette's `TestClient`, which speaks the socket.
Only the engines are doubles: `StubSttEngine` (no library, no GPU, scripted
events) and `StubTtsEngine` (silence at the real 24 kHz and the real 20 ms
frame size). VAD is off in every test here, so the turn ends by the client's
`commit`, which is the one path that needs no audio model;
`tests/rules/test_turn_end.py` owns the other five.

Every frame the gateway sends is checked twice: once inside the server,
because the config is built with `debug_frames=True`, and once here against
`voice-protocol-v1.schema.json` -- root `oneOf`, the direction's `oneOf`, and
the per-type `$defs` entry with its `required` list, which the schema's own
description defines as "the fields the emitter always writes".
"""

from __future__ import annotations

import asyncio
import json
import pathlib

import jsonschema
import pytest
from brain.body import Hub, frames
from brain.gateway_voice import (
    StubSttEngine,
    StubTtsEngine,
    TtsError,
    VoiceConfig,
    mount_voice,
)
from brain.gateway_voice.stt import SttEvent
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

SCHEMA_PATH = (
    pathlib.Path(__file__).resolve().parents[2]
    / "docs"
    / "contracts"
    / "voice-protocol-v1.schema.json"
)
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
DEFS = SCHEMA["$defs"]
ROOT = jsonschema.Draft202012Validator(SCHEMA)
TO_CLIENT = jsonschema.Draft202012Validator({**DEFS["serverToClient"], "$defs": DEFS})
TO_SERVER = jsonschema.Draft202012Validator({**DEFS["clientToServer"], "$defs": DEFS})

#: Contract 2.1: 32 ms of PCM16 at 16 kHz, the block the Pi sends.
PCM_FRAME = b"\x00\x00" * 512

#: The STT unit's two transcription events (Part B's handoff).
DELTA_TYPE = "conversation.item.input_audio_transcription.delta"
COMPLETED_TYPE = "conversation.item.input_audio_transcription.completed"


def check(frame: dict, *, direction: str = "out") -> dict:
    """Root schema, the direction's schema, and the per-type `required` list."""
    ROOT.validate(frame)
    (TO_CLIENT if direction == "out" else TO_SERVER).validate(frame)
    per_type = DEFS[frame["type"]]
    jsonschema.Draft202012Validator({**per_type, "$defs": DEFS}).validate(frame)
    missing = [f for f in per_type.get("required", ()) if f not in frame]
    assert not missing, f"{frame['type']} is missing {missing}"
    return frame


# --------------------------------------------------------------------------
# the harness
# --------------------------------------------------------------------------


class ScriptedRunEngine:
    """A run engine that answers `submit` by broadcasting a whole run.

    `brain/body/server.py`'s dispatcher calls exactly this method for a
    `chat.send`, so the gateway needs no entry point of its own (Part C.5).
    """

    def __init__(self, hub: Hub, parts=("Sure, ", "I can do that. ", "Anything else?")) -> None:
        self.hub = hub
        self.parts = list(parts)
        self.turns: list[object] = []
        self.run_id = "r0123456789ab"

    async def submit(self, turn):
        self.turns.append(turn)
        sid = turn.session_id
        self.hub.broadcast(sid, frames.user_message_ack(turn.client_msg_id, self.run_id))
        for seq, part in enumerate(self.parts):
            self.hub.broadcast(sid, frames.assistant_delta(self.run_id, seq, part))
        self.hub.broadcast(sid, frames.run_state(self.run_id, "final", ""))
        return self.run_id, None


def build(
    *,
    stt: StubSttEngine | None = None,
    tts: StubTtsEngine | None = None,
    drive: bool = False,
    token: str | None = None,
    engine=None,
    hub=None,
    **config_kwargs,
):
    """The app, its config and the doubles, wired the way `app.py` wires them."""
    app = FastAPI()
    config = VoiceConfig(debug_frames=True, drive_turns=drive, token=token, **config_kwargs)
    stt = stt if stt is not None else StubSttEngine()
    tts = tts if tts is not None else StubTtsEngine()
    mount_voice(
        app,
        config=config,
        stt_engine=stt,
        tts_engine=tts,
        engine=engine,
        hub=hub,
        vad_factory=lambda: None,  # the audio model is not part of this contract
    )
    return app, config, stt, tts


def drain(ws, count: int, *, timeout_frames: int = 400) -> list:
    """Read `count` messages, checking every JSON one against the schema."""
    out: list = []
    for _ in range(timeout_frames):
        if len(out) >= count:
            return out
        message = ws.receive()
        if message.get("type") == "websocket.close":
            raise WebSocketDisconnect(message.get("code", 1000))
        if message.get("bytes") is not None:
            out.append(message["bytes"])
            continue
        frame = json.loads(message["text"])
        out.append(check(frame))
    return out


def read_until(ws, kind: str, *, limit: int = 400) -> tuple[list, dict]:
    """Everything up to and including the first frame of type `kind`."""
    seen: list = []
    for _ in range(limit):
        message = ws.receive()
        if message.get("type") == "websocket.close":
            raise WebSocketDisconnect(message.get("code", 1000))
        if message.get("bytes") is not None:
            seen.append(message["bytes"])
            continue
        frame = check(json.loads(message["text"]))
        seen.append(frame)
        if frame["type"] == kind:
            return seen, frame
    raise AssertionError(f"no {kind} frame in {len(seen)} messages")


def types(messages) -> list[str]:
    return [m["type"] if isinstance(m, dict) else "binary" for m in messages]


# --------------------------------------------------------------------------
# 1. the handshake (contract 1, 3)
# --------------------------------------------------------------------------


def test_the_route_is_the_contract_path() -> None:
    app, config, _, _ = build()
    assert config.path == "/v1/realtime"
    assert any(getattr(r, "path", None) == "/v1/realtime" for r in app.routes)


def test_no_token_configured_means_open() -> None:
    app, _, _, _ = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)


@pytest.mark.parametrize("carrier", ["query", "header"])
def test_a_token_is_accepted_on_either_carrier(carrier: str) -> None:
    """Contract 1: `Authorization: Bearer <token>`, else `?token=<token>`."""
    app, _, _, _ = build(token="s3cret")
    with TestClient(app) as client:
        if carrier == "query":
            ctx = client.websocket_connect("/v1/realtime?token=s3cret")
        else:
            ctx = client.websocket_connect(
                "/v1/realtime", headers={"Authorization": "Bearer s3cret"}
            )
        with ctx as ws:
            ws.send_bytes(PCM_FRAME)


def test_a_bad_token_is_refused_before_accept() -> None:
    """Contract 1: `close(code=4401)` before `accept()`. Ambiguity 2 records
    that the client most likely observes an HTTP 403 handshake failure."""
    app, _, _, _ = build(token="s3cret")
    with TestClient(app) as client, pytest.raises(Exception) as caught:
        with client.websocket_connect("/v1/realtime?token=wrong"):
            pass
    assert caught.value is not None


def test_a_bad_bearer_header_is_refused_before_accept() -> None:
    """Contract 1: the header carrier is checked, not merely tolerated."""
    app, _, _, _ = build(token="s3cret")
    with TestClient(app) as client, pytest.raises(Exception) as caught:
        with client.websocket_connect(
            "/v1/realtime", headers={"Authorization": "Bearer wrong"}
        ):
            pass
    assert caught.value is not None


def test_the_header_is_read_first_and_the_query_form_still_works() -> None:
    """Contract 1's carrier order, and the Pi sends both on every connection
    (`robot/src/rrrobot/voice/cortex_client.py:67-74`). A good header is
    enough on its own; a good query parameter is enough on its own; so
    preferring the header -- which keeps the token out of the request line
    uvicorn logs, `bench/09/partD/03-verify.txt` FINDING 1 -- costs the robot
    nothing."""
    app, _, _, _ = build(token="s3cret")
    with TestClient(app) as client:
        with client.websocket_connect(
            "/v1/realtime?token=wrong", headers={"Authorization": "Bearer s3cret"}
        ) as ws:
            ws.send_bytes(PCM_FRAME)
        with client.websocket_connect(
            "/v1/realtime?token=s3cret", headers={"Authorization": "Bearer wrong"}
        ) as ws:
            ws.send_bytes(PCM_FRAME)


def test_an_unreachable_stt_engine_is_engine_unavailable_then_4502() -> None:
    """Contract 1 and 3.1, and the first of the four error codes."""
    app, _, _, _ = build(stt=StubSttEngine(fail=RuntimeError("no model")))
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        frame = check(ws.receive_json())
        assert frame == {
            "type": "error",
            "error": "engine_unavailable",
            "message": "STT engine not reachable",
        }
        closing = ws.receive()
        assert closing["type"] == "websocket.close"
        assert closing["code"] == 4502


def test_one_stt_session_is_opened_per_socket() -> None:
    """Part C.2: "one session per socket"."""
    app, _, stt, _ = build()
    with TestClient(app) as client:
        with client.websocket_connect("/v1/realtime"):
            pass
        with client.websocket_connect("/v1/realtime"):
            pass
    assert len(stt.streams) == 2
    assert all(stream.closed for stream in stt.streams)


# --------------------------------------------------------------------------
# 2. the up-path and the transcript frames (contract 2.1, 5.1, 5.2, 5.3)
# --------------------------------------------------------------------------


def test_partials_are_forwarded_as_they_arrive_and_are_cumulative() -> None:
    app, _, stt, _ = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)  # opens the stream on the server side
        stream = stt.streams[0]
        for text in ("can you", "can you turn the", "can you turn the lights off"):
            stream.script = [SttEvent("partial", text)]
            ws.send_bytes(PCM_FRAME)
            frame = check(ws.receive_json())
            assert frame == {"type": "partial", "text": text}


def test_an_odd_length_frame_loses_its_trailing_byte_and_an_empty_one_is_ignored() -> None:
    """Contract 2.1: "Odd-length frame: server drops the trailing byte";
    "Empty frame: ignored"."""
    app, _, stt, _ = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(b"")
        ws.send_bytes(PCM_FRAME + b"\x01")
        ws.send_bytes(b"\x01")
        stream = stt.streams[0]
        stream.script = [SttEvent("partial", "x")]
        ws.send_bytes(PCM_FRAME)
        check(ws.receive_json())
    assert len(stream.pushed) == 2 * len(PCM_FRAME)


def test_a_commit_yields_exactly_one_final_then_turn_end() -> None:
    """Contract 4.1, 5.2, 5.3, and path 6 of the turn-end rules."""
    app, _, stt, _ = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        stream = stt.streams[0]
        stream.script = [SttEvent("partial", "hello there")]
        ws.send_bytes(PCM_FRAME)
        check(ws.receive_json())
        stream.final_text = "Hello there."
        ws.send_json(check({"type": "commit"}, direction="in"))
        messages = drain(ws, 2)
    assert types(messages) == ["final", "turn_end"]
    assert messages[0] == {"type": "final", "text": "Hello there."}
    assert messages[1] == {"type": "turn_end"}
    assert stream.commits == 1


def test_final_carries_no_diarization_fields() -> None:
    """Part C.1 and contract 5.2: the four speaker fields are present only
    when the diarizer produced a result, and no diarizer is wired. The
    schema's `dependentRequired` makes any partial set invalid, and
    `speaker_epoch` is typed `string`, so a null would fail its own type."""
    app, _, stt, _ = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        stt.streams[0].final_text = "anything"
        ws.send_json({"type": "commit"})
        messages = drain(ws, 2)
    for frame in messages:
        assert "speaker" not in frame
        assert "speakers" not in frame
        assert "turn" not in frame
        assert "speaker_epoch" not in frame


def test_an_empty_final_is_legal() -> None:
    """Contract ambiguity 3: a commit on audio that produced no partial yields
    `{"type":"final","text":""}` plus `turn_end`."""
    app, _, stt, _ = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        stt.streams[0].final_text = ""
        ws.send_json({"type": "commit"})
        messages = drain(ws, 2)
    assert messages[0] == {"type": "final", "text": ""}


def test_a_stalled_engine_closes_the_turn_from_the_latest_partial() -> None:
    """Rules 2, the commit watchdog, end to end at 0.2 s instead of 3.0 s."""
    app, _, stt, _ = build(commit_timeout_s=0.2)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        stream = stt.streams[0]
        stream.script = [SttEvent("partial", "the watchdog text")]
        ws.send_bytes(PCM_FRAME)
        check(ws.receive_json())
        stream.final_text = None  # the engine never answers
        ws.send_json({"type": "commit"})
        messages = drain(ws, 2)
    assert messages[0] == {"type": "final", "text": "the watchdog text"}
    assert messages[1] == {"type": "turn_end"}


def test_an_stt_failure_is_stream_begin_failed() -> None:
    """The second of the four error codes (contract 5.8)."""
    app, _, stt, _ = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        stt.streams[0].raise_on_push = RuntimeError("the stream died")
        ws.send_bytes(PCM_FRAME)
        frame = check(ws.receive_json())
    assert frame["type"] == "error"
    assert frame["error"] == "stream_begin_failed"


def test_unknown_and_unparseable_client_frames_are_ignored() -> None:
    """Contract 2 and 4: text that is not JSON is ignored, and any `type` not
    in the dispatcher's list falls through with no reply -- including
    `configure` and `cancel` (4.4), which no engine here implements."""
    app, _, stt, _ = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_text("not json at all")
        ws.send_json({"type": "configure", "anything": 1})
        ws.send_json({"type": "cancel"})
        ws.send_json({"type": "who_knows"})
        ws.send_json({"no_type": True})
        ws.send_bytes(PCM_FRAME)
        stt.streams[0].final_text = "still alive"
        ws.send_json({"type": "commit"})
        messages = drain(ws, 2)
    assert types(messages) == ["final", "turn_end"]


# --------------------------------------------------------------------------
# 3. the down-path and the audio accounting (contract 2.2, 4.2, 5.4 to 5.6)
# --------------------------------------------------------------------------


def test_a_tts_clause_is_audio_start_then_pcm_then_one_audio_end() -> None:
    app, _, _, tts = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json(check({"type": "tts", "text": "Sure.", "flush": True}, direction="in"))
        messages, _ = read_until(ws, "audio.end")
    assert types(messages)[0] == "audio.start"
    assert types(messages)[-1] == "audio.end"
    assert messages[0] == {"type": "audio.start", "sample_rate": 24000, "format": "pcm16"}
    binaries = [m for m in messages if isinstance(m, bytes)]
    assert binaries, "the clause produced no PCM"
    # Contract 2.2: 20 ms frames at 24 kHz = 960 bytes; the last may be short.
    assert all(len(b) == 960 for b in binaries[:-1])
    assert 0 < len(binaries[-1]) <= 960
    assert all(len(b) % 2 == 0 for b in binaries)
    assert tts.requests == [("Sure.", None)]


def test_the_instructions_field_reaches_the_engine() -> None:
    """Contract 4.2: `instructions` is optional and per clause."""
    app, _, _, tts = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json(
            check(
                {
                    "type": "tts",
                    "text": "Sure, I can do that.",
                    "flush": True,
                    "instructions": "emotion:happy:subtle",
                },
                direction="in",
            )
        )
        read_until(ws, "audio.end")
    assert tts.requests == [("Sure, I can do that.", "emotion:happy:subtle")]


def test_a_clause_that_synthesises_to_nothing_emits_nothing() -> None:
    """Contract ambiguity 10: emoji-only or whitespace-only text after
    stripping produces no `audio.start`/`audio.end` at all."""
    app, _, stt, tts = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json({"type": "tts", "text": "\U0001f680\U0001f916", "flush": True})
        ws.send_json({"type": "tts", "text": "   ", "flush": True})
        ws.send_bytes(PCM_FRAME)
        stt.streams[0].final_text = "marker"
        ws.send_json({"type": "commit"})
        messages = drain(ws, 2)
    assert types(messages) == ["final", "turn_end"]  # nothing audio-shaped came first
    assert tts.requests == []


def test_flush_false_holds_the_trailing_partial_word() -> None:
    """Rules 7's word-boundary hold: "never send a clause ending mid-word"."""
    app, _, _, tts = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json({"type": "tts", "text": "Turn the ligh", "flush": False})
        ws.send_json({"type": "tts", "text": "ts off.", "flush": True})
        read_until(ws, "audio.end")
        read_until(ws, "audio.end")
    # The held "ligh" rejoined its own tail: the engine never saw a split word.
    assert [text for text, _ in tts.requests] == ["Turn the", "lights off."]


def test_clauses_are_synthesised_in_order_one_at_a_time() -> None:
    """Rules 7: "a new {tts} must NOT preempt the clause still synthesizing"."""
    app, _, _, tts = build(tts=StubTtsEngine(delay_s=0.002))
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        for text in ("One.", "Two.", "Three."):
            ws.send_json({"type": "tts", "text": text, "flush": True})
        for _ in range(3):
            read_until(ws, "audio.end")
    assert [text for text, _ in tts.requests] == ["One.", "Two.", "Three."]


def test_a_non_200_backend_is_tts_backend_with_its_status() -> None:
    """The third error code, contract 5.8: `status` only on a non-200 reply,
    and no `audio.start` was sent, so no `audio.end` is owed."""
    app, _, _, _ = build(tts=StubTtsEngine(fail=TtsError("backend said no", status=503)))
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json({"type": "tts", "text": "Hello.", "flush": True})
        _, frame = read_until(ws, "error")
    assert frame["error"] == "tts_backend"
    assert frame["status"] == 503


def test_a_mid_clause_failure_still_terminates_the_utterance() -> None:
    """Contract 5.5 and rules 7: a post-`audio.start` failure sends `error`
    and then `audio.end`, "without an audio.end the relay's `speaking` flag
    stays stuck True"."""
    app, _, _, _ = build(tts=StubTtsEngine(fail_after_first=TtsError("died mid-clause")))
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        messages, _ = read_until_after_tts(ws, "The quick brown fox jumps.")
    assert types(messages)[0] == "audio.start"
    assert "error" in types(messages)
    assert types(messages)[-1] == "audio.end"


def read_until_after_tts(ws, text: str):
    ws.send_json({"type": "tts", "text": text, "flush": True})
    return read_until(ws, "audio.end")


def test_an_unreachable_tts_engine_is_tts_unavailable_and_then_silent() -> None:
    """The fourth error code, and contract ambiguity 8: the failure is sticky
    -- "every later `tts` is dropped with no message"."""
    app, _, stt, tts = build(tts=StubTtsEngine(open_fail=RuntimeError("down")))
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json({"type": "tts", "text": "Hello.", "flush": True})
        _, frame = read_until(ws, "error")
        assert frame == {
            "type": "error",
            "error": "tts_unavailable",
            "message": "TTS engine not reachable",
        }
        ws.send_json({"type": "tts", "text": "And again.", "flush": True})
        ws.send_bytes(PCM_FRAME)
        stt.streams[0].final_text = "marker"
        ws.send_json({"type": "commit"})
        messages = drain(ws, 2)
    assert types(messages) == ["final", "turn_end"]  # no second error
    assert tts.requests == []


def test_tts_cancel_after_audio_start_yields_audio_cancelled() -> None:
    """Contract 4.3 and 5.6."""
    app, _, _, _ = build(tts=StubTtsEngine(delay_s=0.01))
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json({"type": "tts", "text": "A long sentence to interrupt.", "flush": True})
        read_until(ws, "audio.start")
        ws.send_json(check({"type": "tts_cancel"}, direction="in"))
        _, frame = read_until(ws, "audio.cancelled")
    assert frame == {"type": "audio.cancelled"}


def test_tts_cancel_before_any_audio_start_says_nothing() -> None:
    """Contract 4.3: queued clauses vanish with no message (ambiguity 9)."""
    app, _, stt, tts = build(tts=StubTtsEngine(delay_s=0.05))
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json({"type": "tts", "text": "First.", "flush": True})
        ws.send_json({"type": "tts", "text": "Second, queued behind it.", "flush": True})
        read_until(ws, "audio.start")
        ws.send_json({"type": "tts_cancel"})
        _, frame = read_until(ws, "audio.cancelled")
        ws.send_bytes(PCM_FRAME)
        stt.streams[0].final_text = "marker"
        ws.send_json({"type": "commit"})
        messages = drain(ws, 2)
    assert types(messages) == ["final", "turn_end"]
    assert [text for text, _ in tts.requests] == ["First."]


# --------------------------------------------------------------------------
# 4. the two sockets as the Pi uses them (contract 2.3)
# --------------------------------------------------------------------------


def test_the_pi_topology_one_stt_socket_and_a_separate_tts_socket() -> None:
    """Contract 2.3: "it opens one long-lived socket for STT and a separate
    socket for each TTS run, so each TTS socket is its own server session"."""
    app, _, stt, tts = build()
    with TestClient(app) as client:
        with client.websocket_connect("/v1/realtime") as mic:
            mic.send_bytes(PCM_FRAME)
            stt.streams[0].script = [SttEvent("partial", "play some music")]
            mic.send_bytes(PCM_FRAME)
            assert check(mic.receive_json())["text"] == "play some music"

            # A second socket carries one TTS run and nothing else.
            with client.websocket_connect("/v1/realtime") as speaker:
                speaker.send_json({"type": "tts", "text": "Playing.", "flush": True})
                messages, _ = read_until(speaker, "audio.end")
            assert types(messages)[0] == "audio.start"

            # The microphone socket is untouched by the TTS run.
            stt.streams[0].final_text = "play some music"
            mic.send_json({"type": "commit"})
            assert types(drain(mic, 2)) == ["final", "turn_end"]
    assert len(stt.streams) == 2
    assert [text for text, _ in tts.requests] == ["Playing."]


# --------------------------------------------------------------------------
# 5. the wiring: a final becomes a chat.send, deltas become speech (Part C.5)
# --------------------------------------------------------------------------


def test_a_final_becomes_a_chat_send_and_the_reply_is_spoken() -> None:
    hub = Hub()
    engine = ScriptedRunEngine(hub)
    app, _, stt, tts = build(drive=True, engine=engine, hub=hub)
    with TestClient(app) as client:
        with client.websocket_connect("/v1/realtime?session=reachy") as ws:
            ws.send_bytes(PCM_FRAME)
            stt.streams[0].final_text = "Can you turn the lights off?"
            ws.send_json({"type": "commit"})
            messages, _ = read_until(ws, "final")
            read_until(ws, "audio.end")
    turn = engine.turns[0]
    assert turn.text == "Can you turn the lights off?"
    assert turn.session_id == "reachy"
    assert turn.trigger == "voice" and turn.via == "voice"
    # Part C.1: no diarizer, so both speaker fields are null on the way in.
    assert turn.speaker is None and turn.speaker_epoch is None
    assert turn.client_msg_id
    # 6.1: the first cut is a clause boundary, not a sentence boundary.
    assert tts.requests[0][0] == "Sure,"


def test_a_non_lexical_final_is_not_a_turn() -> None:
    """Rules 6's pre-gate, carried: "a '...' final ... clobbered a turn"."""
    hub = Hub()
    engine = ScriptedRunEngine(hub)
    app, _, stt, _ = build(drive=True, engine=engine, hub=hub)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        stt.streams[0].final_text = "..."
        ws.send_json({"type": "commit"})
        messages = drain(ws, 2)
    assert types(messages) == ["final", "turn_end"]
    assert engine.turns == []


def test_emotion_tags_are_stripped_and_become_instruct() -> None:
    """Plan 6.1: the brain owns the one table; the tag never reaches the
    engine's `input` and its direction rides `instruct`."""
    hub = Hub()
    engine = ScriptedRunEngine(hub, parts=["[EMOTION:happy] Sure, ", "I can do that."])
    app, _, stt, tts = build(drive=True, engine=engine, hub=hub)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        stt.streams[0].final_text = "Turn on the lights"
        ws.send_json({"type": "commit"})
        read_until(ws, "final")
        read_until(ws, "audio.end")
        read_until(ws, "audio.end")
    spoken = [text for text, _ in tts.requests]
    assert all("[EMOTION" not in text for text in spoken)
    # First sentence after the tag: the dramatic register of the one table.
    assert tts.requests[0][1] == "speak with bright, delighted happiness, energetic and warm"


def test_the_drive_path_is_off_unless_asked() -> None:
    """The default keeps the deployed Pi's flow: the turn reaches the brain as
    `chat.send` over `/robot`, so a gateway that also submitted it would run
    every turn twice. `?drive=1` is what the Part C smoke uses."""
    hub = Hub()
    engine = ScriptedRunEngine(hub)
    app, config, stt, _ = build(engine=engine, hub=hub)
    assert config.drive_turns is False
    with TestClient(app) as client:
        with client.websocket_connect("/v1/realtime") as ws:
            ws.send_bytes(PCM_FRAME)
            stt.streams[0].final_text = "Hello"
            ws.send_json({"type": "commit"})
            drain(ws, 2)
        assert engine.turns == []
        with client.websocket_connect("/v1/realtime?drive=1") as ws:
            ws.send_bytes(PCM_FRAME)
            stt.streams[1].final_text = "Hello"
            ws.send_json({"type": "commit"})
            read_until(ws, "final")
            read_until(ws, "audio.end")
    assert [turn.text for turn in engine.turns] == ["Hello"]


def test_the_terminal_run_state_ends_the_tts_stream() -> None:
    """Part C.5: the reply's tail is flushed by the run's one terminal frame,
    even when it never reached a sentence boundary."""
    hub = Hub()
    engine = ScriptedRunEngine(hub, parts=["A tail with no final mark"])
    app, _, stt, tts = build(drive=True, engine=engine, hub=hub)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        stt.streams[0].final_text = "hello"
        ws.send_json({"type": "commit"})
        read_until(ws, "final")
        read_until(ws, "audio.end")
    assert [text for text, _ in tts.requests] == ["A tail with no final mark"]


# --------------------------------------------------------------------------
# 6. the STT unit's incremental deltas become the contract's cumulative partial
# --------------------------------------------------------------------------


class FakeEngineSocket:
    """Just enough of a `websockets` connection for the adapter."""

    def __init__(self) -> None:
        self.sent: list = []

    async def send(self, payload) -> None:
        self.sent.append(payload)

    async def close(self) -> None:
        pass

    def __aiter__(self):
        raise AssertionError("the reader task is not started in this test")


@pytest.mark.asyncio
async def test_incremental_deltas_accumulate_into_cumulative_partials() -> None:
    """`bench/09/partB/STT-GATEWAY-HANDOFF.md`, "the three things that will
    bite" #1: the engine's `delta` is incremental and sub-word, most deltas
    are empty, and contract 5.1 says `partial.text` is "the cumulative
    transcript of the turn so far (not a delta)". A `partial` is emitted only
    when the accumulation actually grew, because turn-end path 5 and path 2's
    grace both key on word growth.
    """
    from brain.gateway_voice.stt import NemoSpeechWsEngine, NemoSpeechWsStream

    engine = NemoSpeechWsEngine()
    stream = NemoSpeechWsStream(engine, FakeEngineSocket())
    seen: list[str] = []

    async def collect(event) -> None:
        seen.append(event.text)

    stream.on_event = collect
    # The first fragments of `11-ws-probe.txt`, verbatim, empties included.
    for delta in ("The", "", "", "", " dull", "", " light", "", "", " fell"):
        await stream._on_message({"type": DELTA_TYPE, "delta": delta})
    assert seen == ["The", "The dull", "The dull light", "The dull light fell"]

    # `completed` answers the commit and resets the accumulator for turn two.
    fut = asyncio.get_running_loop().create_future()
    stream._final = fut
    await stream._on_message({"type": COMPLETED_TYPE, "transcript": "The dull light fell."})
    assert fut.result() == "The dull light fell."
    seen.clear()
    await stream._on_message({"type": DELTA_TYPE, "delta": "Second"})
    assert seen == ["Second"]


@pytest.mark.asyncio
async def test_the_session_update_carries_no_endpointing() -> None:
    """Part B: "Do not send `endpointing_ms`" -- the engine's rule-based
    endpointer fires inside utterances and doubles WER (task 04 Part E), so
    the gateway stays the endpointer of record and `engine_eou` is a stub."""
    from brain.gateway_voice.stt import NemoSpeechWsEngine

    update = NemoSpeechWsEngine().session_update()
    assert update["type"] == "session.update"
    assert update["session"]["sample_rate"] == 16000
    assert "endpointing_ms" not in update["session"]


@pytest.mark.asyncio
async def test_an_engine_error_event_fails_the_commit() -> None:
    from brain.gateway_voice.stt import NemoSpeechWsEngine, NemoSpeechWsStream, SttError

    stream = NemoSpeechWsStream(NemoSpeechWsEngine(), FakeEngineSocket())
    stream._final = asyncio.get_running_loop().create_future()
    await stream._on_message({"type": "error", "error": {"message": "engine said no"}})
    with pytest.raises(SttError):
        stream._final.result()


# --------------------------------------------------------------------------
# 7. the schema itself
# --------------------------------------------------------------------------


def test_every_builder_produces_a_valid_frame() -> None:
    """One assertion per JSON type the contract lists, both directions."""
    from brain.gateway_voice import protocol as p

    for frame in (
        p.partial("cumulative text"),
        p.final(""),
        p.final("Some text."),
        p.turn_end(),
        p.audio_start(),
        p.audio_end(),
        p.audio_cancelled(),
        p.barge_in(),
        p.error(p.ERROR_ENGINE_UNAVAILABLE, "STT engine not reachable"),
        p.error(p.ERROR_TTS_UNAVAILABLE, "TTS engine not reachable"),
        p.error(p.ERROR_TTS_BACKEND, "backend", 503),
        p.error(p.ERROR_STREAM_BEGIN_FAILED, "stream"),
    ):
        check(frame)
    inbound = (p.commit(), p.tts("hi"), p.tts("hi", False, "emotion:sad:subtle"), p.tts_cancel())
    for frame in inbound:
        check(frame, direction="in")
    assert set(p.ERROR_CODES) == {
        "engine_unavailable",
        "tts_unavailable",
        "tts_backend",
        "stream_begin_failed",
    }
    assert p.schema_available()
