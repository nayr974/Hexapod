"""710b: the second listen is the English-only model.

Ryan, 2026-11-30: "Swap the second listen for the english-only version. We
can do it on the real robot and I can make a judgement." The swap is the
second-listen unit's model path, `nvidia/parakeet-tdt-0.6b-v3` to
`nvidia/parakeet-tdt-0.6b-v2`, in the same binary and quantisation. The
server ignores the request's `model` field, so the gateway reads the id its
server answers at `/v1/models` and sends and records THAT: the rows across
the swap then say which model wrote them, and nothing pins a string.

The answers below are real: the two `/v1/models` payloads and the texts are
bench 710b's, on the onset ring's clips (`bench/710b/`). Nothing here opens a
socket, calls a model or reads the live store.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
import urllib.error
from typing import Any

import pytest
from brain.gateway_voice import second_pass as sp
from brain.gateway_voice.config import VoiceConfig
from brain.gateway_voice.session import VoiceSession
from brain.row_keys import MARKS_SECOND_PASS_MODEL, MARKS_STT_SOURCE

from tests.rules.live_state import no_live_state_dir  # noqa: F401

#: `GET /v1/models` on the two bench servers, verbatim (bench 710b).
V2_PAYLOAD = {"data": [{"capability": "transcription", "device": "cuda:0",
                        "id": "parakeet-tdt-0.6b-v2.q8_0", "object": "model",
                        "owned_by": "local"}], "object": "list"}
V3_PAYLOAD = {"data": [{"capability": "transcription", "device": "cuda:0",
                        "id": "parakeet-tdt-0.6b-v3.oss-align.q8_0",
                        "object": "model", "owned_by": "local"}],
              "object": "list"}
V2_ID = "parakeet-tdt-0.6b-v2.q8_0"
V3_ID = "parakeet-tdt-0.6b-v3.oss-align.q8_0"
URL = "http://192.168.88.3:18804/v1/audio/transcriptions"

#: Three of 710's Cyrillic answers the ring still held (2026-11-30
#: 07:36Z): (first listen, v3 as stored, v2 on the same clip).
RING = [
    ("Richie", "Витя.", "Reachy."),
    ("Reggie.", "Причи.", "Reach here."),
    ("Richie", "Включи.", "Richie."),
]


def _run(coro):
    return asyncio.run(coro)


def _pcm(seconds: float = 1.0) -> bytes:
    return b"\x01\x00" * int(seconds * sp.SAMPLE_RATE)


class _Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


class _Reader:
    """A `_read_served_id` double with production's signature."""

    def __init__(self, *ids: str | Exception) -> None:
        self.ids = list(ids)
        self.calls: list[tuple[str, str | None, float]] = []

    def __call__(self, url, key, timeout_s):
        self.calls.append((url, key, timeout_s))
        nxt = self.ids.pop(0) if len(self.ids) > 1 else self.ids[0]
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


def _served(reader, clock=None) -> sp.ServedModel:
    s = sp.ServedModel(read=reader, clock=clock or _Clock(),
                       spawn=lambda fn: fn())
    s.enable("k")
    return s


def _post(answer: str, sent: list[str] | None = None):
    def post(url, pcm, key, timeout, model, contexts):
        if sent is not None:
            sent.append(model)
        return answer
    return post


# =========================================================================
# 1. THE GATEWAY TAKES THE SECOND LISTEN'S ID FROM THE SERVER
# =========================================================================


def test_the_models_route_is_the_transcription_server_s():
    assert sp.models_url(URL) == "http://192.168.88.3:18804/v1/models"
    assert sp.models_url("http://127.0.0.1:18914/v1/audio/transcriptions?x=1") \
        == "http://127.0.0.1:18914/v1/models"


def test_the_id_is_data_0_id_of_the_answer():
    assert sp.served_id_from_payload(V2_PAYLOAD) == V2_ID
    assert sp.served_id_from_payload(V3_PAYLOAD) == V3_ID
    for empty in ({}, {"data": []}, {"data": [{"id": ""}]}, [], None):
        assert sp.served_id_from_payload(empty) is None


