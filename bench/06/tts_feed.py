#!/usr/bin/env python3
"""bench/05/tts_feed.py — the streaming harness for task 05, Part B.

Feeds a manifest of replies to one TTS engine **the way the voice gateway
will**: the first sentence the moment it is complete, every later sentence
at the wall time an LLM decoding at 9 tok/s would have finished it. Records
every audio chunk that came back, when it arrived and how long it was, and
assembles the listening WAV. One adapter per engine behind the common
interface in `bench/05/adapters/base.py`; the harness itself is stdlib only
and imports no engine client — an adapter is imported lazily, by name, only
when `--engine` asks for it, so `--dry-run` works on a box with no TTS
installed.

    # validate the harness with no engine at all
    python3 bench/05/tts_feed.py --dry-run --manifest bench/05/text/manifest.tsv \
        --limit 5 --out bench/05/runs/dryrun

    # a smoke pass on a real engine
    python3 bench/05/tts_feed.py --engine kokoro \
        --manifest bench/05/text/manifest.tsv --limit 5 \
        --out bench/05/runs/kokoro-smoke \
        --listen-dir bench/05/listen/kokoro

    # the full pass, with the 1 Hz sampler and the instruments
    bash bench/05/run_pass.sh kokoro bench/05/runs/kokoro-full

How the text is fed
-------------------
One clock, `time.monotonic()`, started at the **first text send** of that
item. Every wall time in the JSONL is seconds since then.

  sentences       `text_tagged` is split into sentences (bracket-aware, so
                  an inline `[happy]` or `[long pause]` never splits a
                  sentence and never becomes one). The split happens on the
                  canonical tagged text, once, before any adapter sees it,
                  so every engine is paced on exactly the same schedule.
  the form sent   each sentence goes through `adapter.map_text()` first. An
                  engine that eats tags inline gets them unchanged; one that
                  controls emotion another way strips them there and records
                  what it did instead in `tag_map()`.
  sentence 1      sent immediately, at t = 0: it is the first sentence the
                  gateway has complete, and the clock starts when it is sent.
  sentence k      sent at the time its **last token** would have been
                  decoded, i.e. (words of sentences 2..k) / 0.75 tokens per
                  word / 9 tokens per second after t = 0. A 30-word second
                  sentence is therefore sent 4.44 s after the first.
  words           counted on the tag-stripped sentence by default
                  (`--pace-count tagged` counts the tags as words instead),
                  so the schedule does not depend on how heavily an item is
                  tagged.

`--tok-per-s` and `--words-per-token` move the simulated decoder; the
defaults, 9 and 0.75, are the brief's. `--no-pace` sends every sentence at
once, which is a different measurement and is labelled as such.

What is derived, per item
-------------------------
  time to first audio   first audio chunk's arrival minus the first text
                        send. This is the number the brief's 250 ms line is
                        about, and it is measured against text, not against
                        an engine call.
  real-time factor      total synthesis wall / total audio duration, where
                        the synthesis wall is the last audio arrival minus
                        the first text send. It therefore *includes* the
                        simulated decode wait, which is what the gateway
                        lives with; `rtf_gen` beside it (last audio minus
                        first audio) is the engine-only reading.
  underruns             against a playback clock started at the first
                        chunk's arrival plus 100 ms (`--prebuffer-ms`). The
                        buffer runs dry whenever the cumulative audio
                        delivered is behind the playback position; each dry
                        stretch is one underrun and its length in seconds is
                        summed. A run with zero underruns is a run the
                        speaker could have played without a gap.
  chunk granularity     the median chunk duration in ms. For an engine that
                        returns one WAV per sentence (`streaming = False`)
                        this is the sentence length, and the summary says so.
  the listening WAV     every chunk's PCM concatenated, written to
                        `--listen-dir/<NN>-<slug>.wav` at the engine's native
                        rate, PCM16 mono. The harness never resamples: there
                        is no ffmpeg and no sox on this box, and an adapter
                        that needs a different rate resamples in process.

Per-engine summary: TTFA p50/p95, RTF p50, underrun items over total,
granularity, error count, `load_s`. p50 and p95 are linear-interpolated
percentiles, the same `pct()` as `bench/03/loadgen.py` and
`bench/04/stream_feed.py`, so task 05's percentiles are the same statistic
as the earlier tasks'.

Outputs, in `--out DIR`
-----------------------
  items.jsonl    one record per manifest item: the sentences with their
                 scheduled and actual send times, every chunk's arrival and
                 duration, the derived metrics, the tag mapping, any error.
  summary.json   the run: adapter info, counts, the derived metrics, the
                 pacing check, versions and the argv.
  summary.txt    the same numbers as text, for the results document.

`--metrics-only PATH` recomputes `summary.json` and `summary.txt` from an
existing `items.jsonl` with no engine loaded, so a metric definition can be
fixed after a pass without rerunning it. `--limit N` runs the first N rows.
`--dry-run` forces the mock adapter, which emits a tone at a configurable
delay and chunk size and needs no engine.
"""

import argparse
import importlib
import json
import math
import os
import platform
import re
import socket
import sys
import time
import wave
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

SCHEMA_ITEM = "bench05-tts-item/1"
SCHEMA_SUM = "bench05-tts-summary/1"
NA = "n/a"

TOK_PER_S = 9.0          # the brief's simulated LLM decode rate
WORDS_PER_TOKEN = 0.75   # tokens ~= words / 0.75
PREBUFFER_S = 0.100      # the playback clock starts here after chunk 1


# ---------------------------------------------------------------- utilities

def now() -> float:
    return time.monotonic()


def iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def pct(vals, q: float):
    """Linear-interpolated percentile; None for an empty list.

    Identical to bench/03/loadgen.py's and bench/04/stream_feed.py's.
    """
    s = sorted(v for v in vals if v is not None)
    if not s:
        return None
    if len(s) == 1:
        return round(float(s[0]), 6)
    k = (len(s) - 1) * q
    f, c = math.floor(k), math.ceil(k)
    if f == c:
        return round(float(s[int(k)]), 6)
    return round(s[f] * (c - k) + s[c] * (k - f), 6)


def stats(vals, unavailable=False):
    """{n, p50, p95, mean, min, max} or the string "n/a"."""
    if unavailable:
        return NA
    vals = [v for v in vals if v is not None]
    if not vals:
        return {"n": 0, "p50": None, "p95": None, "mean": None,
                "min": None, "max": None}
    return {
        "n": len(vals),
        "p50": pct(vals, 0.50),
        "p95": pct(vals, 0.95),
        "mean": round(sum(vals) / len(vals), 6),
        "min": round(min(vals), 6),
        "max": round(max(vals), 6),
    }


def coerce(v: str):
    """'3' -> 3, '0.5' -> 0.5, 'true' -> 1, anything else stays a string."""
    s = v.strip()
    low = s.lower()
    if low in ("true", "yes", "on"):
        return 1
    if low in ("false", "no", "off"):
        return 0
    try:
        return int(s)
    except ValueError:
        pass
    try:
        return float(s)
    except ValueError:
        return s


# ---------------------------------------------------------------- sentences

_SENT_END = ".?!…"
_CLOSERS = ".?!…\"')]»”’"
_OPEN = "([{<"
_CLOSE = ")]}>"
# Abbreviations that end in a period and do not end a spoken sentence.
_ABBREV = {"mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs", "etc",
           "eg", "ie", "fig", "no", "approx", "inc", "ltd", "co", "dept",
           "min", "max", "sec", "hr", "hrs", "am", "pm"}

_TAG_RE = re.compile(r"\([^()]*\)|\[[^\[\]]*\]|\{[^{}]*\}|<[^<>]*>")


def strip_tags(text: str) -> str:
    """Inline emotion/pause tags out, whitespace collapsed. Same rule as
    `adapters/base.strip_tags`; duplicated so the harness needs no adapter
    import to parse a manifest."""
    return " ".join(_TAG_RE.sub(" ", text or "").split())


def _looks_abbrev(buf: str) -> bool:
    """True if `buf` ends in something that is not a sentence end."""
    body = buf.rstrip(_CLOSERS)
    if not body:
        return False
    last = body.split()[-1] if body.split() else ""
    last = re.sub(r"[^A-Za-z]", "", last).lower()
    if not last:
        return False
    if len(last) == 1:            # an initial: "R. Smith"
        return True
    return last in _ABBREV


def split_sentences(text: str):
    """Split a reply into the sentences the gateway would emit.

    Bracket-aware: nothing inside `[...]` (this project's tag form),
    `(...)`, `{...}` or `<...>` ever ends a sentence, so an inline `[happy]`
    tag, a `[long pause]`, or an SSML-shaped `<break time="0.3s"/>` stays
    inside the sentence it belongs to. A piece
    with no words of its own (a lone tag) is merged into the next sentence,
    so no engine is ever handed a fragment that is only a tag.
    """
    text = " ".join((text or "").split())
    if not text:
        return []
    raw, buf, depth = [], [], 0
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        buf.append(ch)
        if ch in _OPEN:
            depth += 1
        elif ch in _CLOSE:
            depth = max(0, depth - 1)
        elif depth == 0 and ch in _SENT_END:
            j = i + 1
            while j < n and text[j] in _CLOSERS:
                buf.append(text[j])
                j += 1
            if (j >= n or text[j].isspace()) and not _looks_abbrev("".join(buf)):
                raw.append("".join(buf).strip())
                buf = []
            i = j - 1
        i += 1
    tail = "".join(buf).strip()
    if tail:
        raw.append(tail)

    out, pend = [], ""
    for s in raw:
        cand = (pend + " " + s).strip() if pend else s
        if not strip_tags(cand).split():
            pend = cand                      # a lone tag: carry it forward
        else:
            out.append(cand)
            pend = ""
    if pend:
        if out:
            out[-1] = out[-1] + " " + pend
        else:
            out.append(pend)
    return out


def count_words(sentence: str, mode: str = "plain") -> int:
    """Words for the pacing arithmetic. 'plain' ignores the tags."""
    if mode == "tagged":
        return len(sentence.split())
    return len(strip_tags(sentence).split())


def schedule_for(sentences, tok_per_s=TOK_PER_S,
                 words_per_token=WORDS_PER_TOKEN, mode="plain"):
    """(words[], send_times[]) — sentence k's send time in seconds since the
    first send.

    The clock starts when sentence 1 is sent, which is the moment its last
    token was decoded. Sentence k's last token follows it by the tokens of
    sentences 2..k, so `sched[k] = cum_words(2..k) / words_per_token /
    tok_per_s`. `sched[0]` is 0 by construction.
    """
    words = [count_words(s, mode) for s in sentences]
    sched, cum = [], 0.0
    for k, w in enumerate(words):
        if k == 0:
            sched.append(0.0)
            continue
        cum += w
        sched.append(round((cum / float(words_per_token)) / float(tok_per_s), 6))
    return words, sched


# ---------------------------------------------------------------- manifest

_NUM_RE = re.compile(r"(\d+)")


