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
import re
import time

import jsonschema
import pytest
from brain.body import Hub, frames
from brain.gateway_voice import (
    FIRST_CUT_MIN_WORDS,
    StubSttEngine,
    StubTtsEngine,
    TtsError,
    VoiceConfig,
    mount_voice,
)
from brain.gateway_voice.diarization import SpeakerWord
from brain.gateway_voice.stt import SttEvent
from brain.gateway_voice.tts import CLAUSE_TRIM_HEAD_ENV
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
    ledger=None,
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
        ledger=ledger,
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


def wait_for_stream(stt: StubSttEngine, index: int = 0, timeout: float = 2.0):
    """The STT session is opened by the first binary frame (task 10 Part A.2),
    on the server's loop, so a test that reaches for the stream right after
    `send_bytes` waits for it rather than racing it."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if len(stt.streams) > index:
            return stt.streams[index]
        time.sleep(0.005)
    raise AssertionError(f"no STT stream {index} after {timeout} s")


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
    """Contract 1 and 3.1, and the first of the four error codes.

    Task 10 Part A.2 moved the open from `accept()` to the first binary frame,
    so the answer is one frame later and otherwise identical -- the same error
    object, the same close code. Nothing is sent to a socket that never claims
    to be a microphone.
    """
    app, _, _, _ = build(stt=StubSttEngine(fail=RuntimeError("no model")))
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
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
    """Part C.2: "one session per socket" -- one, and only for a microphone."""
    app, _, stt, _ = build()
    with TestClient(app) as client:
        with client.websocket_connect("/v1/realtime") as ws:
            ws.send_bytes(PCM_FRAME)
            ws.send_bytes(PCM_FRAME)  # the second frame opens nothing new
        with client.websocket_connect("/v1/realtime") as ws:
            ws.send_bytes(PCM_FRAME)
    assert len(stt.streams) == 2
    assert all(stream.closed for stream in stt.streams)


def test_a_tts_only_socket_opens_no_stt_session() -> None:
    """Task 10 Part A.2: the Pi opens a socket per TTS reply (contract 2.3)
    and never sends it a binary frame. That socket must not cost a
    NeMo-Speech session -- task 09 deployed one per reply that nothing read.
    """
    app, _, stt, tts = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json({"type": "tts", "text": "Playing.", "flush": True})
        read_until(ws, "audio.end")
        ws.send_json({"type": "tts_cancel"})
    assert stt.streams == []
    assert [text for text, _ in tts.requests] == ["Playing."]


def test_a_microphone_socket_opens_its_stt_session_on_the_first_frame() -> None:
    """The other half of Part A.2: the role is declared by the first payload
    (contract 1 has no session hello to declare it at the handshake), so one
    binary frame is what opens the recognizer -- and it is opened once."""
    app, _, stt, _ = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        assert stt.streams == []
        ws.send_bytes(PCM_FRAME)
        stream = wait_for_stream(stt)
        stream.script = [SttEvent("partial", "hello")]
        ws.send_bytes(PCM_FRAME)
        assert check(ws.receive_json()) == {"type": "partial", "text": "hello"}
    assert len(stt.streams) == 1
    assert stt.streams[0].closed


# --------------------------------------------------------------------------
# 2. the up-path and the transcript frames (contract 2.1, 5.1, 5.2, 5.3)
# --------------------------------------------------------------------------


def test_partials_are_forwarded_as_they_arrive_and_are_cumulative() -> None:
    app, _, stt, _ = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)  # opens the stream on the server side
        stream = wait_for_stream(stt)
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
        stream = wait_for_stream(stt)
        stream.script = [SttEvent("partial", "x")]
        ws.send_bytes(PCM_FRAME)
        check(ws.receive_json())
    assert len(stream.pushed) == 2 * len(PCM_FRAME)


def test_a_commit_yields_exactly_one_final_then_turn_end() -> None:
    """Contract 4.1, 5.2, 5.3, and path 6 of the turn-end rules."""
    app, _, stt, _ = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        stream = wait_for_stream(stt)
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
        wait_for_stream(stt).final_text = "anything"
        ws.send_json({"type": "commit"})
        messages = drain(ws, 2)
    for frame in messages:
        assert "speaker" not in frame
        assert "speakers" not in frame
        assert "turn" not in frame
        assert "speaker_epoch" not in frame


def test_a_tagged_final_carries_the_four_diarization_fields_together() -> None:
    """Task 34 D.2, contract 5.2. The STT service tags every word when asked
    (results 34 D.1b, live on gx10-2); the gateway reduces the word tags to
    one turn speaker and mints the `speaker_epoch` itself, because the engine
    has no such field. `check()` validates the frame against the schema, whose
    `dependentRequired` would reject any partial set."""
    rows: list = []
    app, _, stt, _ = build(ledger=rows.append)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        stream = wait_for_stream(stt)
        stream.final_text = "Can you turn the lights off?"
        stream.final_words = (
            SpeakerWord(word="Can", speaker="speaker_1", start=12.416, end=12.7),
            SpeakerWord(word="you", speaker="speaker_1", start=12.7, end=14.72),
        )
        ws.send_json({"type": "commit"})
        messages = drain(ws, 2)
    final, turn_end = messages
    assert final["speaker"] == "speaker_1"
    assert final["speakers"] == [{"spk": "speaker_1", "talk_s": 2.304}]
    assert final["turn"] == [12.416, 14.72]
    assert re.match(r"^[0-9a-f]{8}$", final["speaker_epoch"])
    # contract 5.3: the same two values on the turn_end that follows it
    assert turn_end["speaker"] == "speaker_1"
    assert turn_end["speaker_epoch"] == final["speaker_epoch"]
    # and the turn's own row says who spoke it
    marks = next(row for row in marks_rows(rows))
    assert marks["speaker"]["speaker"] == "speaker_1"
    assert marks["speaker"]["split"] is False


def test_a_split_turn_sends_a_null_speaker_with_the_set_complete() -> None:
    """The rule fixed in results 34 before it was built: a tie or a split
    binds nobody. `final.speaker` is typed `["string","null"]`, so a split
    turn is a COMPLETE set with `speaker: null` -- the contract's "the
    diarizer ranked no speaker" -- and never three fields out of four."""
    rows: list = []
    app, _, stt, _ = build(ledger=rows.append)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        stream = wait_for_stream(stt)
        stream.final_text = "yes no"
        stream.final_words = (
            SpeakerWord(word="yes", speaker="speaker_1", start=0.0, end=0.3),
            SpeakerWord(word="no", speaker="speaker_2", start=0.4, end=0.7),
        )
        ws.send_json({"type": "commit"})
        messages = drain(ws, 2)
    final = messages[0]
    assert final["speaker"] is None
    assert [entry["spk"] for entry in final["speakers"]] == ["speaker_1", "speaker_2"]
    assert "speaker_epoch" in final and "turn" in final
    marks = next(row for row in marks_rows(rows))
    assert marks["speaker"]["split"] is True and marks["speaker"]["speaker"] is None


