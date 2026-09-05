"""Task 04, Part C candidate 4: Whisper large-v3-turbo through CTranslate2
CUDA, via faster-whisper. Batch-only.

Whisper is an encoder-decoder model over a fixed 30 s log-mel window. It has
no streaming API, no incremental hypothesis and no endpoint detector, so this
adapter is deliberately the simplest thing the contract allows: `feed()`
buffers PCM16 bytes, `end_of_speech()` transcribes the whole buffer once, and
exactly one `final` event comes back. `streaming = False` and
`emits_eou = False`, so `stream_feed.py` writes "n/a" for every partial and
EOU metric. Per the brief that is the result, not a failure: this candidate
is the offline rescore path, and the number that matters from it is final
latency after end of speech, plus WER.

Engine build
------------
The PyPI `ctranslate2` aarch64 wheel is CPU-only (no CUDA symbols at all), so
this box runs a source build of CTranslate2 v4.8.2 with -DWITH_CUDA=ON
-DWITH_CUDNN=ON for sm_121, installed to /home/ryan/build/ct2-install, with
its Python bindings in /home/ryan/venvs/ct2. The full record, including the
CMake patch sm_121 needed, is bench/04/engines/ct2/BUILD.md.

Run it with that venv's interpreter:

    /home/ryan/venvs/ct2/bin/python bench/04/stream_feed.py --engine ct2 ...

The venv carries a .pth that dlopens the self-built CUDA library, so no
LD_LIBRARY_PATH is required. `load()` asserts CUDA is really there rather
than letting CTranslate2 fall back to the CPU and quietly report a
20x-slower number as if it were the GPU result.

Audio
-----
The harness hands over 16 kHz mono PCM16 little-endian bytes. This adapter
converts them to a float32 numpy array in [-1, 1) with the standard library
plus numpy and passes the array to faster-whisper. It deliberately does NOT
hand over a file path: there is no ffmpeg, sox or flac binary on this box,
and while faster-whisper's PyAV decode path does work here (measured, see
BUILD.md), decoding a file inside the measured window would charge the
engine for work the gateway will never do — the gateway already has the
samples in memory.

Options (`--adapter-opt k=v`)
----------------------------
  compute_type   float16 (default) or int8_float16, bfloat16, float32
  device         cuda (default)
  device_index   int, default 0
  model          HF repo id or a local CT2 model directory
  revision       HF revision; pinned by default to the sha this task measured
  beam_size      int, default 1 (greedy — what a voice gateway would use;
                 raise it and you are measuring a different operating point)
  language       default "en"; set to "" to let Whisper detect it, which
                 costs an extra encoder pass
  vad_filter     bool, default False. faster-whisper's Silero VAD runs on
                 the CPU through onnxruntime and would trim the audio before
                 the encoder sees it. Off, because Part B's harness defines
                 end of speech and the bake-off compares engines on the same
                 audio.
  temperature    float, default 0.0
  cpu_threads    int, passed through to CTranslate2
  num_workers    int, passed through to CTranslate2
"""

import struct

from .base import BatchAdapter, now

DEFAULT_MODEL = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
# The revision measured in bench/04/engines/ct2/BUILD.md. `Systran/faster-
# whisper-large-v3-turbo`, which the brief guessed at, does not exist;
# faster-whisper 1.2.1's own _MODELS table maps "large-v3-turbo" and "turbo"
# to mobiuslabsgmbh/..., which now redirects to dropbox-dash/... on the Hub.
DEFAULT_REVISION = "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"

SAMPLE_RATE = 16000


def _as_bool(v, default=False):
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    return str(v).strip().lower() in ("1", "true", "yes", "on", "y")