def slugify(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", (s or "").strip().lower()).strip("-")
    return s[:48] or "item"


def read_manifest(path: str, limit=None, keep_ids=None):
    """Read the Part A text manifest TSV.

    Columns, by header name: `id`, `slug`, `kind`, `tags`, `text_tagged`,
    `text_plain`, `words`. `id` is required and at least one of the two text
    columns; `slug` falls back to a slug of the id, `text_plain` to the
    tag-stripped `text_tagged`, `text_tagged` to `text_plain`, and `words`
    to the plain word count. `nn` is the two-digit prefix of the listening
    file name: the digits in the id if it has any, otherwise the row's
    position in the manifest, so the names are identical across engines
    whatever `--limit` is.
    """
    rows = []
    with open(path, "r", encoding="utf-8", newline="") as fh:
        header = [h.strip() for h in fh.readline().rstrip("\n\r").split("\t")]
        if "id" not in header:
            raise SystemExit("manifest %s: header must contain 'id', got %r"
                             % (path, header))
        if not ({"text_tagged", "text_plain"} & set(header)):
            raise SystemExit("manifest %s: header must contain 'text_tagged' "
                             "or 'text_plain', got %r" % (path, header))
        for lineno, line in enumerate(fh, start=2):
            line = line.rstrip("\n\r")
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < len(header):
                parts += [""] * (len(header) - len(parts))
            row = dict(zip(header, parts))
            rid = (row.get("id") or "").strip() or "row%d" % lineno
            tagged = (row.get("text_tagged") or "").strip()
            plain = (row.get("text_plain") or "").strip()
            if not tagged and not plain:
                continue
            if not tagged:
                tagged = plain
            if not plain:
                plain = strip_tags(tagged)
            try:
                nwords = int(float(row.get("words") or 0)) or len(plain.split())
            except ValueError:
                nwords = len(plain.split())
            m = _NUM_RE.findall(rid)
            pos = len(rows) + 1
            nn = m[-1].zfill(2) if m else "%02d" % pos
            rows.append({
                "id": rid,
                "slug": (row.get("slug") or "").strip() or slugify(rid),
                "kind": (row.get("kind") or "").strip(),
                "tags": (row.get("tags") or "").strip(),
                "text_tagged": tagged,
                "text_plain": plain,
                "words": nwords,
                "nn": nn,
                "row": pos,
            })
    if keep_ids:
        want = set(keep_ids)
        rows = [r for r in rows if r["id"] in want]
    if limit:
        rows = rows[:limit]
    return rows


def read_id_list(path: str):
    ids, seen = [], set()
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            uid = line.split("\t")[0].strip()
            if not uid or uid == "id" or uid in seen:
                continue
            seen.add(uid)
            ids.append(uid)
    return ids


# ---------------------------------------------------------------- wav output

def write_wav(path: str, pcm: bytes, rate: int) -> int:
    """PCM16 mono at the engine's native rate. No resampling, ever."""
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(rate))
        w.writeframes(pcm)
    return os.path.getsize(path)


# ---------------------------------------------------------------- adapters

def load_adapter(name: str, opts: dict):
    """Import bench/05/adapters/<name>.py lazily and build its Adapter."""
    import adapters as pkg
    from adapters import base as abase

    mod_name = pkg.ALIASES.get(name, name)
    try:
        mod = importlib.import_module("adapters.%s" % mod_name)
    except ModuleNotFoundError as e:
        if getattr(e, "name", "") in ("adapters.%s" % mod_name, mod_name):
            raise SystemExit(
                "no adapter module 'adapters/%s.py'. Known: %s"
                % (mod_name, ", ".join(pkg.EXPECTED)))
        raise SystemExit(
            "adapter 'adapters/%s.py' imported but its engine client is "
            "missing: %s" % (mod_name, e))
    if hasattr(mod, "build"):
        ad = mod.build(**opts)
    else:
        cands = [v for v in vars(mod).values()
                 if isinstance(v, type) and issubclass(v, abase.Adapter)
                 and v.__module__ == mod.__name__]
        if not cands:
            raise SystemExit("adapters/%s.py defines neither build() nor an "
                             "Adapter subclass" % mod_name)
        ad = cands[0](**opts)
    return ad, mod_name


# ---------------------------------------------------------------- the feeder

