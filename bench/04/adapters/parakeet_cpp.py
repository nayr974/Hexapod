"""Task 04 candidate 1: parakeet.cpp (ggml + CUDA) through its C-API.

Two engines behind one module, because parakeet.cpp is one library with two
model roles and the bake-off measures both:

  parakeet_stream   the cache-aware streaming model, real partials, and the
                    model's own <EOU>/<EOB> events where the checkpoint has
                    them. This is the streaming candidate.
  parakeet_tdt      the offline TDT 0.6B, batch-only, one transcribe call at
                    end of speech. This is RRRobot's "final rescore" path,
                    measured on its own so the rescore cost is visible.

`adapters/parakeet_stream.py` and `adapters/parakeet_tdt.py` are one-line
modules that select one of these, so `--engine parakeet_stream` and
`--engine parakeet_tdt` both work. `--engine parakeet_cpp` (the name in
`adapters/__init__.py`'s EXPECTED list) defaults to the streaming one; pass
`--adapter-opt mode=tdt` to get the batch one from that name.

Nothing here is imported at module import time except the stdlib, so
`stream_feed.py --dry-run` still works on a box with no build. `ctypes.CDLL`
happens in `load()`.

Options (`--adapter-opt k=v`), each with an env fallback so `run.sh` can set
them:

  lib=PATH        libparakeet.so            $PARAKEET_LIB
  model=PATH      the .gguf to load         $PARAKEET_MODEL / $PARAKEET_TDT_MODEL
  device=NAME     CUDA0 | cpu | ...         $PARAKEET_DEVICE   (default CUDA0)
  lang=LOCALE     prompt language for the multilingual streaming model,
                  e.g. en-US. Empty = the model's default / `auto`.
                                            $PARAKEET_LANG
  decoder=0|1|2   batch decoder: 0 default, 1 ctc, 2 tdt
                                            $PARAKEET_DECODER
  strip_tags=1    strip inline <xx-YY> language tags from the text (the
                  multilingual model emits them). Default on.
  exit_hack=1     see "Teardown" below. Default on.

Teardown
--------
parakeet.cpp's CUDA backend is held in a static that is destroyed by
`__run_exit_handlers` while the CUDA driver is already shutting down;
`ggml_backend_cuda_buffer_free_buffer` then calls `ggml_abort` and the
process dies with SIGABRT (exit 134) *after* it has finished its work. It is
a teardown-only fault: every transcript and every timestamp is already
correct and already written. RRRobot hit the same thing and worked around it
the same way (`cortex/engines/BUILD-parakeet-cpp.md:82-83`,
`cortex/engines/parakeet_cpp_stt.py`). We register an `atexit` handler at
`load()` time; because atexit runs LIFO and ours is registered first, it runs
*last*, after `stream_feed.py` has written `utterances.jsonl` and
`summary.json`, and calls `os._exit(0)` so the C++ destructor never runs.
Set `--adapter-opt exit_hack=0` to see the abort instead.

Audio
-----
The harness hands over PCM16 mono little-endian bytes and the library wants
float32 in [-1, 1); the conversion is stdlib `array` + `ctypes`, so this
adapter needs no numpy, no soundfile, no ffmpeg. (There is no ffmpeg, sox or
flac on this box, and torchaudio cannot decode here — Part A.)
"""

import array
import atexit
import ctypes
import os
import sys
import time

from .base import Adapter, BatchAdapter, now

__all__ = ["ParakeetStream", "ParakeetTDT", "build"]

SAMPLE_RATE = 16000

# Bits of parakeet_capi_stream_feed's *eou_out mask, and the `kind` field of
# parakeet_stream_event: the token ids of <EOU> and <EOB> in the EOU model's
# vocabulary (include/parakeet_capi.h, "Bits for parakeet_capi_stream_feed").
EOU_BIT, EOB_BIT = 1, 2
EOU_TOKEN, EOB_TOKEN = 1024, 1025


class _StreamEvent(ctypes.Structure):
    """`parakeet_stream_event` from include/parakeet_capi.h."""
    _fields_ = [("kind", ctypes.c_int),
                ("frame", ctypes.c_int),
                ("time_sec", ctypes.c_float)]


_VP = ctypes.c_void_p
_CP = ctypes.c_char_p
_PF = ctypes.POINTER(ctypes.c_float)
_PEV = ctypes.POINTER(_StreamEvent)


def _opt(opts, key, env, default=None):
    if key in opts and opts[key] not in ("", None):
        return opts[key]
    v = os.environ.get(env)
    return default if v in (None, "") else v


