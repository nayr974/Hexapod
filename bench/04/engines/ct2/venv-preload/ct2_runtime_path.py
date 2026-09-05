"""Preload the self-built CTranslate2 CUDA runtime for this venv.

The PyPI `ctranslate2` aarch64 wheel is CPU-only, so task 04 candidate 4
builds CTranslate2 from source with -DWITH_CUDA=ON -DWITH_CUDNN=ON and
installs it to /home/ryan/build/ct2-install. That library is outside the
wheel and outside the default loader path, and it needs cuBLAS from the CUDA
toolkit and cuDNN 9 from the nvidia-cudnn-cu13 wheel.

Rather than force every caller to set LD_LIBRARY_PATH, this module is run by
zzz_ct2_runtime.pth at interpreter start and dlopens the three sets with
RTLD_GLOBAL, in dependency order. Once a soname is loaded, the loader
resolves later references to it by name, so `import ctranslate2` then works
with no environment at all.

Setting LD_LIBRARY_PATH to the same three directories is an equivalent
fallback and is what bench/04/engines/ct2/run.py documents.
"""

import ctypes
import glob
import os

_CT2_LIB = "/home/ryan/build/ct2-install/lib"
_CUDNN_LIB = os.path.join(os.path.dirname(__file__), "nvidia", "cudnn", "lib")
_CUDA_LIB = "/usr/local/cuda/lib64"

_MODE = ctypes.RTLD_GLOBAL


def _load(path):
    try:
        ctypes.CDLL(path, mode=_MODE)
        return True
    except OSError:
        return False


def preload():
    for name in ("libcublasLt.so.13", "libcublas.so.13", "libnvrtc.so.13"):
        _load(os.path.join(_CUDA_LIB, name))
    # cuDNN: libcudnn.so.9 is a shim that dlopens the sub-libraries by
    # soname, so load the sub-libraries first and it finds them in-process.
    for path in sorted(glob.glob(os.path.join(_CUDNN_LIB, "libcudnn_*.so.9"))):
        _load(path)
    _load(os.path.join(_CUDNN_LIB, "libcudnn.so.9"))
    _load(os.path.join(_CT2_LIB, "libctranslate2.so.4"))


preload()
