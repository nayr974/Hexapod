"""Brief 744: the bench copy's driver, 704's (bench/704/bench704.py.txt on
review/704) with four additions: MSL defaults to the live 1024; every job
reports its peak CUDA memory; `quant` swaps the talker's and/or predictor's
Linear layers for an 8-bit route and re-captures the graphs; `ncb` rebuilds
the predictor graph to decode fewer codebooks (the rest stay 0; bench only);
`qbench` times one Linear per route inside a CUDA graph. Runs INSIDE the bench
container (unit `bench744-tts`, the live image by id, --network none).

704's own header follows.

Brief 704: the bench copy's driver. Runs INSIDE the bench container (unit
`bench704-tts`, the live image by id, 127.0.0.1 only, no port is even served).

It loads the model exactly as the live server does (`openai_server.main`:
FasterQwen3TTS.from_pretrained(model, dtype=bfloat16, max_seq_len=4096)) and the
live voice's own prompt (`ref_voice.pt`, a read-only copy), then waits for job
files in /out/cmd (one JSON per job, run in name order) and writes each result
to /out/res/<name>.json. The live path's per-request arguments are copied from
deploy/tts-qwen3-vc/run_server.py: language from voices.json (English),
non_streaming_mode=True, temperature 0.8, top_k 50, top_p 0.9, seed 1234 per
render, chunk_size from voices.json (8).

`render` with path=lib calls the library's own generate_voice_clone_streaming
(the live call). path=mine runs `decode_loop` below: the library's
fast_generate_streaming and its wrapper's hybrid decode, copied, with three
knobs: a chunk SCHEDULE (first chunk n frames, then 8), the reference codes
kept as decode context in phase 1 (all, as the library, or the last k), and
timers. With schedule [8] and ref_ctx None it is the library's loop exactly
(checked: identical PCM to path=lib on the same seed, job `parity_check`).

Nothing in the image is edited. Ablations rebind names in this process only.
"""
import glob
import json
import os
import sys
import time
import traceback

import numpy as np
import torch

OUT = "/out"
MODEL = sys.argv[1]
MSL = int(sys.argv[2]) if len(sys.argv) > 2 else 1024
SR = 24000

from faster_qwen3_tts import FasterQwen3TTS  # noqa: E402
from faster_qwen3_tts.sampling import apply_repetition_penalty, sample_logits  # noqa: E402
from faster_qwen3_tts import streaming as fstream  # noqa: E402
from faster_qwen3_tts.talker_graph import TalkerGraph  # noqa: E402

VOICE = json.load(open("/config/voices.json"))["ref_voice"]
VCP = torch.load("/config/speakers/ref_voice.pt", map_location="cpu", weights_only=False)

t_load = time.time()
tts = FasterQwen3TTS.from_pretrained(MODEL, device="cuda", dtype=torch.bfloat16, max_seq_len=MSL)
t_load = time.time() - t_load

LIVE = dict(language=VOICE.get("language", "Auto"), ref_audio=VOICE.get("ref_audio"),
            ref_text=VOICE.get("ref_text", ""), non_streaming_mode=True,
            temperature=0.8, top_k=50, top_p=0.9)
STATE = {"pred_eager": False, "talker_eager": False, "codec_compiled": False, "msl": MSL}


def seed(s=1234):
    torch.manual_seed(s)
    torch.cuda.manual_seed_all(s)


def to_pcm16(a):
    return np.clip(a * 32768, -32768, 32767).astype(np.int16).tobytes()


class Timers:
    """Per-step segment timers. mode None: step boundaries only (the loop's own
    token.item() already syncs once a step). 'sync': cuda.synchronize around
    every segment. 'events': CUDA events, no extra sync (GPU-timeline ms)."""

    def __init__(self, mode):
        self.mode = mode
        self.rows = []
        self.cur = None
        self.ev = []

    def step(self):
        self.cur = {}
        self.rows.append(self.cur)
        self.cur["_t0"] = time.perf_counter()
        self.cur["at"] = time.time()
        self.cur["_c0"] = time.thread_time()

    def begin(self, name):
        if self.mode == "sync":
            torch.cuda.synchronize()
            self.cur[name] = -time.perf_counter()
        elif self.mode == "events":
            e0 = torch.cuda.Event(enable_timing=True)
            e0.record()
            self.cur[name] = e0

    def end(self, name):
        if self.mode == "sync":
            torch.cuda.synchronize()
            self.cur[name] += time.perf_counter()
            self.cur[name] *= 1000.0
        elif self.mode == "events":
            e1 = torch.cuda.Event(enable_timing=True)
            e1.record()
            self.ev.append((self.cur, name, self.cur[name], e1))

    def close_step(self):
        if self.cur is not None:
            self.cur["wall"] = (time.perf_counter() - self.cur.pop("_t0")) * 1000.0
            self.cur["cpu"] = (time.thread_time() - self.cur.pop("_c0")) * 1000.0

    def finish(self):
        torch.cuda.synchronize()
        for row, name, e0, e1 in self.ev:
            row[name] = e0.elapsed_time(e1)
        self.ev = []


