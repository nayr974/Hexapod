"""BRIEF 437: a clip carries its turn's start and every kept clip has a path.

`docs/tasks/437-a-clip-carries-its-turns-start.md`, box gx10-2. 428 named a
clip from the take time less the clip's length, a derived stamp; and a capture
with no recognised speech wrote its `turn_marks` row before the ring's write
landed, so the row said `clip_path=None` beside a file that existed.

The brief's three tests. Every directory is under `tmp_path`; the PCM is
generated here and never played; the `_post` double stands in for the engine.
New names are imported inside the tests so each fails on its own against the
code before this landing.
"""

from __future__ import annotations

import asyncio
import contextlib
import types
from pathlib import Path
from typing import Any

from brain.gateway_voice import clip_ring
from brain.gateway_voice import second_pass as sp
from brain.gateway_voice.config import VoiceConfig
from brain.gateway_voice.session import VoiceSession
from brain.row_keys import MARKS_CLIP_PATH

from tests.rules.live_state import no_live_state_dir  # noqa: F401

LIVE = "reachy"


def _speech(seconds: float, level: int = 1200) -> bytes:
    """A square wave as PCM16 -- bytes for the file, never sound in a room."""
    n = int(seconds * sp.SAMPLE_RATE)
    hi, lo = level.to_bytes(2, "little", signed=True), (-level).to_bytes(
        2, "little", signed=True)
    return b"".join(hi if (i // 40) % 2 else lo for i in range(n))


@contextlib.contextmanager
def _fresh_ring():
    clip_ring.CLIP_RING.reset()
    try:
        yield clip_ring.CLIP_RING
    finally:
        clip_ring.CLIP_RING.reset()


def _session(clips: Path, rows: list, *, drive: bool = True) -> VoiceSession:
    cfg = VoiceConfig.from_env({"BRAIN_VOICE_SECOND_PASS": "1",
                                "BRAIN_VOICE_SECOND_PASS_DEADLINE_MS": "1000",
                                "BRAIN_VOICE_CLIP_DIR": str(clips)})

    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    s = VoiceSession(send_json=_json, send_bytes=_bytes, config=cfg,
                     stt_engine=None, tts_engine=None, ledger=rows.append,
                     session_id=LIVE, live_session_id=LIVE, drive=drive)

    async def _submit(text, **kw):
        s.submitted.append(text)

    s.submitted = []  # type: ignore[attr-defined]
    s.submit_turn = _submit  # type: ignore[assignment]
    return s


@contextlib.contextmanager
def _engine(answer: str):
    def post(url, pcm, key, timeout, model, contexts):
        return answer

    real = sp.transcribe

    async def wrapped(pcm, streaming_text, **kw):
        kw["post"] = post
        return await real(pcm, streaming_text, **kw)

    sp.transcribe = wrapped
    try:
        yield
    finally:
        sp.transcribe = real


def _add_at(buf: Any, pcm: bytes, wall: float, monkeypatch) -> None:
    """One mic frame arriving at `wall` on the box's clock."""
    clock = types.SimpleNamespace(**{k: getattr(sp.time, k) for k in dir(sp.time)
                                     if not k.startswith("_")})
    clock.time = lambda: wall
    with monkeypatch.context() as m:
        m.setattr(sp, "time", clock)
        buf.add(pcm)


async def _final(s: VoiceSession, rows: list, text: str, peak: float) -> None:
    for _ in range(20):
        s._second_pass_audio.note_vad(peak)
    s.marks["final"] = asyncio.get_running_loop().time()
    await s._emit_final(text, "pause", False)
    pending = [t for t in list(s._tasks) if not t.done()]
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
    if not _marks(rows):
        s._finish_turn("final")


def _marks(rows: list) -> list[dict]:
    return [r for r in rows if r.get("event") == "turn_marks"]


# =========================================================================
# 1. A TAKE WHOSE FIRST FRAME ARRIVES AT T NAMES ITS CLIP T
# =========================================================================


def test_a_take_whose_first_frame_arrives_at_t_names_its_clip_t(tmp_path, monkeypatch):
    """T is 40 s before the take, the clip 1.5 s long: take-end minus length
    would be ~38.5 s off, so only the first frame's own arrival passes."""
    import time

    clips = tmp_path / "voice-clips"
    rows: list = []
    with _fresh_ring():
        s = _session(clips, rows)
        t0 = round(time.time() - 40.0, 3)
        _add_at(s._second_pass_audio, _speech(0.5), t0, monkeypatch)
        _add_at(s._second_pass_audio, _speech(1.0), t0 + 0.5, monkeypatch)
        with _engine("Turn the lights down a bit."):
            asyncio.run(_final(s, rows, "turn the lights down a bit", 0.97))
    (row,) = _marks(rows)
    path = Path(row[MARKS_CLIP_PATH])
    assert path.is_file()
    assert path.name == clip_ring.clip_name(t0, LIVE)
    assert abs(clip_ring.parse_stamp(path.name.partition("_")[0]) - t0) < 0.002
    #: The row carries the same instant, ISO UTC.
    from brain.row_keys import MARKS_TURN_STARTED_UTC

    assert row[MARKS_TURN_STARTED_UTC] == clip_ring.iso_utc(t0)


# =========================================================================
# 2. A NO-SPEECH CAPTURE LEAVES A ROW WHOSE clip_path IS THE KEPT FILE
# =========================================================================


def test_a_no_speech_capture_leaves_a_row_whose_clip_path_is_the_kept_file(tmp_path):
    clips = tmp_path / "voice-clips"
    rows: list = []
    with _fresh_ring() as ring:
        s = _session(clips, rows)
        s._second_pass_audio.add(_speech(1.2, level=30))
        with _engine("Thank you."):
            asyncio.run(_final(s, rows, "", 0.05))
        kept = sorted(p for p in clips.iterdir() if clip_ring.CLIP_NAME_RE.match(p.name))
        (row,) = _marks(rows)
        assert s.submitted == []
        assert row["second_pass_reason"] == sp.REASON_NO_SPEECH
        assert row["transcript_chars"] == 0
        assert len(kept) == 1
        assert row[MARKS_CLIP_PATH] == str(kept[0])
        health = ring.health(s.config)
        assert health["kept_no_speech"] == 1
        assert health["writes"] == 1


def test_a_drive_0_socket_s_row_names_its_kept_file(tmp_path):
    """The deployed microphone is `drive=0` and takes the same early branch."""
    clips = tmp_path / "voice-clips"
    rows: list = []
    with _fresh_ring():
        s = _session(clips, rows, drive=False)
        s._second_pass_audio.add(_speech(1.2))
        with _engine("Turn the lights down a bit."):
            asyncio.run(_final(s, rows, "turn the lights down a bit", 0.97))
        kept = sorted(p for p in clips.iterdir() if clip_ring.CLIP_NAME_RE.match(p.name))
        (row,) = _marks(rows)
        assert len(kept) == 1
        assert row[MARKS_CLIP_PATH] == str(kept[0])


# =========================================================================
# 3. /health.gateway.clip_ring HELD EQUAL TO ITS DECLARED KEYS
# =========================================================================


def test_health_gateway_clip_ring_keys_equal_the_declared_set(tmp_path):
    from brain.app import Brain, Config
    from brain.row_keys import HEALTH_GATEWAY_CLIP_RING_KEYS, HEALTH_WRITES

    assert "gateway" in HEALTH_WRITES
    assert {"writes", "kept_no_speech"} <= HEALTH_GATEWAY_CLIP_RING_KEYS
    cfg = VoiceConfig.from_env({"BRAIN_VOICE_CLIP_DIR": str(tmp_path / "c")})
    with _fresh_ring():
        block = Brain(Config(voice=cfg)).health()["gateway"]["clip_ring"]
    assert set(block) == HEALTH_GATEWAY_CLIP_RING_KEYS
    assert block["kept_no_speech"] == 0
