"""`--engine onnx` / `sherpa`: sherpa-onnx over ONNX Runtime.

Task 04 Part C candidate 3. Build, wheel provenance and the CUDA answer:
`bench/04/engines/onnx/BUILD.md`.

Streaming model
    `sherpa-onnx-nemotron-speech-streaming-en-0.6b-160ms-int8-2026-04-25`,
    the ONNX int8 export of the same `nvidia/nemotron-speech-streaming-en-0.6b`
    the baseline and candidate 2 use, pulled from sherpa-onnx's `asr-models`
    release (URL and sha256 in BUILD.md). 160 ms encoder chunk.

Provider
    **CPU.** `onnxruntime-gpu` 1.29.0's aarch64 wheel *is* a CUDA 13 build
    and its CUDAExecutionProvider does load on sm_121 (BUILD.md, part 1) —
    but sherpa-onnx does not use it. The PyPI `sherpa-onnx` wheel bundles its
    own ONNX Runtime compiled without GPU support, and asking for
    `provider=cuda` prints

        Please compile with -DSHERPA_ONNX_ENABLE_GPU=ON.
        Available providers: CPUExecutionProvider, . Fallback to cpu!

    and runs on CPU anyway. The `+cuda` aarch64 wheel k2-fsa publishes is a
    JetPack 4 build (ORT 1.11.0, libcudart.so.10.2, cubins for sm_53/62/72
    only, no PTX) and cannot run here at all. So `provider` is recorded but
    the honest answer is CPU until sherpa-onnx is built from source against
    onnxruntime-gpu 1.29. `provider_actual` in the summary says which ran.

Options (`--adapter-opt k=v`)

  model         model directory (default: the nemotron 160 ms export above)
  provider      "cpu" (default) | "cuda" | "trt". Recorded verbatim; see above.
  num_threads   4
  endpoint      1 — enable sherpa's endpoint detection (see below)
  rule1 / rule2 / rule3
                2.4 / 1.2 / 20.0, sherpa's trailing-silence rules in seconds

End of utterance
  `emits_eou = True`, with a caveat worth carrying into Part E: sherpa-onnx's
  `is_endpoint()` is a **trailing-silence rule**, not a learned end-of-turn
  head. Rule 1 fires after `rule1` seconds of silence with nothing decoded,
  rule 2 after `rule2` seconds of silence *after* something was decoded, rule
  3 on utterance length. On a LibriSpeech utterance, which is trimmed, it
  fires roughly `rule2` seconds after the last speech frame and therefore
  *after* the harness's end of speech; on microphone audio with real trailing
  silence it fires while audio is still arriving. It is a vote, not a
  prediction.

Run it with the ONNX venv's interpreter, since the harness is stdlib:

    /home/ryan/venvs/onnx/bin/python bench/04/stream_feed.py --engine onnx \
        --manifest bench/04/corpus/manifest.tsv --limit 3
"""

import os
import queue
import threading

from .base import Adapter, BatchAdapter, now

MODELS = "/home/ryan/build/sherpa-models"
STREAMING_MODEL = os.path.join(
    MODELS, "sherpa-onnx-nemotron-speech-streaming-en-0.6b-160ms-int8-2026-04-25")
TDT_MODEL = os.path.join(MODELS, "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8")

_SENTINEL = object()


def _files(model_dir):
    out = {}
    for key, stem in (("tokens", "tokens.txt"), ("encoder", "encoder"),
                      ("decoder", "decoder"), ("joiner", "joiner")):
        if key == "tokens":
            out[key] = os.path.join(model_dir, stem)
            continue
        for suffix in (".int8.onnx", ".onnx"):
            p = os.path.join(model_dir, stem + suffix)
            if os.path.exists(p):
                out[key] = p
                break
        else:
            raise RuntimeError("no %s*.onnx in %s (see "
                               "bench/04/engines/onnx/BUILD.md)" % (stem, model_dir))
    if not os.path.exists(out["tokens"]):
        raise RuntimeError("no tokens.txt in %s" % model_dir)
    return out


def _provider_actual(requested):
    """What ONNX Runtime inside sherpa-onnx can actually offer."""
    try:
        import sherpa_onnx  # noqa: F401
    except Exception:
        return "unknown"
    # sherpa-onnx bundles its own libonnxruntime; the PyPI wheel is CPU-only
    # and silently falls back. Detect it by looking for the CUDA provider
    # library next to the bundled runtime.
    import sherpa_onnx as so
    libdir = os.path.join(os.path.dirname(os.path.abspath(so.__file__)), "lib")
    has_cuda = os.path.exists(os.path.join(libdir, "libonnxruntime_providers_cuda.so"))
    if str(requested).lower() in ("cuda", "trt") and has_cuda:
        return str(requested).lower()
    if str(requested).lower() in ("cuda", "trt"):
        return "cpu (fallback: sherpa-onnx built without -DSHERPA_ONNX_ENABLE_GPU=ON)"
    return "cpu"