@torch.inference_mode()
def gen_loop(talker, tie, tam, tth, tpe, config, pg, tg, schedule, timers=None,
             max_new_tokens=2048, min_new_tokens=2, temperature=0.8, top_k=50, top_p=0.9,
             repetition_penalty=1.05):
    """faster_qwen3_tts.streaming.fast_generate_streaming, copied, with a chunk
    schedule and segment timers. Sampling, penalty and graphs are the library's."""
    eos_id = config.codec_eos_token_id
    vocab_size = config.vocab_size
    device = tie.device
    _tm = time.time()
    suppress_mask = torch.zeros(vocab_size, dtype=torch.bool, device=device)
    if STATE.get("fast_mask"):
        # 744: the same mask in two writes instead of 1,023 single-element writes,
        # each a pageable host-to-device copy that blocks the host.
        suppress_mask[max(0, vocab_size - 1024):] = True
        suppress_mask[eos_id] = False
    else:
        for i in range(max(0, vocab_size - 1024), vocab_size):
            if i != eos_id:
                suppress_mask[i] = True
    MASK_MS[0] = (time.time() - _tm) * 1000.0
    predictor = talker.code_predictor
    talker_codec_embed = talker.get_input_embeddings()
    talker_codec_head = talker.codec_head
    predictor_codec_embeds = predictor.get_input_embeddings()
    ncg = config.num_code_groups
    kw = dict(temperature=temperature, top_k=top_k, top_p=top_p, do_sample=True)

    t_start = time.time()
    out = talker.forward(inputs_embeds=tie, attention_mask=tam, use_cache=True,
                         output_hidden_states=True, return_dict=True,
                         trailing_text_hidden=tth, tts_pad_embed=tpe, generation_step=None,
                         past_hidden=None, past_key_values=None)
    past_hidden = out.past_hidden
    gen_step = out.generation_step
    token = sample_logits(out.logits[:, -1, :], suppress_mask=suppress_mask,
                          suppress_tokens=[eos_id] if min_new_tokens > 0 else None, **kw)
    prefill_len = tg.prefill_kv(out.past_key_values)
    tg.set_generation_state(tam, getattr(talker, "rope_deltas", None))
    torch.cuda.synchronize()
    t_prefill = (time.time() - t_start) * 1000.0

    buf, firsts = [], []
    k = 0
    target = schedule[0]
    T = timers
    for step_idx in range(max_new_tokens):
        if T:
            T.close_step()
            T.step()
            T.begin("sync_item")
        tid = token.item()
        if T:
            T.end("sync_item")
        if tid == eos_id:
            if T:
                T.rows.pop()
            break
        if T:
            T.begin("predictor")
        last_id_hidden = talker_codec_embed(token.unsqueeze(1))
        pred_input = torch.cat((past_hidden, last_id_hidden), dim=1)
        cb = pg.run(pred_input)
        if T:
            T.end("predictor")
            T.begin("embed")
        buf.append(torch.cat([token.view(1), cb]).detach())
        firsts.append(token.detach())
        hs = [last_id_hidden]
        for i in range(ncg - 1):
            hs.append(predictor_codec_embeds[i](cb[i].unsqueeze(0).unsqueeze(0)))
        ie = torch.cat(hs, dim=1).sum(1, keepdim=True)
        ie = ie + (tth[:, gen_step].unsqueeze(1) if gen_step < tth.shape[1] else tpe)
        current_pos = prefill_len + step_idx
        if current_pos >= tg.max_seq_len - 1:
            break
        if T:
            T.end("embed")
            T.begin("talker")
        h = tg.run(ie, position=current_pos)
        if T:
            T.end("talker")
            T.begin("sample")
        logits = talker_codec_head(h[:, -1, :]).unsqueeze(0)
        if repetition_penalty != 1.0 and firsts:
            logits = apply_repetition_penalty(logits, torch.stack(firsts), repetition_penalty)
        token = sample_logits(logits.squeeze(0), suppress_mask=suppress_mask,
                              suppress_tokens=[eos_id] if len(firsts) < min_new_tokens else None, **kw)
        past_hidden = h[:, -1:, :].clone()
        gen_step += 1
        if T:
            T.end("sample")
        if len(buf) >= target:
            if T:
                T.close_step()
                T.cur = None
            torch.cuda.synchronize()
            yield torch.stack(buf), {"prefill_ms": t_prefill if k == 0 else 0.0}
            buf = []
            k += 1
            target = schedule[min(k, len(schedule) - 1)]
    if T and T.cur is not None:
        T.close_step()
        T.cur = None
    if buf:
        torch.cuda.synchronize()
        yield torch.stack(buf), {"prefill_ms": t_prefill if k == 0 else 0.0}