class Feeder:
    """Feeds one item's sentences on the decode schedule and collects the
    engine's audio."""

    def __init__(self, adapter, poll_ms=5.0, done_timeout=60.0,
                 tok_per_s=TOK_PER_S, words_per_token=WORDS_PER_TOKEN,
                 pace_count="plain", prebuffer_s=PREBUFFER_S,
                 underrun_eps=0.0, paced=True):
        self.ad = adapter
        self.poll = poll_ms / 1000.0
        self.done_timeout = done_timeout
        self.tok_per_s = tok_per_s
        self.words_per_token = words_per_token
        self.pace_count = pace_count
        self.prebuffer_s = prebuffer_s
        self.eps = underrun_eps
        self.paced = paced

    # -- event collection --------------------------------------------------
    def _drain(self, chunks, pcm, meta):
        """Pull whatever the adapter has ready; stamp arrival if it did not.

        Returns True once a `done` event has been seen.
        """
        got_done = False
        for ev in self.ad.events():
            t = now()
            e = dict(ev)
            typ = str(e.get("type") or "audio")
            if e.get("wall_s") is None:
                e["wall_s"] = t
                stamped = "harness"
            else:
                stamped = "adapter"
            if typ == "done":
                if meta.get("done_wall") is None:
                    meta["done_wall"] = e["wall_s"]
                    meta["done_stamped_by"] = stamped
                got_done = True
                continue
            if typ != "audio":
                meta.setdefault("other_events", []).append(
                    {k: v for k, v in e.items() if k != "pcm"})
                continue
            raw = e.pop("pcm", b"") or b""
            rate = int(e.pop("sample_rate", 0) or self.ad.native_rate or 0)
            if rate <= 0:
                raise ValueError("audio chunk with no sample_rate and the "
                                 "adapter declares native_rate=%r"
                                 % self.ad.native_rate)
            if len(raw) % 2:
                meta["odd_bytes"] = meta.get("odd_bytes", 0) + 1
                raw = raw[:len(raw) - 1]
            dur = len(raw) / float(rate * 2)
            rec = {
                "i": len(chunks),
                "wall_s": e.pop("wall_s"),
                "audio_s": round(dur, 6),
                "bytes": len(raw),
                "sample_rate": rate,
                "wall_stamped_by": stamped,
            }
            for k, v in e.items():
                if k != "type":
                    rec[k] = v
            chunks.append(rec)
            pcm.extend(raw)
            meta["rates"].add(rate)
        return got_done

    def _drain_until(self, target_wall, chunks, pcm, meta):
        got_done = False
        while True:
            if now() >= target_wall:
                break
            got_done |= self._drain(chunks, pcm, meta)
            time.sleep(min(self.poll, max(0.0, target_wall - now())))
        got_done |= self._drain(chunks, pcm, meta)
        return got_done

    # -- one item ----------------------------------------------------------
    def run(self, item: dict) -> dict:
        canon = split_sentences(item.get("text_tagged") or
                                item.get("text_plain") or "")
        words, sched = schedule_for(canon, self.tok_per_s,
                                    self.words_per_token, self.pace_count)
        rec = {
            "schema": SCHEMA_ITEM,
            "id": item["id"],
            "slug": item.get("slug"),
            "nn": item.get("nn"),
            "kind": item.get("kind"),
            "tags": item.get("tags"),
            "text_tagged": item.get("text_tagged"),
            "text_plain": item.get("text_plain"),
            "words_manifest": item.get("words"),
            "started_iso": iso(),
            "pace": {
                "tok_per_s": self.tok_per_s,
                "words_per_token": self.words_per_token,
                "count": self.pace_count,
                "paced": bool(self.paced),
            },
            "n_sentences": len(canon),
            "error": None,
            "error_stage": None,
        }
        if not canon:
            rec["error"] = "ValueError: no sentences in the manifest text"
            rec["error_stage"] = "split"
            rec["sentences"] = []
            rec["chunks"] = []
            return rec

        try:
            rec["tag_mapping"] = self.ad.tag_map(item.get("tags"))
        except Exception as e:
            rec["tag_mapping"] = {"error": "%s: %s" % (type(e).__name__, e)}
        try:
            pieces = [self.ad.map_text(s, item) for s in canon]
        except Exception as e:
            rec["error"] = "%s: %s" % (type(e).__name__, e)
            rec["error_stage"] = "map_text"
            rec["sentences"] = []
            rec["chunks"] = []
            return rec

        sents = [{"i": k, "text": canon[k], "sent_text": pieces[k],
                  "words": words[k],
                  "tokens": round(words[k] / float(self.words_per_token), 3),
                  "scheduled_s": sched[k], "sent_wall_s": None,
                  "is_final": k == len(canon) - 1}
                 for k in range(len(canon))]
        rec["sentences"] = sents

        chunks, pcm = [], bytearray()
        meta = {"rates": set(), "done_wall": None}
        opened = False
        t0 = None
        timed_out = False
        try:
            self.ad.open(item)
            opened = True
            for k, piece in enumerate(pieces):
                if k == 0:
                    t0 = now()
                elif self.paced:
                    self._drain_until(t0 + sched[k], chunks, pcm, meta)
                else:
                    self._drain(chunks, pcm, meta)
                w = now()
                self.ad.feed_text(piece, sents[k]["is_final"])
                sents[k]["sent_wall_s"] = round(w - t0, 6)
                sents[k]["send_late_s"] = round((w - t0) - sched[k], 6)
                self._drain(chunks, pcm, meta)
            last_text = now()
            deadline = last_text + self.done_timeout
            got_done = meta["done_wall"] is not None
            while not got_done and now() < deadline:
                got_done = self._drain(chunks, pcm, meta) or got_done
                if got_done:
                    break
                time.sleep(self.poll)
            timed_out = not got_done
        except Exception as e:
            rec["error"] = "%s: %s" % (type(e).__name__, e)
            rec["error_stage"] = "feed" if opened else "open"
        finally:
            if opened:
                try:
                    self.ad.close()
                except Exception as e:
                    rec["error"] = rec["error"] or "close: %s" % e

        if t0 is None:
            rec["chunks"] = []
            rec["n_chunks"] = 0
            rec["timed_out"] = False
            return rec

        # everything becomes relative to the first text send
        for c in chunks:
            c["wall_s"] = round(c["wall_s"] - t0, 6)
        rec["chunks"] = chunks
        rec["n_chunks"] = len(chunks)
        rec["timed_out"] = timed_out
        rec["first_text_wall_s"] = 0.0
        sent = [s["sent_wall_s"] for s in sents if s["sent_wall_s"] is not None]
        rec["last_text_wall_s"] = max(sent) if sent else None
        rec["send_late_s"] = {
            "p50": pct([s.get("send_late_s") for s in sents], 0.50),
            "max": round(max([s.get("send_late_s") for s in sents
                              if s.get("send_late_s") is not None] or [0.0]), 6),
        }
        if meta.get("done_wall") is not None:
            rec["done_wall_s"] = round(meta["done_wall"] - t0, 6)
            rec["done_stamped_by"] = meta.get("done_stamped_by")
        else:
            rec["done_wall_s"] = None
        if meta.get("other_events"):
            rec["other_events"] = meta["other_events"]
        if meta.get("odd_bytes"):
            rec["odd_byte_chunks"] = meta["odd_bytes"]

        rates = sorted(meta["rates"])
        rate = rates[0] if rates else int(self.ad.native_rate or 0)
        rec["sample_rate"] = rate
        rec["native_rate"] = int(self.ad.native_rate or 0)
        if len(rates) > 1:
            rec["sample_rate_mixed"] = rates

        derive(rec, prebuffer_s=self.prebuffer_s, eps=self.eps)
        rec["_pcm"] = bytes(pcm)          # stripped before the JSONL is written
        return rec


