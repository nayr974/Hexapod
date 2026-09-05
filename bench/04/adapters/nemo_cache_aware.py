"""`--engine nemo` / `nemo_cache_aware`: NVIDIA NeMo cache-aware streaming.

Task 04 Part C candidate 2. Build and versions:
`bench/04/engines/nemo/BUILD.md`.

Streaming model
    `nvidia/nemotron-speech-streaming-en-0.6b`, revision
    `ebe59e5a817142986528bbbee5dba8db7b38ed50`, an `EncDecRNNTBPEModel` with
    a `ConformerEncoder` in `chunked_limited` attention style. Its four
    cache-aware right-context settings are the latency dial:

        att_context_size   lookahead   encoder step
        [70, 0]              80 ms      80 ms
        [70, 1]             160 ms     160 ms      <- adapter default
        [70, 6]             480 ms     480 ms
        [70, 13]           1120 ms    1120 ms      (the checkpoint default)

    The batch-only Canary-class model lives in this file too, as
    `NemoCanary`, and is reached with `--engine nemo_canary`
    (`adapters/nemo_canary.py` is the one-line wrapper).

Run it with the NeMo venv's interpreter, since the harness itself is stdlib:

    /home/ryan/venvs/nemo/bin/python bench/04/stream_feed.py --engine nemo \
        --manifest bench/04/corpus/manifest.tsv --limit 3

Options (`--adapter-opt k=v`)

  model        path to the .nemo checkpoint. Default: the pinned HF snapshot
               under ~/.cache/huggingface/hub (see MODEL below).
  device       "cuda" (default) or "cpu".
  att_context  "70,1" (default). The right-hand number is the lookahead in
               80 ms encoder frames; "70,0" is the lowest-latency setting.
  amp          0 (default). 1 runs the encoder step under torch.autocast
               bfloat16.

End of utterance
  None. `conformer_stream_step` returns hypotheses and cache tensors and
  nothing else; the RNN-T decoder has no endpoint or EOU head, so
  `emits_eou = False` and the harness's EOU columns read "n/a" for this
  engine. The gateway would have to endpoint on its own rules.

Why a worker thread
  One encoder step on this box takes ~20-25 ms at [70,1] and ~200 ms at
  [70,13], both of which can exceed one 80 ms chunk. `feed()` therefore only
  enqueues bytes; a single worker thread does the mel + encoder step and
  stamps `wall_s` itself, as README-adapters.md requires.
"""

import os
import queue
import threading

from .base import Adapter, BatchAdapter, now

HF = os.path.expanduser("~/.cache/huggingface/hub")
MODEL = os.path.join(
    HF, "models--nvidia--nemotron-speech-streaming-en-0.6b", "snapshots",
    "ebe59e5a817142986528bbbee5dba8db7b38ed50",
    "nemotron-speech-streaming-en-0.6b.nemo")
MODEL_REPO = "nvidia/nemotron-speech-streaming-en-0.6b"
MODEL_REV = "ebe59e5a817142986528bbbee5dba8db7b38ed50"

CANARY = os.path.join(
    HF, "models--nvidia--canary-1b-flash", "snapshots",
    "2b6e4d2dacb11cc1b1724de31bb48fe68c26c12e", "canary-1b-flash.nemo")
CANARY_REPO = "nvidia/canary-1b-flash"
CANARY_REV = "2b6e4d2dacb11cc1b1724de31bb48fe68c26c12e"

FRAME_S = 0.01          # the preprocessor's hop: 160 samples at 16 kHz
_SENTINEL = object()


def _touch_cuda(device):
    """Create the CUDA primary context before this process grows.

    On GB10 the GPU shares the 121 GiB unified pool with the two vLLM
    servers. A process that first touches CUDA *after* it has grown to
    several GiB of RSS gets CUDA_ERROR_OUT_OF_MEMORY out of
    cuDevicePrimaryCtxRetain even with ~30 GiB reported free; touching CUDA
    while the process is still small makes the load deterministic. Measured
    and recorded in bench/04/engines/nemo/BUILD.md.
    """
    import torch
    if str(device).startswith("cuda"):
        torch.zeros(1, device=device)