def decode_loop(text, schedule=(8,), ref_ctx=None, timers=None, codec_rows=None):
    """model.generate_voice_clone_streaming's hybrid decode, copied, over gen_loop.
    Yields (pcm float32, info). ref_ctx=None keeps all reference codes as phase-1
    context (the library); an int keeps the last ref_ctx of them; a dict
    {"start": s} keeps ref_codes[s:], and "sil_after": n appends n frames of the
    codec's own encoding of digital silence after the kept context (704 follow-up).
    OFFLINE[0] is set to the one-shot decode of (all reference + all generated
    codes), the codec's undisturbed output, for comparison."""
    _tp = time.time()
    m, talker, config, tie, tam, tth, tpe, ref_codes = tts._prepare_generation(
        text=text, language=LIVE["language"], ref_audio=LIVE["ref_audio"], ref_text=LIVE["ref_text"],
        xvec_only=False, non_streaming_mode=True, append_silence=True,
        voice_clone_prompt=VCP, instruct=None)
    PREP[0] = (_tp, time.time())
    full_ref = ref_codes
    tok = m.speech_tokenizer
    if ref_codes is not None and isinstance(ref_ctx, dict):
        ref_codes = ref_codes[ref_ctx.get("start", 0):]
        n = int(ref_ctx.get("sil_after", 0))
        if n:
            ref_codes = torch.cat([ref_codes, silence_codes(tok)[:n].to(ref_codes.device)], 0)
    elif ref_codes is not None and ref_ctx is not None:
        ref_codes = ref_codes[-ref_ctx:] if ref_ctx > 0 else None
    context_frames = 25
    min_cal = max(context_frames, schedule[-1])
    all_codes, prev_len, spf = [], 0, None
    for chunk, info in gen_loop(talker, tie, tam, tth, tpe, config, tts.predictor_graph,
                                tts.talker_graph, list(schedule), timers=timers,
                                temperature=LIVE["temperature"], top_k=LIVE["top_k"],
                                top_p=LIVE["top_p"]):
        td = time.perf_counter()
        all_codes.append(chunk)
        n_new = chunk.shape[0]
        flat = torch.cat(all_codes, dim=0)
        n_total = flat.shape[0]
        if spf is None:
            ci = torch.cat([ref_codes.to(flat.device), flat], 0) if ref_codes is not None else flat
            wl, _ = tok.decode({"audio_codes": ci.unsqueeze(0)})
            a = wl[0]
            a = a.flatten().cpu().numpy() if hasattr(a, "cpu") else a.flatten()
            if ref_codes is not None:
                cut = int(ref_codes.shape[0] / max(ci.shape[0], 1) * len(a))
                g = a[cut:]
            else:
                g = a
            new = g[prev_len:]
            prev_len = len(g)
            if n_total >= min_cal:
                spf = len(g) / n_total
            phase, frames_in = 1, ci.shape[0]
        else:
            cs = max(0, n_total - n_new - context_frames)
            w = flat[cs:]
            n_ctx = w.shape[0] - n_new
            wl, _ = tok.decode({"audio_codes": w.unsqueeze(0)})
            a = wl[0]
            a = a.flatten().cpu().numpy() if hasattr(a, "cpu") else a.flatten()
            new = a[int(round(n_ctx * spf)):] if n_ctx > 0 else a
            phase, frames_in = 2, w.shape[0]
        dec_ms = (time.perf_counter() - td) * 1000.0
        if codec_rows is not None:
            codec_rows.append({"phase": phase, "frames_in": int(frames_in), "new": n_new, "ms": dec_ms})
        info = dict(info, frames=n_new, decode_ms=dec_ms, phase=phase)
        yield new, info
    if OFFLINE_ON[0] and all_codes:
        flat = torch.cat(all_codes, dim=0)
        ci = torch.cat([full_ref.to(flat.device), flat], 0) if full_ref is not None else flat
        wl, _ = tok.decode({"audio_codes": ci.unsqueeze(0)})
        a = wl[0]
        a = a.flatten().cpu().numpy() if hasattr(a, "cpu") else a.flatten()
        cut = int(full_ref.shape[0] / ci.shape[0] * len(a)) if full_ref is not None else 0
        OFFLINE[0] = a[cut:]


PREP = [None]  # (start, end) epochs of the last render's _prepare_generation
MASK_MS = [None]  # the last render's suppress-mask build, ms
OFFLINE = [None]
OFFLINE_ON = [False]
_SIL = {}


def silence_codes(tok):
    if "c" not in _SIL:
        z = np.zeros(2 * SR, dtype=np.float32)
        _SIL["c"] = tok.encode(z, sr=SR).audio_codes[0]
    return _SIL["c"]


