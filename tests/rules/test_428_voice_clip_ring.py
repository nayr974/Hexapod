"""BRIEF 428: the last N voice clips are kept.

`docs/tasks/428-the-last-n-voice-clips-are-kept.md`, box gx10-2. The clip the
second pass is sent is written once more, AFTER the request, as a 16 kHz mono
16-bit WAV into `BRAIN_VOICE_CLIP_DIR`; the ring is bounded by
`BRAIN_VOICE_CLIP_MAX_N` and `BRAIN_VOICE_CLIP_MAX_MB`, oldest first; the
`turn_marks` row carries `clip_path`; `/health.gateway.clip_ring` reports it.

The brief's six tests, plus the surface. Every directory is under `tmp_path`;
the PCM is generated here and is never played. Nothing opens a socket, calls a
model or reads a store; the `_post` double stands in for the engine. The
imports of the new names are inside the tests so each test fails on its own
against the code before this landing rather than the file failing to collect.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import threading
import time
import wave
from pathlib import Path
from typing import Any

import pytest
from brain.gateway_voice import second_pass as sp
from brain.gateway_voice.config import VoiceConfig
from brain.gateway_voice.session import VoiceSession

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO_ROOT = Path(__file__).resolve().parents[2]
LIVE = "reachy"
SPOKEN = "turn the lights down a bit"
SECOND = "Turn the lights down a bit."


def _speech(seconds: float, level: int = 1200) -> bytes:
    """A square wave as PCM16 -- bytes for the file, never sound in a room."""
    n = int(seconds * sp.SAMPLE_RATE)
    hi, lo = level.to_bytes(2, "little", signed=True), (-level).to_bytes(
        2, "little", signed=True)
    return b"".join(hi if (i // 40) % 2 else lo for i in range(n))


def _ring():
    from brain.gateway_voice import clip_ring
    return clip_ring


def _clip_key() -> str:
    from brain.row_keys import MARKS_CLIP_PATH
    return MARKS_CLIP_PATH


@pytest.fixture(autouse=True)
def _fresh_ring():
    with contextlib.suppress(ImportError):
        _ring().CLIP_RING.reset()
    yield
    with contextlib.suppress(ImportError):
        _ring().CLIP_RING.reset()


def _config(clip_dir: Path | None, **extra: str) -> VoiceConfig:
    env = {"BRAIN_VOICE_SECOND_PASS": "1",
           "BRAIN_VOICE_SECOND_PASS_DEADLINE_MS": "1000", **extra}
    if clip_dir is not None:
        env["BRAIN_VOICE_CLIP_DIR"] = str(clip_dir)
    return VoiceConfig.from_env(env)


def _session(config: VoiceConfig, rows: list, *, session_id: str = LIVE,
             **kw: Any) -> VoiceSession:
    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    s = VoiceSession(send_json=_json, send_bytes=_bytes, config=config,
                     stt_engine=None, tts_engine=None, ledger=rows.append,
                     session_id=session_id, drive=True, **kw)

    async def _submit(text, **kw):
        s.submitted.append(text)

    s.submitted = []  # type: ignore[attr-defined]
    s.submit_turn = _submit  # type: ignore[assignment]
    return s


@contextlib.contextmanager
def _engine(order: list[str] | None = None, *, answer: str = SECOND):
    """`transcribe` with the HTTP leg doubled; `test_303`'s `_engine`."""
    def post(url, pcm, key, timeout, model, contexts):
        if order is not None:
            order.append("post")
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


async def _one_turn(s: VoiceSession, pcm: bytes, text: str = SPOKEN) -> str:
    """One of his turns through the production entry point, then its row."""
    s._second_pass_audio.add(pcm)
    for _ in range(20):
        s._second_pass_audio.note_vad(0.97)
    s.marks["final"] = asyncio.get_running_loop().time()
    await s._emit_final(text, "pause", False)
    pending = [t for t in list(s._tasks) if not t.done()]
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
    s._finish_turn("final")
    return s.submitted[-1] if s.submitted else ""


def _marks(rows: list) -> list[dict]:
    return [r for r in rows if r.get("event") == "turn_marks"]


# =========================================================================
# 1. UNSET MEANS NOTHING IS WRITTEN
# =========================================================================


def test_an_unset_clip_dir_writes_nothing(tmp_path, monkeypatch):
    """The default is off: no dir knob, no file anywhere, and the row says so.

    Run from inside `tmp_path`, so a writer that fell back to a relative or
    default directory would leave its file here and fail the emptiness check.
    """
    monkeypatch.chdir(tmp_path)
    cfg = _config(None)
    assert cfg.clip_dir == ""
    rows: list = []
    s = _session(cfg, rows, live_session_id=LIVE)
    with _engine():
        said = asyncio.run(_one_turn(s, _speech(1.2)))
    assert said == SECOND
    assert sorted(tmp_path.rglob("*")) == []
    (row,) = _marks(rows)
    key = _clip_key()
    assert key in row and row[key] is None
    assert _ring().CLIP_RING.writes == 0