def test_each_stt_session_writes_its_own_acceptance_row() -> None:
    """Task 34 D.2's positive check. Three states -- accepted, refused,
    not_asked -- one `ledger` row each, with the epoch and the reason, because
    `turns.speaker` going NULL is what a lost diarizer looks like and it is
    also what all 2,327 voice turns in this store already look like."""
    rows: list = []
    app, _, stt, _ = build(ledger=rows.append)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        stream = wait_for_stream(stt)
        stream.final_text = "hello"
        stream.final_words = (
            SpeakerWord(word="hello", speaker="speaker_1", start=0.0, end=0.4),
        )
        ws.send_json({"type": "commit"})
        drain(ws, 2)
    diar = [row for row in rows if row.get("event") == "stt_diarization"]
    assert [row["state"] for row in diar] == ["accepted"]
    assert diar[0]["rotation"] == 0 and diar[0]["reason"]
    assert re.match(r"^[0-9a-f]{8}$", diar[0]["speaker_epoch"])


def test_a_session_that_did_not_get_diarization_says_so_in_the_ledger() -> None:
    """The half that matters: absence is recorded, not inferred.

    **Task 34 Part C sharpened what counts as absence.** A final with WORDS
    and none tagged is the diarizer answering and not tagging -- a refusal,
    and it stays one. A final with no words at all is nobody speaking, and
    saying "refused" about it was the false alarm that read 10 refused against
    20 accepted on the live record.
    """
    rows: list = []
    app, _, stt, _ = build(ledger=rows.append)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        stream = wait_for_stream(stt)
        stream.final_text = "hello"
        stream.final_words = (
            SpeakerWord(word="hello", speaker=None, start=0.0, end=0.4),
        )
        ws.send_json({"type": "commit"})
        drain(ws, 2)
    diar = [row for row in rows if row.get("event") == "stt_diarization"]
    assert [row["state"] for row in diar] == ["refused"]
    assert "words carried a speaker" in diar[0]["reason"]


def test_a_silent_utterance_is_recorded_as_silence_and_not_as_a_refusal() -> None:
    """Task 34 Part C, fix 3. No words at all is nobody speaking.

    The socket never got any word evidence either way, so it closes `empty`
    with the count of silences beside it -- not `refused`, which would say the
    service had declined to diarize when it had never been asked a question it
    could answer.
    """
    rows: list = []
    app, _, stt, _ = build(ledger=rows.append)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        wait_for_stream(stt).final_text = ""  # silence: a final with no words
        ws.send_json({"type": "commit"})
        drain(ws, 2)
    diar = [row for row in rows if row.get("event") == "stt_diarization"]
    assert [row["state"] for row in diar] == ["empty"]
    assert diar[0]["empty"] == 1
    assert "nobody spoke" in diar[0]["reason"]


def test_a_build_that_never_asked_records_that_rather_than_a_refusal() -> None:
    rows: list = []
    app, _, stt, _ = build(stt=StubSttEngine(diarization=False), ledger=rows.append)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        wait_for_stream(stt).final_text = "hello"
        ws.send_json({"type": "commit"})
        drain(ws, 2)
    diar = [row for row in rows if row.get("event") == "stt_diarization"]
    assert [row["state"] for row in diar] == ["not_asked"]


def test_an_empty_final_is_legal() -> None:
    """Contract ambiguity 3: a commit on audio that produced no partial yields
    `{"type":"final","text":""}` plus `turn_end`."""
    app, _, stt, _ = build()
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        wait_for_stream(stt).final_text = ""
        ws.send_json({"type": "commit"})
        messages = drain(ws, 2)
    assert messages[0] == {"type": "final", "text": ""}


