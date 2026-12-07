"""704b step 2: a clause's first chunks are 3, 5 and then 8 codec frames.

The voice server's chunk schedule is one setting, `TTS_CHUNK_SCHEDULE`
(`deploy/tts-qwen3-vc/run_server.py`, `chunk_schedule`): comma-separated frame
counts for a clause's first chunks, the last repeating. Unset is upstream's loop
untouched (every chunk voices.json's `chunk_size`, 8); "8" is the same; "3,5,8"
is 704's option 3 (first byte ~202 ms at 50 reference frames, results 704).

`run_server.py` is imported for real (`tests/deploy/tts_server.py`); the stand-in
for the image's streaming module keeps upstream's chunk bookkeeping and the
line that decides a chunk is full verbatim, so the rebound copy is run on it.
"""

from __future__ import annotations

import sys

import pytest

from tests.deploy.tts_server import KEY, load_server, seed_store


def server_with(tmp_path, monkeypatch, value):
    if value is None:
        monkeypatch.delenv("TTS_CHUNK_SCHEDULE", raising=False)
    else:
        monkeypatch.setenv("TTS_CHUNK_SCHEDULE", value)
    root = tmp_path / "store"
    seed_store(root)
    return load_server(monkeypatch, root, KEY)


def chunks(mod, steps: int, chunk_size: int = 8) -> list[int]:
    streaming = sys.modules["faster_qwen3_tts.streaming"]
    return streaming.fast_generate_streaming(streaming._Config(3072, 2150),
                                             steps=steps, chunk_size=chunk_size)


@pytest.mark.parametrize("raw,want", [
    (None, ()), ("", ()), ("  ", ()), ("3,5,8", (3, 5, 8)), (" 3, 5 ,8 ", (3, 5, 8)),
    ("8", (8,)), ("2,3,5,8", (2, 3, 5, 8)), ("3,,8", ()), ("3,x,8", ()), ("0,8", ()),
    ("-3,8", ()), ("3.5,8", ()),
])
def test_the_setting_parses_or_is_the_way_back(tmp_path, monkeypatch, raw, want):
    mod = server_with(tmp_path, monkeypatch, None)
    env = {} if raw is None else {"TTS_CHUNK_SCHEDULE": raw}
    assert mod.chunk_schedule(env) == want


def test_3_5_8_gives_a_clause_3_5_then_8s(tmp_path, monkeypatch):
    mod = server_with(tmp_path, monkeypatch, "3,5,8")
    # 39 steps: 3 + 5 + 8 + 8 + 8 = 32, and a final 7.
    assert chunks(mod, 39) == [3, 5, 8, 8, 8, 7]
    # The first chunk is 3 frames: 240 ms of audio at the codec's 12.5 Hz.
    assert chunks(mod, 2) == [2]
    assert mod.CHUNK_SCHEDULE == (3, 5, 8)


@pytest.mark.parametrize("raw", [None, "", "8", "nonsense"])
def test_unset_or_8_is_todays_chunking(tmp_path, monkeypatch, raw):
    mod = server_with(tmp_path, monkeypatch, raw)
    assert chunks(mod, 39) == [8, 8, 8, 8, 7]
    # The rebound copy still carries 747's two-write mask either way.
    streaming = sys.modules["faster_qwen3_tts.streaming"]
    assert getattr(streaming.fast_generate_streaming, "__hexapod_747__", False) is True


def test_unset_leaves_upstreams_chunk_line_as_it_is(tmp_path, monkeypatch):
    mod = server_with(tmp_path, monkeypatch, None)
    src = mod.fast_mask_source(mod.UPSTREAM_FAST_GENERATE)
    assert mod.schedule_source(src, ()) == src
    assert mod.UPSTREAM_CHUNK_FULL in src


def test_a_changed_upstream_chunk_line_refuses(tmp_path, monkeypatch):
    mod = server_with(tmp_path, monkeypatch, None)
    with pytest.raises(RuntimeError, match="704b"):
        mod.schedule_source("def f():\n    return 1\n", (3, 5, 8))


def test_the_unit_passes_the_setting_and_states_no_value_before_the_dry_replay():
    """The container gets the setting from the unit; the unit sets none, so a
    landing changes nothing the voice does until the value is stated."""
    from pathlib import Path

    repo = Path(__file__).resolve().parents[2]
    unit = (repo / "deploy" / "gx10-2" / "tts-qwen3-vc.service").read_text()
    assert "-e TTS_CHUNK_SCHEDULE=${TTS_CHUNK_SCHEDULE}" in unit
    assert not [line for line in unit.splitlines()
                if line.startswith("Environment=TTS_CHUNK_SCHEDULE")]