# --------------------------------------------------------------- streaming
class SherpaOnnxStreaming(Adapter):
    name = "onnx_sherpa"
    streaming = True
    emits_eou = True            # sherpa's silence-rule endpoint, see docstring

    DEFAULTS = {"model": STREAMING_MODEL, "provider": "cpu", "num_threads": 4,
                "endpoint": 1, "rule1": 2.4, "rule2": 1.2, "rule3": 20.0}

    def __init__(self, **opts):
        super().__init__(**opts)
        o = dict(self.DEFAULTS)
        o.update(self.opts)
        self.opts = o
        self.rec = None

    def load(self):
        import sherpa_onnx
        f = _files(str(self.opts["model"]))
        self.rec = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=f["tokens"], encoder=f["encoder"], decoder=f["decoder"],
            joiner=f["joiner"],
            num_threads=int(self.opts["num_threads"]),
            provider=str(self.opts["provider"]),
            decoding_method="greedy_search",
            enable_endpoint_detection=bool(int(self.opts["endpoint"])),
            rule1_min_trailing_silence=float(self.opts["rule1"]),
            rule2_min_trailing_silence=float(self.opts["rule2"]),
            rule3_min_utterance_length=float(self.opts["rule3"]),
        )
        actual = _provider_actual(self.opts["provider"])
        self.opts["provider_actual"] = actual
        self.version = "sherpa-onnx %s / provider=%s (actual %s) / %s" % (
            sherpa_onnx.__version__, self.opts["provider"], actual,
            os.path.basename(str(self.opts["model"])))
        self.emits_eou = bool(int(self.opts["endpoint"]))

    def open(self, utt=None):
        self._q = queue.Queue()
        self._out = queue.Queue()
        self._err = []
        self._stream = self.rec.create_stream()
        self._last = ""
        self._worker = threading.Thread(target=self._run, daemon=True,
                                        name="sherpa-stream")
        self._worker.start()

    def feed(self, chunk: bytes, audio_time_end_s: float):
        self._q.put((chunk, audio_time_end_s, False))

    def end_of_speech(self):
        self._q.put((b"", None, True))
        self._worker.join(timeout=60.0)
        if self._err:
            raise self._err[0]

    def events(self):
        out = []
        while True:
            try:
                out.append(self._out.get_nowait())
            except queue.Empty:
                break
        return iter(out)

    def close(self):
        if getattr(self, "_q", None) is not None:
            self._q.put(_SENTINEL)
        w = getattr(self, "_worker", None)
        if w is not None and w.is_alive():
            w.join(timeout=5.0)
        self._worker = None
        self._stream = None

    def _run(self):
        try:
            self._loop()
        except BaseException as e:
            self._err.append(e)

    def _loop(self):
        import numpy as np
        sr = 16000
        st = self._stream
        rec = self.rec
        while True:
            item = self._q.get()
            if item is _SENTINEL:
                return
            chunk, t_end, is_eos = item
            if chunk:
                samples = np.frombuffer(chunk, dtype="<i2").astype("float32") / 32768.0
                st.accept_waveform(sr, samples)
            if is_eos:
                st.input_finished()
            while rec.is_ready(st):
                rec.decode_stream(st)
            wall = now()
            txt = rec.get_result(st)
            if txt != self._last:
                self._last = txt
                self._out.put({"type": "final" if is_eos else "partial",
                               "text": txt, "audio_time_s": t_end, "wall_s": wall})
            elif is_eos:
                self._out.put({"type": "final", "text": txt,
                               "audio_time_s": None, "wall_s": wall})
            if self.emits_eou and rec.is_endpoint(st):
                self._out.put({"type": "eou", "text": "",
                               "audio_time_s": t_end, "wall_s": now(),
                               "is_endpoint": True})
            if is_eos:
                return


# ------------------------------------------------------------- batch-only
class SherpaOnnxOffline(BatchAdapter):
    """`--engine onnx_parakeet_tdt`: the parakeet TDT 0.6B v3 int8 ONNX export
    through sherpa-onnx's offline recogniser. No streaming, no EOU: one
    final per utterance, which is what a rescore path looks like.
    """

    name = "onnx_parakeet_tdt"
    streaming = False
    emits_eou = False

    DEFAULTS = {"model": TDT_MODEL, "provider": "cpu", "num_threads": 4}

    def __init__(self, **opts):
        super().__init__(**opts)
        o = dict(self.DEFAULTS)
        o.update(self.opts)
        self.opts = o
        self.rec = None

    def load(self):
        import sherpa_onnx
        f = _files(str(self.opts["model"]))
        self.rec = sherpa_onnx.OfflineRecognizer.from_transducer(
            tokens=f["tokens"], encoder=f["encoder"], decoder=f["decoder"],
            joiner=f["joiner"],
            num_threads=int(self.opts["num_threads"]),
            provider=str(self.opts["provider"]),
            model_type="nemo_transducer",
            decoding_method="greedy_search",
        )
        actual = _provider_actual(self.opts["provider"])
        self.opts["provider_actual"] = actual
        self.version = "sherpa-onnx %s / provider=%s (actual %s) / %s" % (
            sherpa_onnx.__version__, self.opts["provider"], actual,
            os.path.basename(str(self.opts["model"])))

    def transcribe(self, pcm: bytes) -> str:
        import numpy as np
        if not pcm:
            return ""
        samples = np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768.0
        s = self.rec.create_stream()
        s.accept_waveform(16000, samples)
        self.rec.decode_stream(s)
        return (s.result.text or "").strip()


def build(**opts):
    """The factory `stream_feed.py` calls (README-adapters.md)."""
    mode = str(opts.pop("mode", "stream")).lower()
    if mode in ("offline", "batch", "tdt"):
        return SherpaOnnxOffline(**opts)
    return SherpaOnnxStreaming(**opts)