def test_a_stalled_engine_closes_the_turn_from_the_latest_partial() -> None:
    """Rules 2, the commit watchdog, end to end at 0.2 s instead of 3.0 s."""
    app, _, stt, _ = build(commit_timeout_s=0.2)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        stream = wait_for_stream(stt)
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
        wait_for_stream(stt).raise_on_push = RuntimeError("the stream died")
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
        wait_for_stream(stt).final_text = "still alive"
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
        wait_for_stream(stt).final_text = "marker"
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
        wait_for_stream(stt).final_text = "marker"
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


def _cancel_a_queued_clause(monkeypatch):
    """The scenario: two clauses, a cancel before the second one is spoken.

    BRIEF 662: the head hold is PINNED OFF here. `StubTtsEngine` makes pure
    silence, so under the first clause's hold the whole of "First." is one
    held head released at its stream's end -- `audio.start`, its PCM and its
    `audio.end` then go out together and the cancel lands BETWEEN the two
    clauses, where nothing is speaking and no `audio.cancelled` is owed. That
    is the stub having no onset, not the contract; the contract this pins is
    what a cancel does to the QUEUED clause, and the hold is not part of it.
    """
    monkeypatch.setenv(CLAUSE_TRIM_HEAD_ENV, "0")
    app, _, stt, tts = build(tts=StubTtsEngine(delay_s=0.05))
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json({"type": "tts", "text": "First.", "flush": True})
        ws.send_json({"type": "tts", "text": "Second, queued behind it.", "flush": True})
        read_until(ws, "audio.start")
        ws.send_json({"type": "tts_cancel"})
        _, frame = read_until(ws, "audio.cancelled")
        ws.send_bytes(PCM_FRAME)
        wait_for_stream(stt).final_text = "marker"
        ws.send_json({"type": "commit"})
        messages = drain(ws, 2)
    return messages, [text for text, _ in tts.requests]


def test_tts_cancel_before_any_audio_start_says_nothing(monkeypatch) -> None:
    """Contract 4.3: queued clauses vanish with no message (ambiguity 9).

    **THE STRONG CLAIM, RESTORED.** This read `tts.requests == ["First."]`
    until 2026-09-23, when `2f6e0f73` WEAKENED it to
    `requests[1:] in ([], ["Second, queued behind it."])` so that task 71's
    clause of lookahead could pass it: with a producer running ahead, the
    queued clause's request leaves while the clause before it is still being
    spoken, and a cancel arriving afterwards cancels a synthesis that is
    already running. The weaker line was honest about the code of that night
    and would have survived the feature by accident.

    Task 84 removed the lookahead (results 78 Part C: the speech service holds
    one graph set per process, so a second synthesis cannot overlap the first
    and running ahead gains nothing), so the clause queue is sequential again
    and the engine cannot hear of a clause that was cancelled while it was
    still text. The serial claim is exactly true once more and is asserted as
    an equality, which is the form that can fail.

    Its twin, `test_tts_cancel_at_lookahead_zero_never_asks_for_the_queued_clause`,
    was the same scenario pinned at `BRAIN_CLAUSE_LOOKAHEAD=0`; with the knob
    gone it was this test, word for word, and it went with the feature rather
    than leaving two spellings of one claim.
    """
    messages, requests = _cancel_a_queued_clause(monkeypatch)
    assert types(messages) == ["final", "turn_end"]
    assert requests == ["First."], requests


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
            wait_for_stream(stt).script = [SttEvent("partial", "play some music")]
            mic.send_bytes(PCM_FRAME)
            assert check(mic.receive_json())["text"] == "play some music"

            # A second socket carries one TTS run and nothing else -- and,
            # since task 10 Part A.2, no recognizer of its own.
            with client.websocket_connect("/v1/realtime") as speaker:
                speaker.send_json({"type": "tts", "text": "Playing.", "flush": True})
                messages, _ = read_until(speaker, "audio.end")
            assert types(messages)[0] == "audio.start"

            # The microphone socket is untouched by the TTS run.
            wait_for_stream(stt).final_text = "play some music"
            mic.send_json({"type": "commit"})
            assert types(drain(mic, 2)) == ["final", "turn_end"]
    assert len(stt.streams) == 1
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
            wait_for_stream(stt).final_text = "Can you turn the lights off?"
            ws.send_json({"type": "commit"})
            messages, _ = read_until(ws, "final")
            read_until(ws, "audio.end")
    turn = engine.turns[0]
    assert turn.text == "Can you turn the lights off?"
    assert turn.session_id == "reachy"
    assert turn.trigger == "voice" and turn.via == "voice"
    # Part C.1: nothing was tagged on this turn, so both are null.
    assert turn.speaker is None and turn.speaker_epoch is None
    assert turn.client_msg_id
    # 6.1 plus task 10 Part C.2: the first cut is a clause boundary once eight
    # words are in, and a sentence end before that -- "Sure," alone is one word.
    assert tts.requests[0][0] == "Sure, I can do that."