def derive(rec, prebuffer_s=PREBUFFER_S, eps=0.0):
    """Per-item metrics from the chunk arrivals. Also the --metrics-only
    path, so a record recomputes without an engine."""
    chunks = rec.get("chunks") or []
    rate = int(rec.get("sample_rate") or rec.get("native_rate") or 0)
    total_bytes = sum(int(c.get("bytes") or 0) for c in chunks)
    audio_s = (total_bytes / float(rate * 2)) if rate else 0.0
    rec["audio_bytes"] = total_bytes
    rec["audio_s"] = round(audio_s, 6)

    if not chunks:
        rec.update({"first_audio_wall_s": None, "last_audio_wall_s": None,
                    "ttfa_s": None, "rtf": None, "rtf_gen": None,
                    "synthesis_wall_s": None,
                    "underruns": {"n": 0, "total_gap_s": 0.0,
                                  "worst_gap_s": None,
                                  "playback_start_wall_s": None},
                    "granularity_ms": {"p50": None, "min": None, "max": None,
                                       "n": 0}})
        return rec

    first = chunks[0]["wall_s"]
    last = chunks[-1]["wall_s"]
    rec["first_audio_wall_s"] = first
    rec["last_audio_wall_s"] = last
    # first text send is t = 0 by construction, so TTFA is the arrival itself
    rec["ttfa_s"] = round(first, 6)
    rec["synthesis_wall_s"] = round(last, 6)
    rec["rtf"] = round(last / audio_s, 6) if audio_s > 0 else None
    rec["rtf_gen"] = round((last - first) / audio_s, 6) if audio_s > 0 else None

    # Underruns against a playback clock started at the first chunk plus
    # `prebuffer_s`. The player consumes the buffer in real time and
    # **stalls** when it is empty, so `dry_at` is the wall time at which
    # everything delivered so far has been played: chunk i underruns iff it
    # arrives after that, and the gap is the silence the speaker would have
    # emitted. Modelling the stall is what stops one late chunk from being
    # charged again to every chunk behind it.
    # Each dry stretch is also given a cause. If, at the moment the buffer
    # emptied, a sentence had been sent that the engine had not finished
    # rendering, the engine was behind: cause "engine". If instead every
    # sentence sent so far had been fully rendered and the harness had not
    # yet reached the next one's scheduled send, the gap belongs to the
    # simulated 9 tok/s decode, not to the engine: cause "text_pace". Both
    # are real gaps in the speaker and both are counted; only the first is
    # a fact about the engine.
    sends = [s.get("sent_wall_s") for s in (rec.get("sentences") or [])
             if s.get("sent_wall_s") is not None]
    pb_start = first + prebuffer_s
    dry_at = pb_start                      # buffer empty at this wall time
    n_under, gap_total, worst = 0, 0.0, None
    n_eng, gap_eng = 0, 0.0
    gaps = []
    for c in chunks:
        ready = c["wall_s"]
        if ready > dry_at + eps:
            g = ready - dry_at
            cause = "text_pace" if any(w > dry_at for w in sends) else "engine"
            n_under += 1
            gap_total += g
            if cause == "engine":
                n_eng += 1
                gap_eng += g
            worst = g if worst is None else max(worst, g)
            gaps.append({"chunk": c["i"], "gap_s": round(g, 6),
                         "at_wall_s": round(dry_at, 6), "cause": cause})
            start = ready
        else:
            start = dry_at
        dry_at = start + float(c.get("audio_s") or 0.0)
    rec["underruns"] = {
        "n": n_under,
        "total_gap_s": round(gap_total, 6),
        "worst_gap_s": round(worst, 6) if worst is not None else None,
        "engine_n": n_eng,
        "engine_gap_s": round(gap_eng, 6),
        "text_pace_n": n_under - n_eng,
        "text_pace_gap_s": round(gap_total - gap_eng, 6),
        "playback_start_wall_s": round(pb_start, 6),
        "playback_end_wall_s": round(dry_at, 6),
        "prebuffer_s": prebuffer_s,
        "events": gaps[:20],
    }

    durs_ms = [1000.0 * float(c.get("audio_s") or 0.0) for c in chunks]
    rec["granularity_ms"] = {
        "n": len(durs_ms),
        "p50": pct(durs_ms, 0.50),
        "p95": pct(durs_ms, 0.95),
        "min": round(min(durs_ms), 6),
        "max": round(max(durs_ms), 6),
    }
    return rec


# ---------------------------------------------------------------- summary

