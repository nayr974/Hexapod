"""Brief 674: the stand-in's launcher. The live wrapper, plus a thin bench layer.

Runs INSIDE the stand-in container (unit `bench662d-tts`, 127.0.0.1:8015), never
the live one. It imports the LIVE wrapper `deploy/tts-qwen3-vc/run_server.py`,
mounted read-only, so every arm goes through the live request path (lock, seed,
`_merge_instruct`, `non_streaming_mode=True`, sampling defaults). The image's
clone (`/app/faster_qwen3_tts`) is not edited; three names are rebound here:

1. `faster_qwen3_tts.streaming.sample_logits` -- codebook 0's sampler. It is
   called OUTSIDE the captured graphs (`streaming.py:82` after the HF prefill,
   `:144` after `talker_graph.run` at `:135`), so arm (b)'s ban needs no clone patch. For
   the first `ban_frames` tokens of a generation, the silence vocabulary is
   added to the existing `suppress_mask` (vllm-omni PR 5048's rule). It also
   records the first 24 codebook-0 tokens of every generation.
2. `faster_qwen3_tts.streaming.fast_generate_streaming` -- resets the frame
   counter per generation and writes the token record to /config/tokens.jsonl.
   `model.py:928` imports it at call time, so rebinding the module name works.
3. `openai_server._load_voice_clone_prompt` -- reads the voice's own
   `ban_frames` key, so the arm is chosen by the request's voice id.

The silence vocabulary is derived at load by encoding digital silence with the
model's own speech tokenizer (codebook 0 of 2 s of zeros). Prompt variants for
arms (c), (c2) and (d) are built at load from `/voices/voice.wav` by the
qwen_tts `create_voice_clone_prompt` the live `.pt` was made with, with the
reference padded by `silence_s` of zeros (faster-qwen3-tts's `append_silence`
is 0.5 s; `model.py:375`) or in x-vector-only mode.
"""
import asyncio
import json
import os
import sys
import time
from contextlib import asynccontextmanager

sys.path.insert(0, "/srv")
import run_server  # noqa: E402  the live wrapper; registers its routes on import
import openai_server  # noqa: E402
import faster_qwen3_tts.streaming as fstream  # noqa: E402

TOKENS_LOG = "/config/tokens.jsonl"
PREP_LOG = "/config/prep.json"


class _State:
    ban = 0
    count = 0
    voice = None
    tokens = []
    sil_ids = []      # the "zeros" set, for the token record's flags
    masks = {}        # ban_set name -> bool mask over codebook 0's vocabulary
    ban_set = "zeros"


S = _State()
_orig_sample = fstream.sample_logits
_orig_fast = fstream.fast_generate_streaming
_orig_load = openai_server._load_voice_clone_prompt


def _sample(logits, *, suppress_mask=None, **kw):
    mask = S.masks.get(S.ban_set)
    if mask is not None and S.count < S.ban:
        suppress_mask = mask if suppress_mask is None else (suppress_mask | mask)
    tok = _orig_sample(logits, suppress_mask=suppress_mask, **kw)
    if len(S.tokens) < 24:
        S.tokens.append(int(tok.reshape(-1)[0].item()))
    S.count += 1
    return tok


def _fast(*a, **kw):
    S.count = 0
    S.tokens = []
    t0 = time.time()
    try:
        yield from _orig_fast(*a, **kw)
    finally:
        with open(TOKENS_LOG, "a") as f:
            f.write(json.dumps({"at": t0, "voice": S.voice, "ban": S.ban, "ban_set": S.ban_set,
                                "cb0": S.tokens,
                                "silent": [t in S.sil_ids for t in S.tokens]}) + "\n")


def _load(voice_cfg, voice_name, tts_model):
    S.voice = voice_name
    S.ban = int(voice_cfg.get("ban_frames", 0) or 0)
    bs = voice_cfg.get("ban_set", "zeros")
    S.ban_set = voice_name if isinstance(bs, list) else bs
    return _orig_load(voice_cfg, voice_name, tts_model)