def test_a_drive_socket_puts_the_speaker_on_the_turn_it_submits() -> None:
    """Task 34 D.2, the drive=1 stop. `submit_turn` hardcoded `speaker=None,
    speaker_epoch=None`, so a driving socket wrote `turns.speaker` NULL on
    every turn even with a working diarizer. The deployed microphone is
    `drive=0` and its turn arrives as the Pi's `chat.send`, so this never
    showed -- and body protocol v2 makes this path the only one."""
    hub = Hub()
    engine = ScriptedRunEngine(hub)
    app, _, stt, _ = build(drive=True, engine=engine, hub=hub)
    with TestClient(app) as client:
        with client.websocket_connect("/v1/realtime?session=reachy&speak=0") as ws:
            ws.send_bytes(PCM_FRAME)
            stream = wait_for_stream(stt)
            stream.final_text = "Can you turn the lights off?"
            stream.final_words = (
                SpeakerWord(word="Can", speaker="speaker_1", start=0.0, end=0.4),
                SpeakerWord(word="you", speaker="speaker_1", start=0.4, end=0.9),
            )
            ws.send_json({"type": "commit"})
            _, final = read_until(ws, "final")
    turn = engine.turns[0]
    assert turn.speaker == "speaker_1"
    # The pair, not the id: the ids are positional and session-local (results
    # 34 D.1c), so the epoch travels with every tag that is stored.
    assert turn.speaker_epoch == final["speaker_epoch"]


def test_a_split_turn_binds_nobody_on_the_drive_path_either() -> None:
    hub = Hub()
    engine = ScriptedRunEngine(hub)
    app, _, stt, _ = build(drive=True, engine=engine, hub=hub)
    with TestClient(app) as client:
        with client.websocket_connect("/v1/realtime?session=reachy&speak=0") as ws:
            ws.send_bytes(PCM_FRAME)
            stream = wait_for_stream(stt)
            stream.final_text = "yes no"
            stream.final_words = (
                SpeakerWord(word="yes", speaker="speaker_1", start=0.0, end=0.3),
                SpeakerWord(word="no", speaker="speaker_2", start=0.4, end=0.7),
            )
            ws.send_json({"type": "commit"})
            _, final = read_until(ws, "final")
    turn = engine.turns[0]
    assert turn.speaker is None
    # The epoch still rides along, and the contract allows exactly that: "a
    # `speaker` may be `null` with `speaker_epoch` present" (voice contract,
    # ambiguity 5). It says WHICH renumbering this turn's tags belonged to,
    # which is what makes the split readable afterwards.
    assert turn.speaker_epoch == final["speaker_epoch"]


def test_a_non_lexical_final_is_not_a_turn() -> None:
    """Rules 6's pre-gate, carried: "a '...' final ... clobbered a turn"."""
    hub = Hub()
    engine = ScriptedRunEngine(hub)
    app, _, stt, _ = build(drive=True, engine=engine, hub=hub)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_bytes(PCM_FRAME)
        wait_for_stream(stt).final_text = "..."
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
        wait_for_stream(stt).final_text = "Turn on the lights"
        ws.send_json({"type": "commit"})
        read_until(ws, "final")
        read_until(ws, "audio.end")
    spoken = [text for text, _ in tts.requests]
    assert all("[EMOTION" not in text for text in spoken)
    # One clause: with task 10's eight-word floor the whole short reply is the
    # first cut, so the tag's instruct rides it.
    assert spoken == ["Sure, I can do that."]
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
            wait_for_stream(stt).final_text = "Hello"
            ws.send_json({"type": "commit"})
            drain(ws, 2)
        assert engine.turns == []
        with client.websocket_connect("/v1/realtime?drive=1") as ws:
            ws.send_bytes(PCM_FRAME)
            wait_for_stream(stt, 1).final_text = "Hello"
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
        wait_for_stream(stt).final_text = "hello"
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
# 7. driven speech: the gateway speaks a run the Pi submitted (contract v1.1)
# --------------------------------------------------------------------------
#
# Task 10 Part C.2 as Ryan amended it: "the robot does not orchestrate TTS
# chunking; the GX10 does". The Pi still submits the turn over `/robot` -- here
# that is `POST /test/chat-send`, which runs `engine.submit` on the server's
# own loop exactly as the body dispatcher does -- and then opens a socket and
# sends one `{"type":"tts","driven":true}`.
#
# The invariant every one of these guards: **one `audio.start` and one
# `audio.end` per reply**, because the Pi counts one `audio.end` per `tts` it
# sent (`cortex_client.py:535-542`) and a driven Pi sends exactly one.


class SteppedRunEngine(ScriptedRunEngine):
    """A run that stops mid-reply until the test lets it finish.

    `ScriptedRunEngine` broadcasts a whole run inside `submit`, so with it
    "first audio before the run ended" would be an artefact of the stub. This
    one broadcasts the ack and `head`, and nothing else until `finish()`.
    """

    def __init__(self, hub: Hub, head, tail) -> None:
        super().__init__(hub, parts=head)
        self.tail = list(tail)
        self.finished = False
        self.session_id = "reachy"

    async def submit(self, turn):
        self.turns.append(turn)
        self.session_id = turn.session_id
        self.hub.broadcast(
            self.session_id, frames.user_message_ack(turn.client_msg_id, self.run_id)
        )
        for seq, part in enumerate(self.parts):
            self.hub.broadcast(self.session_id, frames.assistant_delta(self.run_id, seq, part))
        return self.run_id, None

    async def finish(self) -> None:
        for seq, part in enumerate(self.tail, start=len(self.parts)):
            self.hub.broadcast(self.session_id, frames.assistant_delta(self.run_id, seq, part))
        self.hub.broadcast(self.session_id, frames.run_state(self.run_id, "final", ""))
        self.finished = True


