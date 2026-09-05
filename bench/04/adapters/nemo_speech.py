"""Task 04 candidate 5: NVIDIA NeMo-Speech.cpp through its stable C ABI.

Two engines behind one module, the same shape as `parakeet_cpp.py`, because
NeMo-Speech.cpp is one library with two model roles and the bake-off measures
both:

  nemo_speech_stream   the cache-aware streaming recognizer
                       (`nemo_speech_asr_streaming_recognize` /
                       `_stream_push_f32` / `_stream_next` / `_stream_finish`),
                       with real interim results and, with `endpointing=1`,
                       the engine's own mid-stream end-of-utterance decision.
                       Default model: `nvidia/nemotron-speech-streaming-en-0.6b`
                       q8_0 — the English checkpoint RRRobot actually runs, and
                       the one mudler/parakeet.cpp cannot load (scoping.md §1,
                       §7.1: two GGUF dialects).
  nemo_speech_tdt      the offline Parakeet TDT 0.6B v3, batch-only, one
                       `nemo_speech_asr_recognize_f32` at end of speech. The
                       library rejects `--stream`/StreamingRecognize on this
                       encoder outright, so the partial columns are "n/a" by
                       construction.

`adapters/nemo_speech_stream.py` and `adapters/nemo_speech_tdt.py` are the
one-line modules that select one of these, so `--engine nemo_speech_stream`
and `--engine nemo_speech_tdt` both work. `--engine nemo_speech` defaults to
the streaming one; `--adapter-opt mode=tdt` gets the batch one from that name.

Nothing but the stdlib is imported at module import time, so
`stream_feed.py --dry-run` still works on a box with no install; `ctypes.CDLL`
happens in `load()`.

The C ABI is `include/nemo_speech/asr.h` from the release tarball: opaque
handles, size-prefixed append-only POD config structs, thread-local
`nemo_speech_asr_last_error()`. Every input struct is zeroed and has `size`
set to `ctypes.sizeof(...)`, which is what the header asks for; the runtime
defaults any field a shorter struct does not carry.

Options (`--adapter-opt k=v`), each with an env fallback so `run.sh` can set
them:

  prefix=DIR      the extracted release tree     $NEMO_SPEECH_PREFIX
                  (default /home/ryan/build/nemo-speech/
                   nemo-speech-0.1.0-linux-aarch64-cuda13)
  lib=PATH        libnemo_speech_asr_c.so.1     $NEMO_SPEECH_LIB
                  (default <prefix>/lib/libnemo_speech_asr_c.so.1)
  model=PATH      the .gguf to load             $NEMO_SPEECH_MODEL /
                                                $NEMO_SPEECH_TDT_MODEL
  gpu=N           CUDA device index, -1 = CPU   $NEMO_SPEECH_GPU  (default 0)
  lang=CODE       language code / prompt for the multilingual checkpoint,
                  e.g. en-US. Empty = the model's default.
                                                $NEMO_SPEECH_LANG
  punctuation=1   automatic punctuation and casing (the library's default;
                  set 0 for `--no-punctuation`)  $NEMO_SPEECH_PNC
  interim=1       ask for interim results (streaming only, default on)
  endpointing=0|1 the engine's own mid-stream EOU. Off by default because it
                  changes the transcript (it finalizes a segment and starts a
                  new one mid-utterance), so the WER row and the EOU row are
                  two separate runs, not one.   $NEMO_SPEECH_ENDPOINTING
  eou_ms=N        trailing silence before that EOU, ms (library default 800)
                                                $NEMO_SPEECH_EOU_MS
  vad_model=PATH  Silero VAD GGUF; only then can endpointing ride the VAD
                  timeline instead of token silence
                                                $NEMO_SPEECH_VAD_MODEL
  vad_based=0|1   use the VAD timeline for endpointing (needs vad_model)
  rnnt_right_context=N  cache-aware R: 1 = the low-latency preset the CLI
                  uses, -1 = the model's maximum. Default: library default.
  words=0|1       ask for word time offsets; the streaming adapter uses them
                  for `audio_time_s` when `audio_processed` is 0. Default on.

The EOU model
-------------
`--adapter-opt model=eou` is accepted and *fails with an explanatory error*:
NVIDIA publishes `nvidia/parakeet_realtime_eou_120m-v1` as a `.nemo`
checkpoint only — there is no NVIDIA GGUF of it, it is not in
`share/nemo-speech/model-index.json`, and mudler's `realtime_eou_120m-v1-f16.gguf`
is the other GGUF dialect (`general.architecture=parakeet`), which this
runtime rejects by name. NeMo-Speech.cpp's end-of-utterance signal is
therefore the *rule-based* endpointer (`endpointing=1`), not a learned `<EOU>`
token. See `bench/04/engines/nemo_speech/BUILD.md` §2.

Audio
-----
The harness hands over PCM16 mono little-endian bytes; the library wants mono
float32 (and resamples 8-96 kHz itself, so we pass 16000 explicitly). The
conversion is stdlib `array` + `ctypes`: no numpy, no soundfile, no ffmpeg,
none of which this box has for audio (README-adapters.md, "Audio on this box").
"""