def render(text, path="mine", schedule=(8,), ref_ctx=None, timers=None, codec_rows=None,
           parity=False):
    seed(1234)
    t0 = time.perf_counter()
    chunks, pcm = [], []
    if path == "lib":
        it = tts.generate_voice_clone_streaming(
            text=text, chunk_size=VOICE.get("chunk_size", 8), voice_clone_prompt=VCP,
            instruct=None, parity_mode=parity, **LIVE)
        it = ((c, dict(t or {})) for c, _sr, t in it)
    else:
        it = decode_loop(text, schedule, ref_ctx, timers, codec_rows)
    for a, info in it:
        b = to_pcm16(a)
        pcm.append(b)
        chunks.append({"t_ms": (time.perf_counter() - t0) * 1000.0, "bytes": len(b),
                       "frames": info.get("frames", info.get("chunk_steps")),
                       "decode_ms": info.get("decode_ms"), "prefill_ms": info.get("prefill_ms")})
    # The last chunk's arrival, so an offline decode after it (704 follow-up)
    # is never counted in the render's time.
    total = chunks[-1]["t_ms"] if chunks else (time.perf_counter() - t0) * 1000.0
    pcm = b"".join(pcm)
    audio_s = len(pcm) / 2 / SR
    fb = chunks[0]["t_ms"] if chunks else None
    after_audio = (len(pcm) - chunks[0]["bytes"]) / 2 / SR if chunks else 0
    after_wall = (total - fb) / 1000.0 if chunks else 0
    return {"first_byte_ms": fb, "total_ms": total, "audio_s": audio_s,
            "xrt": audio_s / (total / 1000.0) if total else None,
            "xrt_after_first": after_audio / after_wall if after_wall > 0 else None,
            "first_chunk_audio_ms": chunks[0]["bytes"] / 2 / SR * 1000 if chunks else None,
            "chunks": chunks}, pcm


def save_wav(path, pcm):
    import wave
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm)


# ------------------------------------------------------------- ablations


def set_pred_eager(on):
    pg = tts.predictor_graph
    if on:
        def run(pred_input):
            pg.input_buf.copy_(pred_input)
            pg.static_cache.reset()
            pg._full_loop()
            return pg.output_tokens.clone()
        pg.run = run
    elif "run" in pg.__dict__:
        del pg.__dict__["run"]
    STATE["pred_eager"] = on


def set_msl(n):
    """A new talker graph at max_seq_len n (static KV cache length), captured."""
    old = tts.talker_graph
    talker = tts.model.model.talker
    tg = TalkerGraph(talker.model, tts.model.model.config.talker_config, device="cuda",
                     dtype=torch.bfloat16, max_seq_len=n)
    tg.capture(prefill_len=100, num_warmup=3)
    tts.talker_graph = tg
    tts.max_seq_len = n
    del old
    torch.cuda.empty_cache()
    STATE["msl"] = n


def set_codec_compile(mode, dynamic=True):
    dec = tts.model.model.speech_tokenizer.model.decoder
    if "_fwd" not in dec.__dict__:
        dec.__dict__["_fwd"] = dec.forward
    if mode:
        dec.forward = torch.compile(dec.__dict__["_fwd"], mode=None if mode == "default" else mode,
                                    dynamic=dynamic)
    else:
        dec.forward = dec.__dict__["_fwd"]
    STATE["codec_compiled"] = mode


import torch.nn as nn  # noqa: E402
import torch.nn.functional as F  # noqa: E402
from faster_qwen3_tts.predictor_graph import PredictorGraph  # noqa: E402

FP8 = torch.float8_e4m3fn
_CC = {}


def _wo_fn(x, w, s):
    return F.linear(x, w.to(x.dtype)) * s


def _compiled_wo():
    if "wo" not in _CC:
        import torch._dynamo.config as dc
        import torch._inductor.config as ic
        ic.coordinate_descent_tuning = True
        dc.recompile_limit = 128  # one compile per (shape, dtype): about 12 per route
        dc.cache_size_limit = 128
        _CC["wo"] = torch.compile(_wo_fn, dynamic=False, fullgraph=True)
    return _CC["wo"]