def _flag(opts, key, env, default=True):
    v = _opt(opts, key, env, None)
    if v is None:
        return default
    return str(v).strip().lower() not in ("0", "false", "no", "off")


def _bind(lib_path):
    """dlopen libparakeet.so and declare the symbols we use."""
    c = ctypes.CDLL(lib_path)
    c.parakeet_capi_load.restype = _VP
    c.parakeet_capi_load.argtypes = [_CP]
    c.parakeet_capi_free.argtypes = [_VP]
    c.parakeet_capi_last_error.restype = _CP
    c.parakeet_capi_last_error.argtypes = [_VP]
    c.parakeet_capi_free_string.argtypes = [_VP]

    c.parakeet_capi_transcribe_pcm.restype = _VP
    c.parakeet_capi_transcribe_pcm.argtypes = [
        _VP, _PF, ctypes.c_int, ctypes.c_int, ctypes.c_int]

    c.parakeet_capi_stream_begin.restype = _VP
    c.parakeet_capi_stream_begin.argtypes = [_VP]
    c.parakeet_capi_stream_free.argtypes = [_VP]
    c.parakeet_capi_stream_feed.restype = _VP
    c.parakeet_capi_stream_feed.argtypes = [
        _VP, _PF, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
    c.parakeet_capi_stream_finalize.restype = _VP
    c.parakeet_capi_stream_finalize.argtypes = [_VP]
    # Optional across C-API versions; guard each one.
    for name, res, args in (
        ("parakeet_capi_stream_begin_lang", _VP, [_VP, _CP]),
        ("parakeet_capi_stream_drain_events", ctypes.c_int,
         [_VP, ctypes.POINTER(_PEV)]),
        ("parakeet_capi_free_events", None, [_PEV]),
    ):
        fn = getattr(c, name, None)
        if fn is not None:
            fn.restype = res
            fn.argtypes = args
    return c


def _strip_tags(s):
    """Drop inline <en-US>-style language tags and squeeze whitespace.

    The multilingual streaming checkpoint emits them; the English ones do
    not. Token text arrives as sub-word fragments whose own leading spaces
    mark word starts, so only collapse runs of whitespace, never strip the
    single leading space of a fragment mid-stream.
    """
    out = []
    i = 0
    n = len(s)
    while i < n:
        if s[i] == "<":
            j = s.find(">", i + 1)
            if 0 < j <= i + 12 and ("-" in s[i + 1:j] or s[i + 1:j].isalpha()):
                i = j + 1
                continue
        out.append(s[i])
        i += 1
    t = "".join(out)
    while "  " in t:
        t = t.replace("  ", " ")
    return t


class _Base(Adapter):
    """Shared model loading, ctypes plumbing and the exit hack."""

    lib_default = "/home/ryan/build/parakeet.cpp/build/libparakeet.so"
    model_env = "PARAKEET_MODEL"
    model_default = ("/home/ryan/build/parakeet-models/"
                     "nemotron-3.5-asr-streaming-0.6b-f16.gguf")

    def __init__(self, **opts):
        super().__init__(**opts)
        self.lib_path = _opt(opts, "lib", "PARAKEET_LIB", self.lib_default)
        self.model_path = _opt(opts, "model", self.model_env,
                               self.model_default)
        self.device = _opt(opts, "device", "PARAKEET_DEVICE", "CUDA0")
        self.strip = _flag(opts, "strip_tags", "PARAKEET_STRIP_TAGS", True)
        self.exit_hack = _flag(opts, "exit_hack", "PARAKEET_EXIT_HACK", True)
        self._c = None
        self._ctx = None

    # -- lifecycle ---------------------------------------------------------
    def load(self):
        if not os.path.exists(self.lib_path):
            raise RuntimeError("libparakeet.so not found at %s — build it "
                               "(bench/04/engines/parakeet_cpp/BUILD.md)"
                               % self.lib_path)
        if not os.path.exists(self.model_path):
            raise RuntimeError("model not found at %s" % self.model_path)
        # PARAKEET_DEVICE is read by the library itself at backend init.
        if self.device:
            os.environ["PARAKEET_DEVICE"] = str(self.device)
        self._c = _bind(self.lib_path)
        self._ctx = self._c.parakeet_capi_load(self.model_path.encode())
        if not self._ctx:
            err = self._c.parakeet_capi_last_error(None)
            raise RuntimeError("parakeet_capi_load failed for %s: %s"
                               % (self.model_path,
                                  (err or b"").decode("utf-8", "replace")))
        self.version = "parakeet.cpp %s | %s | %s" % (
            self._build_version(), os.path.basename(self.model_path),
            self.device)
        if self.exit_hack:
            atexit.register(self._hard_exit)
        return None

    def _build_version(self):
        """The commit the .so was built from, if BUILD.md's sibling file has
        it; otherwise just the path. Cheap and never fatal."""
        pin = os.path.join(os.path.dirname(self.lib_path), "..", "COMMIT")
        try:
            with open(os.path.normpath(pin), "r", encoding="utf-8") as fh:
                return fh.read().strip()[:12]
        except Exception:
            return "unpinned"

    @staticmethod
    def _hard_exit():
        """Last atexit handler: skip the C++ static destructor (see module
        docstring). Everything is already flushed by the time we get here."""
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:
            pass
        os._exit(0)

    def shutdown(self):
        # Deliberately does NOT call parakeet_capi_free: freeing the CUDA
        # buffers is exactly what aborts. The OS reclaims the GPU.
        return None

    # -- helpers -----------------------------------------------------------
    def _take(self, ptr):
        if not ptr:
            return ""
        s = ctypes.cast(ptr, _CP).value or b""
        self._c.parakeet_capi_free_string(_VP(ptr))
        return s.decode("utf-8", "replace")

    @staticmethod
    def _to_f32(pcm_bytes):
        """PCM16LE bytes -> a ctypes float array in [-1, 1). stdlib only."""
        a = array.array("h")
        a.frombytes(pcm_bytes[:len(pcm_bytes) - (len(pcm_bytes) % 2)])
        if sys.byteorder == "big":
            a.byteswap()
        n = len(a)
        buf = (ctypes.c_float * n)()
        inv = 1.0 / 32768.0
        for i in range(n):
            buf[i] = a[i] * inv
        return buf, n

    def _clean(self, s):
        return _strip_tags(s) if self.strip else s


class ParakeetStream(_Base):
    """Cache-aware streaming: real partials, and <EOU>/<EOB> if the model has
    them."""

    name = "parakeet_stream"
    streaming = True
    # Declared per model, not per engine: only parakeet_realtime_eou_120m-v1
    # carries <EOU>=1024 / <EOB>=1025 in its vocabulary (docs/parity.md), so
    # only that checkpoint can emit one. The 0.6B nemotron streaming models
    # (vocab 13087 / 1025, no EOU token) cannot. Declaring True for a model
    # that never emits would make every run report a declared-vs-seen
    # disagreement that is not a finding, so the default is read off the
    # model and `--adapter-opt emits_eou=1|0` overrides it.
    emits_eou = False
    model_env = "PARAKEET_MODEL"

    def __init__(self, **opts):
        super().__init__(**opts)
        self.lang = _opt(opts, "lang", "PARAKEET_LANG", "") or ""
        declared = _opt(opts, "emits_eou", "PARAKEET_EMITS_EOU", None)
        if declared is None:
            self.emits_eou = "eou" in os.path.basename(self.model_path).lower()
        else:
            self.emits_eou = str(declared).strip().lower() not in (
                "0", "false", "no", "off")
        self._s = None
        self._text = ""
        self._events = []
        self._audio_s = 0.0

    def open(self, utt=None):
        self._text = ""
        self._events = []
        self._audio_s = 0.0
        if self.lang and hasattr(self._c, "parakeet_capi_stream_begin_lang"):
            self._s = self._c.parakeet_capi_stream_begin_lang(
                self._ctx, self.lang.encode())
        else:
            self._s = self._c.parakeet_capi_stream_begin(self._ctx)
        if not self._s:
            err = self._c.parakeet_capi_last_error(self._ctx)
            raise RuntimeError("parakeet_capi_stream_begin failed (not a "
                               "cache-aware streaming model?): %s"
                               % (err or b"").decode("utf-8", "replace"))

    def _drain_events(self, audio_time_s, wall_s):
        """Pull the typed <EOU>/<EOB> queue, if this C-API has it."""
        fn = getattr(self._c, "parakeet_capi_stream_drain_events", None)
        if fn is None or not self._s:
            return
        arr = _PEV()
        n = fn(self._s, ctypes.byref(arr))
        if n <= 0:
            return
        try:
            for i in range(n):
                ev = arr[i]
                kind = int(ev.kind)
                # <EOB> is a backchannel ("mm-hm"), not a turn end. RRRobot
                # ignores it (parakeet_cpp_stt.py) and so do we, but record
                # that it happened.
                self._events.append({
                    "type": "eou" if kind == EOU_TOKEN else "backchannel",
                    "text": self._clean(self._text).strip(),
                    "audio_time_s": (float(ev.time_sec) or None) or audio_time_s,
                    "wall_s": wall_s,
                    "eou_kind": kind,
                    "eou_frame": int(ev.frame),
                    "eou_model_time_s": round(float(ev.time_sec), 3),
                })
        finally:
            free = getattr(self._c, "parakeet_capi_free_events", None)
            if free is not None:
                free(arr)

    def feed(self, chunk, audio_time_end_s):
        buf, n = self._to_f32(chunk)
        if n == 0:
            return
        mask = ctypes.c_int(0)
        ptr = self._c.parakeet_capi_stream_feed(self._s, buf, n,
                                                ctypes.byref(mask))
        t = now()
        new = self._take(ptr)
        self._audio_s = audio_time_end_s
        if new:
            self._text += new
            self._events.append({
                "type": "partial",
                "text": self._clean(self._text).strip(),
                "audio_time_s": audio_time_end_s,
                "wall_s": t,
            })
        if mask.value & EOU_BIT:
            self._events.append({
                "type": "eou",
                "text": self._clean(self._text).strip(),
                "audio_time_s": audio_time_end_s,
                "wall_s": t,
                "eou_source": "feed_mask",
            })
        if mask.value & EOB_BIT:
            self._events.append({
                "type": "backchannel",
                "text": "",
                "audio_time_s": audio_time_end_s,
                "wall_s": t,
                "eou_source": "feed_mask",
            })
        self._drain_events(audio_time_end_s, t)

    def end_of_speech(self):
        tail = self._take(self._c.parakeet_capi_stream_finalize(self._s))
        t = now()
        if tail:
            self._text += tail
        # The library emits the streaming tail's <EOU> here, not during feed,
        # so drain before the final so the harness sees the eou first.
        self._drain_events(self._audio_s, t)
        self._events.append({
            "type": "final",
            "text": self._clean(self._text).strip(),
            "audio_time_s": self._audio_s,
            "wall_s": now(),
        })

    def events(self):
        out, self._events = self._events, []
        return iter(out)

    def close(self):
        if self._s:
            try:
                self._c.parakeet_capi_stream_free(_VP(self._s))
            except Exception:
                pass
            self._s = None
        self._text = ""
        self._events = []


class ParakeetTDT(BatchAdapter, _Base):
    """Offline TDT 0.6B: one transcribe call at end of speech.

    This is RRRobot's rescore path measured as an engine of its own
    (`cortex/engines/run-stt.sh:18-24`,
    `cortex/engines/parakeet_cpp_stt.py:53-64`). parakeet.cpp's TDT models are
    offline-only — they do not stream through the incremental API — so the
    partial columns are "n/a" by construction, which Part B allows.
    """

    name = "parakeet_tdt"
    streaming = False
    emits_eou = False
    model_env = "PARAKEET_TDT_MODEL"
    model_default = "/home/ryan/build/parakeet-models/tdt-0.6b-v2-f16.gguf"

    def __init__(self, **opts):
        BatchAdapter.__init__(self, **opts)
        _Base.__init__(self, **opts)
        self._buf = bytearray()
        self._events = []
        self._audio_s = 0.0
        # 0 = the model's default head, 1 = ctc, 2 = tdt.
        self.decoder = int(_opt(opts, "decoder", "PARAKEET_DECODER", 0) or 0)

    def open(self, utt=None):
        self._buf = bytearray()
        self._events = []
        self._audio_s = 0.0

    def transcribe(self, pcm):
        buf, n = self._to_f32(pcm)
        if n == 0:
            return ""
        ptr = self._c.parakeet_capi_transcribe_pcm(
            self._ctx, buf, n, SAMPLE_RATE, self.decoder)
        text = self._take(ptr)
        if not text:
            err = self._c.parakeet_capi_last_error(self._ctx)
            err = (err or b"").decode("utf-8", "replace")
            if err:
                raise RuntimeError("parakeet_capi_transcribe_pcm: %s" % err)
        return self._clean(text).strip()


def build(**opts):
    """`--engine parakeet_cpp` lands here. Default: the streaming model."""
    mode = str(opts.pop("mode", "") or
               os.environ.get("PARAKEET_MODE", "stream")).lower()
    if mode in ("tdt", "batch", "offline", "rescore"):
        return ParakeetTDT(**opts)
    return ParakeetStream(**opts)
