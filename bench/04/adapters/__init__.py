"""Engine adapters for bench/04/stream_feed.py (task 04, Part B).

The contract is in `base.py` and, in prose, in `README-adapters.md`. Nothing
engine-specific is imported here: `stream_feed.py` resolves an adapter by
name and imports that one module only, at run time, so a missing or broken
engine client breaks exactly one `--engine` and never `--dry-run`.

Module names the harness expects (one per task 04 Part C candidate):

  mock.py                 no engine; validates the harness itself
  parakeet_cpp.py         baseline: parakeet.cpp, nemotron cache-aware 0.6B
                          streaming, and the TDT 0.6B batch-only rescore
  nemo_cache_aware.py     NVIDIA NeMo cache-aware streaming (and the
                          Canary-class batch-only model)
  onnx_sherpa.py          the same models through ONNX Runtime / sherpa-onnx
  ctranslate2_whisper.py  Whisper large-turbo through CTranslate2, batch-only

`--engine NAME` maps to `bench/04/adapters/NAME.py`; the alias table below
lets an engine be named more naturally on the command line.
"""

ALIASES = {
    "mock": "mock",
    "dry": "mock",
    "parakeet": "parakeet_cpp",
    "parakeet.cpp": "parakeet_cpp",
    "parakeet_cpp": "parakeet_cpp",
    "nemo": "nemo_cache_aware",
    "nemo_cache_aware": "nemo_cache_aware",
    "nemo_canary": "nemo_canary",
    "canary": "nemo_canary",
    "onnx": "onnx_sherpa",
    "sherpa": "onnx_sherpa",
    "onnx_sherpa": "onnx_sherpa",
    "onnx_parakeet_tdt": "onnx_parakeet_tdt",
    "sherpa_tdt": "onnx_parakeet_tdt",
    "ct2": "ctranslate2_whisper",
    "whisper": "ctranslate2_whisper",
    "ctranslate2_whisper": "ctranslate2_whisper",
}

EXPECTED = [
    "mock",
    "parakeet_cpp",
    "nemo_cache_aware",
    "nemo_canary",
    "onnx_sherpa",
    "onnx_parakeet_tdt",
    "ctranslate2_whisper",
]
