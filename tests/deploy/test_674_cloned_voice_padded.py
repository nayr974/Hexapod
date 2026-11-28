"""674b: a cloned voice's reference is stored with 0.3 s of digital silence after it.

Results 674: the clone prompt is built from the stored clip as it is, and a
clip that ends on speech makes the talker open every reply on ~500 ms of
silence (it finishes the reference first). The same 0.3 s pad that takes the
robot's own voice to a ~45 ms onset is applied when a clone is registered, so
the prompt the engine builds lazily from that clip carries it too.
"""

from __future__ import annotations

import hashlib
import io
import json
import struct
import wave

from tests.deploy.tts_server import clip, load_voice_store


def frames_of(data: bytes) -> tuple[tuple[int, int, int], bytes]:
    with wave.open(io.BytesIO(data)) as w:
        return (w.getnchannels(), w.getsampwidth(), w.getframerate()), w.readframes(w.getnframes())


def stereo_16k(seconds: float) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x01\x00\x02\x00" * int(16000 * seconds))
    return buf.getvalue()


def float_wav() -> bytes:
    """IEEE-float WAVE (format 3): RIFF/WAVE by its bytes, unreadable by `wave`."""
    data = struct.pack("<4f", 0.1, -0.1, 0.2, -0.2) * 100
    fmt = struct.pack("<HHIIHH", 3, 1, 24000, 24000 * 4, 4, 32)
    return (b"RIFF" + struct.pack("<I", 4 + 8 + len(fmt) + 8 + len(data)) + b"WAVE"
            + b"fmt " + struct.pack("<I", len(fmt)) + fmt
            + b"data" + struct.pack("<I", len(data)) + data)


def stored(root, voice: str) -> bytes:
    entry = json.loads((root / "voices.json").read_text())[voice]
    return (root / entry["ref_audio"].rsplit("/", 1)[-1]).read_bytes()


def test_the_default_pad_is_three_tenths_of_a_second() -> None:
    assert load_voice_store().PAD_S == 0.3


def test_a_clone_is_stored_with_the_pad_after_its_own_frames(tmp_path) -> None:
    store = load_voice_store()
    audio = clip(0.5, 3)
    out = store.register(tmp_path, "sam", "words", audio)
    params, frames = frames_of(stored(tmp_path, "sam"))
    _, original = frames_of(audio)
    assert params == (1, 2, 24000)
    assert frames == original + b"\0" * (2 * 7200)
    assert out["pad_ms"] == 300
    # the name still carries the UPLOAD's hash, so the same upload names the same files
    stem = json.loads((tmp_path / "voices.json").read_text())["sam"]["ref_audio"]
    assert hashlib.sha256(audio).hexdigest()[:8] in stem
    assert out["bytes"] == len(audio)


def test_the_pad_follows_the_clip_s_own_rate_and_channels(tmp_path) -> None:
    store = load_voice_store()
    audio = stereo_16k(0.25)
    store.register(tmp_path, "sam", "words", audio)
    params, frames = frames_of(stored(tmp_path, "sam"))
    _, original = frames_of(audio)
    assert params == (2, 2, 16000)
    assert frames == original + b"\0" * (4 * 4800)


def test_a_clip_wave_cannot_read_is_stored_as_uploaded(tmp_path) -> None:
    store = load_voice_store()
    audio = float_wav()
    out = store.register(tmp_path, "sam", "words", audio)
    assert stored(tmp_path, "sam") == audio
    assert out["pad_ms"] == 0


def test_the_switch_off_stores_the_clip_unchanged(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("TTS_REF_PAD_S", "0")
    store = load_voice_store()
    audio = clip(0.5, 3)
    out = store.register(tmp_path, "sam", "words", audio)
    assert stored(tmp_path, "sam") == audio
    assert out["pad_ms"] == 0