# =========================================================================
# 2. A VOICE CLIP IS WRITTEN, AND NAMED FROM ITS ROW
# =========================================================================


def test_a_voice_clip_is_written_and_named_from_its_row(tmp_path):
    clips = tmp_path / "voice-clips"
    pcm = _speech(1.5)
    rows: list = []
    s = _session(_config(clips), rows, live_session_id=LIVE)
    before = time.time()
    with _engine():
        asyncio.run(_one_turn(s, pcm))
    after = time.time()
    (row,) = _marks(rows)
    path = Path(row[_clip_key()])
    assert path.parent == clips
    assert path.is_file()
    #: `<turn_started_utc>_<session_id>.wav`, the session being the row's own.
    stamp, _, rest = path.name.partition("_")
    assert rest == f"{row['session_id']}.wav"
    assert _ring().CLIP_NAME_RE.match(path.name)
    #: BRIEF 437: the stamp is the clip's first frame's arrival on the box's
    #: clock (the frame is added inside this call), and the row carries the
    #: same instant -- no longer the take time less the clip's length.
    started = _ring().parse_stamp(stamp)
    assert before - 0.01 <= started <= after + 0.01
    assert row["turn_started_utc"] == _ring().iso_utc(started)
    #: The same bytes, as 16 kHz mono 16-bit -- the second pass's own `_wav`.
    with wave.open(str(path), "rb") as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
        assert w.readframes(w.getnframes()) == pcm
    assert path.read_bytes() == sp._wav(pcm)
    assert row["second_pass_clip_s"] == pytest.approx(1.5, abs=0.01)


# =========================================================================
# 3. A WEB OR BENCH SESSION WRITES NOTHING
# =========================================================================


def test_a_bench_session_writes_nothing(tmp_path):
    clips = tmp_path / "voice-clips"
    rows: list = []
    s = _session(_config(clips), rows, session_id="bench-428",
                 live_session_id=LIVE)
    with _engine():
        assert asyncio.run(_one_turn(s, _speech(1.0))) == SECOND
    assert not clips.exists() or sorted(clips.iterdir()) == []
    (row,) = _marks(rows)
    assert row[_clip_key()] is None


def test_a_web_source_writes_nothing(tmp_path):
    """The writer's own gate: `source='voice'` on the live session, nothing else."""
    clips = tmp_path / "voice-clips"
    ring = _ring().ClipRing()
    common = dict(clip_dir=str(clips), session_id=LIVE, live_session_id=LIVE,
                  started_wall=time.time(), max_n=200, max_mb=500.0)
    assert ring.keep(_speech(0.5), source="web", **common) is None
    assert ring.keep(_speech(0.5), source="bench", **common) is None
    #: and a live session the server did not name is not a live session.
    assert ring.keep(_speech(0.5), source="voice",
                     **{**common, "live_session_id": None}) is None
    assert not clips.exists()
    assert ring.writes == 0
    #: The control: the same call as `voice` writes.
    assert ring.keep(_speech(0.5), source="voice", **common) is not None


def test_the_server_names_the_live_session_to_the_socket():
    """`?session=bench-x` must reach the gate as a non-live session."""
    src = (REPO_ROOT / "brain/src/brain/gateway_voice/server.py").read_text()
    assert "live_session_id=default_session_id" in src


# =========================================================================
# 4. THE RING DROPS THE OLDEST AT N+1 AND AT THE BYTE BOUND
# =========================================================================


def _keep(ring, clips: Path, i: int, pcm: bytes, **bounds) -> str | None:
    return ring.keep(pcm, clip_dir=str(clips), session_id=LIVE, source="voice",
                     live_session_id=LIVE,
                     started_wall=time.time() + 7.0 * i, **bounds)


def test_the_ring_drops_the_oldest_at_n_plus_one(tmp_path):
    clips = tmp_path / "voice-clips"
    clips.mkdir()
    foreign = clips / "notes.wav"
    foreign.write_bytes(b"not the ring's")
    ring = _ring().ClipRing()
    n = 4
    paths = [_keep(ring, clips, i, _speech(0.2), max_n=n, max_mb=500.0)
             for i in range(n)]
    assert all(paths)
    assert ring.count == n
    newest = _keep(ring, clips, n, _speech(0.2), max_n=n, max_mb=500.0)
    kept = sorted(p.name for p in clips.iterdir()
                  if _ring().CLIP_NAME_RE.match(p.name))
    assert kept == sorted(Path(p).name for p in paths[1:] + [newest])
    assert not Path(paths[0]).exists()
    assert ring.count == n
    #: Only the ring's own files are ever removed.
    assert foreign.exists()


