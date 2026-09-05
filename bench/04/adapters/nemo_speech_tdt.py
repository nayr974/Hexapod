"""`--engine nemo_speech_tdt`: NeMo-Speech.cpp's offline Parakeet TDT 0.6B v3.

The implementation is in `nemo_speech.py`. Batch-only: the library rejects
StreamingRecognize on this encoder ("this transducer encoder is offline-only
and cannot serve StreamingRecognize"), so every partial metric reads "n/a".
This is the offline-rescore role, the same one `parakeet_tdt` measures on the
other runtime, with NVIDIA's own q8_0 GGUF of the same model family.
"""

from .nemo_speech import NemoSpeechTDT

__all__ = ["NemoSpeechTDT", "build"]


def build(**opts):
    opts.pop("mode", None)
    return NemoSpeechTDT(**opts)