import array
import ctypes
import os
import sys

from .base import Adapter, BatchAdapter, now

__all__ = ["NemoSpeechStream", "NemoSpeechTDT", "build"]

SAMPLE_RATE = 16000

PREFIX_DEFAULT = ("/home/ryan/build/nemo-speech/"
                  "nemo-speech-0.1.0-linux-aarch64-cuda13")
MODELS_DEFAULT = "/home/ryan/build/nemo-speech/models"
EN_DEFAULT = (MODELS_DEFAULT +
              "/nvidia/nemotron-speech-streaming-en-0.6b"
              "/ebe59e5a817142986528bbbee5dba8db7b38ed50"
              "/nemotron-speech-streaming-en-0.6b.q8_0.gguf")
TDT_DEFAULT = (MODELS_DEFAULT +
               "/nvidia/parakeet-tdt-0.6b-v3"
               "/541d1f99c6b0c3cd0b11a95167540bb8edefd82b"
               "/parakeet-tdt-0.6b-v3.q8_0.gguf")

OK = 0
_STATUS = {0: "OK", 1: "INVALID_ARGUMENT", 2: "OUT_OF_MEMORY",
           3: "RUNTIME", 4: "CANCELLED"}

_SZ = ctypes.c_size_t
_I32 = ctypes.c_int32
_F32 = ctypes.c_float
_B = ctypes.c_bool
_CP = ctypes.c_char_p
_VP = ctypes.c_void_p
_PF = ctypes.POINTER(ctypes.c_float)


# ---------------------------------------------------------------- the structs
# include/nemo_speech/asr.h, v1. Every one starts with `size`; ctypes'
# natural alignment matches the C compiler's for these POD layouts.

class _Backend(ctypes.Structure):
    _fields_ = [("size", _SZ), ("gpu", _I32)]


class _Model(ctypes.Structure):
    _fields_ = [("size", _SZ), ("path", _CP), ("name", _CP)]


class _Streaming(ctypes.Structure):
    _fields_ = [("size", _SZ), ("chunk_size", _F32),
                ("ctc_left_padding", _F32), ("ctc_right_padding", _F32),
                ("rnnt_right_context", _I32)]


class _Decoder(ctypes.Structure):
    _fields_ = [("size", _SZ), ("kind", _I32),
                ("flashlight_lm", _CP), ("flashlight_lexicon", _CP),
                ("flashlight_tokenizer", _CP),
                ("beam_size", _I32), ("beam_size_token", _I32),
                ("beam_threshold", ctypes.c_double),
                ("lm_weight", ctypes.c_double),
                ("word_insertion_score", ctypes.c_double),
                ("max_boost", ctypes.c_double)]


class _Vad(ctypes.Structure):
    _fields_ = [("size", _SZ), ("model_path", _CP), ("enable_masking", _B),
                ("onset", _F32), ("offset", _F32)]


