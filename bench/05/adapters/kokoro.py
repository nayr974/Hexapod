"""Kokoro adapter — task 05 Part C candidate 1, the floor.

Route: **kokoro-onnx 0.6.1 on ONNX Runtime 1.29.0, CUDAExecutionProvider**,
model `onnx-community/Kokoro-82M-v1.0-ONNX` @ `1939ad2a…` (an ONNX export of
`hexgrad/Kokoro-82M` v1.0, Apache-2.0). Build record, versions, hashes and the
one verbatim failure: `bench/05/engines/kokoro/BUILD.md`.

What this engine is, in the terms the contract asks for:

* **Not streaming.** Kokoro is a one-shot acoustic model: the whole utterance
  is produced by a single `session.run()` and there is no partial output. It
  is therefore a `BatchAdapter` and `streaming = False`; **the chunk
  granularity of a Kokoro run is one sentence**, and time to first audio
  includes synthesising the whole first sentence. Nothing here slices the
  waveform into fake 80 ms pieces.
* **No emotion control.** Kokoro v1.0 exposes exactly three inputs —
  `input_ids`, a 256-float `style` vector selected by voice and phoneme
  count, and `speed`. There is no style prompt, no reference clip, no emotion
  parameter, and no cloning. The manifest's inline tags have nothing to map
  onto, so `map_text()` **strips** them and `tag_map()` records
  `"none — stripped"` for every item. A `[whisper]` item is rendered in the
  ordinary voice; that is the result, not a defect in the run.
* **24 kHz native**, mono, float32 from the model, converted to PCM16 here.

Options (`--adapter-opt k=v`):

  voice=af_heart       any of the 55 voices in the pack; default `af_heart`,
                       the v1.0 default and the one the model card leads with
  speed=1.0            the model's `speed` input
  lang=en-us           the espeak-ng voice the phonemizer uses
  provider=CUDAExecutionProvider   or CPUExecutionProvider to compare
  model=..., voices=...            override the default paths
"""

import os
import time

from . import base

_HERE = os.path.dirname(os.path.abspath(__file__))
_ENGINE = os.path.join(os.path.dirname(_HERE), "engines", "kokoro")
DEFAULT_MODEL = os.path.join(_ENGINE, "model", "kokoro-v1.0.onnx")
DEFAULT_VOICES = os.path.join(_ENGINE, "model", "voices-v1.0.npz")

# The v1.0 default voice. No cloning is possible, so this is the whole of
# "which voice" for the listening set.
DEFAULT_VOICE = "af_heart"


