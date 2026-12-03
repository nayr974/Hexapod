"""747: the voice's suppress mask is made in two writes, not 1,023.

Upstream's `fast_generate_streaming` (faster-qwen3-tts 0.2.6, streaming.py:49-52 in
the live image) builds the codec's suppress mask one element at a time: 1,023
`suppress_mask[i] = True` writes per request, each a host-blocking copy to the
GPU. Alone that is 6 ms; beside Tier B on gx10-2's time-sliced GPU each write
waits for the voice's next slice, 1.6-1.8 s a request (bench/744, results 744 E).
`deploy/tts-qwen3-vc/run_server.py` rebinds the function to a copy whose mask is
the same, element for element, made in two writes.

`run_server.py` is imported for real (`tests/deploy/tts_server.py`), with a
stand-in for the image's streaming module that keeps upstream's mask lines verbatim.
"""

from __future__ import annotations

import sys

import numpy as np
import pytest

from tests.deploy.tts_server import KEY, load_server, seed_store

#: The live talker's codec vocabulary and end-of-speech id (the model's
#: config.json talker_config: vocab_size 3072, codec_eos_token_id 2150).
LIVE_VOCAB, LIVE_EOS = 3072, 2150


def upstream_mask(vocab_size: int, eos_id: int) -> np.ndarray:
    """Upstream's loop, verbatim (streaming.py:48-52)."""
    suppress_mask = np.zeros(vocab_size, dtype=bool)
    suppress_start = max(0, vocab_size - 1024)
    for i in range(suppress_start, vocab_size):
        if i != eos_id:
            suppress_mask[i] = True
    return suppress_mask


@pytest.fixture
def server(tmp_path, monkeypatch):
    root = tmp_path / "store"
    seed_store(root)
    return load_server(monkeypatch, root, KEY)


@pytest.mark.parametrize("vocab,eos", [
    (LIVE_VOCAB, LIVE_EOS),      # the live model
    (3072, 100),                 # eos below the suppressed span
    (3072, 3071),                # eos the last id
    (3072, 2048),                # eos the span's first id
    (800, 5),                    # a vocabulary under 1,024
])
def test_two_write_mask_equals_the_1023_write_mask(server, vocab, eos):
    mask = np.zeros(vocab, dtype=bool)
    got = server.two_write_mask(mask, max(0, vocab - 1024), vocab, eos)
    assert got is mask
    want = upstream_mask(vocab, eos)
    assert got.shape == want.shape and got.dtype == want.dtype
    assert np.array_equal(got, want)
    if vocab == LIVE_VOCAB and eos == LIVE_EOS:
        assert int(want.sum()) == 1023  # the 1,023 writes it replaces


def test_the_rebind_is_in_effect_at_import(server):
    streaming = sys.modules["faster_qwen3_tts.streaming"]
    fn = streaming.fast_generate_streaming
    assert getattr(fn, "__hexapod_747__", False) is True
    assert fn is server.FAST_GENERATE_STREAMING
    # The rebound copy is upstream's function with only the mask lines changed:
    # its result, through the stand-in, is the mask upstream makes.
    cfg = streaming._Config(LIVE_VOCAB, LIVE_EOS)
    assert np.array_equal(fn(cfg), upstream_mask(LIVE_VOCAB, LIVE_EOS))
    assert server.UPSTREAM_MASK_LOOP not in server.fast_mask_source(server.UPSTREAM_FAST_GENERATE)


def test_a_changed_upstream_refuses_at_import(server):
    """The copy is made from upstream's source by replacing the mask loop. If an
    image ever carried a different loop the rebind would be wrong, so it refuses."""

    def other(config):
        return [i for i in range(config.vocab_size)]

    with pytest.raises(RuntimeError, match="747"):
        server.fast_mask_source(other)
