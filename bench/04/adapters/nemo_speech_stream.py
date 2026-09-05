"""`--engine nemo_speech_stream`: NeMo-Speech.cpp's cache-aware streaming model.

The implementation is in `nemo_speech.py`; this module exists so the streaming
and the batch role of the same library are two engine names in the harness,
and therefore two rows in the per-engine table.

Default model: `nvidia/nemotron-speech-streaming-en-0.6b` q8_0 — the English
cache-aware checkpoint RRRobot runs, which mudler/parakeet.cpp cannot load
(`bench/04/scoping.md` section 7.1: two GGUF dialects). Pass
`--adapter-opt model=/path/to/nemotron-3.5-asr-streaming-0.6b.q8_0.gguf` for
the multilingual one, and `--adapter-opt endpointing=1` (optionally with
`eou_ms=N`) for the engine's own end-of-utterance signal.

There is no NVIDIA GGUF of the learned-EOU model
(`nvidia/parakeet_realtime_eou_120m-v1`); `--adapter-opt model=eou` fails with
that explanation. See `bench/04/engines/nemo_speech/BUILD.md` section 2.
"""

from .nemo_speech import NemoSpeechStream

__all__ = ["NemoSpeechStream", "build"]


def build(**opts):
    opts.pop("mode", None)
    return NemoSpeechStream(**opts)
