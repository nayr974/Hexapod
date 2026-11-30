"""704b: the codec's context at a clause start is one stated setting.

`deploy/tts-qwen3-vc/run_server.py` is imported for real (`tests/deploy/tts_server.py`).
The engine double models upstream's call as far as the setting reaches it:
`generate_voice_clone_streaming` takes its reference codes from
`self._prepare_generation` (upstream `model.py`) and decodes them in front of
the clause's first frames. The double reports how many it got.
"""

from __future__ import annotations

import asyncio
import threading

import pytest

from tests.deploy.tts_server import KEY, load_server, seed_store

REF_FRAMES = 125  # the live voice's reference, in codec frames
CFG = {"ref_audio": "/voices/voice.wav", "ref_text": "t", "chunk_size": 8}


class Codes:
    """Stands in for the reference's codec frames: rows, and a slice of them."""

    def __init__(self, rows: range) -> None:
        self.rows = rows
        self.shape = (len(rows), 16)

    def __getitem__(self, key):
        return Codes(self.rows[key])


class EngineDouble:
    def __init__(self) -> None:
        self.seen: list[range] = []

    def _prepare_generation(self, **_kw):
        return ("m", "talker", "config", "tie", "tam", "tth", "tpe", Codes(range(REF_FRAMES)))

    def generate_voice_clone_streaming(self, *, text, **kw):
        *_rest, ref_codes = self._prepare_generation(text=text, **kw)
        self.seen.append(ref_codes.rows)
        yield b"\x01\x00" * 240, 24000, {"chunk_index": 0, "is_final": True}


def server_with(tmp_path, monkeypatch, value):
    if value is None:
        monkeypatch.delenv("TTS_REF_CONTEXT_FRAMES", raising=False)
    else:
        monkeypatch.setenv("TTS_REF_CONTEXT_FRAMES", value)
    root = tmp_path / "store"
    seed_store(root)
    mod = load_server(monkeypatch, root, KEY)
    up = mod.openai_server
    up._model_lock = threading.Lock()
    up.SAMPLE_RATE = 24000
    up.tts_model = EngineDouble()
    up._seed_rng = lambda _seed: None
    up._voice_seed = lambda _name: 0
    up._split_text_for_generation = lambda text, _n: [text]
    up._max_chars_per_segment = lambda: 1000
    up._merge_instruct = lambda _cfg, instruct: instruct
    up._load_voice_clone_prompt = lambda *_a: None
    up._to_pcm16 = lambda chunk: chunk
    return mod


def speak(mod, text="I will back you up."):
    async def run():
        async for _ in mod._stream_chunks_timed(CFG, text, "ref_voice", 1.0):
            pass
    asyncio.run(run())
    return mod.openai_server.tts_model.seen[-1]


@pytest.mark.parametrize("raw,want", [
    (None, 125), ("", 125), ("  ", 125), ("50", 50), (" 50 ", 50), ("125", 125), ("1", 1),
    ("400", 400), ("abc", 125), ("50.5", 125), ("0", 125), ("-3", 125),
])
def test_the_setting_parses_to_a_positive_frame_count_or_the_default(
        tmp_path, monkeypatch, raw, want):
    mod = server_with(tmp_path, monkeypatch, None)
    env = {} if raw is None else {"TTS_REF_CONTEXT_FRAMES": raw}
    assert mod.ref_context_frames(env) == want


def test_unset_is_125_and_leaves_upstreams_call_untouched(tmp_path, monkeypatch):
    mod = server_with(tmp_path, monkeypatch, None)
    assert mod.REF_CONTEXT_DEFAULT == 125
    assert mod.REF_CONTEXT_FRAMES == 125
    engine = mod.openai_server.tts_model
    assert mod._with_ref_context(engine) is engine
    assert speak(mod) == range(REF_FRAMES)


def test_125_is_the_way_back_even_for_a_longer_reference(tmp_path, monkeypatch):
    mod = server_with(tmp_path, monkeypatch, "125")
    engine = mod.openai_server.tts_model
    assert mod._with_ref_context(engine) is engine


def test_50_keeps_the_references_last_50_frames_on_the_streaming_route(tmp_path, monkeypatch):
    mod = server_with(tmp_path, monkeypatch, "50")
    assert mod.REF_CONTEXT_FRAMES == 50
    assert speak(mod) == range(REF_FRAMES - 50, REF_FRAMES)


def test_a_setting_longer_than_the_reference_keeps_all_of_it(tmp_path, monkeypatch):
    mod = server_with(tmp_path, monkeypatch, "400")
    assert speak(mod) == range(REF_FRAMES)


def test_a_bad_setting_falls_back_to_the_default(tmp_path, monkeypatch):
    mod = server_with(tmp_path, monkeypatch, "fifty")
    assert mod.REF_CONTEXT_FRAMES == 125
    assert speak(mod) == range(REF_FRAMES)


def test_the_live_unit_states_50_and_names_125_as_the_way_back():
    from pathlib import Path
    repo = Path(__file__).resolve().parents[2]
    unit = (repo / "deploy" / "gx10-2" / "tts-qwen3-vc.service").read_text()
    assert "Environment=TTS_REF_CONTEXT_FRAMES=50" in unit
    assert "-e TTS_REF_CONTEXT_FRAMES=${TTS_REF_CONTEXT_FRAMES}" in unit
    assert "Way back: 125" in unit