class _Endpointing(ctypes.Structure):
    _fields_ = [("size", _SZ), ("enable", _B), ("vad_based", _B),
                ("stop_history_eou_ms", _I32)]


class _Postproc(ctypes.Structure):
    _fields_ = [("size", _SZ), ("profanity_list_path", _CP),
                ("itn_model_dir", _CP), ("pnc_model_path", _CP)]


class _Diar(ctypes.Structure):
    _fields_ = [("size", _SZ), ("model_path", _CP), ("chunk_frames", _I32),
                ("right_context_frames", _I32), ("left_context_frames", _I32),
                ("fifo_frames", _I32), ("spkcache_frames", _I32),
                ("update_period_frames", _I32)]


class _Batching(ctypes.Structure):
    _fields_ = [("size", _SZ), ("enable", _B), ("max_batch_size", _I32),
                ("max_queue_delay_us", _I32), ("max_queue_depth", _I32),
                ("ingress_cohort_delay_us", _I32), ("state_arena_slots", _I32)]


class _RecogCfg(ctypes.Structure):
    _fields_ = [("size", _SZ),
                ("backend", ctypes.POINTER(_Backend)),
                ("model", ctypes.POINTER(_Model)),
                ("streaming", ctypes.POINTER(_Streaming)),
                ("decoder", ctypes.POINTER(_Decoder)),
                ("vad", ctypes.POINTER(_Vad)),
                ("endpointing", ctypes.POINTER(_Endpointing)),
                ("postproc", ctypes.POINTER(_Postproc)),
                ("diar", ctypes.POINTER(_Diar)),
                ("batching", ctypes.POINTER(_Batching))]


class _SpeechContext(ctypes.Structure):
    _fields_ = [("size", _SZ), ("phrases", ctypes.POINTER(_CP)),
                ("phrase_count", _SZ), ("boost", _F32)]


class _Options(ctypes.Structure):
    _fields_ = [("size", _SZ),
                ("request_id", _CP),
                ("language_code", _CP),
                ("interim_results", _B),
                ("enable_word_time_offsets", _B),
                ("enable_automatic_punctuation", _B),
                ("verbatim_transcripts", _B),
                ("profanity_filter", _B),
                ("stop_history_eou_ms", _I32),
                ("speech_contexts", ctypes.POINTER(_SpeechContext)),
                ("speech_context_count", _SZ),
                ("max_alternatives", _I32),
                ("enable_speaker_diarization", _B),
                ("max_speaker_count", _I32)]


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
    """dlopen libnemo_speech_asr_c.so and declare the symbols we use."""
    c = ctypes.CDLL(lib_path)
    c.nemo_speech_asr_create.restype = _I32
    c.nemo_speech_asr_create.argtypes = [ctypes.POINTER(_RecogCfg),
                                         ctypes.POINTER(_VP)]
    c.nemo_speech_asr_destroy.restype = None
    c.nemo_speech_asr_destroy.argtypes = [_VP]
    c.nemo_speech_asr_last_error.restype = _CP
    c.nemo_speech_asr_last_error.argtypes = []
    c.nemo_speech_asr_version.restype = _CP
    c.nemo_speech_asr_version.argtypes = []

    c.nemo_speech_asr_recognition_options_default.restype = _Options
    c.nemo_speech_asr_recognition_options_default.argtypes = []

    c.nemo_speech_asr_recognize_f32.restype = _I32
    c.nemo_speech_asr_recognize_f32.argtypes = [
        _VP, ctypes.POINTER(_Options), _PF, _SZ, _I32, ctypes.POINTER(_VP)]

    c.nemo_speech_asr_streaming_recognize.restype = _I32
    c.nemo_speech_asr_streaming_recognize.argtypes = [
        _VP, ctypes.POINTER(_Options), ctypes.POINTER(_VP)]
    c.nemo_speech_asr_stream_push_f32.restype = _I32
    c.nemo_speech_asr_stream_push_f32.argtypes = [_VP, _PF, _SZ, _I32]
    c.nemo_speech_asr_stream_force_endpoint.restype = _I32
    c.nemo_speech_asr_stream_force_endpoint.argtypes = [_VP]
    c.nemo_speech_asr_stream_finish.restype = _I32
    c.nemo_speech_asr_stream_finish.argtypes = [_VP]
    c.nemo_speech_asr_stream_next.restype = _I32
    c.nemo_speech_asr_stream_next.argtypes = [_VP, ctypes.POINTER(_VP)]
    c.nemo_speech_asr_stream_close.restype = None
    c.nemo_speech_asr_stream_close.argtypes = [_VP]

    c.nemo_speech_asr_result_is_final.restype = _B
    c.nemo_speech_asr_result_is_final.argtypes = [_VP]
    c.nemo_speech_asr_result_audio_processed.restype = _F32
    c.nemo_speech_asr_result_audio_processed.argtypes = [_VP]
    c.nemo_speech_asr_result_alternative_count.restype = _SZ
    c.nemo_speech_asr_result_alternative_count.argtypes = [_VP]
    c.nemo_speech_asr_result_transcript.restype = _CP
    c.nemo_speech_asr_result_transcript.argtypes = [_VP, _SZ]
    c.nemo_speech_asr_result_confidence.restype = _F32
    c.nemo_speech_asr_result_confidence.argtypes = [_VP, _SZ]
    c.nemo_speech_asr_result_word_count.restype = _SZ
    c.nemo_speech_asr_result_word_count.argtypes = [_VP, _SZ]
    c.nemo_speech_asr_result_word_end_time.restype = _I32
    c.nemo_speech_asr_result_word_end_time.argtypes = [_VP, _SZ, _SZ]
    c.nemo_speech_asr_result_destroy.restype = None
    c.nemo_speech_asr_result_destroy.argtypes = [_VP]
    return c