class CTranslate2WhisperAdapter(BatchAdapter):
    """Whisper large-v3-turbo, CTranslate2 CUDA, one final per utterance."""

    name = "ct2_whisper"
    streaming = False
    emits_eou = False

    def __init__(self, **opts):
        super().__init__(**opts)
        self.model = None
        self._np = None

        self.model_id = str(self.opts.get("model", DEFAULT_MODEL))
        rev = self.opts.get("revision", DEFAULT_REVISION)
        self.revision = None if rev in (None, "", "none") else str(rev)
        self.compute_type = str(self.opts.get("compute_type", "float16"))
        self.device = str(self.opts.get("device", "cuda"))
        self.device_index = int(self.opts.get("device_index", 0))
        self.beam_size = int(self.opts.get("beam_size", 1))
        lang = self.opts.get("language", "en")
        self.language = None if lang in (None, "", "auto") else str(lang)
        self.vad_filter = _as_bool(self.opts.get("vad_filter"), False)
        self.temperature = float(self.opts.get("temperature", 0.0))
        self.cpu_threads = int(self.opts.get("cpu_threads", 0))
        self.num_workers = int(self.opts.get("num_workers", 1))

        self.version = None
        self._last_info = None

    # -- lifecycle ---------------------------------------------------------
    def load(self):
        """Import the engine, check CUDA is real, build the model.

        Called once by the harness outside the measured window; the time it
        takes lands in the summary as `load_s`.
        """
        import numpy  # noqa: F401  (kept on self for the hot path)
        import ctranslate2
        import faster_whisper
        from faster_whisper import WhisperModel

        self._np = numpy

        if self.device == "cuda":
            n = ctranslate2.get_cuda_device_count()
            if n < 1:
                raise RuntimeError(
                    "CTranslate2 reports 0 CUDA devices. This is almost "
                    "certainly the CPU-only PyPI aarch64 wheel rather than "
                    "the source build; see bench/04/engines/ct2/BUILD.md. "
                    "Run with /home/ryan/venvs/ct2/bin/python, or pass "
                    "--adapter-opt device=cpu to measure the CPU path on "
                    "purpose."
                )
            supported = ctranslate2.get_supported_compute_types("cuda")
            if self.compute_type not in supported:
                raise RuntimeError(
                    "compute_type %r is not supported on this GPU; "
                    "supported: %s" % (self.compute_type, sorted(supported))
                )

        self.model = WhisperModel(
            self.model_id,
            revision=self.revision,
            device=self.device,
            device_index=self.device_index,
            compute_type=self.compute_type,
            cpu_threads=self.cpu_threads,
            num_workers=self.num_workers,
        )

        self.version = "ctranslate2 %s / faster-whisper %s / %s@%s / %s" % (
            ctranslate2.__version__,
            getattr(faster_whisper, "__version__", "?"),
            self.model_id,
            (self.revision or "main")[:12],
            self.compute_type,
        )
        return self.version

    # -- the one measured call --------------------------------------------
    def transcribe(self, pcm: bytes) -> str:
        """PCM16 mono little-endian -> transcript.

        `BatchAdapter.end_of_speech()` calls this with the whole utterance and
        turns the return value into the single `final` event, stamping its
        wall time straight after. Everything in here is inside the final
        latency the bake-off reports, which is why the conversion is a single
        numpy view and not a Python loop.
        """
        if self.model is None:
            raise RuntimeError("transcribe() before load()")

        np = self._np
        n = len(pcm) // 2
        if n == 0:
            return ""
        # Drop a trailing odd byte rather than let frombuffer raise; a
        # truncated chunk is a harness bug, not a reason to lose the row.
        audio = np.frombuffer(pcm[: n * 2], dtype="<i2").astype(np.float32)
        audio /= 32768.0

        segments, info = self.model.transcribe(
            audio,
            language=self.language,
            beam_size=self.beam_size,
            temperature=self.temperature,
            vad_filter=self.vad_filter,
            condition_on_previous_text=False,
            without_timestamps=True,
        )
        # `segments` is a generator; the decode happens here.
        text = " ".join(s.text.strip() for s in segments).strip()
        self._last_info = info
        return text

    # -- reporting ---------------------------------------------------------
    def info(self) -> dict:
        d = super().info()
        d.update({
            "model": self.model_id,
            "revision": self.revision,
            "compute_type": self.compute_type,
            "device": self.device,
            "device_index": self.device_index,
            "beam_size": self.beam_size,
            "language": self.language,
            "vad_filter": self.vad_filter,
            "temperature": self.temperature,
            "batch_only": True,
            "note": (
                "Whisper is an offline encoder-decoder over a 30 s window: no "
                "streaming API, no partials, no endpoint signal. Partial and "
                "EOU metrics are n/a by construction."
            ),
        })
        return d

    def shutdown(self):
        self.model = None
        return None


def build(**opts) -> CTranslate2WhisperAdapter:
    """The factory `stream_feed.py` calls, per README-adapters.md.

    `opts` is whatever `--adapter-opt k=v` gave, with int / float /
    true-false already coerced; the constructor reads the keys documented in
    the module docstring and copies all of them into `summary.json` verbatim.
    """
    return CTranslate2WhisperAdapter(**opts)