def add_submit_route(app, engine, session_id: str = "reachy") -> None:
    """The Pi's `/robot` `chat.send`, as a route the test client can call."""
    from brain.turn import Turn

    @app.post("/test/chat-send")
    async def _chat_send(text: str = "hello") -> dict:  # noqa: ANN202
        await engine.submit(
            Turn(text=text, session_id=session_id, trigger="voice", via="robot")
        )
        return {"ok": True}

    if hasattr(engine, "finish"):

        @app.post("/test/finish")
        async def _finish() -> dict:  # noqa: ANN202
            await engine.finish()
            return {"ok": True}


def wait_for_driven(app, timeout: float = 2.0):
    """The attach happens on the server's loop; do not race it."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for session in list(app.state.voice_sessions):
            if session.driven:
                return session
        time.sleep(0.005)
    raise AssertionError("no socket attached as driven")


def build_driven(parts, **kwargs):
    """App + hub + a scripted run, with the Pi's submit route mounted."""
    hub = Hub()
    engine = ScriptedRunEngine(hub, parts=parts)
    app, config, stt, tts = build(engine=engine, hub=hub, **kwargs)
    add_submit_route(app, engine)
    return app, config, stt, tts, engine


DRIVEN = {"type": "tts", "driven": True}


def test_a_driven_socket_speaks_a_run_it_did_not_submit() -> None:
    """The whole of contract 10.2 in one turn: attach, then play to audio.end."""
    parts = ["Sure thing, ", "I can take care of that for you. ", "Anything else?"]
    app, _, _, tts, engine = build_driven(parts)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json(check(DRIVEN, direction="in"))
        wait_for_driven(app)
        client.post("/test/chat-send?text=can+you+help")
        messages, _ = read_until(ws, "audio.end")
    kinds = types(messages)
    # Contract 10.3: exactly one pair, whatever the reply was cut into.
    assert kinds[0] == "audio.start"
    assert kinds.count("audio.start") == 1
    assert kinds.count("audio.end") == 1
    assert "binary" in kinds
    # The gateway did the cutting, and the Pi asked for nothing but the attach.
    assert len(tts.requests) >= 2
    assert engine.turns[0].text == "can you help"


def test_the_driven_first_cut_honours_the_eight_word_minimum() -> None:
    """Part C.2: "comma, semicolon, colon, dash, or a sentence end; minimum
    eight words". The first comma is at one word and is not a cut."""
    parts = ["Sure, ", "I can absolutely take care of all of that, ", "right now. "]
    app, _, _, tts, _ = build_driven(parts)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json(DRIVEN)
        wait_for_driven(app)
        client.post("/test/chat-send?text=help")
        read_until(ws, "audio.end")
    first = tts.requests[0][0]
    assert first.startswith("Sure, I can absolutely")
    assert first.endswith(",")
    assert len(first.split()) >= FIRST_CUT_MIN_WORDS


def test_a_short_driven_reply_cuts_at_the_sentence_end() -> None:
    """The floor never delays a reply that ends before it: eight words never
    arrive, so the period is the cut."""
    parts = ["Sure, ", "I can do that. ", "Anything else?"]
    app, _, _, tts, _ = build_driven(parts)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json(DRIVEN)
        wait_for_driven(app)
        client.post("/test/chat-send?text=help")
        read_until(ws, "audio.end")
    spoken = [text for text, _ in tts.requests]
    assert spoken[0] == "Sure, I can do that."
    # After the first cut the policy is sentence marks only.
    assert spoken[1] == "Anything else?"


def test_first_audio_is_sent_before_the_run_is_over() -> None:
    """The point of the mode: the first clause is spoken while the rest is
    still being decoded, and the second joins the *same* utterance."""
    hub = Hub()
    engine = SteppedRunEngine(
        hub,
        head=["The first sentence is right here. "],
        tail=["And the second one follows. "],
    )
    app, _, _, tts = build(engine=engine, hub=hub)
    add_submit_route(app, engine)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json(DRIVEN)
        wait_for_driven(app)
        client.post("/test/chat-send?text=help")
        first, _ = read_until(ws, "audio.start")
        assert engine.finished is False  # audio is out and the run is not over
        client.post("/test/finish")
        rest, _ = read_until(ws, "audio.end")
    assert types(first).count("audio.start") == 1
    # Contract 10.3: the second clause joins the open utterance; no second pair.
    assert types(rest).count("audio.start") == 0
    assert [text for text, _ in tts.requests] == [
        "The first sentence is right here.",
        "And the second one follows.",
    ]


def test_tts_cancel_mid_driven_stream_is_audio_cancelled_and_no_audio_end() -> None:
    """Contract 10.4 / the Pi's clobber: one terminal, and it is not both."""
    parts = ["A long opening sentence that runs on. "] * 6
    app, _, _, _, _ = build_driven(parts, tts=StubTtsEngine(delay_s=0.01))
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json(DRIVEN)
        wait_for_driven(app)
        client.post("/test/chat-send?text=help")
        read_until(ws, "audio.start")
        ws.send_json({"type": "tts_cancel"})
        messages, _ = read_until(ws, "audio.cancelled")
    assert "audio.end" not in types(messages)