class _Base(Adapter):
    """Shared recognizer creation and ctypes plumbing."""

    model_env = "NEMO_SPEECH_MODEL"
    model_default = EN_DEFAULT

    def __init__(self, **opts):
        super().__init__(**opts)
        self.prefix = _opt(opts, "prefix", "NEMO_SPEECH_PREFIX",
                           PREFIX_DEFAULT)
        self.lib_path = _opt(opts, "lib", "NEMO_SPEECH_LIB",
                             os.path.join(self.prefix, "lib",
                                          "libnemo_speech_asr_c.so.1"))
        self.model_path = _opt(opts, "model", self.model_env,
                               self.model_default)
        self.gpu = int(_opt(opts, "gpu", "NEMO_SPEECH_GPU", 0) or 0)
        self.lang = _opt(opts, "lang", "NEMO_SPEECH_LANG", "") or ""
        self.pnc = _flag(opts, "punctuation", "NEMO_SPEECH_PNC", True)
        self.words = _flag(opts, "words", "NEMO_SPEECH_WORDS", True)
        self.vad_model = _opt(opts, "vad_model", "NEMO_SPEECH_VAD_MODEL",
                              "") or ""
        rrc = _opt(opts, "rnnt_right_context",
                   "NEMO_SPEECH_RNNT_RIGHT_CONTEXT", None)
        self.rnnt_right_context = None if rrc is None else int(rrc)
        self._c = None
        self._rec = None
        # Config structs are copied by nemo_speech_asr_create, but keep them
        # alive anyway: the encoded bytes behind every char* must outlive the
        # call, and Python would otherwise free them mid-call.
        self._keep = []

    # -- lifecycle ---------------------------------------------------------
    def _err(self):
        try:
            return (self._c.nemo_speech_asr_last_error()
                    or b"").decode("utf-8", "replace")
        except Exception:
            return ""

    def _check(self, status, what):
        if status != OK:
            raise RuntimeError("%s: %s (%s)"
                               % (what, self._err(),
                                  _STATUS.get(status, status)))

    def _endpointing_cfg(self):
        """Overridden by the streaming adapter; the batch one has none."""
        return None

    def load(self):
        if str(self.model_path).strip().lower() in ("eou", "eou_120m",
                                                    "realtime_eou"):
            raise RuntimeError(
                "there is no NVIDIA GGUF of parakeet_realtime_eou_120m-v1: "
                "the Hub repo nvidia/parakeet_realtime_eou_120m-v1 "
                "@a7e2b4629593dce0ec19f600e00e9904353fda2d ships the .nemo "
                "checkpoint only, the model is absent from "
                "share/nemo-speech/model-index.json, and mudler's "
                "realtime_eou_120m-v1-f16.gguf is the other GGUF dialect "
                "(general.architecture=parakeet), which this runtime rejects. "
                "NeMo-Speech.cpp's end-of-utterance signal is the rule-based "
                "endpointer: --adapter-opt endpointing=1. See "
                "bench/04/engines/nemo_speech/BUILD.md section 2.")
        if not os.path.exists(self.lib_path):
            raise RuntimeError(
                "libnemo_speech_asr_c.so.1 not found at %s — extract the "
                "release tarball (bench/04/engines/nemo_speech/BUILD.md)"
                % self.lib_path)
        if not os.path.exists(self.model_path):
            raise RuntimeError("model not found at %s (nemo-speech pull …)"
                               % self.model_path)
        self._c = _bind(self.lib_path)

        backend = _Backend(size=ctypes.sizeof(_Backend), gpu=self.gpu)
        mpath = self.model_path.encode()
        model = _Model(size=ctypes.sizeof(_Model), path=mpath, name=None)
        self._keep += [backend, model, mpath]

        cfg = _RecogCfg(size=ctypes.sizeof(_RecogCfg))
        cfg.backend = ctypes.pointer(backend)
        cfg.model = ctypes.pointer(model)

        if self.rnnt_right_context is not None:
            st = _Streaming(size=ctypes.sizeof(_Streaming),
                            chunk_size=0.0, ctc_left_padding=0.0,
                            ctc_right_padding=0.0,
                            rnnt_right_context=self.rnnt_right_context)
            self._keep.append(st)
            cfg.streaming = ctypes.pointer(st)
        if self.vad_model:
            vp = self.vad_model.encode()
            vad = _Vad(size=ctypes.sizeof(_Vad), model_path=vp,
                       enable_masking=False, onset=0.5, offset=0.3)
            self._keep += [vad, vp]
            cfg.vad = ctypes.pointer(vad)
        ep = self._endpointing_cfg()
        if ep is not None:
            self._keep.append(ep)
            cfg.endpointing = ctypes.pointer(ep)
        self._keep.append(cfg)

        rec = _VP()
        self._check(self._c.nemo_speech_asr_create(ctypes.byref(cfg),
                                                   ctypes.byref(rec)),
                    "nemo_speech_asr_create(%s)" % self.model_path)
        if not rec:
            raise RuntimeError("nemo_speech_asr_create returned a null "
                               "recognizer for %s" % self.model_path)
        self._rec = rec
        self.version = "NeMo-Speech.cpp %s | %s | %s" % (
            (self._c.nemo_speech_asr_version() or b"?").decode(),
            os.path.basename(self.model_path),
            "cpu" if self.gpu < 0 else "cuda:%d" % self.gpu)
        return None

    def _options(self, interim=False):
        o = self._c.nemo_speech_asr_recognition_options_default()
        o.size = ctypes.sizeof(_Options)
        o.interim_results = bool(interim)
        o.enable_word_time_offsets = bool(self.words)
        o.enable_automatic_punctuation = bool(self.pnc)
        if self.lang:
            self._lang_buf = self.lang.encode()
            o.language_code = self._lang_buf
        return o

    def shutdown(self):
        # Free the recognizer while the CUDA driver is still up. Unlike
        # parakeet.cpp this one tears down cleanly (BUILD.md section 3), so no
        # os._exit hack is needed here.
        if self._rec:
            try:
                self._c.nemo_speech_asr_destroy(self._rec)
            except Exception:
                pass
            self._rec = None
        return None

    # -- helpers -----------------------------------------------------------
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

    def _read_result(self, res):
        """Pull what we need out of a result handle and destroy it."""
        c = self._c
        text = ""
        if c.nemo_speech_asr_result_alternative_count(res):
            text = (c.nemo_speech_asr_result_transcript(res, 0)
                    or b"").decode("utf-8", "replace")
        final = bool(c.nemo_speech_asr_result_is_final(res))
        audio = float(c.nemo_speech_asr_result_audio_processed(res))
        if audio <= 0.0 and self.words:
            # audio_processed is the stream's own clock; fall back to the last
            # word end time (ms) when the build reports 0 for a result.
            n = c.nemo_speech_asr_result_word_count(res, 0)
            if n:
                audio = c.nemo_speech_asr_result_word_end_time(
                    res, 0, n - 1) / 1000.0
        c.nemo_speech_asr_result_destroy(res)
        return text, final, (audio if audio > 0.0 else None)