def test_the_ring_drops_the_oldest_at_the_byte_bound(tmp_path):
    clips = tmp_path / "voice-clips"
    ring = _ring().ClipRing()
    pcm = _speech(1.0)                      # 32,044 bytes as a WAV
    size = len(sp._wav(pcm))
    max_mb = (2.5 * size) / 1_000_000       # room for two, not three
    paths = [_keep(ring, clips, i, pcm, max_n=200, max_mb=max_mb)
             for i in range(3)]
    assert all(paths)
    assert not Path(paths[0]).exists()
    assert Path(paths[1]).exists() and Path(paths[2]).exists()
    assert ring.count == 2
    assert ring.bytes == 2 * size <= max_mb * 1_000_000


# =========================================================================
# 5. THE WRITE FOLLOWS THE REQUEST
# =========================================================================


def test_the_write_follows_the_request_and_the_turn_does_not_wait(tmp_path, monkeypatch):
    """The order is `post` then `write`, and the turn is out while the write
    is still blocked -- so the writer adds nothing to the turn's latency."""
    ring_mod = _ring()
    order: list[str] = []
    release = threading.Event()
    real_write = ring_mod._write_wav

    def write(path, pcm):
        order.append("write")
        assert release.wait(5.0)
        return real_write(path, pcm)

    monkeypatch.setattr(ring_mod, "_write_wav", write)
    clips = tmp_path / "voice-clips"
    rows: list = []
    s = _session(_config(clips), rows, live_session_id=LIVE)

    async def drive() -> str:
        s._second_pass_audio.add(_speech(1.0))
        for _ in range(20):
            s._second_pass_audio.note_vad(0.97)
        text = await s._maybe_second_pass(SPOKEN)
        #: The turn's text is in hand and the writer has not finished.
        for _ in range(50):
            if order[-1:] == ["write"]:
                break
            await asyncio.sleep(0.01)
        assert order == ["post", "write"]
        assert not any(clips.glob("*.wav"))
        release.set()
        await asyncio.gather(*list(s._tasks), return_exceptions=True)
        return text

    with _engine(order):
        assert asyncio.run(drive()) == SECOND
    assert len(list(clips.glob("*.wav"))) == 1


# =========================================================================
# 6. A FAILING WRITER LEAVES THE TURN'S TEXT UNCHANGED
# =========================================================================


@pytest.mark.parametrize("how", ["unwritable_dir", "disk_full"])
def test_a_failing_writer_leaves_the_turn_s_text_unchanged(tmp_path, monkeypatch,
                                                           caplog, how):
    ring_mod = _ring()
    clips = tmp_path / "voice-clips"
    if how == "unwritable_dir":
        clips.write_bytes(b"a file where the directory should be")
    else:
        def full(path, pcm):
            raise OSError(28, "No space left on device")
        monkeypatch.setattr(ring_mod, "_write_wav", full)
    rows: list = []
    s = _session(_config(clips), rows, live_session_id=LIVE)
    caplog.set_level(logging.INFO)
    with _engine():
        said = asyncio.run(_one_turn(s, _speech(1.0)))
    assert said == SECOND
    (row,) = _marks(rows)
    assert row[_clip_key()] is None
    assert row["stt_source"] == sp.SOURCE_SECOND_PASS
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING
                and r.name == ring_mod.log.name]
    assert len(warnings) == 1, [r.getMessage() for r in warnings]
    assert ring_mod.CLIP_RING.failures == 1
    assert not any(tmp_path.rglob("*.wav"))
    assert not any(tmp_path.rglob("*.part"))


# =========================================================================
# THE SURFACE: /health.gateway.clip_ring and the knobs
# =========================================================================


def test_health_gateway_clip_ring_reports_the_knobs_and_the_ring(tmp_path):
    from brain.app import Brain, Config
    from brain.row_keys import TURN_MARKS_WRITES

    assert _clip_key() in TURN_MARKS_WRITES
    clips = tmp_path / "voice-clips"
    cfg = _config(clips, BRAIN_VOICE_CLIP_MAX_N="12", BRAIN_VOICE_CLIP_MAX_MB="3.5")
    assert (cfg.clip_max_n, cfg.clip_max_mb) == (12, 3.5)
    off = VoiceConfig.from_env({})
    assert (off.clip_dir, off.clip_max_n, off.clip_max_mb) == ("", 200, 500.0)

    gateway = Brain(Config(voice=cfg)).health()["gateway"]
    assert "offline_lines" in gateway
    ring = gateway["clip_ring"]
    assert ring["dir"] == str(clips)
    assert ring["enabled"] is True
    assert (ring["max_n"], ring["max_mb"]) == (12, 3.5)
    assert ring["count"] is None and ring["last_write"] is None

    _keep(_ring().CLIP_RING, clips, 0, _speech(0.5), max_n=12, max_mb=3.5)
    ring = Brain(Config(voice=cfg)).health()["gateway"]["clip_ring"]
    assert ring["count"] == 1
    assert ring["bytes"] == len(sp._wav(_speech(0.5)))
    assert ring["last_write"].endswith("Z")

    ring = Brain(Config(voice=off)).health()["gateway"]["clip_ring"]
    assert ring["dir"] is None and ring["enabled"] is False