def test_a_driven_socket_attaches_mid_run_and_speaks_the_unspoken_text() -> None:
    """Contract 10.1: "the session's current or next run ... the text that has
    not been spoken yet". The observer is up from the first socket on the
    session, so a socket that attaches after the reply began loses nothing."""
    parts = ["Right away, here is the answer you asked for. ", "That is all of it."]
    app, _, _, tts, _ = build_driven(parts)
    with TestClient(app) as client:
        # A socket on the session, so the run watcher is running; it speaks
        # nothing itself (it is neither driving nor driven).
        with client.websocket_connect("/v1/realtime?session=reachy") as idle:
            assert idle is not None
            client.post("/test/chat-send?text=help")
            with client.websocket_connect("/v1/realtime?session=reachy") as ws:
                ws.send_json(DRIVEN)
                messages, _ = read_until(ws, "audio.end")
    assert types(messages)[0] == "audio.start"
    assert types(messages).count("audio.end") == 1
    spoken = " ".join(text for text, _ in tts.requests)
    assert spoken.startswith("Right away, here is the answer")
    assert "That is all of it." in spoken


def test_a_driven_reply_with_nothing_to_say_still_ends() -> None:
    """Contract 10.4: the Pi is owed exactly one `audio.end` for its one `tts`
    request, so a reply that synthesises to nothing sends a bare one rather
    than leaving the client to time out on its 3 s idle backstop."""
    app, _, _, tts, _ = build_driven(["   ", "\U0001f680"])
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json(DRIVEN)
        wait_for_driven(app)
        client.post("/test/chat-send?text=help")
        messages, _ = read_until(ws, "audio.end")
    assert types(messages) == ["audio.end"]  # no audio.start, no PCM
    assert tts.requests == []


def test_a_v1_tts_with_text_still_works_and_is_still_one_pair_per_clause() -> None:
    """Contract 10.5: absent `driven` is v1, byte for byte."""
    app, _, _, tts, _ = build_driven(["unused"])
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json({"type": "tts", "text": "Playing.", "flush": True})
        first, _ = read_until(ws, "audio.end")
        ws.send_json({"type": "tts", "text": "Done.", "flush": True})
        second, _ = read_until(ws, "audio.end")
    assert types(first)[0] == "audio.start" and types(first)[-1] == "audio.end"
    assert types(second)[0] == "audio.start" and types(second)[-1] == "audio.end"
    assert [text for text, _ in tts.requests] == ["Playing.", "Done."]


def test_a_driven_request_with_no_run_watcher_is_tts_unavailable() -> None:
    """Contract 10.4's last row: no new error code, and it is sticky."""
    app, _, _, tts = build()  # no hub, so no observer
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json(DRIVEN)
        frame = check(ws.receive_json())
        ws.send_json({"type": "tts", "text": "Anything.", "flush": True})
        ws.send_json({"type": "commit"})
        drain(ws, 2)
    assert frame["error"] == "tts_unavailable"
    assert tts.requests == []  # ambiguity 8: sticky and silent afterwards


def test_driven_speech_off_refuses_the_attachment() -> None:
    """The gateway's own switch, so a robot left with the flag on is told."""
    app, config, _, tts, _ = build_driven(["unused"], driven_speech=False)
    assert config.driven_speech is False
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json(DRIVEN)
        frame = check(ws.receive_json())
    assert frame["error"] == "tts_unavailable"
    assert tts.requests == []


def test_the_driven_turn_writes_its_own_ledger_row() -> None:
    """Part A.2's row, with v1.1's `driven` flag and `attach` anchor on it."""
    rows: list = []
    hub = Hub()
    engine = ScriptedRunEngine(hub, parts=["Here is a whole sentence for you. "])
    app, _, _, _ = build(engine=engine, hub=hub, ledger=rows.append)
    add_submit_route(app, engine)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json(DRIVEN)
        wait_for_driven(app)
        client.post("/test/chat-send?text=help")
        read_until(ws, "audio.end")
    row = next(r for r in marks_rows(rows) if r["driven"])
    assert row["drive"] is False
    assert row["anchor"] == "attach"
    assert row["chain"]["attach_to_first_audio_ms"] is not None
    assert row["pcm_bytes"] > 0


def test_the_speech_progress_hook_counts_what_was_emitted_and_spoken() -> None:
    """Part D's `SpeechProgress`: the driven socket is the session's speaker,
    so it is the thing that fills the unspoken-text buffer."""
    from brain.turn.pacing import PROGRESS

    PROGRESS.clear()
    parts = ["One whole sentence here. ", "And a second one after it. "]
    app, _, _, _, _ = build_driven(parts)
    try:
        with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
            ws.send_json(DRIVEN)
            wait_for_driven(app)
            progress = PROGRESS.get("reachy")
            assert progress is not None
            client.post("/test/chat-send?text=help")
            read_until(ws, "audio.end")
            assert progress.emitted_chars == len("".join(parts))
            # Every clause's audio went out, so nothing is owed but the
            # whitespace the cutter strips between clauses (one char each).
            assert progress.unspoken_chars() <= len(parts)
            assert progress.unspoken_seconds() < 1.0
    finally:
        PROGRESS.clear()