# --------------------------------------------------------------- streaming
class NemoCacheAware(Adapter):
    name = "nemo_cache_aware"
    streaming = True
    emits_eou = False           # the RNN-T model emits no endpoint of its own

    DEFAULTS = {"model": MODEL, "device": "cuda", "att_context": "70,1", "amp": 0}

    def __init__(self, **opts):
        super().__init__(**opts)
        o = dict(self.DEFAULTS)
        o.update(self.opts)
        self.opts = o
        self.model = None
        self.preproc = None
        self._q = None
        self._out = None
        self._worker = None

    # -- load ------------------------------------------------------------
    def load(self):
        import torch
        from omegaconf import open_dict
        from nemo.collections.asr.models import ASRModel

        self.torch = torch
        self.device = torch.device(str(self.opts["device"]))
        _touch_cuda(self.device)

        path = str(self.opts["model"])
        if not os.path.exists(path):
            raise RuntimeError(
                "NeMo checkpoint not found: %s. Fetch it with the command in "
                "bench/04/engines/nemo/BUILD.md." % path)
        model = ASRModel.restore_from(path, map_location="cpu").to(self.device)
        model.eval()

        acs = [int(x) for x in str(self.opts["att_context"]).split(",")]
        model.encoder.set_default_att_context_size(acs)
        model.encoder.setup_streaming_params()

        dcfg = model.cfg.decoding
        with open_dict(dcfg):
            dcfg.strategy = "greedy"
            dcfg.preserve_alignments = False
            if hasattr(model, "joint"):
                dcfg.greedy.max_symbols = 10
                dcfg.fused_batch_size = -1
        model.change_decoding_strategy(dcfg)

        # A preprocessor configured the way NeMo's own cache-aware example
        # does it: no dither, no padding, and normalisation moved per-chunk.
        from omegaconf import OmegaConf
        import copy
        cfg = copy.deepcopy(model._cfg)
        self.norm_type = cfg.preprocessor.normalize
        self.online_norm = (self.norm_type == "per_feature")
        OmegaConf.set_struct(cfg.preprocessor, False)
        cfg.preprocessor.dither = 0.0
        cfg.preprocessor.pad_to = 0
        if self.online_norm:
            cfg.preprocessor.normalize = "None"
        self.preproc = model.from_config_dict(cfg.preprocessor).to(self.device)

        self.model = model
        self.scfg = model.encoder.streaming_cfg
        self.feat_in = model.encoder._feat_in
        self.sample_rate = int(model.cfg.preprocessor.sample_rate)
        self.amp = bool(int(self.opts.get("amp", 0)))

        import nemo
        self.version = "nemo %s / torch %s / %s@%s / att_context=%s" % (
            nemo.__version__, torch.__version__, MODEL_REPO, MODEL_REV[:8],
            list(model.encoder.att_context_size))
        self.opts["_streaming_cfg"] = str(self.scfg)

    # -- per-utterance ----------------------------------------------------
    def open(self, utt=None):
        import torch
        self._pcm = bytearray()
        self._events = []
        self._q = queue.Queue()
        self._out = queue.Queue()
        self._err = []
        cache = self.model.encoder.get_initial_cache_state(batch_size=1)
        self._state = {
            "cache_ch": cache[0], "cache_t": cache[1], "cache_len": cache[2],
            "prev_hyp": None, "pred_out": None,
            "buffer_idx": 0, "step": 0, "last_text": "",
        }
        self._worker = threading.Thread(target=self._run, daemon=True,
                                        name="nemo-stream")
        self._worker.start()
        del torch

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
        if self._q is not None:
            self._q.put(_SENTINEL)
        if self._worker is not None and self._worker.is_alive():
            self._worker.join(timeout=5.0)
        self._worker = None

    # -- the worker -------------------------------------------------------
    def _run(self):
        try:
            self._loop()
        except BaseException as e:                       # recorded, then raised
            self._err.append(e)

    def _loop(self):
        import numpy as np
        import torch
        pcm = bytearray()
        eos = False
        while True:
            item = self._q.get()
            if item is _SENTINEL:
                return
            chunk, _t_end, is_eos = item
            if chunk:
                pcm.extend(chunk)
            if is_eos:
                eos = True
            # features over the whole prefix: this is exactly what NeMo's
            # CacheAwareStreamingAudioBuffer does over a whole file, so a
            # prefix of it is faithful, and the mel of <=10 s costs ~1 ms.
            if len(pcm) < 2:
                if eos:
                    self._finish("")
                    return
                continue
            samples = np.frombuffer(bytes(pcm), dtype="<i2").astype("float32") / 32768.0
            with torch.inference_mode():
                sig = torch.from_numpy(samples).unsqueeze(0).to(self.device)
                slen = torch.tensor([sig.size(-1)], device=self.device)
                feats, flen = self.preproc(input_signal=sig, length=slen)
                total = int(flen[0].item())
                while self._step_ready(total, eos):
                    self._one_step(feats, total, final=False)
                if eos:
                    # flush whatever frames are left, keeping all outputs
                    while self._state["buffer_idx"] < total:
                        self._one_step(feats, total, final=True)
                    self._finish(self._state["last_text"])
                    return

    def _sizes(self):
        s = self.scfg
        first = self._state["buffer_idx"] == 0
        pick = lambda v: (v[0] if first else v[1]) if isinstance(v, list) else v
        return pick(s.chunk_size), pick(s.shift_size), pick(s.pre_encode_cache_size)

    def _step_ready(self, total, eos):
        chunk_size, _shift, _pes = self._sizes()
        return (self._state["buffer_idx"] + chunk_size) <= total

    def _one_step(self, feats, total, final):
        import torch
        st = self._state
        chunk_size, shift, pes = self._sizes()
        idx = st["buffer_idx"]
        audio_chunk = feats[:, :, idx:idx + chunk_size]
        if idx == 0:
            cache_pre = torch.zeros((1, self.feat_in, pes), device=feats.device,
                                    dtype=feats.dtype)
            zeros_pad = None
        else:
            start = max(0, idx - pes)
            cache_pre = feats[:, :, start:idx]
            zeros_pad = None
            if cache_pre.size(-1) < pes:
                zeros_pad = torch.zeros((1, self.feat_in, pes - cache_pre.size(-1)),
                                        device=feats.device, dtype=feats.dtype)
        added = cache_pre.size(-1)
        audio_chunk = torch.cat((cache_pre, audio_chunk), dim=-1)
        if self.online_norm:
            from nemo.collections.asr.parts.preprocessing.features import normalize_batch
            audio_chunk, _m, _s = normalize_batch(
                x=audio_chunk,
                seq_len=torch.tensor([audio_chunk.size(-1)], device=audio_chunk.device),
                normalize_type=self.norm_type)
        if zeros_pad is not None:
            audio_chunk = torch.cat((zeros_pad, audio_chunk), dim=-1)
            added += zeros_pad.size(-1)
        chunk_len = torch.clamp(torch.tensor([total - idx + added], device=feats.device),
                                min=0, max=audio_chunk.size(-1))

        drop = 0 if st["step"] == 0 else self.scfg.drop_extra_pre_encoded
        ctx = (torch.autocast(device_type="cuda", dtype=torch.bfloat16)
               if (self.amp and self.device.type == "cuda") else _null())
        with ctx:
            (pred_out, transcribed, cache_ch, cache_t, cache_len, prev_hyp) = \
                self.model.conformer_stream_step(
                    processed_signal=audio_chunk,
                    processed_signal_length=chunk_len,
                    cache_last_channel=st["cache_ch"],
                    cache_last_time=st["cache_t"],
                    cache_last_channel_len=st["cache_len"],
                    keep_all_outputs=final,
                    previous_hypotheses=st["prev_hyp"],
                    previous_pred_out=st["pred_out"],
                    drop_extra_pre_encoded=drop,
                    return_transcription=True)
        wall = now()
        st.update(cache_ch=cache_ch, cache_t=cache_t, cache_len=cache_len,
                  prev_hyp=prev_hyp, pred_out=pred_out)
        st["buffer_idx"] = idx + shift
        st["step"] += 1

        covered = min(idx + chunk_size, total) * FRAME_S
        text = transcribed[0] if transcribed else ""
        if hasattr(text, "text"):
            text = text.text
        text = text or ""
        if text != st["last_text"]:
            st["last_text"] = text
            self._out.put({"type": "partial", "text": text,
                           "audio_time_s": covered, "wall_s": wall,
                           "step": st["step"]})

    def _finish(self, text):
        self._out.put({"type": "final", "text": text or "",
                       "audio_time_s": None, "wall_s": now()})


