#!/usr/bin/env python3
"""bench/05/turn.py — the turn, end to end, for task 05 Part D.

One turn is: send the **task 03 r6 interactive request** to Tier A, streaming;
split the reply into sentences as the tokens arrive; hand each sentence to the
TTS adapter the moment it is complete; write down when the first token, the
first complete sentence, the first audio chunk, the last token and the last
audio chunk happened. N turns, `--period` seconds apart, exactly as task 03's
interactive stream fires.

    # the mock TTS adapter against the real Tier A: validates the whole path
    python3 bench/05/turn.py --engine mock --turns 2 --period 5 \\
        --out bench/05/runs/partD/smoke

    # LLM only, no synthesis: the clean pair for "what synthesis costs Tier A"
    python3 bench/05/turn.py --no-tts --turns 10 --period 30 \\
        --out bench/05/runs/partD/no-tts

    # the real thing, one engine, ten turns
    python3 bench/05/turn.py --engine kokoro --turns 10 --period 30 \\
        --out bench/05/runs/partD/kokoro/idle

`bench/05/run_part_d.sh <engine> <outdir>` drives the three arms (with the r6
ambient load, idle, and `--no-tts` with the load) and writes the SUMMARY.md.
The ambient load is **not** started from here: this file measures one turn and
nothing else.

Nothing is copied
-----------------
The request is built by importing `bench/03/loadgen.py`:
`build_interactive_messages(rng, tail_tokens)` — the same 16k stable system
prefix and the same volatile room / self / recall / user tail, at
`--interactive-tail-tokens 500` — and `align_filler()` /
`set_interactive_prefix()` for `--align-prefix 1600`, whose padding is
deterministic, so the prefix this script sends is **byte-identical** to the
one the r6 load's own interactive stream sends and both hit the same prefix
cache block. The reply is sent with `priority: 0`, `chat_template_kwargs
{"enable_thinking": false}`, `max_tokens 150`, `stream: true` and
`stream_options {"include_usage": true}`, which is task 03's interactive fire
exactly (`loadgen.LoadGen.fire`).

The tail varies per turn: turn *k* seeds `Rng(stream_seed("interactive", k +
--seed-offset))`, the loadgen seeding with an offset (default 1,000,000) so a
turn's tail is never the tail a concurrently running r6 load already sent —
which would hand this script a cached tail and a TTFT that is not a turn's.

The TTS side is `bench/05/tts_feed.py`'s: `load_adapter()` resolves
`--engine NAME` to `bench/05/adapters/NAME.py` lazily, `split_sentences()` is
the same bracket-aware splitter, `Feeder._drain()` is the same audio
bookkeeping (chunk arrival, byte count, `sample_rate`, `wall_stamped_by`) and
`derive()` computes the same audio seconds, granularity and underruns —
`_drain()` is reached through a `Feeder` instance rather than reimplemented,
so a change to how a chunk is recorded lands here too. Only
the pacing differs, and it is the whole point: `tts_feed.py` sends sentence
*k* at the time a **simulated** 9 tok/s decoder would have finished it, this
sends it at the time Tier A **actually** finished it.

The clock
---------
`time.monotonic()`, zeroed at **the wall time the request was sent**. That is
the brief's "end of prompt", and every `*_s` in the JSONL is seconds after it,
including every audio chunk's arrival — so `ttfa_s` as `derive()` computes it
*is* end-of-prompt-to-first-audio, with no second subtraction anywhere.

The five numbers, per turn
--------------------------
  llm_ttft_s                  send -> first delta carrying non-empty content.
                              The same definition as loadgen's `ttft_s`.
  first_sentence_s            send -> the delta that completed sentence 1.
                              A sentence is complete when the splitter, run on
                              everything received so far, yields more than one
                              piece: the trailing piece is always held back, so
                              "3." is never mistaken for the end of a sentence
                              when the "5" has not arrived yet.
  first_audio_s (`ttfa_s`)    send -> the first audio chunk. The headline.
  last_token_s                send -> the last delta carrying content.
  last_audio_s                send -> the last audio chunk.
  tail_latency_s              last_audio_s - last_token_s: what the speaker is
                              still saying after the LLM has stopped.
  decode_tok_s                completion_tokens / (llm_total_s - llm_ttft_s),
                              loadgen's `decode_tok_s` arithmetic, with the
                              request wall taken at the moment the SSE stream
                              closed. NOT at the end of the turn: with an
                              engine attached the turn runs on past the last
                              token while the engine finishes the last
                              sentence, and charging that to the decoder would
                              invent a synthesis cost Tier A never paid.

`--no-tts` runs the identical turn with no adapter loaded at all: the reply is
still split into sentences and `first_sentence_s` is still recorded, so the
pair of runs isolates what synthesis costs Tier A's TTFT and decode.

Outputs, in `--out DIR`
-----------------------
  turns.jsonl    one record per turn: the request's token counts, every
                 sentence with the wall it completed and the wall it was fed,
                 every audio chunk's arrival and duration, the derived
                 metrics, the reply text, any error.
  summary.json   p50/p95/mean/min/max of the five metrics plus audio seconds,
                 underruns and granularity; the adapter info, the align result
                 and the argv.
  summary.txt    the same, as text, for `SUMMARY.md` and the results document.
  audio/turn-NN.wav   the assembled reply audio, unless `--no-wav`.
"""