class QLinear(nn.Module):
    """An 8-bit Linear. Weights quantised per output channel (absmax).
    routes: int8_mm (torch._weight_int8pack_mm), int8_cc / fp8_cc (weight-only,
    dequant fused by torch.compile), fp8_sm (torch._scaled_mm, the activation
    quantised per row on the fly: W8A8)."""

    def __init__(self, lin, route):
        super().__init__()
        w = lin.weight.data.float()
        self.route = route
        self.bias = None if lin.bias is None else lin.bias.data.clone()
        self.out_features, self.in_features = w.shape
        amax = w.abs().amax(dim=1, keepdim=True).clamp(min=1e-8)
        if route == "bf16_cc":
            s = torch.ones_like(amax)
            self.w = lin.weight.data.clone().contiguous()
        elif route.startswith("int8"):
            s = amax / 127.0
            self.w = torch.round(w / s).clamp(-127, 127).to(torch.int8).contiguous()
        else:
            s = amax / 448.0
            self.w = (w / s).to(FP8).contiguous()
        self.s = s.squeeze(1).to(torch.bfloat16).contiguous()  # [N]
        self.s32 = s.view(1, -1).float().contiguous()  # [1, N] for _scaled_mm
        if route == "fp8_sm":
            self.wt = self.w.t()  # column-major view as _scaled_mm wants
        del w

    def forward(self, x):
        shp = x.shape
        x2 = x.reshape(-1, shp[-1])
        r = self.route
        if x2.shape[0] > 2 and r in ("int8_cc", "fp8_cc", "bf16_cc"):
            # A prefill (M = the prompt's length, a new shape per text): dequantise
            # eagerly rather than compile per length. Decode steps (M 1 or 2) compile.
            y = F.linear(x2, self.w.to(x2.dtype)) * self.s
            if self.bias is not None:
                y = y + self.bias
            return y.reshape(*shp[:-1], self.out_features)
        if r == "int8_mm":
            y = torch._weight_int8pack_mm(x2, self.w, self.s)
        elif r in ("int8_cc", "fp8_cc", "bf16_cc"):
            y = _compiled_wo()(x2, self.w, self.s)
        elif r == "fp8_sm":
            m = x2.shape[0]
            pad = (-m) % 16
            xp = F.pad(x2, (0, 0, 0, pad)) if pad else x2
            xa = xp.abs().amax(dim=1, keepdim=True).float().clamp(min=1e-8) / 448.0
            xq = (xp.float() / xa).to(FP8)
            y = torch._scaled_mm(xq, self.wt, scale_a=xa, scale_b=self.s32, out_dtype=torch.bfloat16)[:m]
        else:
            raise ValueError(r)
        if self.bias is not None:
            y = y + self.bias
        return y.reshape(*shp[:-1], self.out_features)


ORIG = {}


def _swap(root, route, tag):
    n = 0
    for name, mod in list(root.named_modules()):
        for cn, ch in list(mod.named_children()):
            if isinstance(ch, nn.Linear):
                key = (tag, name, cn)
                ORIG.setdefault(key, ch)
                setattr(mod, cn, ch if route == "bf16" else QLinear(ORIG[key], route))
                n += 1
            elif isinstance(ch, QLinear):
                key = (tag, name, cn)
                setattr(mod, cn, ORIG[key] if route == "bf16" else QLinear(ORIG[key], route))
                n += 1
    return n


def rebuild_predictor(ncb=15):
    old = tts.predictor_graph
    cp = tts.model.model.talker.code_predictor
    pg = PredictorGraph(cp, cp.model.config, tts.model.model.config.talker_config.hidden_size,
                        device="cuda", dtype=torch.bfloat16, do_sample=True, top_k=50, temperature=0.9)
    pg.num_codebooks = ncb  # the loop runs range(1, ncb); codebooks ncb..14 stay 0
    pg.capture(num_warmup=3)
    tts.predictor_graph = pg
    del old
    torch.cuda.empty_cache()
    STATE["ncb"] = ncb


def set_quant(talker_route=None, pred_route=None):
    """Swap Linear layers, then re-capture what they feed. The talker's 28 layers
    (attention and MLP projections; its codec_head and text projection stay bf16);
    the predictor's 5 layers, its small_to_mtp projection and its 15 heads."""
    out = {}
    m = tts.model.model
    if talker_route:
        out["talker_linears"] = _swap(m.talker.model.layers, talker_route, "talker")
        set_msl(STATE["msl"])
        STATE["talker_q"] = talker_route
    if pred_route:
        cp = m.talker.code_predictor
        out["pred_linears"] = _swap(cp.model.layers, pred_route, "pred") + \
            _swap(cp.lm_head, pred_route, "pred_head")
        if isinstance(cp.small_to_mtp_projection, (nn.Linear, QLinear)):
            k = ("pred_proj", "", "small_to_mtp_projection")
            ORIG.setdefault(k, cp.small_to_mtp_projection)
            cp.small_to_mtp_projection = ORIG[k] if pred_route == "bf16" else QLinear(ORIG[k], pred_route)
            out["pred_linears"] += 1
        rebuild_predictor(STATE.get("ncb", 15))
        STATE["pred_q"] = pred_route
    torch.cuda.empty_cache()
    return out