class NemoSpeechStream(_Base):
    """Cache-aware streaming: interim results, and the rule-based endpointer's
    mid-stream final as the engine's own EOU vote."""

    name = "nemo_speech_stream"
    streaming = True
    emits_eou = False          # set True by __init__ when endpointing=1
    model_env = "NEMO_SPEECH_MODEL"
    model_default = EN_DEFAULT

    def __init__(self, **opts):
        super().__init__(**opts)
        self.interim = _flag(opts, "interim", "NEMO_SPEECH_INTERIM", True)
        self.endpointing = _flag(opts, "endpointing",
                                 "NEMO_SPEECH_ENDPOINTING", False)
        self.eou_ms = int(_opt(opts, "eou_ms", "NEMO_SPEECH_EOU_MS", 0) or 0)
        self.vad_based = _flag(opts, "vad_based", "NEMO_SPEECH_VAD_BASED",
                               False)
        # The only end-of-utterance signal this engine has is the endpointer,
        # so declaring one is exactly "endpointing is on".
        self.emits_eou = bool(self.endpointing)
        self._s = None
        self._events = []
        self._committed = ""     # text of segments the endpointer already cut
        self._last = ""          # newest interim/final text of this segment
        self._audio_s = 0.0
        self._fed_s = 0.0

    def _endpointing_cfg(self):
        if not self.endpointing:
            return None
        return _Endpointing(size=ctypes.sizeof(_Endpointing),
                            enable=True,
                            vad_based=bool(self.vad_based and self.vad_model),
                            stop_history_eou_ms=self.eou_ms)

    def _text(self):
        return " ".join(t for t in (self._committed, self._last) if t).strip()

    def open(self, utt=None):
        self._events = []
        self._committed = ""
        self._last = ""
        self._audio_s = 0.0
        self._fed_s = 0.0
        o = self._options(interim=self.interim)
        if self.eou_ms:
            o.stop_history_eou_ms = self.eou_ms
        self._o = o              # must outlive the call
        s = _VP()
        self._check(self._c.nemo_speech_asr_streaming_recognize(
            self._rec, ctypes.byref(o), ctypes.byref(s)),
            "nemo_speech_asr_streaming_recognize")
        if not s:
            raise RuntimeError("streaming_recognize returned a null stream "
                               "(offline-only encoder?)")
        self._s = s

    def _drain(self, finishing=False):
        """`next()` until it says 'need more audio'. One event per result."""
        c = self._c
        while True:
            res = _VP()
            st = c.nemo_speech_asr_stream_next(self._s, ctypes.byref(res))
            t = now()
            self._check(st, "nemo_speech_asr_stream_next")
            if not res:
                return
            text, is_final, audio = self._read_result(res)
            if audio is not None:
                self._audio_s = audio
            at = audio if audio is not None else self._fed_s
            # `audio_processed` is this stream's own clock and it tracks the
            # audio we pushed exactly; but its float value and the harness's
            # running sum of 80 ms chunks disagree in the last bit, which
            # makes the harness charge an event to the *next* chunk boundary
            # and report a latency of about -80 ms. When the two agree to
            # within half a chunk, report the harness's own boundary, which
            # is the number the latency is measured against.
            if abs(at - self._fed_s) < 0.04:
                at = self._fed_s
            if is_final and not finishing:
                # The endpointer cut the utterance here: this is the engine's
                # own end-of-utterance decision, mid-stream, and the segment
                # text is committed. Emit the eou, keep feeding.
                self._committed = (self._committed + " " + text).strip()
                self._last = ""
                self._events.append({
                    "type": "eou",
                    "text": self._text(),
                    "audio_time_s": at,
                    "wall_s": t,
                    "eou_source": "endpointer_is_final",
                    "segment_text": text,
                })
            elif is_final:
                self._last = text
                self._events.append({
                    "type": "final",
                    "text": self._text(),
                    "audio_time_s": at,
                    "wall_s": t,
                })
            else:
                self._last = text
                self._events.append({
                    "type": "partial",
                    "text": self._text(),
                    "audio_time_s": at,
                    "wall_s": t,
                })

    def feed(self, chunk, audio_time_end_s):
        buf, n = self._to_f32(chunk)
        self._fed_s = audio_time_end_s
        if n == 0:
            return
        self._check(self._c.nemo_speech_asr_stream_push_f32(
            self._s, buf, n, SAMPLE_RATE), "nemo_speech_asr_stream_push_f32")
        self._drain()

    def end_of_speech(self):
        self._check(self._c.nemo_speech_asr_stream_finish(self._s),
                    "nemo_speech_asr_stream_finish")
        self._drain(finishing=True)
        # finish() always yields the end-of-stream final, but be explicit: if
        # the endpointer had already cut everything there may be no trailing
        # segment, and the harness still needs exactly one final.
        if not any(e["type"] == "final" for e in self._events):
            self._events.append({
                "type": "final",
                "text": self._text(),
                "audio_time_s": self._audio_s or self._fed_s,
                "wall_s": now(),
                "note": "synthesised: finish() produced no trailing result",
            })

    def events(self):
        out, self._events = self._events, []
        return iter(out)

    def close(self):
        if self._s:
            try:
                self._c.nemo_speech_asr_stream_close(self._s)
            except Exception:
                pass
            self._s = None
        self._events = []