import argparse
import json
import os
import platform
import queue
import socket
import sys
import threading
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
BENCH03 = os.path.join(os.path.dirname(HERE), "03")
for _p in (HERE, BENCH03):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# the TTS side: adapter loading, the sentence splitter, the audio bookkeeping
# and the percentiles all come from the Part B harness, by import.
import tts_feed as tf                                    # noqa: E402
from tts_feed import (Feeder, derive, fmt, load_adapter,  # noqa: E402
                      split_sentences, stats, write_wav)

# the request side: the task 03 r6 interactive turn, by import.
import loadgen as lg                                     # noqa: E402

SCHEMA_TURN = "bench05-turn/1"
SCHEMA_SUM = "bench05-turn-summary/1"

# Turn k's tail is Rng(stream_seed("interactive", k + SEED_OFFSET)). The offset
# keeps it clear of the fires a concurrently running loadgen is making with
# k = 0, 1, 2, ... on the same seed stream; a repeated tail would be served
# from the prefix cache and would not be a turn.
SEED_OFFSET = 1_000_000

DEFAULT_BASE_URL = "http://127.0.0.1:8000/v1"
DEFAULT_MODEL = "tier-a"
TAIL_TOKENS = 500          # task 03 r6: --interactive-tail-tokens 500
ALIGN_N = 1600             # task 03 r6: --align-prefix 1600
MAX_TOKENS = 150           # task 03 interactive: MAXTOK_INTERACTIVE
PRIORITY = 0               # task 03 interactive: priority 0, served first


def iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(
        timespec="milliseconds")


def now() -> float:
    return time.monotonic()


# ------------------------------------------------------------------- http

def _split_url(base_url: str):
    """-> (host, port, root_path, https). `root_path` has no trailing /v1."""
    import urllib.parse
    u = urllib.parse.urlsplit(base_url)
    https = u.scheme == "https"
    port = u.port or (443 if https else 80)
    path = (u.path or "").rstrip("/")
    root = path[:-3].rstrip("/") if path.endswith("/v1") else path
    return u.hostname, port, root, path, https


def _conn(host, port, https, timeout):
    import http.client
    if https:
        return http.client.HTTPSConnection(host, port, timeout=timeout)
    return http.client.HTTPConnection(host, port, timeout=timeout)


def _post_json(host, port, https, path, body, headers, timeout):
    c = _conn(host, port, https, timeout)
    try:
        c.request("POST", path, body=json.dumps(body).encode("utf-8"),
                  headers=headers)
        r = c.getresponse()
        data = r.read()
        return r.status, data
    finally:
        c.close()


# ----------------------------------------------------- --align-prefix 1600

