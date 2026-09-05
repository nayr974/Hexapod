"""`--engine nemo_canary`: nvidia/canary-1b-flash through NeMo, batch-only.

The implementation is in `nemo_cache_aware.py`. Canary-class models have no
streaming API in NeMo, so this adapter buffers the utterance and transcribes
once at end of speech; the partial metrics read "n/a" by construction, and
there is no end-of-utterance signal.
"""

from .nemo_cache_aware import NemoCanary

__all__ = ["NemoCanary", "build"]


def build(**opts):
    opts.pop("mode", None)
    return NemoCanary(**opts)