class NemoSpeechTDT(BatchAdapter, _Base):
    """Offline Parakeet TDT 0.6B v3: one recognize_f32 at end of speech.

    The library rejects StreamingRecognize on this encoder outright —
    "this transducer encoder is offline-only and cannot serve
    StreamingRecognize" — so the partial columns are "n/a" by construction,
    which Part B allows.
    """

    name = "nemo_speech_tdt"
    streaming = False
    emits_eou = False
    model_env = "NEMO_SPEECH_TDT_MODEL"
    model_default = TDT_DEFAULT

    def __init__(self, **opts):
        BatchAdapter.__init__(self, **opts)
        _Base.__init__(self, **opts)
        self._buf = bytearray()
        self._events = []
        self._audio_s = 0.0

    def open(self, utt=None):
        self._buf = bytearray()
        self._events = []
        self._audio_s = 0.0

    def transcribe(self, pcm):
        buf, n = self._to_f32(pcm)
        if n == 0:
            return ""
        o = self._options(interim=False)
        res = _VP()
        self._check(self._c.nemo_speech_asr_recognize_f32(
            self._rec, ctypes.byref(o), buf, n, SAMPLE_RATE,
            ctypes.byref(res)), "nemo_speech_asr_recognize_f32")
        if not res:
            return ""
        text, _final, _audio = self._read_result(res)
        return text.strip()


def build(**opts):
    """`--engine nemo_speech` lands here. Default: the streaming model."""
    mode = str(opts.pop("mode", "") or
               os.environ.get("NEMO_SPEECH_MODE", "stream")).lower()
    if mode in ("tdt", "batch", "offline", "rescore"):
        return NemoSpeechTDT(**opts)
    return NemoSpeechStream(**opts)