def qbench(spec):
    """One Linear of each shape, 50 calls captured in one CUDA graph, per route:
    the GPU time of the matmul alone, no launch gaps."""
    res = {}
    for (k, n) in spec.get("shapes", [[2048, 2048], [2048, 1024], [2048, 6144], [6144, 2048],
                                      [1024, 2048], [1024, 1024], [1024, 3072], [3072, 1024]]):
        # 8 distinct weights cycled, so no call finds its weight in L2 (GB10's L2
        # flattered a single repeated weight in the first run of this job).
        lins = [nn.Linear(k, n, bias=False, device="cuda", dtype=torch.bfloat16) for _ in range(8)]
        lin = lins[0]
        x = torch.randn(1, 1, k, device="cuda", dtype=torch.bfloat16)
        row = {}
        ref = lin(x)
        for route in ["bf16"] + spec.get("routes", ["bf16_cc", "int8_mm", "int8_cc", "fp8_cc", "fp8_sm"]):
            try:
                mods = lins if route == "bf16" else [QLinear(m_, route) for m_ in lins]
                mod = mods[0]
                for _ in range(3):
                    y = mod(x)
                torch.cuda.synchronize()
                g = torch.cuda.CUDAGraph()
                s = torch.cuda.Stream()
                s.wait_stream(torch.cuda.current_stream())
                with torch.cuda.stream(s):
                    for m_ in mods:
                        m_(x)
                    torch.cuda.synchronize()
                    with torch.cuda.graph(g):
                        for j in range(48):
                            y = mods[(j + 1) % 8](x)
                    y = mods[0](x)
                torch.cuda.current_stream().wait_stream(s)
                g.replay()
                torch.cuda.synchronize()
                ts = []
                for _ in range(10):
                    e0, e1 = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
                    e0.record()
                    g.replay()
                    e1.record()
                    torch.cuda.synchronize()
                    ts.append(e0.elapsed_time(e1) * 1000 / 48)
                err = (y.float() - ref.float()).norm().item() / max(ref.float().norm().item(), 1e-9)
                row[route] = {"us": sorted(ts)[5], "rel_err": err}
            except Exception as e:  # noqa: BLE001
                row[route] = {"error": f"{type(e).__name__}: {str(e)[:300]}"}
        res[f"{k}x{n}"] = row
    return res


def step_summary(rows):
    out = {}
    for key in ("talker", "predictor", "embed", "sample", "sync_item", "wall"):
        v = [r[key] for r in rows if isinstance(r.get(key), (int, float))]
        if v:
            out[key] = float(np.median(v))
    out["n"] = len(rows)
    return out


def info():
    import importlib.metadata as md
    m = tts.model.model
    tg, pg = tts.talker_graph, tts.predictor_graph
    out = {"load_s": t_load, "torch": torch.__version__, "cuda": torch.version.cuda,
           "cudnn": torch.backends.cudnn.version(), "device": torch.cuda.get_device_name(0),
           "capability": torch.cuda.get_device_capability(0),
           "sm_count": torch.cuda.get_device_properties(0).multi_processor_count,
           "python": sys.version.split()[0],
           "tf32_matmul": torch.backends.cuda.matmul.allow_tf32,
           "talker_dtype": str(next(m.talker.parameters()).dtype),
           "codec_dtype": str(next(m.speech_tokenizer.model.decoder.parameters()).dtype),
           "attn_impl": getattr(m.config, "_attn_implementation", None),
           "talker_attn_impl": getattr(m.talker.config, "_attn_implementation", None),
           "predictor_graph_captured": pg.captured, "talker_graph_captured": tg.captured,
           "talker_static_cache": type(tg.static_cache).__name__, "max_seq_len": tg.max_seq_len,
           "predictor_static_cache": type(pg.static_cache).__name__,
           "flash_sdp": torch.backends.cuda.flash_sdp_enabled(),
           "mem_eff_sdp": torch.backends.cuda.mem_efficient_sdp_enabled(),
           "cuda_mem_alloc_gib": torch.cuda.memory_allocated() / 2**30,
           "cuda_mem_reserved_gib": torch.cuda.memory_reserved() / 2**30,
           "talker_params_m": sum(p.numel() for p in m.talker.model.parameters()) / 1e6,
           "predictor_params_m": sum(p.numel() for p in m.talker.code_predictor.parameters()) / 1e6,
           "codec_decoder_params_m": sum(p.numel() for p in m.speech_tokenizer.model.decoder.parameters()) / 1e6,
           "ref_code_frames": int(VCP["ref_code"][0].shape[0]) if VCP.get("ref_code") else None}
    for p in ("faster-qwen3-tts", "qwen-tts", "transformers", "triton", "accelerate", "numpy"):
        try:
            out[p] = md.version(p)
        except Exception as e:  # noqa: BLE001
            out[p] = f"missing ({type(e).__name__})"
    try:
        out["git_head"] = open("/app/.git/HEAD").read().strip()
        ref = out["git_head"].split(" ")[-1]
        p = os.path.join("/app/.git", ref)
        out["git_commit"] = open(p).read().strip() if os.path.exists(p) else open("/app/.git/packed-refs").read()[-200:]
    except Exception as e:  # noqa: BLE001
        out["git_head"] = repr(e)
    return out


