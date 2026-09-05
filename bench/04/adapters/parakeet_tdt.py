"""`--engine parakeet_tdt`: parakeet.cpp's offline TDT 0.6B, batch-only.

The implementation is in `parakeet_cpp.py`. TDT models in parakeet.cpp are
offline-only, so this adapter buffers the utterance and transcribes once at
end of speech; the partial metrics read "n/a" by construction.
"""

from .parakeet_cpp import ParakeetTDT

__all__ = ["ParakeetTDT", "build"]


def build(**opts):
    opts.pop("mode", None)
    return ParakeetTDT(**opts)
