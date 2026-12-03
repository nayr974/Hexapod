"""747: a stand-in for the image's `faster_qwen3_tts/streaming.py` (upstream 0.2.6,
5ae964a39; the file in image sha256:85d459f3...44d16 has sha256 39a1420626c49b87...),
loaded by `tests/deploy/tts_server.py` so `run_server.py` can be imported for real.

`fast_generate_streaming` here keeps upstream's suppress-mask lines VERBATIM
(streaming.py:46-52 in the image) with numpy in place of torch (the test venv has
no torch; the mask is a 1-D bool array either way), and returns the mask, which is
all a test of the 747 rebind needs from it. Not collected (no test_ prefix).
"""

import numpy as np


class _Config:
    def __init__(self, vocab_size, eos_id):
        self.vocab_size = vocab_size
        self.codec_eos_token_id = eos_id


def fast_generate_streaming(config):
    eos_id = config.codec_eos_token_id
    vocab_size = config.vocab_size

    suppress_mask = np.zeros(vocab_size, dtype=bool)
    suppress_start = max(0, vocab_size - 1024)
    for i in range(suppress_start, vocab_size):
        if i != eos_id:
            suppress_mask[i] = True

    return suppress_mask