def summarize(records, meta: dict) -> dict:
    streaming = meta.get("streaming", True)
    ttfa, rtf, rtf_gen, gran, audio_total = [], [], [], [], 0.0
    n_err = n_to = n_audio = 0
    under_items = under_events = 0
    under_gap = 0.0
    eng_items = eng_events = 0
    eng_gap = 0.0
    tp_items = 0
    late = []
    for r in records:
        if r.get("error"):
            n_err += 1
        if r.get("timed_out"):
            n_to += 1
        if r.get("n_chunks"):
            n_audio += 1
        audio_total += float(r.get("audio_s") or 0.0)
        if r.get("ttfa_s") is not None:
            ttfa.append(r["ttfa_s"])
        if r.get("rtf") is not None:
            rtf.append(r["rtf"])
        if r.get("rtf_gen") is not None:
            rtf_gen.append(r["rtf_gen"])
        g = r.get("granularity_ms") or {}
        if g.get("p50") is not None:
            gran.append(g["p50"])
        u = r.get("underruns") or {}
        if u.get("n"):
            under_items += 1
            under_events += int(u["n"])
            under_gap += float(u.get("total_gap_s") or 0.0)
        if u.get("engine_n"):
            eng_items += 1
            eng_events += int(u["engine_n"])
            eng_gap += float(u.get("engine_gap_s") or 0.0)
        if u.get("text_pace_n"):
            tp_items += 1
        sl = (r.get("send_late_s") or {}).get("max")
        if sl is not None:
            late.append(sl)

    n_chunks = sum(int(r.get("n_chunks") or 0) for r in records)
    s = {
        "schema": SCHEMA_SUM,
        "counts": {
            "items": len(records),
            "ok": len(records) - n_err,
            "error": n_err,
            "timed_out": n_to,
            "with_audio": n_audio,
            "chunks": n_chunks,
        },
        "audio_s_total": round(audio_total, 3),
        "streaming": streaming,
        "metrics": {
            # time to first audio = first chunk arrival - first text sent.
            "ttfa_s": stats(ttfa),
            # real-time factor = (last audio arrival - first text sent) /
            # total audio seconds. Includes the simulated decode wait.
            "rtf": stats(rtf),
            # the engine-only reading: last audio - first audio, over audio.
            "rtf_gen": stats(rtf_gen),
            # underruns against a playback clock at first chunk + prebuffer.
            "underruns": {
                "items": under_items,
                "items_total": len(records),
                "events": under_events,
                "total_gap_s": round(under_gap, 6),
                # the subset the engine is responsible for: the buffer ran
                # dry while text it had already been given was still
                # unrendered. The rest is the simulated 9 tok/s decode.
                "engine_items": eng_items,
                "engine_events": eng_events,
                "engine_gap_s": round(eng_gap, 6),
                "text_pace_items": tp_items,
                "text_pace_events": under_events - eng_events,
                "text_pace_gap_s": round(under_gap - eng_gap, 6),
            },
            # median chunk duration; the sentence length for a batch engine.
            "granularity_ms": stats(gran),
            "granularity_is_sentence": not streaming,
            # the harness's own pacing error on the text schedule.
            "pacing": {"send_late_s_max": stats(late)},
        },
    }
    s.update({k: v for k, v in meta.items() if k != "streaming"})
    return s


def read_jsonl(path: str):
    out = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


# ---------------------------------------------------------------- reporting

def fmt(v, unit="s"):
    if v is None:
        return "-"
    if isinstance(v, str):
        return v
    return "%.3f%s" % (v, unit)


def metrics_text(s: dict) -> str:
    m = s["metrics"]
    c = s["counts"]
    lines = []
    if s.get("paced") is False:
        lines.append("PACING            UNPACED (--no-pace): every sentence "
                     "was sent at once; TTFA and RTF are not the paced "
                     "numbers")
    lines.append("engine            %s (%s)" % (s.get("engine"),
                                                s.get("adapter_module")))
    ad = s.get("adapter") or {}
    lines.append("capability        streaming=%s  native_rate=%s Hz  "
                 "emotion_control=%s  version=%s"
                 % (s.get("streaming"), ad.get("native_rate"),
                    ad.get("emotion_control"), ad.get("version")))
    lines.append("items             %d (ok %d, error %d, no done %d, with "
                 "audio %d, chunks %d)"
                 % (c["items"], c["ok"], c["error"], c["timed_out"],
                    c["with_audio"], c["chunks"]))
    lines.append("audio             %.1f s synthesised, run wall %.1f s, "
                 "load %.1f s"
                 % (s.get("audio_s_total") or 0.0, s.get("wall_s") or 0.0,
                    s.get("load_s") or 0.0))
    t = m["ttfa_s"]
    if t != NA and t.get("n"):
        lines.append("TTFA              p50 %s  p95 %s  (n=%d, min %s, max %s)"
                     % (fmt(t["p50"]), fmt(t["p95"]), t["n"], fmt(t["min"]),
                        fmt(t["max"])))
    else:
        lines.append("TTFA              no samples")
    r = m["rtf"]
    g = m["rtf_gen"]
    if r != NA and r.get("n"):
        lines.append("RTF               p50 %.3f  p95 %.3f  (n=%d)   "
                     "generation-only p50 %s"
                     % (r["p50"], r["p95"], r["n"],
                        "%.3f" % g["p50"] if g.get("p50") is not None else "-"))
    u = m["underruns"]
    lines.append("underruns         %d of %d items, %d events, %.3f s total "
                 "gap  (engine %d items / %d events / %.3f s; text pace %d / "
                 "%d / %.3f s)"
                 % (u["items"], u["items_total"], u["events"],
                    u["total_gap_s"], u.get("engine_items", 0),
                    u.get("engine_events", 0), u.get("engine_gap_s", 0.0),
                    u.get("text_pace_items", 0), u.get("text_pace_events", 0),
                    u.get("text_pace_gap_s", 0.0)))
    gr = m["granularity_ms"]
    if gr != NA and gr.get("n"):
        lines.append("granularity       p50 %.1f ms  (min %.1f, max %.1f, "
                     "n=%d items)%s"
                     % (gr["p50"], gr["min"], gr["max"], gr["n"],
                        "  [one WAV per sentence]"
                        if m.get("granularity_is_sentence") else ""))
    p = m["pacing"]["send_late_s_max"]
    if p != NA and p.get("n"):
        lines.append("pacing            sentence send late p50 %s max %s"
                     % (fmt(p["p50"]), fmt(p["max"])))
    if s.get("listen_dir"):
        lines.append("listening set     %d WAV -> %s"
                     % (s.get("wav_written") or 0, s["listen_dir"]))
    return "\n".join(lines)


