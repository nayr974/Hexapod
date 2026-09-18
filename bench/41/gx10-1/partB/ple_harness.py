"""Scaffolding for task 41 Part B.1's tests: import the PLE loader off-GPU, off-engine.

Three things this file exists to do, none of them interesting in itself:

1. **Load the loader twice.** `~/Repos/qwen3.8-Flash-DGX` is a read-only
   third-party clone (CLAUDE.md), so the patched loader is never written there.
   `load_pair()` verifies the clone's `src/vllm_ple_mmap.py` against the sha256
   pinned in `docs/results/41-qad-checkpoint.md`, copies it to a scratchpad,
   applies `deploy/qwen38-flash-ple-mmap-nvfp4.patch` to the copy with
   `git apply`, and imports both files as two independent modules. The test
   therefore exercises the *patch file we ship*, not a hand-edited copy.

2. **Stub torch.** There is no torch on this host outside the engine image
   (Part B.2 established that, and the image is out of scope for Part B), and
   the loader imports it at module scope. Nothing here runs a tensor op: the
   loader's torch use on the paths under test is dtype sentinels, a
   `register_buffer`, and `_read_scale`'s scalar unpack. The stub covers exactly
   that and raises on anything else, so a path that needs real torch fails
   loudly instead of quietly passing.

3. **Write safetensors by hand.** `_find_shards` reads raw file offsets out of
   the header, which the safetensors Python API does not expose and which is why
   the loader parses the header itself; the tests need files with the same
   layout. `write_safetensors()` is the 15 lines that produce one.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import types

import numpy as np

HEXAPOD = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
CLONE = os.path.expanduser("~/Repos/qwen3.8-Flash-DGX")
LOADER = os.path.join(CLONE, "src", "vllm_ple_mmap.py")
PATCH = os.path.join(HEXAPOD, "deploy", "qwen38-flash-ple-mmap-nvfp4.patch")

# The base pinned in docs/results/41-qad-checkpoint.md ("Part B's precondition").
BASE_COMMIT = "bd60fcb1b492ca920f74df7462f05da7b6d98f73"
BASE_SHA256 = "95a97c7333d1ca06e29bac82eac912f1abfec84daaa67202535eb7f01a2f4e90"


# --------------------------------------------------------------------- torch --
class _FakeDtype:
    __slots__ = ("name", "itemsize")

    def __init__(self, name, itemsize):
        self.name, self.itemsize = name, itemsize

    def __repr__(self):
        return f"torch.{self.name}"


class _FakeScalar:
    """What `_read_scale` returns: a 0-d value that can be moved and floated."""

    def __init__(self, value):
        self.value = float(value)

    def to(self, *_a, **_k):
        return self

    def detach(self):
        return self

    def squeeze(self):
        return self

    def view(self, _dt):
        return self

    def item(self):
        return self.value

    def __float__(self):
        return self.value

    def __eq__(self, other):
        return float(self) == float(other)

    def __repr__(self):
        return f"_FakeScalar({self.value!r})"


class _FakeModule:
    def __init__(self):
        self._buffers = {}

    def register_buffer(self, name, value, persistent=True):
        self._buffers[name] = value
        object.__setattr__(self, name, value)


def _install_fake_torch():
    if "torch" in sys.modules and getattr(sys.modules["torch"], "_ple_fake", False):
        return sys.modules["torch"]
    t = types.ModuleType("torch")
    t._ple_fake = True
    for name, size in [
        ("float8_e4m3fn", 1), ("float8_e5m2", 1), ("bfloat16", 2),
        ("float16", 2), ("float32", 4), ("int32", 4), ("uint8", 1),
    ]:
        setattr(t, name, _FakeDtype(name, size))
    t.dtype = _FakeDtype
    t.Tensor = _FakeScalar

    def _tensor(value, dtype=None):
        return _FakeScalar(value)

    def _frombuffer(buf, dtype=None):
        return _FakeScalar(np.frombuffer(bytes(buf), dtype=np.float16)[0])

    def _nope(*_a, **_k):
        raise AssertionError(
            "ple_harness: the fake torch was asked for a real tensor op; this "
            "test does not cover that path"
        )

    t.tensor = _tensor
    t.frombuffer = _frombuffer
    t.empty = t.zeros = t.from_numpy = _nope
    nn = types.ModuleType("torch.nn")
    nn.Module = _FakeModule
    t.nn = nn
    acc = types.ModuleType("torch.accelerator")
    acc.current_accelerator = lambda: "cpu"
    t.accelerator = acc
    ops = types.SimpleNamespace()
    # Present, so `_register_op()` short-circuits and never imports vllm.
    ops.vllm = types.SimpleNamespace(ple_mmap_lookup=lambda *a, **k: None)
    t.ops = ops
    sys.modules["torch"] = t
    sys.modules["torch.nn"] = nn
    sys.modules["torch.accelerator"] = acc
    return t


# -------------------------------------------------------------- module pair --
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def verify_base(strict=True):
    """The patch's base, checked before anything is applied to it."""
    got = sha256(LOADER)
    head = subprocess.run(
        ["git", "-C", CLONE, "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    ok = got == BASE_SHA256 and head == BASE_COMMIT
    if strict and not ok:
        raise AssertionError(
            f"PLE loader base moved: sha256 {got} (pinned {BASE_SHA256}), "
            f"HEAD {head} (pinned {BASE_COMMIT}). The patch's base is no longer "
            "what results 41 recorded; re-pin before trusting anything below."
        )
    return got, head, ok


def load_pair(workdir):
    """(unpatched_module, patched_module). The clone is only ever read."""
    _install_fake_torch()
    os.environ["VLLM_PLE_MMAP"] = "1"
    os.environ.setdefault("VLLM_PLE_MMAP_STATS_SEC", "0")
    a = os.path.join(workdir, "a", "src")
    b = os.path.join(workdir, "b", "src")
    for d in (a, b):
        os.makedirs(d, exist_ok=True)
        shutil.copyfile(LOADER, os.path.join(d, "vllm_ple_mmap.py"))
    subprocess.run(
        ["git", "apply", "-p1", "--verbose", PATCH],
        cwd=os.path.join(workdir, "b"), check=True,
        capture_output=True, text=True,
    )
    return _load(a, "ple_before"), _load(b, "ple_after")


def _load(directory, name):
    path = os.path.join(directory, "vllm_ple_mmap.py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# -------------------------------------------------------------- safetensors --
def write_safetensors(path, tensors):
    """tensors: {name: (dtype_str, shape, bytes)} -> a safetensors file."""
    header, blobs, off = {}, [], 0
    for name, (dtype, shape, data) in tensors.items():
        header[name] = {
            "dtype": dtype, "shape": list(shape), "data_offsets": [off, off + len(data)]
        }
        off += len(data)
        blobs.append(data)
    raw = json.dumps(header).encode()
    raw += b" " * ((-len(raw)) % 8)
    with open(path, "wb") as f:
        f.write(struct.pack("<Q", len(raw)))
        f.write(raw)
        for blob in blobs:
            f.write(blob)
    return path


# ---------------------------------------------------------------- fake layer --
def make_layer(mod, head_dim, parts, vocab, prefix="model.layers.3.ple",
               model_path=None, out_dtype=None):
    """A stand-in for `Qwen3_8FlashNextNGramEmbedding` with `apply()` run on it.

    Only `_setup_table` is exercised; the stock `__init__` (hash buffers, the
    real VocabParallelEmbedding) is not reachable off-GPU and is not what B.1
    changes.
    """
    import torch

    cls = type("FakeNGramEmbedding", (_FakeModule,), {
        "__init__": lambda self: _FakeModule.__init__(self),
        "load_weights": lambda self, weights: set(),
        "forward_impl": lambda self, *a, **k: None,
    })
    mod.apply(cls)
    # `apply()` replaces __init__ with the patched constructor, which wants the
    # real vLLM config; only `_setup_table` is under test here.
    obj = cls.__new__(cls)
    _FakeModule.__init__(obj)
    obj.head_dim = head_dim
    obj.split_ngram_parts = parts
    obj.ngram_embedding = mod._MmapNgramEmbedding(vocab, head_dim)
    if out_dtype is not None:
        obj.ngram_embedding._zeros_dtype = out_dtype
    else:
        obj.ngram_embedding._zeros_dtype = torch.bfloat16
    obj._ple_mmap_prefix = prefix
    obj._ple_mmap_model_path = model_path
    return obj