fstream.sample_logits = _sample
fstream.fast_generate_streaming = _fast
openai_server._load_voice_clone_prompt = _load


def _prep():
    import numpy as np
    import soundfile as sf
    import torch

    tts = openai_server.tts_model
    base = tts.model                       # qwen_tts Qwen3TTSModel
    tok = base.model.speech_tokenizer
    sr = tts.sample_rate
    out = {"sample_rate": sr}

    codes = tok.encode(np.zeros(2 * sr, dtype=np.float32), sr=sr).audio_codes[0]
    cb0 = codes[:, 0] if codes.dim() == 2 else codes.reshape(-1, 16)[:, 0]
    ids = sorted({int(x) for x in cb0.tolist()})
    vocab = tts.model.model.config.talker_config.vocab_size
    S.sil_ids = ids
    out["silence_cb0_ids"] = ids
    out["silence_codes_shape"] = list(codes.shape)

    # "ctx": digital silence encoded AFTER the reference, as the ICL prompt sees
    # it: the reference + 1.0 s of zeros, codebook 0 of the frames past the
    # reference's own length (+1, skipping the frame that straddles the edge).
    dv = openai_server.voices[openai_server.default_voice]
    ref, rsr = sf.read(dv["ref_audio"], dtype="float32", always_2d=False)
    n_ref = tok.encode(ref, sr=rsr).audio_codes[0].shape[0]
    padded = np.concatenate([ref, np.zeros(rsr, dtype=np.float32)])
    pc = tok.encode(padded, sr=rsr).audio_codes[0]
    ctx = sorted({int(x) for x in pc[n_ref + 1:, 0].tolist()})
    out["ctx_cb0_ids"] = ctx
    sets = {"zeros": ids, "ctx": ctx}
    for name, cfg in openai_server.voices.items():
        bs = cfg.get("ban_set")
        if isinstance(bs, list):
            sets[name] = [int(x) for x in bs]
            cfg["ban_set"] = name
    for name, members in sets.items():
        mask = torch.zeros(vocab, dtype=torch.bool, device=tts.device)
        mask[members] = True
        S.masks[name] = mask
    out["ban_sets"] = sets

    out["voices"] = {}
    for name, cfg in openai_server.voices.items():
        b = cfg.get("bench_build")
        pt = cfg.get("speaker_embeddings")
        if b:
            audio, asr = sf.read(cfg["ref_audio"], dtype="float32", always_2d=False)
            pad = float(b.get("silence_s", 0.0))
            if pad > 0:
                audio = np.concatenate([audio, np.zeros(int(pad * asr), dtype=np.float32)])
            items = base.create_voice_clone_prompt(
                ref_audio=(audio, asr), ref_text=cfg.get("ref_text", ""),
                x_vector_only_mode=bool(b.get("xvec", False)))
            torch.save(base._prompt_items_to_voice_clone_prompt(items), pt)
        vcp = torch.load(pt, map_location="cpu", weights_only=False)
        rc = vcp.get("ref_code", [None])[0]
        info = {"pt": pt, "build": b, "ban_frames": cfg.get("ban_frames", 0),
                "icl": bool(vcp.get("icl_mode", [False])[0])}
        if rc is not None:
            info["ref_code_shape"] = list(rc.shape)
            tail = [int(x) for x in rc[-12:, 0].tolist()]
            info["ref_cb0_tail12"] = tail
            info["ref_tail_silent"] = [t in ids for t in tail]
        out["voices"][name] = info
    with open(PREP_LOG, "w") as f:
        json.dump(out, f, indent=1)


_live_lifespan = openai_server.app.router.lifespan_context


@asynccontextmanager
async def _lifespan(app):
    await asyncio.get_event_loop().run_in_executor(None, _prep)
    async with _live_lifespan(app):
        yield


openai_server.app.router.lifespan_context = _lifespan

if __name__ == "__main__":
    os.makedirs("/config/speakers", exist_ok=True)
    openai_server.main()
