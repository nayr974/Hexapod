"""`--engine onnx_parakeet_tdt`: parakeet TDT 0.6B v3 int8 ONNX, batch-only.

The implementation is in `onnx_sherpa.py`. The TDT export is offline-only in
sherpa-onnx, so this adapter buffers the utterance and transcribes once at
end of speech; partial metrics read "n/a" and there is no EOU signal.
"""

from .onnx_sherpa import SherpaOnnxOffline

__all__ = ["SherpaOnnxOffline", "build"]


def build(**opts):
    opts.pop("mode", None)
    return SherpaOnnxOffline(**opts)