# ---------------------------------------------------------------- main

def build_parser():
    p = argparse.ArgumentParser(
        prog="tts_feed.py",
        description="Task 05 Part B: feed a text manifest to a TTS engine on "
                    "a simulated LLM decode schedule and record what came "
                    "back, when.",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--manifest", help="Part A text manifest TSV (id, slug, "
                                      "kind, tags, text_tagged, text_plain, "
                                      "words)")
    p.add_argument("--engine", default="mock",
                   help="adapter name under bench/05/adapters/ "
                        "(default: mock)")
    p.add_argument("--dry-run", action="store_true",
                   help="no engine: force the mock adapter. With no "
                        "--manifest, print the mock's usage and exit.")
    p.add_argument("--limit", type=int, default=0, metavar="N",
                   help="run only the first N rows of the manifest")
    p.add_argument("--limit-ids", dest="limit_ids", default=None,
                   metavar="FILE",
                   help="run only the manifest rows whose id is listed in "
                        "FILE (one per line, '#' comments ignored)")
    p.add_argument("--out", default=None, metavar="DIR",
                   help="output directory (default bench/05/runs/"
                        "<engine>-<timestamp>)")
    p.add_argument("--listen-dir", default=None, metavar="DIR",
                   help="where the assembled WAVs go, as <NN>-<slug>.wav "
                        "(default <out>/listen; the listening set proper is "
                        "bench/05/listen/<engine>)")
    p.add_argument("--metrics-only", metavar="PATH", default=None,
                   help="recompute summary.json/summary.txt from an existing "
                        "items.jsonl (a file or a run directory); no engine "
                        "is loaded and no WAV is written")
    p.add_argument("--no-wav", action="store_true",
                   help="do not write the listening WAVs (metrics only)")
    p.add_argument("--tok-per-s", type=float, default=TOK_PER_S,
                   help="simulated LLM decode rate (default %g)" % TOK_PER_S)
    p.add_argument("--words-per-token", type=float, default=WORDS_PER_TOKEN,
                   help="tokens = words / this (default %g)"
                        % WORDS_PER_TOKEN)
    p.add_argument("--pace-count", default="plain", choices=["plain", "tagged"],
                   help="count words for the pacing on the tag-stripped "
                        "sentence (default) or on the tagged one")
    p.add_argument("--no-pace", action="store_true",
                   help="send every sentence at once instead of on the decode "
                        "schedule. A different measurement; the run is "
                        "labelled 'paced': false.")
    p.add_argument("--prebuffer-ms", type=float, default=PREBUFFER_S * 1000.0,
                   help="the playback clock starts this long after the first "
                        "chunk (default 100)")
    p.add_argument("--underrun-eps", type=float, default=0.0, metavar="S",
                   help="ignore dry stretches shorter than this (default 0)")
    p.add_argument("--gap", type=float, default=0.5, metavar="S",
                   help="seconds between items (default 0.5)")
    p.add_argument("--poll-ms", type=float, default=5.0,
                   help="how often the harness drains adapter events "
                        "(default 5 ms)")
    p.add_argument("--done-timeout", type=float, default=60.0, metavar="S",
                   help="give up waiting for 'done' this long after the last "
                        "sentence was sent (default 60 s)")
    p.add_argument("--adapter-opt", action="append", default=[], metavar="K=V",
                   help="repeatable option passed to the adapter constructor")
    p.add_argument("--note", default=None, help="free text into summary.json")
    p.add_argument("--quiet", action="store_true",
                   help="no per-item progress on stderr")
    return p


def write_outputs(outdir, records, s):
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "summary.json"), "w",
              encoding="utf-8") as fh:
        json.dump(s, fh, indent=2, sort_keys=False)
        fh.write("\n")
    txt = metrics_text(s)
    with open(os.path.join(outdir, "summary.txt"), "w",
              encoding="utf-8") as fh:
        fh.write(txt + "\n")
    return txt