def test_the_gateway_sends_and_records_the_id_the_server_answers():
    reader = _Reader(V2_ID)
    served = _served(reader)
    sent: list[str] = []
    res = _run(sp.transcribe(_pcm(), "Richie", url=URL, peak_prob=0.96,
                             served=served, post=_post("Reachy.", sent)))
    assert reader.calls == [(URL, "k", sp.SERVED_MODEL_READ_TIMEOUT_S)]
    assert sent == [V2_ID]
    assert res.model == V2_ID


def test_a_swap_is_read_and_not_pinned():
    """v3 before the unit's restart, v2 after: the id follows the server."""
    clock = _Clock()
    served = _served(_Reader(V3_ID, V2_ID), clock)
    first = _run(sp.transcribe(_pcm(), "hello", url=URL, peak_prob=0.96,
                               served=served, post=_post("Hello.")))
    assert first.model == V3_ID
    clock.t += sp.SERVED_MODEL_TTL_S
    second = _run(sp.transcribe(_pcm(), "hello", url=URL, peak_prob=0.96,
                                served=served, post=_post("Hello.")))
    assert second.model == V2_ID


def test_a_request_that_reached_no_server_reads_again_at_once():
    """A unit restart is an unreachable server; the next turn reads the id."""
    clock = _Clock()
    reader = _Reader(V3_ID, V2_ID)
    served = _served(reader, clock)
    _run(sp.transcribe(_pcm(), "hello", url=URL, peak_prob=0.96,
                       served=served, post=_post("Hello.")))

    def refused(url, pcm, key, timeout, model, contexts):
        raise urllib.error.URLError(ConnectionRefusedError())

    down = _run(sp.transcribe(_pcm(), "hello", url=URL, peak_prob=0.96,
                              served=served, post=refused))
    assert down.source == sp.SOURCE_ERROR
    back = _run(sp.transcribe(_pcm(), "hello", url=URL, peak_prob=0.96,
                              served=served, post=_post("Hello.")))
    assert back.model == V2_ID
    assert len(reader.calls) == 2


def test_a_failed_read_keeps_the_id_and_falls_back_before_any():
    clock = _Clock()
    served = _served(_Reader(OSError("down")), clock)
    assert served.model_for(URL, sp.MODEL) == sp.MODEL
    served = _served(_Reader(V2_ID, OSError("down")), clock)
    assert served.model_for(URL, sp.MODEL) == V2_ID
    clock.t += sp.SERVED_MODEL_TTL_S
    assert served.model_for(URL, sp.MODEL) == V2_ID


def test_disabled_it_reads_nothing_and_sends_the_configured_model():
    """A test, a bench or a brain with the second pass off sends the old bytes."""
    reader = _Reader(V2_ID)
    served = sp.ServedModel(read=reader, spawn=lambda fn: fn())
    sent: list[str] = []
    res = _run(sp.transcribe(_pcm(), "hello", url=URL, peak_prob=0.96,
                             served=served, post=_post("Hello.", sent)))
    assert reader.calls == []
    assert sent == [sp.MODEL] and res.model == sp.MODEL
    assert served.snapshot() == {sp.SERVED_HEALTH_KEY: None}