def test_the_flush_hook_speaks_the_clause_the_cutter_is_holding() -> None:
    """The other half of the Part D addendum, on the real socket.

    `SpeechProgress.request_flush` is what breaks the deadlock of
    `bench/10/runs/d-paced/BLOCK.md`, and it only works if the socket that is
    speaking has registered it. A reply that stops with no sentence mark -- the
    run is still open, so `_on_terminal` has not flushed -- leaves the cutter
    holding text, and the engine's call is what gets it spoken. The call goes
    through a route because the run engine makes it from the server's own
    loop, which is where the flush spawns its synthesis.
    """
    from brain.turn.pacing import PROGRESS

    PROGRESS.clear()
    hub = Hub()
    engine = SteppedRunEngine(
        hub,
        head=[
            "The opening clause is long enough to be cut here, "
            "and then some more words follow with no mark on the end "
        ],
        tail=["and the rest arrives later. "],
    )
    # A short clause of PCM, so `audio.end` is inside `read_until`'s budget.
    app, _, _, tts = build(engine=engine, hub=hub, tts=StubTtsEngine(ms_per_char=1.0))
    add_submit_route(app, engine)

    @app.post("/test/flush")
    async def _flush() -> dict:  # noqa: ANN202
        progress = PROGRESS.get("reachy")
        return {"flushed": bool(progress is not None and progress.request_flush())}

    try:
        with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
            ws.send_json(DRIVEN)
            session = wait_for_driven(app)
            client.post("/test/chat-send?text=help")
            read_until(ws, "audio.start")
            # The first cut went out; the run is not over, so what follows it
            # is still in the cutter with no sentence mark to release it.
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline and not session._cutter.buffer.strip():
                time.sleep(0.005)
            held = session._cutter.buffer.strip()
            assert held, "the cutter is holding a tail"
            assert client.post("/test/flush").json() == {"flushed": True}
            # TASK 97 C.2, 2026-09-24: WAIT ON BOTH EVENTS, NOT ONE.
            # Draining the cutter and the spawned synthesis reaching the TTS
            # stub are two events on the server's loop, and this loop used to
            # watch only the first. Measured 6 failures in 3,000 runs, every
            # one at `assert held in [...tts.requests]` and never at the empty
            # buffer -- and FLAT against the box: 1 of 499 with the memcpy
            # instrument under 22 GB/s, 3 of 849 at 25 and above, 5 of 1,685
            # with the GPU coasting under 30 W. Task 97 Part C's DRAM-bandwidth
            # mechanism does not explain this one at all; it is a plain
            # wait-on-the-wrong-event race. The 2.0 s budget is unchanged, and
            # a flush that releases nothing still exhausts it and still fails.
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline and (
                    session._cutter.buffer
                    or held not in [text for text, _ in tts.requests]):
                time.sleep(0.005)
            assert session._cutter.buffer == "", "the tail was released"
            assert held in [text for text, _ in tts.requests]
            # A second call has nothing to release and says so.
            assert client.post("/test/flush").json() == {"flushed": False}
            client.post("/test/finish")
            read_until(ws, "audio.end")
    finally:
        PROGRESS.clear()


# --------------------------------------------------------------------------
# 7b. `?speak=0`: submit the turn, leave the speech to the driven socket
# --------------------------------------------------------------------------
#
# Task 10, Parts C.3 / D. `drive=1` arrived as one flag for two things -- this
# socket's `final` becomes the turn, AND this socket speaks the reply -- so a
# measurement harness driving turns with the Pi attached as a driven speaker
# made the gateway synthesise every reply twice on the one `tts-qwen3-vc`
# engine, and every number taken that way was a pessimistic bound rather than
# the deployed path. `speak=0` keeps the submit and drops the speech.


def marks_rows(rows) -> list:
    """The `turn_marks` rows only.

    The gateway's `ledger` sink carries four events on `source='gateway'` --
    `turn_marks`, `tts_trace`, `turn_null_run` and, since task 34 D.2,
    `stt_diarization` (one row per STT session saying whether it got speaker
    diarization). Every reader filters on `json.event`; a helper here that did
    not was reading a `speech_dropped` row's missing `drive` key as a failure.
    """
    return [row for row in list(rows) if row.get("event") == "turn_marks"]