def align_prefix(base_url, model, n, headers, think_off=True, timeout=120.0):
    """Pad loadgen's stable interactive prefix to a multiple of `n` tokens.

    A synchronous port of `loadgen.LoadGen.align_prefix` — the same
    `/tokenize` messages form, the same convergence loop, the same
    `align_filler()` text — so the padded prefix is the same bytes the r6 load
    sends. Returns the note dict; raises on failure, because a run that says
    "aligned" and is not would be mislabelled.
    """
    import math
    host, port, root, _vpath, https = _split_url(base_url)
    url = (root or "") + "/tokenize"
    base = lg.INTERACTIVE_PREFIX
    method = [None]

    def count(text: str) -> int:
        msg = {"model": model,
               "messages": [{"role": "system", "content": text}],
               "add_generation_prompt": False,
               "add_special_tokens": False}
        if think_off:
            msg["chat_template_kwargs"] = {"enable_thinking": False}
        forms = {"messages": msg,
                 "prompt": {"model": model, "prompt": text,
                            "add_special_tokens": False}}
        order = [method[0]] if method[0] else ["messages", "prompt"]
        last = None
        for form in order:
            st, data = _post_json(host, port, https, url, forms[form],
                                  headers, timeout)
            if st == 200:
                method[0] = form
                return int(json.loads(data)["count"])
            last = "http %s on the %s form: %s" % (st, form, data[:200])
        raise RuntimeError(last)

    c0 = count(base)
    if c0 % n == 0:
        return {"n": n, "before": c0, "after": c0, "filler_words": 0,
                "method": method[0],
                "note": "already a multiple of %d; no filler added" % n}
    per_word = 1.0 / lg.WORDS_PER_TOKEN
    words = max(1, int(round(((-c0) % n) * lg.WORDS_PER_TOKEN)))
    text, c, used = base, c0, 0
    for used in range(1, lg.MAX_ALIGN_ITERS + 1):
        text = base + lg.align_filler(words)
        c = count(text)
        if c % n == 0:
            break
        if c > c0:
            per_word = max(0.25, (c - c0) / float(words))
        target = max(n * (c0 // n + 1), n * math.ceil(c / n))
        step = int(round((target - c) / per_word))
        words = max(1, words + (step if step else (1 if target > c else -1)))
    if c % n != 0:
        raise RuntimeError("--align-prefix %d: %d /tokenize calls did not "
                           "reach a multiple of %d (last count %d)"
                           % (n, lg.MAX_ALIGN_ITERS, n, c))
    lg.set_interactive_prefix(text)
    return {"n": n, "before": c0, "after": c, "filler_words": words,
            "method": method[0], "calls": used + 1,
            "note": "%d -> %d tokens, %d filler words, %d /tokenize calls "
                    "(%s form)" % (c0, c, words, used + 1, method[0])}


# ------------------------------------------------------------ the LLM turn

class Deltas:
    """Reads one streaming chat completion on a thread and hands the main
    loop `(wall, text)` pairs.

    The wall time is stamped **in the reader thread, the moment the SSE line
    came off the socket**, so TTFT is the token's arrival and not the moment
    a busy main loop got round to looking at it. The main loop must stay free
    to drain the adapter every few milliseconds; that is why this is a thread
    and not an inline read.
    """

    def __init__(self, host, port, https, path, body, headers, timeout):
        self.args = (host, port, https, path, body, headers, timeout)
        self.q = queue.Queue()
        self.status = None
        self.usage = None
        self.error = None
        self.end_wall = None
        self.done = threading.Event()
        self.t = threading.Thread(target=self._run, daemon=True,
                                  name="llm-stream")

    def start(self):
        self.t.start()

    def _run(self):
        host, port, https, path, body, headers, timeout = self.args
        c = None
        try:
            c = _conn(host, port, https, timeout)
            c.request("POST", path, body=json.dumps(body).encode("utf-8"),
                      headers=headers)
            r = c.getresponse()
            self.status = r.status
            if r.status != 200:
                self.error = "http %s: %r" % (r.status, r.read()[:400])
                return
            while True:
                line = r.readline()
                if not line:
                    break
                t = now()
                line = line.strip()
                if not line or not line.startswith(b"data:"):
                    continue
                payload = line[5:].strip()
                if payload == b"[DONE]":
                    break
                try:
                    obj = json.loads(payload)
                except ValueError:
                    continue
                for ch in obj.get("choices") or ():
                    delta = ch.get("delta") or {}
                    txt = delta.get("content")
                    if txt:
                        self.q.put((t, txt))
                if obj.get("usage"):
                    self.usage = obj["usage"]
        except Exception as e:                       # every failure is a datum
            self.error = "%s: %s" % (type(e).__name__, e)
        finally:
            # the wall the LLM request itself ended, before anything is waited
            # on for the engine: loadgen's `total_s` is measured to here.
            self.end_wall = now()
            if c is not None:
                try:
                    c.close()
                except Exception:
                    pass
            self.done.set()


def build_body(k, model, tail_tokens, max_tokens, seed_offset,
               think_off=True):
    """The task 03 r6 interactive request for turn k. `loadgen.LoadGen.fire`
    for the interactive stream, with the tail seed moved off the load's."""
    rng = lg.Rng(lg.stream_seed("interactive", k + seed_offset))
    messages = lg.build_interactive_messages(rng, tail_tokens)
    body = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.7,              # loadgen: interactive is 0.7
        "stream": True,
        "stream_options": {"include_usage": True},
        "priority": PRIORITY,            # --priority-mode send
    }
    if think_off:
        body["chat_template_kwargs"] = {"enable_thinking": False}
    return body, messages


# ----------------------------------------------------------------- one turn

def run_turn(k, args, adapter, feeder, host, port, https, chat_path, headers):
    """One turn, end to end. Every wall in the record is seconds after the
    request was sent — the brief's "end of prompt"."""
    body, messages = build_body(k, args.model, args.tail_tokens,
                                args.max_tokens, args.seed_offset,
                                think_off=not args.thinking)
    rec = {
        "schema": SCHEMA_TURN,
        "turn": k,
        "ts": iso(),
        "engine": None if args.no_tts else args.engine,
        "no_tts": bool(args.no_tts),
        "priority": PRIORITY,
        "max_tokens": args.max_tokens,
        "tail_tokens": args.tail_tokens,
        "thinking": bool(args.thinking),
        "seed": lg.stream_seed("interactive", k + args.seed_offset),
        "prompt_chars": sum(len(m["content"]) for m in messages),
        "error": None,
        "error_stage": None,
    }

    chunks, pcm = [], bytearray()
    meta = {"rates": set(), "done_wall": None}
    sentences = []
    buf = []
    emitted = 0
    first_sentence_wall = None
    first_token_wall = None
    last_token_wall = None
    n_deltas = 0
    opened = False

    stream = Deltas(host, port, https, chat_path, body, headers, args.timeout)

    def drain():
        if feeder is None:
            return False
        return feeder._drain(chunks, pcm, meta)

    def feed(text, is_final, complete_wall):
        """One complete sentence, the moment it completed."""
        i = len(sentences)
        s = {"i": i, "text": text,
             "complete_wall_s": round(complete_wall - t0, 6),
             "is_final": bool(is_final),
             "words": len(tf.strip_tags(text).split()),
             "sent_text": None, "fed_wall_s": None,
             # `derive()` reads `sent_wall_s` to tell an underrun the engine
             # caused from one caused by text that had not arrived yet. Here
             # the text comes from Tier A, so a gap while a later sentence
             # was still being decoded is charged to the LLM, not the engine.
             "sent_wall_s": None}
        sentences.append(s)
        if adapter is None:
            return
        s["sent_text"] = adapter.map_text(text, rec_item)
        w = now()
        adapter.feed_text(s["sent_text"], is_final)
        s["fed_wall_s"] = s["sent_wall_s"] = round(w - t0, 6)

    # the adapter's `item`: a turn has no manifest row and no emotion tags —
    # the reply is whatever Tier A said. `tags` is empty so an adapter that
    # keys a voice off them falls back to its default and says so in
    # `tag_map()`. `text_*` are filled in after the reply exists.
    rec_item = {"id": "turn-%02d" % k, "slug": "turn-%02d" % k,
                "nn": "%02d" % k, "kind": "turn", "tags": "",
                "text_tagged": "", "text_plain": "", "words": 0}

    t0 = None
    try:
        if adapter is not None:
            adapter.open(rec_item)
            opened = True
        t0 = now()                        # END OF PROMPT: the request is sent
        rec["sent_iso"] = iso()
        stream.start()

        while True:
            got = False
            try:
                while True:
                    wall, txt = stream.q.get_nowait()
                    got = True
                    n_deltas += 1
                    if first_token_wall is None:
                        first_token_wall = wall
                    last_token_wall = wall
                    buf.append(txt)
            except queue.Empty:
                pass
            if got:
                parts = split_sentences("".join(buf))
                # the trailing piece is never complete: more may still arrive
                while emitted < len(parts) - 1:
                    feed(parts[emitted], False, last_token_wall)
                    if first_sentence_wall is None:
                        first_sentence_wall = last_token_wall
                    emitted += 1
            drain()
            if stream.done.is_set() and stream.q.empty():
                break
            if not got:
                time.sleep(args.poll_ms / 1000.0)

        stream.t.join(timeout=5.0)
        if stream.error:
            rec["error"] = stream.error
            rec["error_stage"] = "llm"
        rec["http_status"] = stream.status

        text = "".join(buf)
        parts = split_sentences(text)
        for j in range(emitted, len(parts)):
            feed(parts[j], j == len(parts) - 1, last_token_wall or now())
            if first_sentence_wall is None:
                first_sentence_wall = last_token_wall
            emitted += 1
        if adapter is not None and not parts:
            # nothing to say: the adapter never got an is_final, so do not
            # wait for a `done` it will never send.
            rec["error"] = rec["error"] or "empty reply: no sentences"
            rec["error_stage"] = rec["error_stage"] or "split"

        rec_item["text_tagged"] = rec_item["text_plain"] = text
        rec_item["words"] = len(text.split())

        # wait for the engine to finish the last sentence
        if adapter is not None and parts:
            deadline = now() + args.done_timeout
            got_done = meta["done_wall"] is not None
            while not got_done and now() < deadline:
                got_done = drain() or got_done
                if got_done:
                    break
                time.sleep(args.poll_ms / 1000.0)
            rec["timed_out"] = not got_done
        else:
            rec["timed_out"] = False
    except Exception as e:
        rec["error"] = rec["error"] or "%s: %s" % (type(e).__name__, e)
        rec["error_stage"] = rec["error_stage"] or "turn"
        rec["timed_out"] = rec.get("timed_out", False)
    finally:
        if opened:
            try:
                adapter.close()
            except Exception as e:
                rec["error"] = rec["error"] or ("close: %s" % e)

    if t0 is None:
        rec["sentences"] = []
        rec["chunks"] = []
        rec["n_chunks"] = 0
        return rec

    total_s = now() - t0                       # the whole turn, audio included
    # The LLM request on its own: send -> the stream closed. With TTS on, the
    # turn wall runs past it by however long the engine took to finish the
    # last sentence, so decode tok/s must be measured against THIS or the
    # with-synthesis and without-synthesis numbers are not the same statistic.
    llm_total_s = ((stream.end_wall - t0) if stream.end_wall is not None
                   else total_s)
    for c in chunks:
        c["wall_s"] = round(c["wall_s"] - t0, 6)
    rec["chunks"] = chunks
    rec["n_chunks"] = len(chunks)
    rec["sentences"] = sentences
    rec["n_sentences"] = len(sentences)
    rec["reply_text"] = "".join(buf)
    rec["reply_chars"] = len(rec["reply_text"])
    rec["n_deltas"] = n_deltas
    rec["total_s"] = round(total_s, 6)
    rec["llm_total_s"] = round(llm_total_s, 6)

    # --- the LLM side ----------------------------------------------------
    rec["llm_ttft_s"] = (round(first_token_wall - t0, 6)
                         if first_token_wall is not None else None)
    rec["last_token_s"] = (round(last_token_wall - t0, 6)
                           if last_token_wall is not None else None)
    rec["first_sentence_s"] = (round(first_sentence_wall - t0, 6)
                               if first_sentence_wall is not None else None)
    u = stream.usage or {}
    rec["prompt_tokens"] = u.get("prompt_tokens")
    rec["completion_tokens"] = u.get("completion_tokens") or (n_deltas or None)
    det = u.get("prompt_tokens_details") or {}
    rec["cached_tokens"] = det.get("cached_tokens") if isinstance(det, dict) \
        else None
    if rec["prompt_tokens"] is not None and rec["cached_tokens"] is not None:
        rec["uncached_tokens"] = rec["prompt_tokens"] - rec["cached_tokens"]
    else:
        rec["uncached_tokens"] = None
    # loadgen's arithmetic — completion_tokens / (request wall - ttft) — with
    # the request wall taken at the stream's close, not at the end of the
    # turn. Under `--no-tts` the two are the same thing; with an engine
    # attached they are not, and using the turn wall would report the
    # engine's tail as Tier A decoding more slowly.
    if (rec["llm_ttft_s"] is not None and rec["completion_tokens"]
            and llm_total_s > rec["llm_ttft_s"]):
        rec["decode_tok_s"] = round(
            rec["completion_tokens"] / (llm_total_s - rec["llm_ttft_s"]), 4)
    else:
        rec["decode_tok_s"] = None
    # the same over the content window only: last token minus first token,
    # i.e. without the [DONE] and usage frames at the end of the stream.
    if (rec["llm_ttft_s"] is not None and rec["last_token_s"] is not None
            and rec["completion_tokens"]
            and rec["last_token_s"] > rec["llm_ttft_s"]):
        rec["decode_tok_s_content"] = round(
            rec["completion_tokens"]
            / (rec["last_token_s"] - rec["llm_ttft_s"]), 4)
    else:
        rec["decode_tok_s_content"] = None

    # --- the audio side, tts_feed.py's bookkeeping verbatim ---------------
    rates = sorted(meta["rates"])
    rate = rates[0] if rates else int(getattr(adapter, "native_rate", 0) or 0)
    rec["sample_rate"] = rate
    rec["native_rate"] = int(getattr(adapter, "native_rate", 0) or 0)
    if len(rates) > 1:
        rec["sample_rate_mixed"] = rates
    if meta.get("done_wall") is not None:
        rec["done_wall_s"] = round(meta["done_wall"] - t0, 6)
        rec["done_stamped_by"] = meta.get("done_stamped_by")
    else:
        rec["done_wall_s"] = None
    if meta.get("other_events"):
        rec["other_events"] = meta["other_events"]
    if meta.get("odd_bytes"):
        rec["odd_byte_chunks"] = meta["odd_bytes"]

    # `derive()` measures every audio wall against t = 0, and t = 0 here is
    # the moment the request was sent, so its `ttfa_s` IS end-of-prompt to
    # first audio and `rtf` is the whole turn over the audio it produced.
    derive(rec, prebuffer_s=args.prebuffer_ms / 1000.0, eps=args.underrun_eps)
    rec["first_audio_s"] = rec.get("ttfa_s")
    rec["last_audio_s"] = rec.get("last_audio_wall_s")
    if rec["last_audio_s"] is not None and rec["last_token_s"] is not None:
        rec["tail_latency_s"] = round(rec["last_audio_s"]
                                      - rec["last_token_s"], 6)
    else:
        rec["tail_latency_s"] = None
    rec["_pcm"] = bytes(pcm)
    return rec


# ------------------------------------------------------------------ summary

METRICS = [
    ("llm_ttft_s", "LLM TTFT", "send -> first content token"),
    ("first_sentence_s", "first sentence", "end of prompt -> sentence 1 complete"),
    ("first_audio_s", "first audio", "end of prompt -> first audio chunk"),
    ("decode_tok_s", "decode tok/s", "completion_tokens / (total - ttft)"),
    ("tail_latency_s", "tail latency", "last token -> last audio"),
]


def summarize(records, meta):
    scored = [r for r in records if not r.get("warmup")]
    m = {}
    for key, _label, note in METRICS:
        m[key] = stats([r.get(key) for r in scored])
        m[key + "_note"] = note
    for key in ("decode_tok_s_content", "last_token_s", "last_audio_s",
                "audio_s", "total_s", "llm_total_s", "prompt_tokens",
                "cached_tokens",
                "uncached_tokens", "completion_tokens", "n_sentences",
                "rtf", "rtf_gen"):
        m[key] = stats([r.get(key) for r in scored])
    gran = [(r.get("granularity_ms") or {}).get("p50") for r in scored]
    m["granularity_ms"] = stats(gran)
    under_items = sum(1 for r in scored
                      if (r.get("underruns") or {}).get("n"))
    m["underruns"] = {
        "items": under_items,
        "items_total": len(scored),
        "events": sum(int((r.get("underruns") or {}).get("n") or 0)
                      for r in scored),
        "total_gap_s": round(sum(float((r.get("underruns") or {}).get(
            "total_gap_s") or 0.0) for r in scored), 6),
        "engine_events": sum(int((r.get("underruns") or {}).get("engine_n")
                                 or 0) for r in scored),
        "engine_gap_s": round(sum(float((r.get("underruns") or {}).get(
            "engine_gap_s") or 0.0) for r in scored), 6),
    }
    s = {
        "schema": SCHEMA_SUM,
        "counts": {
            "turns": len(records),
            "scored": len(scored),
            "warmup": len(records) - len(scored),
            "error": sum(1 for r in scored if r.get("error")),
            "timed_out": sum(1 for r in scored if r.get("timed_out")),
            "with_audio": sum(1 for r in scored if r.get("n_chunks")),
            "chunks": sum(int(r.get("n_chunks") or 0) for r in scored),
        },
        "audio_s_total": round(sum(float(r.get("audio_s") or 0.0)
                                   for r in scored), 3),
        "metrics": m,
    }
    s.update(meta)
    return s


def summary_text(s):
    m = s["metrics"]
    c = s["counts"]
    L = []
    L.append("arm               %s" % (s.get("note") or s.get("label") or "-"))
    L.append("engine            %s" % ("(none: --no-tts, LLM only)"
                                       if s.get("no_tts")
                                       else "%s (%s)" % (s.get("engine"),
                                                         s.get("adapter_module"))))
    ad = s.get("adapter") or {}
    if not s.get("no_tts"):
        L.append("capability        streaming=%s  native_rate=%s Hz  "
                 "emotion_control=%s  version=%s"
                 % (ad.get("streaming"), ad.get("native_rate"),
                    ad.get("emotion_control"), ad.get("version")))
    L.append("request           %s at %s  priority=%d  max_tokens=%d  "
             "tail=%d tok  thinking=%s"
             % (s.get("model"), s.get("chat_url"), PRIORITY,
                s.get("max_tokens"), s.get("tail_tokens"),
                "on" if s.get("thinking") else "off"))
    a = s.get("align") or {}
    L.append("align-prefix      %s" % (a.get("note") or "off"))
    L.append("turns             %d (scored %d, warmup %d, error %d, no done "
             "%d, with audio %d, chunks %d)"
             % (c["turns"], c["scored"], c["warmup"], c["error"],
                c["timed_out"], c["with_audio"], c["chunks"]))
    L.append("wall              %.1f s over %g s periods, load %.1f s, "
             "%.1f s audio synthesised"
             % (s.get("wall_s") or 0.0, s.get("period") or 0.0,
                s.get("load_s") or 0.0, s.get("audio_s_total") or 0.0))
    L.append("")
    L.append("%-22s %9s %9s %9s %9s %9s  %s"
             % ("metric", "p50", "p95", "mean", "min", "max", "n"))
    rows = [(k, lab, "" if k == "decode_tok_s" else "s")
            for k, lab, _n in METRICS]
    rows += [("decode_tok_s_content", "decode tok/s (content)", ""),
             ("last_token_s", "last token", "s"),
             ("last_audio_s", "last audio", "s"),
             ("audio_s", "audio per turn", "s"),
             ("llm_total_s", "LLM request wall", "s"),
             ("total_s", "turn wall", "s"),
             ("n_sentences", "sentences", ""),
             ("completion_tokens", "completion tokens", ""),
             ("prompt_tokens", "prompt tokens", ""),
             ("cached_tokens", "cached tokens", ""),
             ("uncached_tokens", "uncached tokens", ""),
             ("granularity_ms", "granularity", " ms")]
    headline = {k for k, _l, _n in METRICS}
    for key, label, unit in rows:
        st = m.get(key) or {}
        if not st or not st.get("n"):
            # a headline metric with no samples is a fact worth printing;
            # an audio row under --no-tts is not, there is no audio.
            if key in headline and not (s.get("no_tts") and key in
                                        ("first_audio_s", "tail_latency_s")):
                L.append("%-22s %9s" % (label, "no samples"))
            continue
        if s.get("no_tts") and key in ("last_audio_s", "audio_s",
                                       "granularity_ms"):
            continue
        L.append("%-22s %9s %9s %9s %9s %9s  %d"
                 % (label, fmt(st["p50"], unit), fmt(st["p95"], unit),
                    fmt(st["mean"], unit), fmt(st["min"], unit),
                    fmt(st["max"], unit), st["n"]))
    u = m.get("underruns") or {}
    if not s.get("no_tts"):
        L.append("")
        L.append("underruns         %d of %d turns, %d events, %.3f s total "
                 "gap  (engine %d events / %.3f s)"
                 % (u.get("items", 0), u.get("items_total", 0),
                    u.get("events", 0), u.get("total_gap_s", 0.0),
                    u.get("engine_events", 0), u.get("engine_gap_s", 0.0)))
    return "\n".join(L)


# --------------------------------------------------------------------- main

def build_parser():
    p = argparse.ArgumentParser(
        prog="turn.py",
        description="Task 05 Part D: the task 03 r6 interactive turn to "
                    "Tier A, split into sentences as it streams and fed to "
                    "one TTS engine, timed end to end.",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--engine", default="mock",
                   help="adapter under bench/05/adapters/ (default: mock)")
    p.add_argument("--no-tts", action="store_true",
                   help="LLM only: no adapter is loaded and nothing is "
                        "synthesised. The reply is still split into "
                        "sentences, so first_sentence_s is still recorded. "
                        "The clean pair for what synthesis costs Tier A.")
    p.add_argument("--adapter-opt", action="append", default=[], metavar="K=V",
                   help="repeatable option passed to the adapter constructor")
    p.add_argument("--turns", type=int, default=10,
                   help="number of turns (default: %(default)s)")
    p.add_argument("--period", type=float, default=30.0,
                   help="seconds between turn starts; a turn that overruns "
                        "does not delay the next one's due time "
                        "(default: %(default)s)")
    p.add_argument("--warmup-turns", type=int, default=0, metavar="N",
                   help="mark the first N turns as warmup: they run and are "
                        "recorded, but are left out of the summary stats "
                        "(default: 0, every turn is scored)")
    p.add_argument("--out", default=None, metavar="DIR",
                   help="output directory (default bench/05/runs/partD/"
                        "<engine>-<timestamp>)")
    p.add_argument("--base-url", default=DEFAULT_BASE_URL,
                   help="Tier A's OpenAI-compatible base URL "
                        "(default: %(default)s)")
    p.add_argument("--model", default=DEFAULT_MODEL,
                   help="model name to request (default: %(default)s)")
    p.add_argument("--api-key", default=os.environ.get("VLLM_API_KEY", ""),
                   help="bearer token, if the server needs one")
    p.add_argument("--tail-tokens", type=int, default=TAIL_TOKENS,
                   metavar="N",
                   help="the interactive turn's volatile tail, in tokens. "
                        "task 03 r6 is 500 (default: %(default)s)")
    p.add_argument("--align-prefix", type=int, default=ALIGN_N, metavar="N",
                   help="pad the stable prefix to a multiple of N tokens, as "
                        "r6 does (default: %(default)s); 0 turns it off")
    p.add_argument("--max-tokens", type=int, default=MAX_TOKENS,
                   help="reply cap (default: %(default)s, task 03's)")
    p.add_argument("--thinking", action="store_true",
                   help="leave reasoning ENABLED. Off by default, as task "
                        "03's interactive stream and the production brain "
                        "run it.")
    p.add_argument("--seed-offset", type=int, default=SEED_OFFSET,
                   help="turn k's tail seed is stream_seed('interactive', "
                        "k + this). The default keeps it clear of a "
                        "concurrently running loadgen's own fires "
                        "(default: %(default)s)")
    p.add_argument("--no-wav", action="store_true",
                   help="do not write the per-turn WAVs")
    p.add_argument("--prebuffer-ms", type=float, default=100.0,
                   help="the playback clock starts this long after the first "
                        "chunk (default: %(default)s)")
    p.add_argument("--underrun-eps", type=float, default=0.0, metavar="S",
                   help="ignore dry stretches shorter than this")
    p.add_argument("--poll-ms", type=float, default=5.0,
                   help="how often the loop drains the adapter and the "
                        "stream queue (default: %(default)s ms)")
    p.add_argument("--done-timeout", type=float, default=60.0, metavar="S",
                   help="give up waiting for the adapter's 'done' this long "
                        "after the last sentence (default: %(default)s)")
    p.add_argument("--timeout", type=float, default=120.0,
                   help="HTTP timeout for the chat request "
                        "(default: %(default)s s)")
    p.add_argument("--note", default=None, help="free text into summary.json")
    p.add_argument("--quiet", action="store_true",
                   help="no per-turn progress on stderr")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.turns <= 0:
        raise SystemExit("--turns must be > 0")

    opts = {}
    for kv in args.adapter_opt:
        if "=" not in kv:
            raise SystemExit("--adapter-opt wants K=V, got %r" % kv)
        k, v = kv.split("=", 1)
        opts[k.strip()] = tf.coerce(v)

    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    label = "no-tts" if args.no_tts else args.engine
    outdir = os.path.abspath(args.out or os.path.join(
        HERE, "runs", "partD", "%s-%s" % (label, stamp)))
    os.makedirs(outdir, exist_ok=True)
    jsonl_path = os.path.join(outdir, "turns.jsonl")
    audio_dir = os.path.join(outdir, "audio")

    host, port, root, vpath, https = _split_url(args.base_url)
    chat_path = (vpath or "/v1") + "/chat/completions"
    chat_url = "%s://%s:%d%s" % ("https" if https else "http", host, port,
                                 chat_path)
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if args.api_key:
        headers["Authorization"] = "Bearer %s" % args.api_key

    # --align-prefix, before anything is timed: the padded prefix must be in
    # place for turn 0, and it is the same bytes the r6 load sends.
    align = {"n": 0, "note": "off (the prefix is sent unpadded)"}
    if args.align_prefix:
        try:
            align = align_prefix(args.base_url, args.model, args.align_prefix,
                                 headers, think_off=not args.thinking,
                                 timeout=args.timeout)
        except Exception as e:
            raise SystemExit("--align-prefix %d failed: %s: %s\nrefusing to "
                             "run; the prefix would not be aligned and the "
                             "turn would not be r6's."
                             % (args.align_prefix, type(e).__name__, e))
        if not args.quiet:
            print("align-prefix %d: %s" % (args.align_prefix, align["note"]),
                  file=sys.stderr, flush=True)

    adapter = None
    feeder = None
    mod_name = None
    load_s = 0.0
    if not args.no_tts:
        adapter, mod_name = load_adapter(args.engine, opts)
        t = now()
        adapter.load()
        load_s = round(now() - t, 3)
        feeder = Feeder(adapter, poll_ms=args.poll_ms,
                        done_timeout=args.done_timeout,
                        prebuffer_s=args.prebuffer_ms / 1000.0,
                        underrun_eps=args.underrun_eps)
        if not args.no_wav:
            os.makedirs(audio_dir, exist_ok=True)

    started = iso()
    t_run = now()
    if not args.quiet:
        print("[%s] %s turns=%d period=%gs -> %s"
              % (started,
                 "no-tts (LLM only)" if args.no_tts
                 else "engine=%s adapter=adapters/%s.py load=%.1fs"
                      % (args.engine, mod_name, load_s),
                 args.turns, args.period, outdir),
              file=sys.stderr, flush=True)

    records = []
    n_wav = 0
    try:
        with open(jsonl_path, "w", encoding="utf-8") as fh:
            for k in range(args.turns):
                due = t_run + k * args.period
                w = due - now()
                if w > 0:
                    time.sleep(w)
                rec = run_turn(k, args, adapter, feeder, host, port, https,
                               chat_path, headers)
                rec["warmup"] = k < args.warmup_turns
                pcm = rec.pop("_pcm", b"")
                if pcm and not args.no_wav:
                    path = os.path.join(audio_dir, "turn-%02d.wav" % k)
                    try:
                        rec["wav_bytes"] = write_wav(
                            path, pcm,
                            rec.get("sample_rate") or adapter.native_rate)
                        rec["wav"] = path
                        n_wav += 1
                    except Exception as e:
                        rec["error"] = rec["error"] or ("wav: %s" % e)
                records.append(rec)
                fh.write(json.dumps(rec) + "\n")
                fh.flush()
                if not args.quiet:
                    print("  turn %2d/%d  ttft %s  sent1 %s  audio1 %s  "
                          "lasttok %s  lastaudio %s  tail %s  %d sent  "
                          "%d chunks  %.2fs audio  %s tok/s%s"
                          % (k + 1, args.turns,
                             fmt(rec.get("llm_ttft_s")),
                             fmt(rec.get("first_sentence_s")),
                             fmt(rec.get("first_audio_s")),
                             fmt(rec.get("last_token_s")),
                             fmt(rec.get("last_audio_s")),
                             fmt(rec.get("tail_latency_s")),
                             rec.get("n_sentences") or 0,
                             rec.get("n_chunks") or 0,
                             rec.get("audio_s") or 0.0,
                             ("%.1f" % rec["decode_tok_s"])
                             if rec.get("decode_tok_s") is not None else "-",
                             ("  WARMUP" if rec["warmup"] else "")
                             + ("  ERROR %s" % rec["error"] if rec["error"]
                                else ("  NO-DONE" if rec.get("timed_out")
                                      else ""))),
                          file=sys.stderr, flush=True)
    finally:
        if adapter is not None:
            try:
                adapter.shutdown()
            except Exception as e:
                print("adapter.shutdown(): %s" % e, file=sys.stderr)

    meta = {
        "engine": None if args.no_tts else args.engine,
        "no_tts": bool(args.no_tts),
        "adapter_module": None if args.no_tts else "adapters/%s.py" % mod_name,
        "adapter": None if args.no_tts else adapter.info(),
        "label": os.path.basename(outdir),
        "base_url": args.base_url,
        "chat_url": chat_url,
        "model": args.model,
        "max_tokens": args.max_tokens,
        "tail_tokens": args.tail_tokens,
        "thinking": bool(args.thinking),
        "priority": PRIORITY,
        "align": align,
        "seed_offset": args.seed_offset,
        "turns_requested": args.turns,
        "period": args.period,
        "warmup_turns": args.warmup_turns,
        "prebuffer_s": args.prebuffer_ms / 1000.0,
        "underrun_eps_s": args.underrun_eps,
        "poll_ms": args.poll_ms,
        "done_timeout_s": args.done_timeout,
        "started_iso": started,
        "ended_iso": iso(),
        "wall_s": round(now() - t_run, 3),
        "load_s": load_s,
        "audio_dir": None if (args.no_tts or args.no_wav) else audio_dir,
        "wav_written": n_wav,
        "host": socket.gethostname(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "loadgen": os.path.join(BENCH03, "loadgen.py"),
        "argv": sys.argv,
        "note": args.note,
        "jsonl": jsonl_path,
    }
    s = summarize(records, meta)
    with open(os.path.join(outdir, "summary.json"), "w",
              encoding="utf-8") as fh:
        json.dump(s, fh, indent=2)
        fh.write("\n")
    txt = summary_text(s)
    with open(os.path.join(outdir, "summary.txt"), "w",
              encoding="utf-8") as fh:
        fh.write(txt + "\n")
    print(txt)
    print("turns             %s" % jsonl_path)
    print("summary           %s" % os.path.join(outdir, "summary.json"))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