def test_the_mounted_gateway_enables_the_read_and_health_names_the_id(monkeypatch):
    from brain.app import Brain, Config

    reader = _Reader(V2_ID)
    served = sp.ServedModel(read=reader, spawn=lambda fn: fn())
    monkeypatch.setattr(sp, "SERVED_MODEL", served)
    import brain.app as app_mod
    monkeypatch.setattr(app_mod, "SECOND_PASS_SERVED", served)
    voice = VoiceConfig.from_env({"BRAIN_VOICE_SECOND_PASS": "1",
                                  "BRAIN_VOICE_SECOND_PASS_URL": URL})
    from pathlib import Path
    repo = Path(__file__).resolve().parents[2]
    brain = Brain(Config(prompts_root=str(repo / "prompts"),
                         tier_a_url="http://127.0.0.1:9", voice=voice))
    import brain.gateway_voice as gv

    class _Writer:
        def start(self) -> None:
            return None

        def snapshot(self) -> dict[str, Any]:
            return {}

    #: The mount's two side effects that are not this brief's: the onset
    #: file and the route table. Neither contacts a server.
    monkeypatch.setattr(app_mod, "onset_writer", lambda: _Writer())
    monkeypatch.setattr(gv, "mount_voice", lambda *a, **k: None)
    brain._mount_voice()
    assert served.enabled
    assert reader.calls == []  # enabling contacts nothing
    assert served.model_for(URL, sp.MODEL) == V2_ID  # the first read
    assert reader.calls[0][0] == URL
    assert brain.health()["voice"][sp.SERVED_HEALTH_KEY] == V2_ID


# =========================================================================
# 2. A v2 ANSWER IS USED AS v3'S WAS; 710'S GUARD STILL REFUSES
# =========================================================================


@pytest.mark.parametrize(("first", "v3", "v2"), RING)
def test_a_v2_answer_is_used_as_v3_s_was(first, v3, v2):
    res = _run(sp.transcribe(_pcm(), first, url=URL, peak_prob=0.96,
                             served=_served(_Reader(V2_ID)), post=_post(v2)))
    assert res.source == sp.SOURCE_SECOND_PASS
    assert res.text == v2
    assert res.model == V2_ID
    assert res.differs == (v2.strip().lower() != first.strip().lower())


@pytest.mark.parametrize(("first", "v3", "v2"), RING)
def test_the_non_latin_guard_still_refuses_under_v2(first, v3, v2):
    res = _run(sp.transcribe(_pcm(), first, url=URL, peak_prob=0.96,
                             served=_served(_Reader(V2_ID)), post=_post(v3)))
    assert res.source == sp.SOURCE_NOT_LATIN
    assert res.reason == sp.REASON_NOT_LATIN
    assert res.text == first
    assert res.model == V2_ID


def _session() -> VoiceSession:
    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    cfg = VoiceConfig.from_env({
        "BRAIN_VOICE_SECOND_PASS": "1",
        "BRAIN_VOICE_SECOND_PASS_URL": URL,
        "BRAIN_VOICE_SECOND_PASS_DEADLINE_MS": "1000",
    })
    return VoiceSession(send_json=_json, send_bytes=_bytes, config=cfg,
                        stt_engine=None, tts_engine=None,
                        ledger=_ROWS.append, drive=True)


_ROWS: list[dict[str, Any]] = []


@contextlib.contextmanager
def _engine(answer: str):
    real = sp.transcribe

    async def wrapped(pcm, streaming_text, **kw):
        kw["post"] = _post(answer)
        return await real(pcm, streaming_text, **kw)

    sp.transcribe = wrapped
    try:
        yield
    finally:
        sp.transcribe = real


def test_through_the_gateway_the_turn_takes_v2_and_the_row_names_it(monkeypatch):
    monkeypatch.setattr(sp, "SERVED_MODEL", _served(_Reader(V2_ID)))
    _ROWS.clear()
    s = _session()
    submitted: list[str] = []

    async def _submit(text, **kw):
        submitted.append(text)

    s.submit_turn = _submit  # type: ignore[assignment]
    s._second_pass_audio.add(_pcm(1.4))
    for _ in range(50):
        s._second_pass_audio.note_vad(0.96)
    s.marks["final"] = time.monotonic()
    with _engine("Reachy."):
        _run(s._emit_final("Richie", "pause", False))
    assert submitted == ["Reachy."]
    s._finish_turn("final")
    marks = [r for r in _ROWS if r.get("event") == "turn_marks"]
    assert len(marks) == 1
    assert marks[0][MARKS_STT_SOURCE] == sp.SOURCE_SECOND_PASS
    assert marks[0][MARKS_SECOND_PASS_MODEL] == V2_ID
