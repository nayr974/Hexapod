"""`--engine parakeet_stream`: parakeet.cpp's cache-aware streaming model.

The implementation is in `parakeet_cpp.py`; this module exists so the
streaming and the batch role of the same library are two engine names in the
harness, and therefore two rows in the per-engine table.
"""

from .parakeet_cpp import ParakeetStream

__all__ = ["ParakeetStream", "build"]


def build(**opts):
    opts.pop("mode", None)
    return ParakeetStream(**opts)