def do_metrics_only(args) -> int:
    path = args.metrics_only
    if os.path.isdir(path):
        jsonl = os.path.join(path, "items.jsonl")
        outdir = args.out or path
    else:
        jsonl = path
        outdir = args.out or os.path.dirname(os.path.abspath(jsonl))
    if not os.path.exists(jsonl):
        raise SystemExit("--metrics-only: no such JSONL: %s" % jsonl)
    records = read_jsonl(jsonl)
    for r in records:
        derive(r, prebuffer_s=args.prebuffer_ms / 1000.0,
               eps=args.underrun_eps)
    old = {}
    old_path = os.path.join(outdir, "summary.json")
    if os.path.exists(old_path):
        try:
            old = json.load(open(old_path, encoding="utf-8"))
        except Exception:
            old = {}
    meta = {k: old.get(k) for k in
            ("engine", "adapter_module", "adapter", "manifest", "limit",
             "gap_s", "pace", "started_iso", "ended_iso", "wall_s", "load_s",
             "host", "python", "platform", "argv", "listen_dir",
             "wav_written", "paced")}
    meta["streaming"] = old.get("streaming",
                                any((r.get("n_chunks") or 0) > 1
                                    for r in records))
    meta.update({
        "recomputed_iso": iso(),
        "recomputed_from": os.path.abspath(jsonl),
        "recomputed_argv": sys.argv,
        "prebuffer_s": args.prebuffer_ms / 1000.0,
        "note": args.note or old.get("note"),
    })
    s = summarize(records, meta)
    print(write_outputs(outdir, records, s))
    print("summary           %s" % os.path.join(outdir, "summary.json"))
    return 0


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    if args.metrics_only:
        return do_metrics_only(args)

    engine = "mock" if args.dry_run else args.engine

    if not args.manifest:
        if args.dry_run or engine == "mock":
            from adapters import mock as mockmod
            print(mockmod.USAGE)
            print("no --manifest given, so nothing was fed. "
                  "Add --manifest bench/05/text/manifest.tsv --limit 5 "
                  "to validate the pipeline end to end.")
            return 0
        raise SystemExit("--manifest is required (or use --dry-run alone to "
                         "print the mock adapter's usage)")

    opts = {}
    for kv in args.adapter_opt:
        if "=" not in kv:
            raise SystemExit("--adapter-opt wants K=V, got %r" % kv)
        k, v = kv.split("=", 1)
        opts[k.strip()] = coerce(v)

    keep_ids = read_id_list(args.limit_ids) if args.limit_ids else None
    rows = read_manifest(args.manifest, args.limit or None, keep_ids)
    if not rows:
        raise SystemExit("manifest %s: no rows after limit=%s"
                         % (args.manifest, args.limit))

    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    outdir = args.out or os.path.join(HERE, "runs", "%s-%s" % (engine, stamp))
    outdir = os.path.abspath(outdir)
    os.makedirs(outdir, exist_ok=True)
    jsonl_path = os.path.join(outdir, "items.jsonl")
    listen_dir = os.path.abspath(args.listen_dir or
                                 os.path.join(outdir, "listen"))
    if not args.no_wav:
        os.makedirs(listen_dir, exist_ok=True)

    adapter, mod_name = load_adapter(engine, opts)
    t_load0 = now()
    adapter.load()
    load_s = round(now() - t_load0, 3)

    paced = not args.no_pace
    feeder = Feeder(adapter, poll_ms=args.poll_ms,
                    done_timeout=args.done_timeout,
                    tok_per_s=args.tok_per_s,
                    words_per_token=args.words_per_token,
                    pace_count=args.pace_count,
                    prebuffer_s=args.prebuffer_ms / 1000.0,
                    underrun_eps=args.underrun_eps, paced=paced)

    started = iso()
    t0 = now()
    records = []
    n_wav = 0
    if not args.quiet:
        print("[%s] engine=%s adapter=adapters/%s.py streaming=%s rate=%s "
              "emotion=%s rows=%d pace=%s out=%s"
              % (started, engine, mod_name, adapter.streaming,
                 adapter.native_rate, adapter.emotion_control, len(rows),
                 ("%g tok/s" % args.tok_per_s) if paced else "UNPACED",
                 outdir), file=sys.stderr, flush=True)
    try:
        with open(jsonl_path, "w", encoding="utf-8") as fh:
            for i, item in enumerate(rows, 1):
                rec = feeder.run(item)
                pcm = rec.pop("_pcm", b"")
                rec["engine"] = engine
                rec["index"] = i
                name = "%s-%s.wav" % (item["nn"], item["slug"])
                rec["listen_name"] = name
                if pcm and not args.no_wav:
                    wav_path = os.path.join(listen_dir, name)
                    try:
                        rec["wav_bytes"] = write_wav(
                            wav_path, pcm,
                            rec.get("sample_rate") or adapter.native_rate)
                        rec["wav"] = wav_path
                        n_wav += 1
                    except Exception as e:
                        rec["error"] = rec["error"] or ("wav: %s" % e)
                records.append(rec)
                fh.write(json.dumps(rec) + "\n")
                fh.flush()
                if not args.quiet:
                    print("  %3d/%d %-20s sent %2d  chunks %4d  audio %6.2fs  "
                          "ttfa %s  rtf %s  under %d/%.2fs%s"
                          % (i, len(rows), rec["id"][:20],
                             rec.get("n_sentences") or 0,
                             rec.get("n_chunks") or 0,
                             rec.get("audio_s") or 0.0,
                             fmt(rec.get("ttfa_s")),
                             ("%.3f" % rec["rtf"]) if rec.get("rtf")
                             is not None else "-",
                             (rec.get("underruns") or {}).get("n", 0),
                             (rec.get("underruns") or {}).get("total_gap_s",
                                                              0.0),
                             "  ERROR %s" % rec["error"] if rec["error"]
                             else ("  NO-DONE" if rec.get("timed_out")
                                   else "")),
                          file=sys.stderr, flush=True)
                if args.gap > 0 and i < len(rows):
                    time.sleep(args.gap)
    finally:
        try:
            adapter.shutdown()
        except Exception as e:
            print("adapter.shutdown(): %s" % e, file=sys.stderr)

    wall = round(now() - t0, 3)
    meta = {
        "engine": engine,
        "adapter_module": "adapters/%s.py" % mod_name,
        "adapter": adapter.info(),
        "streaming": bool(adapter.streaming),
        "manifest": os.path.abspath(args.manifest),
        "limit": args.limit or None,
        "paced": paced,
        "pace": {"tok_per_s": args.tok_per_s,
                 "words_per_token": args.words_per_token,
                 "count": args.pace_count},
        "prebuffer_s": args.prebuffer_ms / 1000.0,
        "underrun_eps_s": args.underrun_eps,
        "gap_s": args.gap,
        "poll_ms": args.poll_ms,
        "done_timeout_s": args.done_timeout,
        "started_iso": started,
        "ended_iso": iso(),
        "wall_s": wall,
        "load_s": load_s,
        "listen_dir": None if args.no_wav else listen_dir,
        "wav_written": n_wav,
        "host": socket.gethostname(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "argv": sys.argv,
        "note": args.note,
        "jsonl": jsonl_path,
    }
    s = summarize(records, meta)
    print(write_outputs(outdir, records, s))
    print("items             %s" % jsonl_path)
    print("summary           %s" % os.path.join(outdir, "summary.json"))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