class _null:
    def __enter__(self):
        return None

    def __exit__(self, *a):
        return False


# ------------------------------------------------------------- batch-only
class NemoCanary(BatchAdapter):
    """`--engine nemo_canary`: nvidia/canary-1b-flash, batch-only.

    No streaming API and no EOU: the whole utterance is sent at end of
    speech and only the final latency means anything, which is a result,
    not a failure (task 04 Part B).

    Options: `model` (path to canary-1b-flash.nemo), `device` (cuda), and the
    multi-task prompt slots `source_lang` / `target_lang` / `task` / `pnc`,
    default `en` / `en` / `asr` / `yes`. Those four are not optional when the
    model is handed raw samples instead of a manifest row: without them NeMo
    raises "Missing key 'prompt_language' in slot_values".
    """

    name = "nemo_canary"
    streaming = False
    emits_eou = False

    DEFAULTS = {"model": CANARY, "device": "cuda", "source_lang": "en",
                "target_lang": "en", "task": "asr", "pnc": "yes"}

    def __init__(self, **opts):
        super().__init__(**opts)
        o = dict(self.DEFAULTS)
        o.update(self.opts)
        self.opts = o
        self.model = None

    def load(self):
        import torch
        from nemo.collections.asr.models import ASRModel
        self.torch = torch
        self.device = torch.device(str(self.opts["device"]))
        _touch_cuda(self.device)
        path = str(self.opts["model"])
        if not os.path.exists(path):
            raise RuntimeError(
                "Canary checkpoint not found: %s. Fetch it with the command "
                "in bench/04/engines/nemo/BUILD.md." % path)
        self.model = ASRModel.restore_from(path, map_location="cpu").to(self.device)
        self.model.eval()
        import nemo
        self.version = "nemo %s / torch %s / %s@%s" % (
            nemo.__version__, torch.__version__, CANARY_REPO, CANARY_REV[:8])
        self._tmp = None

    def transcribe(self, pcm: bytes) -> str:
        import numpy as np
        import torch
        if not pcm:
            return ""
        samples = np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768.0
        # Canary is a multi-task model: without the prompt slots NeMo raises
        # "Missing key 'prompt_language' in slot_values -- cannot resolve the
        # correct sub-tokenizer in the aggregate tokenizer." when it is handed
        # raw samples rather than a manifest row.
        kw = dict(source_lang=str(self.opts["source_lang"]),
                  target_lang=str(self.opts["target_lang"]),
                  task=str(self.opts["task"]), pnc=str(self.opts["pnc"]))
        with torch.inference_mode():
            out = self.model.transcribe(audio=[samples], batch_size=1,
                                        verbose=False, **kw)
        txt = out[0] if out else ""
        if hasattr(txt, "text"):
            txt = txt.text
        return (txt or "").strip()


def build(**opts):
    """The factory `stream_feed.py` calls (README-adapters.md)."""
    mode = str(opts.pop("mode", "stream")).lower()
    if mode in ("canary", "batch"):
        return NemoCanary(**opts)
    return NemoCacheAware(**opts)