class KokoroAdapter(base.BatchAdapter):

    name = "kokoro"
    streaming = False            # one WAV per sentence; granularity = sentence
    native_rate = 24000
    emotion_control = "none"     # tags are stripped, see tag_map()
    version = None               # filled in by load()

    def __init__(self, **opts):
        super().__init__(**opts)
        self.voice = str(self.opts.get("voice", DEFAULT_VOICE))
        self.speed = float(self.opts.get("speed", 1.0))
        self.lang = str(self.opts.get("lang", "en-us"))
        self.provider = str(self.opts.get("provider", "CUDAExecutionProvider"))
        self.model_path = str(self.opts.get("model", DEFAULT_MODEL))
        self.voices_path = str(self.opts.get("voices", DEFAULT_VOICES))
        self._k = None
        self._np = None
        self.load_detail = {}

    # -- lifecycle ---------------------------------------------------------
    def load(self):
        """Open the CUDA context first, then load the graph.

        Task 04's finding (`bench/04/engines/onnx/BUILD.md` §1): on this box a
        third CUDA process can fail at `cudaSetDevice` with
        `CUDA_ERROR_OUT_OF_MEMORY` while page cache is high, because CUDA's
        free figure tracks `MemFree` and not `MemAvailable`. The context is
        therefore created on a one-node graph, while this process is still
        small, before the 325 MB Kokoro graph is read.
        """
        import numpy as np
        import onnxruntime as rt
        self._np = np

        # The CUDA and cuDNN runtimes come from the nvidia-* wheels in the
        # venv, not from the system; ORT only finds them after this call.
        # Without it the session dies with
        #   NOT_IMPLEMENTED ... dlopen failed for libcudnn.so
        try:
            rt.preload_dlls()
            preload = "ok"
        except Exception as e:                     # recorded, never swallowed
            preload = "%s: %s" % (type(e).__name__, e)

        available = list(rt.get_available_providers())
        providers = ([self.provider] if self.provider in available
                     else ["CPUExecutionProvider"])

        ctx_s = None
        if providers[0] == "CUDAExecutionProvider":
            t = time.time()
            from onnx import TensorProto, helper
            g = helper.make_graph(
                [helper.make_node("Add", ["x", "y"], ["z"])], "ctx",
                [helper.make_tensor_value_info("x", TensorProto.FLOAT, [1, 8]),
                 helper.make_tensor_value_info("y", TensorProto.FLOAT, [1, 8])],
                [helper.make_tensor_value_info("z", TensorProto.FLOAT, [1, 8])])
            mp = helper.make_model(
                g, opset_imports=[helper.make_opsetid("", 17)])
            mp.ir_version = 10
            ctx = rt.InferenceSession(mp.SerializeToString(),
                                      providers=["CUDAExecutionProvider"])
            ctx.run(None, {"x": np.ones((1, 8), np.float32),
                           "y": np.ones((1, 8), np.float32)})
            ctx_s = time.time() - t
            self._ctx = ctx          # held: releasing it drops the context

        # ONNX_PROVIDER is how kokoro_onnx.session.resolve_providers() is told
        # which provider to use; it wins over its own auto-detection.
        os.environ["ONNX_PROVIDER"] = providers[0]
        from kokoro_onnx import Kokoro
        t = time.time()
        self._k = Kokoro(self.model_path, self.voices_path)
        graph_s = time.time() - t

        if self.voice not in self._k.get_voices():
            raise ValueError("voice %r is not in %s; available: %s"
                             % (self.voice, self.voices_path,
                                ", ".join(self._k.get_voices())))

        import importlib.metadata as md
        self.version = "kokoro-onnx %s / onnxruntime-gpu %s / Kokoro-82M v1.0" % (
            md.version("kokoro-onnx"), rt.__version__)
        self.load_detail = {
            "preload_dlls": preload,
            "available_providers": available,
            "requested_provider": self.provider,
            "session_providers": list(self._k.sess.get_providers()),
            "cuda_context_s": ctx_s,
            "graph_load_s": graph_s,
            "model_path": os.path.realpath(self.model_path),
            "voices_path": os.path.realpath(self.voices_path),
            "voice": self.voice,
            "speed": self.speed,
            "lang": self.lang,
            "voices_available": len(self._k.get_voices()),
        }
        return self.load_detail

    # -- text and tags -----------------------------------------------------
    def map_text(self, text, item=None):
        """Kokoro has no control the tags could drive, so they are removed.

        Left in, `[very sad]` is phonemized and **spoken aloud**, which would
        make every emotive item unlistenable and would poison the round-trip
        WER. Stripping is the honest rendering of "this engine cannot do it".
        """
        return base.strip_tags(text)

    def tag_map(self, tags):
        return {
            "control": "none",
            "tags": tags,
            "applied": "none — stripped",
            "note": ("Kokoro v1.0 takes only input_ids, a voice-selected "
                     "style vector and speed. No tag, style prompt, "
                     "reference clip or emotion parameter is accepted, so "
                     "every inline tag is removed by map_text() before "
                     "synthesis and nothing is substituted for it. Voice "
                     "%s for every item." % self.voice),
        }

    # -- synthesis ---------------------------------------------------------
    def synth(self, text, item=None):
        """One sentence -> PCM16 mono at 24 kHz. Runs on the worker thread."""
        text = (text or "").strip()
        if not text:
            return None
        audio, rate = self._k.create(text, voice=self.voice,
                                     speed=self.speed, lang=self.lang)
        np = self._np
        a = np.asarray(audio, dtype=np.float32).ravel()
        # float32 [-1, 1] -> PCM16 LE. Clip rather than scale: a per-sentence
        # normalisation would change the loudness between sentences of one
        # listening item.
        pcm = (np.clip(a, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
        return pcm, int(rate)

    def info(self):
        d = super().info()
        d["load_detail"] = self.load_detail
        return d


# The harness resolves the adapter class from the module; both names are
# provided so either convention works.
Adapter = KokoroAdapter
ADAPTER = KokoroAdapter