def job(spec):
    kind = spec["job"]
    if kind == "info":
        return info()
    if kind == "warm":
        for t in spec["texts"]:
            render(t, path="lib")
        return {"ok": True, "state": STATE}
    if kind == "set":
        if "pred_eager" in spec:
            set_pred_eager(spec["pred_eager"])
        if "talker_eager" in spec:
            if spec["talker_eager"]:
                tts.talker_graph.__dict__["_graph_saved"] = tts.talker_graph.graph
                import types
                g = types.SimpleNamespace(replay=tts.talker_graph._decode_step)
                tts.talker_graph.graph = g
            else:
                tts.talker_graph.graph = tts.talker_graph.__dict__.pop("_graph_saved", tts.talker_graph.graph)
            STATE["talker_eager"] = spec["talker_eager"]
        if "msl" in spec:
            set_msl(spec["msl"])
        if "codec_compile" in spec:
            set_codec_compile(spec["codec_compile"], spec.get("dynamic", True))
        out = {}
        if "quant" in spec:
            t = time.time()
            out = set_quant(spec["quant"].get("talker"), spec["quant"].get("pred"))
            out["quant_s"] = time.time() - t
        if "ncb" in spec:
            rebuild_predictor(spec["ncb"])
        if "fast_mask" in spec:
            STATE["fast_mask"] = bool(spec["fast_mask"])
        if spec.get("rebuild_pred"):
            rebuild_predictor(STATE.get("ncb", 15))
        return {"state": dict(STATE), **out}
    if kind == "qbench":
        return {"qbench": qbench(spec)}
    if kind == "prep":
        # The request's preparation alone (model._prepare_generation: tokenise, the
        # talker's input embeddings for text + reference), timed; with "profile",
        # the CUDA kernels, the host<->device copies and the syncs it makes.
        text = spec["text"]

        def once():
            return tts._prepare_generation(
                text=text, language=LIVE["language"], ref_audio=LIVE["ref_audio"],
                ref_text=LIVE["ref_text"], xvec_only=False, non_streaming_mode=True,
                append_silence=True, voice_clone_prompt=VCP, instruct=None)
        once()
        ts = []
        for _ in range(spec.get("reps", 5)):
            torch.cuda.synchronize()
            t = time.perf_counter()
            once()
            torch.cuda.synchronize()
            ts.append((time.perf_counter() - t) * 1000)
        out = {"prep_ms": ts}
        if spec.get("profile"):
            from torch.profiler import ProfilerActivity, profile
            with profile(activities=[ProfilerActivity.CPU, ProfilerActivity.CUDA]) as prof:
                once()
                torch.cuda.synchronize()
            names = {}
            for e in prof.events():
                n = e.name
                if any(k in n for k in ("cudaStreamSynchronize", "cudaMemcpy", "cudaLaunchKernel",
                                        "cudaDeviceSynchronize", "cudaEventSynchronize", "Memcpy",
                                        "aten::item", "aten::_local_scalar_dense", "aten::tolist")):
                    names[n] = names.get(n, 0) + 1
            out["counts"] = names
            out["n_cuda_kernels"] = sum(1 for e in prof.events() if e.device_type.name == "CUDA")
        return out
    if kind == "render_steps":
        # One render with step timers (mode "events" by default), each step stamped
        # with its epoch: the TTS side of an overlap with a Tier B call (arm E).
        T = Timers(spec.get("mode", "events"))
        t0 = time.time()
        r, pcm = render(spec["text"], schedule=tuple(spec.get("schedule", [8])),
                        ref_ctx=spec.get("ref_ctx", 50), timers=T)
        T.finish()
        if spec.get("pcm_tag"):
            os.makedirs(f"{OUT}/pcm/{spec['pcm_tag']}", exist_ok=True)
            open(f"{OUT}/pcm/{spec['pcm_tag']}/{spec.get('id', 'x')}.pcm", "wb").write(pcm)
        return {"t0": t0, "render": r, "summary": step_summary(T.rows), "prep": PREP[0],
                "mask_ms": MASK_MS[0],
                "steps": [{k: v for k, v in s.items() if k in ("at", "wall", "talker", "predictor")}
                          for s in T.rows]}
    if kind == "render":
        OFFLINE_ON[0] = bool(spec.get("offline"))
        rows = []
        for i, t in enumerate(spec["texts"]):
            for rep in range(spec.get("reps", 1)):
                r, pcm = render(t, path=spec.get("path", "mine"), schedule=tuple(spec.get("schedule", [8])),
                                ref_ctx=spec.get("ref_ctx"), parity=spec.get("parity", False))
                r.update(i=i, rep=rep, chars=len(t))
                rows.append(r)
                if spec.get("wav") and rep == 0:
                    save_wav(f"{OUT}/wav/{spec['tag']}/{i:03d}.wav", pcm)
                if spec.get("offline") and rep == 0 and OFFLINE[0] is not None:
                    os.makedirs(f"{OUT}/pcm/{spec['tag']}", exist_ok=True)
                    with open(f"{OUT}/pcm/{spec['tag']}/{spec.get('ids', list(range(len(spec['texts']))))[i]}.off.pcm", "wb") as f:
                        f.write(to_pcm16(OFFLINE[0]))
                OFFLINE[0] = None
                if spec.get("pcm") and rep == 0:
                    os.makedirs(f"{OUT}/pcm/{spec['tag']}", exist_ok=True)
                    with open(f"{OUT}/pcm/{spec['tag']}/{spec.get('ids', list(range(len(spec['texts']))))[i]}.pcm", "wb") as f:
                        f.write(pcm)
        return {"state": dict(STATE), "rows": rows}
    if kind == "steps":
        T = Timers(spec.get("mode"))
        codec = []
        renders = []
        while len(T.rows) < spec.get("min_steps", 200):
            for t in spec["texts"]:
                r, _ = render(t, timers=T, codec_rows=codec)
                renders.append({k: r[k] for k in ("first_byte_ms", "total_ms", "audio_s", "xrt")})
        T.finish()
        return {"state": dict(STATE), "mode": spec.get("mode"), "summary": step_summary(T.rows),
                "steps": T.rows, "codec": codec, "renders": renders}
    if kind == "codec_bench":
        # The decode alone on fixed code windows: phase-1 sizes (ref + n) and phase 2 (25 + 8).
        tok = tts.model.model.speech_tokenizer
        rc = VCP["ref_code"][0].cuda()
        res = {}
        for n in spec.get("sizes", [8, 33, 120, 125, 130, 141]):
            codes = (rc.repeat((n // rc.shape[0]) + 1, 1)[:n]).unsqueeze(0)
            for _ in range(3):
                tok.decode({"audio_codes": codes})
            ts = []
            for _ in range(spec.get("reps", 10)):
                torch.cuda.synchronize()
                t = time.perf_counter()
                tok.decode({"audio_codes": codes})
                torch.cuda.synchronize()
                ts.append((time.perf_counter() - t) * 1000)
            res[n] = ts
        return {"state": dict(STATE), "ms": res}
    if kind == "profile":
        from torch.profiler import ProfilerActivity, profile
        render(spec["texts"][0])
        with profile(activities=[ProfilerActivity.CPU, ProfilerActivity.CUDA]) as prof:
            t = time.perf_counter()
            r, _ = render(spec["texts"][0])
            wall = (time.perf_counter() - t) * 1000
        ev = [e for e in prof.events() if e.device_type.name == "CUDA"] if hasattr(prof, "events") else []
        kern = sum(getattr(e, "device_time", getattr(e, "cuda_time", 0)) for e in ev) / 1000.0
        top = prof.key_averages().table(sort_by="self_cuda_time_total" if hasattr(torch.autograd, "DeviceType") else "cuda_time_total", row_limit=25)
        return {"wall_ms": wall, "gpu_kernel_ms": kern, "n_kernels": len(ev), "render": {k: r[k] for k in ("first_byte_ms", "total_ms", "audio_s")}, "table": top}
    if kind == "parity_check":
        a = render(spec["text"], path="lib")[1]
        b = render(spec["text"], path="mine")[1]
        return {"identical": a == b, "len_lib": len(a), "len_mine": len(b)}
    raise ValueError(kind)


def main():
    os.makedirs(f"{OUT}/cmd", exist_ok=True)
    os.makedirs(f"{OUT}/res", exist_ok=True)
    # Graph capture at the live warmup's call (run_server._do_warmup: chunk 12).
    for _ in tts.generate_voice_clone_streaming(text="Warm up.", chunk_size=12,
                                                voice_clone_prompt=VCP, **LIVE):
        pass
    open(f"{OUT}/ready", "w").write(json.dumps({"load_s": t_load, "at": time.time()}))
    while True:
        names = sorted(glob.glob(f"{OUT}/cmd/*.json"))
        if not names:
            time.sleep(0.2)
            continue
        p = names[0]
        name = os.path.basename(p)[:-5]
        try:
            spec = json.load(open(p))
        except Exception:
            time.sleep(0.2)
            continue
        os.remove(p)
        if spec.get("job") == "quit":
            break
        t0 = time.time()
        torch.cuda.reset_peak_memory_stats()
        try:
            res = job(spec)
            res["ok"] = True
        except Exception:  # noqa: BLE001
            res = {"ok": False, "error": traceback.format_exc()}
        res.update(spec=spec, started=t0, ended=time.time(),
                   cuda_peak_alloc_gib=torch.cuda.max_memory_allocated() / 2**30,
                   cuda_peak_reserved_gib=torch.cuda.max_memory_reserved() / 2**30,
                   cuda_reserved_gib=torch.cuda.memory_reserved() / 2**30)
        with open(f"{OUT}/res/{name}.json.tmp", "w") as f:
            json.dump(res, f, default=str)
        os.rename(f"{OUT}/res/{name}.json.tmp", f"{OUT}/res/{name}.json")


if __name__ == "__main__":
    main()