def _wait_for_drive_row(rows, timeout: float = 3.0) -> dict:
    """The driving socket's own `turn_marks` row, once the turn has written it."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for row in marks_rows(rows):
            if row["drive"] and row.get("run_id"):
                return row
        time.sleep(0.005)
    raise AssertionError("the drive socket wrote no turn_marks row for the turn")


def _drive_beside_a_driven_speaker(query: str, parts) -> dict:
    """One turn on the deployed topology with the harness socket on it too.

    A `?drive=1` microphone socket submits the turn and the Pi's per-reply
    driven socket speaks it, both on session `reachy` -- exactly what
    `bench/10/mic_feed.py` puts in front of the robot.
    """
    from brain.turn.pacing import PROGRESS

    PROGRESS.clear()
    rows: list = []
    hub = Hub()
    engine = ScriptedRunEngine(hub, parts=parts)
    app, _, stt, tts = build(engine=engine, hub=hub, ledger=rows.append)
    out: dict = {}
    try:
        with TestClient(app) as client:
            with client.websocket_connect("/v1/realtime" + query) as mic:
                with client.websocket_connect("/v1/realtime") as pi:
                    pi.send_json(check(DRIVEN, direction="in"))
                    wait_for_driven(app)
                    mic.send_bytes(PCM_FRAME)
                    wait_for_stream(stt).final_text = "can you help"
                    mic.send_json({"type": "commit"})
                    out["mic_frames"], _ = read_until(mic, "turn_end")
                    out["pi_frames"], _ = read_until(pi, "audio.end")
                    out["mic_row"] = _wait_for_drive_row(rows)
                    progress = PROGRESS.get("reachy")
                    out["emitted"] = progress.emitted_chars
                    out["spoken"] = progress.spoken_chars
    finally:
        PROGRESS.clear()
    out["driven_row"] = next(row for row in marks_rows(rows) if row["driven"])
    out["synthesised"] = [text for text, _ in tts.requests]
    return out


PARTS = ["Sure, ", "I can take care of that for you. ", "Anything else?"]


def test_a_speak_zero_drive_socket_submits_the_turn_and_speaks_none_of_it() -> None:
    """The whole of the flag: the transcript half of the turn is unchanged and
    not one byte of PCM leaves on this socket."""
    out = _drive_beside_a_driven_speaker("?drive=1&speak=0", PARTS)
    # The contract's transcript frames are untouched.
    assert types(out["mic_frames"])[-2:] == ["final", "turn_end"]
    assert "audio.start" not in types(out["mic_frames"])
    assert "binary" not in types(out["mic_frames"])

    # The record still has the whole submit chain, and stops where the speech
    # would have been (Part A.2's row).
    marks = out["mic_row"]["marks_ms"]
    assert {"commit", "final", "submit", "first_delta"} <= set(marks)
    assert "first_clause" not in marks and "first_audio" not in marks
    assert out["mic_row"]["pcm_bytes"] == 0

    # The Pi spoke the reply, once.
    assert types(out["pi_frames"])[0] == "audio.start"
    assert out["driven_row"]["pcm_bytes"] > 0
    assert len(out["synthesised"]) == len(set(out["synthesised"])), (
        "every clause was synthesised exactly once"
    )
    assert "".join(out["synthesised"]).startswith("Sure, I can take care of that")

    # Part D: the unspoken buffer is the *speaker's*, so it counts the reply
    # once -- the socket that spoke it fed it.
    assert out["emitted"] == len("".join(PARTS))
    assert out["spoken"] > 0


def test_a_drive_socket_still_speaks_the_reply_by_default() -> None:
    """`speak` defaults to 1, so the flag off is the behaviour that shipped:
    the driving socket speaks the reply as well, and with the Pi attached the
    engine is asked for every clause twice. That is what `speak=0` is for."""
    out = _drive_beside_a_driven_speaker("?drive=1", PARTS)
    marks = out["mic_row"]["marks_ms"]
    assert {"first_clause", "first_audio", "last_audio"} <= set(marks)
    assert out["mic_row"]["pcm_bytes"] > 0
    assert len(out["synthesised"]) == 2 * len(set(out["synthesised"]))
    # Still one accounting of one reply: the driven socket's attach took the
    # buffer over from the driving socket, so nothing is counted twice.
    assert out["emitted"] == len("".join(PARTS))


def test_the_session_hook_outlives_the_socket_that_speaks_with_it() -> None:
    """Part D's hook is the session's, not the socket's.

    The Pi opens a socket per reply (contract 2.3), so a hook attached by the
    speaking socket is attached after the run it should pace has started and
    is detached again before the next turn -- which is why `paced` never
    engaged in service. It is attached instead when a socket that will lead to
    speech opens, held while any voice socket on the session is open, reset at
    every turn, and gone when the last one closes (which is how a brain with
    no robot on it still degrades to continuous decode).
    """
    from brain.turn.pacing import PROGRESS

    PROGRESS.clear()
    app, _, _, _, _ = build_driven(PARTS)
    try:
        with TestClient(app) as client:
            with client.websocket_connect("/v1/realtime?session=reachy") as mic:
                assert mic is not None
                # The microphone socket alone: no reply, no driven socket, and
                # the hook is already up for the run engine to find.
                hook = PROGRESS.get("reachy")
                assert hook is not None
                assert hook.unspoken_chars() == 0

                with client.websocket_connect("/v1/realtime?session=reachy") as pi:
                    pi.send_json(DRIVEN)
                    wait_for_driven(app)
                    client.post("/test/chat-send?text=help")
                    read_until(pi, "audio.end")
                    assert hook.emitted_chars == len("".join(PARTS))
                # Turn 1's speaker has hung up. The session's hook has not.
                assert PROGRESS.get("reachy") is hook

                with client.websocket_connect("/v1/realtime?session=reachy") as pi2:
                    pi2.send_json(DRIVEN)
                    wait_for_driven(app)
                    client.post("/test/chat-send?text=again")
                    read_until(pi2, "audio.end")
                    # One turn, one buffer: turn 2 counts turn 2's reply.
                    assert hook.emitted_chars == len("".join(PARTS))
                assert PROGRESS.get("reachy") is hook
            # The last voice socket closed: nothing is attached, so the next
            # turn on this session decodes continuously.
            assert PROGRESS.get("reachy") is None
    finally:
        PROGRESS.clear()



# --------------------------------------------------------------------------
# 8. the schema itself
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
    inbound = (
        p.commit(),
        p.tts("hi"),
        p.tts("hi", False, "emotion:sad:subtle"),
        p.tts_driven(),
        p.tts_cancel(),
    )
    for frame in inbound:
        check(frame, direction="in")
    assert set(p.ERROR_CODES) == {
        "engine_unavailable",
        "tts_unavailable",
        "tts_backend",
        "stream_begin_failed",
    }
    assert p.schema_available()
