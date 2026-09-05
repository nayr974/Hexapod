"""Adapters for `bench/06/tts_feed.py` (task 06).

`bench/06/tts_feed.py` is a byte-for-byte copy of `bench/05/tts_feed.py`
(sha256 recorded in `bench/06/README.md`). The harness resolves an adapter by
inserting its own directory at the front of `sys.path` and importing
`adapters.<name>` — which means a task-06 adapter cannot be reached from
`bench/05/tts_feed.py` without editing a task-05 file, and the brief forbids
that. There is no `--adapters-dir` option.

So the copy lives here, and this package **extends its own `__path__` with
`bench/05/adapters`** instead of duplicating five adapter modules. The result:

  * `adapters.qwen3_tts_fq2` (this directory)  -- task 06's engine
  * `adapters.base`, `adapters.qwen3_tts`, `adapters.qwen3_tts_fq`,
    `adapters.fish_omni`, `adapters.kokoro`, `adapters.cosyvoice`,
    `adapters.mock`  -- read, unmodified, out of `bench/05/adapters/`

Nothing under `bench/05/` is written to. Run with
`PYTHONDONTWRITEBYTECODE=1` (as `bench/06/run_pass.sh` does) so not even a
`__pycache__` entry is added there.
"""

import os as _os

_HERE = _os.path.dirname(_os.path.abspath(__file__))
B05_ADAPTERS = _os.path.normpath(
    _os.path.join(_HERE, "..", "..", "05", "adapters"))
if _os.path.isdir(B05_ADAPTERS) and B05_ADAPTERS not in __path__:
    __path__.append(B05_ADAPTERS)

# bench/05/adapters/__init__.py's own table, plus task 06's engines.
ALIASES = {
    "mock": "mock",
    "dry": "mock",
    "kokoro": "kokoro",
    "fish": "fish_omni",
    "fish_omni": "fish_omni",
    "s2pro": "fish_omni",
    "s2-pro": "fish_omni",
    "cosyvoice": "cosyvoice",
    "qwen3_tts": "qwen3_tts",
    "qwen3_tts_fq": "qwen3_tts_fq",
    # task 06 Part B: the locally built image, instruct on, chunk_size 4
    "qwen3_tts_fq2": "qwen3_tts_fq2",
    "fq2": "qwen3_tts_fq2",
}

EXPECTED = [
    "qwen3_tts_fq2",
    "mock", "kokoro", "fish_omni", "cosyvoice", "qwen3_tts", "qwen3_tts_fq",
]
