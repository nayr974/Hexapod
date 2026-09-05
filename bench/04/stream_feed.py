#!/usr/bin/env python3
"""bench/04/stream_feed.py — the streaming harness for task 04, Part B.

Feeds a manifest of WAVs to one STT engine **in real time**, 80 ms PCM16
chunks at wall-clock pace, the way the voice gateway will feed microphone
audio, and records what came back and when. One adapter per engine behind
the common interface in `bench/04/adapters/base.py`; the harness itself is
stdlib only and imports no engine client — an adapter is imported lazily,
by name, only when `--engine` asks for it, so `--dry-run` works on a box
with no STT installed.

    # validate the harness with no engine at all
    python3 bench/04/stream_feed.py --dry-run --manifest bench/04/corpus/manifest.tsv \
        --limit 5 --out bench/04/runs/dryrun

    # a smoke pass on a real engine
    python3 bench/04/stream_feed.py --engine parakeet_cpp \
        --manifest bench/04/corpus/manifest.tsv --limit 20 \
        --out bench/04/runs/parakeet-smoke --hyp-out bench/04/runs/parakeet-smoke/hyps.tsv

    # the full pass (about 25-35 minutes, 200 utterances with a 1 s gap)
    bash bench/04/run_pass.sh parakeet_cpp bench/04/runs/parakeet-full

What is measured, and how
------------------------
One clock, `time.monotonic()`. Every wall time in the JSONL is seconds
since **feed start** of that utterance.

  feed start          the moment before the first chunk is handed to the
                      adapter. Model load happens before this and is timed
                      separately as `load_s`.
  chunk pacing        the chunk whose last sample is at audio time t is sent
                      at feed start + t. So a 3 s WAV takes ~3 s to feed and
                      `feed_overrun_s` (feed wall minus audio seconds) is the
                      harness's own pacing error, reported in every summary.
  end of speech       the wall time the last audio chunk was sent.
  partial latency     a partial's arrival wall time minus the wall time at
                      which the audio it covers had been fed. If the engine
                      says what audio a partial covers (`audio_time_s`), that
                      is the chunk that carried that audio time; if it does
                      not, the harness charges the partial to the last chunk
                      it had sent when the partial arrived, which is the
                      optimistic reading, and marks the record
                      `audio_time_source: "harness"`.
  final latency       the final transcript's wall time minus end of speech.
  EOU latency         the engine's own end-of-utterance event minus end of
                      speech, if the engine emits one.

p50 and p95 are linear-interpolated percentiles (the same `pct()` as
`bench/03/loadgen.py`, so numbers compare across tasks). Partial latency
percentiles pool **every partial of every utterance**; final and EOU
percentiles are one sample per utterance.

A batch-only engine (`Adapter.streaming = False`) buffers in `feed()` and
produces only a final at end of speech; its partial metrics are the string
`"n/a"`, never a zero. An engine with no end-of-utterance signal gets
`"n/a"` for the EOU metrics the same way. That is a result, not a failure.

Outputs, in `--out DIR`
-----------------------
  utterances.jsonl   one record per utterance: the events with their audio
                     times and wall arrivals, end of speech, the final, the
                     per-utterance latencies, any error.
  summary.json       the run: adapter info, counts, the derived metrics,
                     the pacing check, versions and the argv.
  hyps.tsv           `id<TAB>hyp`, with a header line, for `wer.py`
                     (`--hyp-out` moves it; `--hyp-no-header` drops the
                     header).

`--metrics-only PATH` recomputes summary.json from an existing
utterances.jsonl without touching an engine, so a metric definition can be
fixed after a 30-minute pass without rerunning it.

`--no-pace`: WER-only passes, faster than real time
---------------------------------------------------
Part F feeds two far-field corpora (52 min and 10 min of audio) to seven
engines and needs only WER from them; the latency columns are carried over
from Part C's paced passes. `--no-pace` drops the wall-clock sleep between
chunks and hands the adapter the next chunk the moment the previous call
returns. **Chunking and the `audio_time_end_s` bookkeeping are unchanged** —
the adapter sees exactly the same 80 ms chunks with exactly the same audio
times, so the transcript is the same object it would be at pace; only the
wall clock differs.

Every record of an unpaced run carries `"paced": false`, and so does
`summary.json`, whose `pacing_mode` is `"unpaced"` and whose latency stats
each carry an extra `"pacing": "unpaced"` key. **Those latencies are not
comparable with a paced run's** and must never be quoted beside Part C's:
with no pacing the "wall time at which the audio a partial covers had been
fed" is meaningless, and `chunk_late_s` goes far negative by construction.
The metric keys themselves are unchanged so that `run_pass.sh` and
`mktable.py` keep working.

`--limit-ids FILE` runs only the manifest rows whose `id` is listed in FILE
(one per line, blanks and `#` comments ignored), in manifest order — the
subset check Part F uses to confirm an unpaced transcript equals the paced
one on the same utterances.
"""

import argparse
import importlib
import json
import math
import os
import platform
import socket
import sys
import time
import wave
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

SCHEMA_UTT = "bench04-stream-utterance/1"
SCHEMA_SUM = "bench04-stream-summary/1"
NA = "n/a"


# ---------------------------------------------------------------- utilities

def now() -> float:
    return time.monotonic()


def iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def pct(vals, q: float):
    """Linear-interpolated percentile; None for an empty list.

    Identical to bench/03/loadgen.py's, so task 04's percentiles are the
    same statistic as task 02's and task 03's.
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
    """{p50, p95, n, mean, min, max} or the string "n/a"."""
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


def truthy(v) -> bool:
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    return s in ("1", "true", "yes", "y", "t", "on")


# ---------------------------------------------------------------- manifest

def read_id_list(path: str):
    """Ids for --limit-ids: one per line, blanks and '#' comments dropped.

    A line with tabs is read as its first field, so a manifest or a hyps.tsv
    can be handed in directly.
    """
    ids = []
    seen = set()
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


def read_manifest(path: str, subset: str = "all", limit=None, wav_root=None,
                  keep_ids=None):
    """Read the Part A manifest TSV.

    Columns, by header name: `id`, `path`, `duration_s`, `reference`,
    `sha256`, `under_8s`. Only `id` and `path` are required; `under_8s` is
    derived from `duration_s < 8` when the column is absent.
    """
    rows = []
    mdir = os.path.dirname(os.path.abspath(path))
    with open(path, "r", encoding="utf-8", newline="") as fh:
        header = fh.readline().rstrip("\n\r").split("\t")
        header = [h.strip() for h in header]
        if "id" not in header or "path" not in header:
            raise SystemExit(
                "manifest %s: header must contain 'id' and 'path', got %r"
                % (path, header))
        for lineno, line in enumerate(fh, start=2):
            line = line.rstrip("\n\r")
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < len(header):
                parts += [""] * (len(header) - len(parts))
            row = dict(zip(header, parts))
            wav = os.path.expanduser(row.get("path", "").strip())
            if not os.path.isabs(wav):
                wav = os.path.abspath(os.path.join(wav_root or mdir, wav))
            try:
                dur = float(row.get("duration_s") or 0.0)
            except ValueError:
                dur = 0.0
            u8 = row.get("under_8s", "")
            under8 = truthy(u8) if str(u8).strip() != "" else (0 < dur < 8.0)
            rows.append({
                "id": row.get("id", "").strip() or "row%d" % lineno,
                "path": wav,
                "duration_s": dur,
                "reference": (row.get("reference") or "").strip(),
                "sha256": (row.get("sha256") or "").strip(),
                "under_8s": bool(under8),
            })
    if subset == "under_8s":
        rows = [r for r in rows if r["under_8s"]]
    elif subset not in ("all", None, ""):
        raise SystemExit("--subset: only 'all' and 'under_8s' are defined")
    if keep_ids:
        want = set(keep_ids)
        rows = [r for r in rows if r["id"] in want]
        got = set(r["id"] for r in rows)
        missing = [i for i in keep_ids if i not in got]
        if missing:
            raise SystemExit(
                "--limit-ids: %d of %d ids are not in %s (first: %s)"
                % (len(missing), len(want), path, ", ".join(missing[:5])))
    if limit:
        rows = rows[:limit]
    return rows


# ---------------------------------------------------------------- wav input

def read_wav_pcm16(path: str):
    """(pcm_bytes, sample_rate, n_frames, duration_s). PCM16 mono only."""
    with wave.open(path, "rb") as w:
        ch, sw, sr, n = (w.getnchannels(), w.getsampwidth(),
                         w.getframerate(), w.getnframes())
        if sw != 2:
            raise ValueError("%s: sample width %d bytes, expected 2 (PCM16)"
                             % (path, sw))
        if ch != 1:
            raise ValueError("%s: %d channels, expected mono" % (path, ch))
        pcm = w.readframes(n)
    return pcm, sr, n, (n / float(sr) if sr else 0.0)


def chunks_of(pcm: bytes, sample_rate: int, chunk_ms: int):
    """Yield (chunk_bytes, audio_time_end_s); the last chunk may be short."""
    per = max(1, int(round(sample_rate * chunk_ms / 1000.0))) * 2  # bytes
    total = len(pcm)
    off = 0
    while off < total:
        end = min(off + per, total)
        chunk = pcm[off:end]
        off = end
        yield chunk, off / 2.0 / float(sample_rate)


# ---------------------------------------------------------------- adapters

def load_adapter(name: str, opts: dict):
    """Import bench/04/adapters/<name>.py lazily and build its Adapter."""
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
    """Feeds one utterance in real time and collects the engine's events."""

    def __init__(self, adapter, chunk_ms=80, poll_ms=5, final_timeout=30.0,
                 post_final_grace=0.05, paced=True):
        self.ad = adapter
        self.chunk_ms = chunk_ms
        self.poll = poll_ms / 1000.0
        self.final_timeout = final_timeout
        self.grace = post_final_grace
        self.paced = paced

    # -- event collection --------------------------------------------------
    def _drain(self, sink):
        """Pull whatever the adapter has ready; stamp arrival if it did not."""
        got_final = False
        for ev in self.ad.events():
            t = now()
            e = dict(ev)
            typ = e.get("type")
            if typ not in ("partial", "final", "eou"):
                e["type"] = typ = "partial" if typ is None else str(typ)
            if e.get("wall_s") is None:
                e["wall_s"] = t
                e["wall_stamped_by"] = "harness"
            else:
                e["wall_stamped_by"] = "adapter"
            e.setdefault("text", "")
            e.setdefault("audio_time_s", None)
            sink.append(e)
            if typ == "final":
                got_final = True
        return got_final

    def _drain_until(self, target_wall, sink):
        got_final = False
        while True:
            t = now()
            if t >= target_wall:
                break
            got_final |= self._drain(sink)
            time.sleep(min(self.poll, max(0.0, target_wall - now())))
        got_final |= self._drain(sink)
        return got_final

    # -- one utterance -----------------------------------------------------
    def run(self, utt: dict) -> dict:
        rec = {
            "schema": SCHEMA_UTT,
            "id": utt["id"],
            "path": utt["path"],
            "duration_s": utt.get("duration_s"),
            "under_8s": utt.get("under_8s"),
            "reference": utt.get("reference", ""),
            "started_iso": iso(),
            "chunk_ms": self.chunk_ms,
            "error": None,
            "error_stage": None,
        }
        if not self.paced:
            # only present on an unpaced run, so a Part C record is unchanged
            rec["paced"] = False
        pcm, sr, nframes, dur = read_wav_pcm16(utt["path"])
        rec["sample_rate"] = sr
        rec["audio_s"] = round(dur, 6)
        if utt.get("duration_s") in (None, 0, 0.0):
            rec["duration_s"] = round(dur, 6)

        events = []
        chunk_sends = []          # (audio_time_end_s, wall_s), monotonic
        opened = False
        eos_wall = None
        timed_out = False
        feed_start = None
        try:
            self.ad.open(dict(utt, sample_rate=sr))
            opened = True
            feed_start = now()
            rec["feed_start_monotonic_s"] = round(feed_start, 6)
            rec["feed_start_wall_s"] = 0.0
            late = []
            for chunk, a_end in chunks_of(pcm, sr, self.chunk_ms):
                target = feed_start + a_end          # real-time pacing
                if self.paced:
                    self._drain_until(target, events)
                self.ad.feed(chunk, a_end)
                w = now()
                chunk_sends.append((a_end, w))
                late.append(w - target)
                self._drain(events)
            eos_wall = chunk_sends[-1][1] if chunk_sends else now()
            self.ad.end_of_speech()
            rec["n_chunks"] = len(chunk_sends)
            rec["chunk_late_s"] = {
                "p50": pct(late, 0.50), "p95": pct(late, 0.95),
                "max": round(max(late), 6) if late else None,
            }
            # wait for the final
            deadline = eos_wall + self.final_timeout
            got_final = any(e["type"] == "final" for e in events)
            while not got_final and now() < deadline:
                got_final = self._drain(events) or got_final
                if got_final:
                    break
                time.sleep(self.poll)
            if got_final and self.grace > 0:
                self._drain_until(now() + self.grace, events)
            else:
                self._drain(events)
            timed_out = not got_final
        except Exception as e:                       # per-utterance, recorded
            rec["error"] = "%s: %s" % (type(e).__name__, e)
            rec["error_stage"] = ("feed" if opened else "open")
        finally:
            if opened:
                try:
                    self.ad.close()
                except Exception as e:
                    rec["error"] = rec["error"] or "close: %s" % e

        if feed_start is None:
            rec.update({"events": [], "n_partials": 0, "final_text": None,
                        "timed_out": False})
            return rec

        rec["end_of_speech_wall_s"] = (round(eos_wall - feed_start, 6)
                                       if eos_wall else None)
        rec["feed_wall_s"] = rec["end_of_speech_wall_s"]
        if rec["end_of_speech_wall_s"] is not None:
            rec["feed_overrun_s"] = round(
                rec["end_of_speech_wall_s"] - rec["audio_s"], 6)
        rec["timed_out"] = timed_out
        annotate(rec, events, chunk_sends, feed_start, eos_wall)
        return rec


def annotate(rec, events, chunk_sends, feed_start, eos_wall):
    """Turn raw events into the record's derived per-event latencies."""
    def wall_for_audio(a):
        """Wall time at which audio time `a` had been fed."""
        for a_end, w in chunk_sends:
            if a_end >= a - 1e-9:
                return a_end, w
        return (chunk_sends[-1] if chunk_sends else (None, None))

    def last_chunk_by(w_arr):
        """The last chunk sent at or before `w_arr` — the fallback charge."""
        prev = None
        for a_end, w in chunk_sends:
            if w <= w_arr:
                prev = (a_end, w)
            else:
                break
        return prev or (chunk_sends[0] if chunk_sends else (None, None))

    out = []
    partial_lat = []
    final_text, final_wall, final_lat = None, None, None
    eou_wall, eou_lat = None, None
    for e in events:
        w = e["wall_s"]
        rel = round(w - feed_start, 6)
        item = {
            "type": e["type"],
            "text": e.get("text", ""),
            "wall_s": rel,
            "wall_stamped_by": e.get("wall_stamped_by", "adapter"),
        }
        for k, v in e.items():
            if k not in ("type", "text", "wall_s", "audio_time_s",
                         "wall_stamped_by"):
                item[k] = v
        a = e.get("audio_time_s")
        if a is None:
            a_end, cw = last_chunk_by(w)
            item["audio_time_s"] = (round(a_end, 6) if a_end is not None
                                    else None)
            item["audio_time_source"] = "harness"
        else:
            a_end, cw = wall_for_audio(float(a))
            item["audio_time_s"] = round(float(a), 6)
            item["audio_time_source"] = "adapter"
        item["audio_covered_wall_s"] = (round(cw - feed_start, 6)
                                        if cw is not None else None)
        if e["type"] == "partial":
            if cw is not None:
                item["latency_s"] = round(w - cw, 6)
                partial_lat.append(item["latency_s"])
        elif e["type"] == "final":
            final_text = e.get("text", "")
            final_wall = rel
            if eos_wall is not None:
                final_lat = round(w - eos_wall, 6)
                item["latency_s"] = final_lat
        elif e["type"] == "eou":
            if eou_wall is None:                     # first EOU counts
                eou_wall = rel
                if eos_wall is not None:
                    eou_lat = round(w - eos_wall, 6)
                    item["latency_s"] = eou_lat
        out.append(item)

    rec["events"] = out
    rec["n_partials"] = sum(1 for e in out if e["type"] == "partial")
    rec["partial_latency_s"] = partial_lat
    rec["final_text"] = final_text
    rec["final_wall_s"] = final_wall
    rec["final_latency_s"] = final_lat
    rec["eou_wall_s"] = eou_wall
    rec["eou_latency_s"] = eou_lat
    return rec


# ---------------------------------------------------------------- summary

def summarize(records, meta: dict) -> dict:
    """Derive the run metrics. Also the only path --metrics-only takes."""
    streaming = meta.get("streaming", True)
    partials, finals, eous, overrun, late = [], [], [], [], []
    n_err = n_to = n_final = 0
    audio_total = 0.0
    for r in records:
        if r.get("error"):
            n_err += 1
        if r.get("timed_out"):
            n_to += 1
        audio_total += float(r.get("audio_s") or 0.0)
        partials.extend(r.get("partial_latency_s") or [])
        if r.get("final_latency_s") is not None:
            finals.append(r["final_latency_s"])
        if r.get("final_text") is not None:
            n_final += 1
        if r.get("eou_latency_s") is not None:
            eous.append(r["eou_latency_s"])
        if r.get("feed_overrun_s") is not None:
            overrun.append(r["feed_overrun_s"])
        cl = (r.get("chunk_late_s") or {}).get("max")
        if cl is not None:
            late.append(cl)

    n_partial_events = sum(int(r.get("n_partials") or 0) for r in records)
    eou_seen = bool(eous)
    # A run is unpaced if it says so, or (for --metrics-only over an older
    # JSONL) if every record says so.
    paced = meta.get("paced")
    if paced is None:
        paced = not (records and all(r.get("paced") is False for r in records))
    s = {
        "schema": SCHEMA_SUM,
        "counts": {
            "utterances": len(records),
            "ok": len(records) - n_err,
            "error": n_err,
            "timed_out": n_to,
            "with_final": n_final,
            "partial_events": n_partial_events,
        },
        "audio_s_total": round(audio_total, 3),
        "streaming": streaming,
        "eou_seen": eou_seen,
        "metrics": {
            # partial latency = partial arrival - wall time the audio it
            # covers had been fed; pooled over every partial of every
            # utterance. "n/a" for a batch-only engine.
            "partial_latency_s": stats(partials, unavailable=not streaming),
            # final latency = final transcript wall time - end of speech.
            "final_latency_s": stats(finals),
            # EOU latency = engine end-of-utterance event - end of speech.
            "eou_latency_s": stats(eous, unavailable=not eou_seen),
            # the harness's own real-time pacing error, per utterance.
            "pacing": {
                "feed_overrun_s": stats(overrun),
                "chunk_late_s_max": stats(late),
            },
        },
    }
    if not paced:
        # Latency is still computed, but it is not the same statistic as a
        # paced run's and must never be read beside Part C's numbers. Say so
        # in three places: at the top, on the metrics block, and inside every
        # latency stat dict.
        s["paced"] = False
        s["pacing_mode"] = "unpaced"
        s["pacing_warning"] = (
            "UNPACED RUN: audio was fed as fast as the adapter accepted it, "
            "not at wall-clock pace. WER is valid; every latency below "
            "(partial, final, EOU, feed_overrun_s, chunk_late_s) is NOT "
            "comparable with a paced run and must not be quoted as a "
            "streaming latency.")
        s["metrics"]["latency_pacing"] = "unpaced"
        for k in ("partial_latency_s", "final_latency_s", "eou_latency_s"):
            v = s["metrics"].get(k)
            if isinstance(v, dict):
                v["pacing"] = "unpaced"
        for k in ("feed_overrun_s", "chunk_late_s_max"):
            v = s["metrics"]["pacing"].get(k)
            if isinstance(v, dict):
                v["pacing"] = "unpaced"
    s.update({k: v for k, v in meta.items() if k not in ("streaming", "paced")})
    return s


def write_hyps(records, path: str, header=True):
    n = 0
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        if header:
            fh.write("id\thyp\n")
        for r in records:
            txt = (r.get("final_text") or "")
            txt = " ".join(str(txt).split())          # no tabs, no newlines
            fh.write("%s\t%s\n" % (r["id"], txt))
            n += 1
    return n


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
    lines = []
    if s.get("paced") is False:
        lines.append("PACING            UNPACED (--no-pace): WER is valid, "
                     "every latency below is not")
    lines.append("engine            %s (%s)" % (s.get("engine"),
                                                s.get("adapter_module")))
    c = s["counts"]
    lines.append("utterances        %d (ok %d, error %d, timed out %d, "
                 "finals %d, partial events %d)"
                 % (c["utterances"], c["ok"], c["error"], c["timed_out"],
                    c["with_final"], c["partial_events"]))
    lines.append("audio             %.1f s fed, run wall %.1f s"
                 % (s.get("audio_s_total") or 0.0, s.get("wall_s") or 0.0))
    for label, key in (("partial latency", "partial_latency_s"),
                       ("final latency  ", "final_latency_s"),
                       ("EOU latency    ", "eou_latency_s")):
        v = m[key]
        if v == NA:
            lines.append("%s   n/a" % label)
        else:
            lines.append("%s   p50 %s  p95 %s  (n=%d, mean %s, max %s)"
                         % (label, fmt(v["p50"]), fmt(v["p95"]), v["n"],
                            fmt(v["mean"]), fmt(v["max"])))
    p = m["pacing"]["feed_overrun_s"]
    q = m["pacing"]["chunk_late_s_max"]
    if p != NA and p["n"]:
        lines.append("pacing            feed overrun p50 %s p95 %s max %s; "
                     "worst chunk late p95 %s max %s"
                     % (fmt(p["p50"]), fmt(p["p95"]), fmt(p["max"]),
                        fmt(q["p95"]), fmt(q["max"])))
    return "\n".join(lines)


# ---------------------------------------------------------------- main

def build_parser():
    p = argparse.ArgumentParser(
        prog="stream_feed.py",
        description="Task 04 Part B: feed a manifest to an STT engine in "
                    "real time and record streaming latencies.",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--manifest", help="Part A manifest TSV "
                                      "(id, path, duration_s, reference, "
                                      "sha256, under_8s)")
    p.add_argument("--engine", default="mock",
                   help="adapter name under bench/04/adapters/ "
                        "(default: mock)")
    p.add_argument("--dry-run", action="store_true",
                   help="no engine: force the mock adapter. With no "
                        "--manifest, print the mock's usage and exit.")
    p.add_argument("--limit", type=int, default=0, metavar="N",
                   help="run only the first N rows of the (subset) manifest")
    p.add_argument("--subset", default="all", choices=["all", "under_8s"],
                   help="'under_8s' keeps the manifest rows marked under_8s")
    p.add_argument("--limit-ids", "--subset-file", dest="limit_ids",
                   default=None, metavar="FILE",
                   help="run only the manifest rows whose id is listed in "
                        "FILE (one per line, '#' comments and blanks "
                        "ignored, first tab-separated field taken), in "
                        "manifest order")
    p.add_argument("--no-pace", action="store_true",
                   help="feed chunks as fast as the adapter accepts them "
                        "instead of at wall-clock pace. Same chunks, same "
                        "audio times, so WER is unchanged; every latency in "
                        "the run becomes meaningless and is labelled "
                        "'unpaced' in summary.json. For WER-only passes.")
    p.add_argument("--gap", type=float, default=1.0, metavar="S",
                   help="seconds of silence between utterances (default 1.0)")
    p.add_argument("--out", default=None, metavar="DIR",
                   help="output directory (default bench/04/runs/"
                        "<engine>-<timestamp>)")
    p.add_argument("--hyp-out", default=None, metavar="TSV",
                   help="hypotheses for wer.py (default <out>/hyps.tsv)")
    p.add_argument("--hyp-no-header", action="store_true",
                   help="write hyps.tsv without the 'id<TAB>hyp' header")
    p.add_argument("--chunk-ms", type=int, default=80,
                   help="chunk size in ms (default 80)")
    p.add_argument("--poll-ms", type=float, default=5.0,
                   help="how often the harness drains adapter events "
                        "(default 5 ms)")
    p.add_argument("--final-timeout", type=float, default=30.0, metavar="S",
                   help="give up waiting for a final this long after end of "
                        "speech (default 30 s)")
    p.add_argument("--adapter-opt", action="append", default=[],
                   metavar="K=V", help="repeatable option passed to the "
                                       "adapter constructor")
    p.add_argument("--wav-root", default=None,
                   help="resolve relative manifest paths against this "
                        "directory (default: the manifest's own directory)")
    p.add_argument("--note", default=None, help="free text into summary.json")
    p.add_argument("--metrics-only", metavar="PATH", default=None,
                   help="recompute summary.json from an existing "
                        "utterances.jsonl (a file or a run directory); no "
                        "engine is loaded")
    p.add_argument("--quiet", action="store_true",
                   help="no per-utterance progress on stderr")
    return p


def do_metrics_only(args) -> int:
    path = args.metrics_only
    if os.path.isdir(path):
        jsonl = os.path.join(path, "utterances.jsonl")
        outdir = args.out or path
    else:
        jsonl = path
        outdir = args.out or os.path.dirname(os.path.abspath(jsonl))
    if not os.path.exists(jsonl):
        raise SystemExit("--metrics-only: no such JSONL: %s" % jsonl)
    records = read_jsonl(jsonl)
    old = {}
    old_path = os.path.join(outdir, "summary.json")
    if os.path.exists(old_path):
        try:
            old = json.load(open(old_path, encoding="utf-8"))
        except Exception:
            old = {}
    meta = {
        "engine": old.get("engine", "unknown"),
        "adapter_module": old.get("adapter_module"),
        "adapter": old.get("adapter"),
        "streaming": old.get("streaming", any(r.get("n_partials")
                                              for r in records)),
        "manifest": old.get("manifest"),
        "subset": old.get("subset"),
        "limit": old.get("limit"),
        "gap_s": old.get("gap_s"),
        "chunk_ms": old.get("chunk_ms"),
        "started_iso": old.get("started_iso"),
        "ended_iso": old.get("ended_iso"),
        "wall_s": old.get("wall_s"),
        "load_s": old.get("load_s"),
        "host": old.get("host"),
        "python": old.get("python"),
        "argv": old.get("argv"),
        "recomputed_iso": iso(),
        "recomputed_from": os.path.abspath(jsonl),
        "recomputed_argv": sys.argv,
        "note": args.note or old.get("note"),
    }
    s = summarize(records, meta)
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "summary.json"), "w",
              encoding="utf-8") as fh:
        json.dump(s, fh, indent=2, sort_keys=False)
        fh.write("\n")
    if args.hyp_out:
        n = write_hyps(records, args.hyp_out, not args.hyp_no_header)
        print("hyps: %d rows -> %s" % (n, args.hyp_out))
    print(metrics_text(s))
    print("summary -> %s" % os.path.join(outdir, "summary.json"))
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
                  "Add --manifest bench/04/corpus/manifest.tsv --limit 5 "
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
    if args.limit_ids and not keep_ids:
        raise SystemExit("--limit-ids %s: no ids in the file" % args.limit_ids)
    rows = read_manifest(args.manifest, args.subset, args.limit or None,
                         args.wav_root, keep_ids)
    if not rows:
        raise SystemExit("manifest %s: no rows after subset=%s limit=%s"
                         % (args.manifest, args.subset, args.limit))

    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    outdir = args.out or os.path.join(HERE, "runs", "%s-%s" % (engine, stamp))
    os.makedirs(outdir, exist_ok=True)
    jsonl_path = os.path.join(outdir, "utterances.jsonl")
    hyp_path = args.hyp_out or os.path.join(outdir, "hyps.tsv")

    adapter, mod_name = load_adapter(engine, opts)
    t_load0 = now()
    adapter.load()
    load_s = round(now() - t_load0, 3)

    paced = not args.no_pace
    feeder = Feeder(adapter, chunk_ms=args.chunk_ms, poll_ms=args.poll_ms,
                    final_timeout=args.final_timeout, paced=paced)

    started = iso()
    t0 = now()
    records = []
    if not args.quiet:
        print("[%s] engine=%s adapter=adapters/%s.py streaming=%s "
              "rows=%d subset=%s gap=%.1fs chunk=%dms%s out=%s"
              % (started, engine, mod_name, adapter.streaming, len(rows),
                 args.subset, args.gap, args.chunk_ms,
                 "" if paced else " pacing=UNPACED", outdir),
              file=sys.stderr, flush=True)
    try:
        with open(jsonl_path, "w", encoding="utf-8") as fh:
            for i, utt in enumerate(rows, 1):
                rec = feeder.run(utt)
                rec["engine"] = engine
                rec["index"] = i
                records.append(rec)
                fh.write(json.dumps(rec) + "\n")
                fh.flush()
                if not args.quiet:
                    print("  %3d/%d %-22s audio %5.2fs feed %5.2fs "
                          "partials %3d final %s eou %s%s"
                          % (i, len(rows), rec["id"][:22],
                             rec.get("audio_s") or 0.0,
                             rec.get("feed_wall_s") or 0.0,
                             rec.get("n_partials") or 0,
                             fmt(rec.get("final_latency_s")),
                             fmt(rec.get("eou_latency_s")),
                             "  ERROR %s" % rec["error"] if rec["error"]
                             else ("  TIMEOUT" if rec.get("timed_out")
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
        "emits_eou_declared": bool(adapter.emits_eou),
        "manifest": os.path.abspath(args.manifest),
        "subset": args.subset,
        "limit": args.limit or None,
        "paced": paced,
        "gap_s": args.gap,
        "chunk_ms": args.chunk_ms,
        "poll_ms": args.poll_ms,
        "final_timeout_s": args.final_timeout,
        "started_iso": started,
        "ended_iso": iso(),
        "wall_s": wall,
        "load_s": load_s,
        "host": socket.gethostname(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "argv": sys.argv,
        "note": args.note,
        "jsonl": os.path.abspath(jsonl_path),
        "hyps": os.path.abspath(hyp_path),
    }
    if args.limit_ids:
        meta["limit_ids_file"] = os.path.abspath(args.limit_ids)
        meta["limit_ids_n"] = len(keep_ids)
    s = summarize(records, meta)
    with open(os.path.join(outdir, "summary.json"), "w",
              encoding="utf-8") as fh:
        json.dump(s, fh, indent=2, sort_keys=False)
        fh.write("\n")
    n = write_hyps(records, hyp_path, not args.hyp_no_header)

    print(metrics_text(s))
    print("hyps              %d rows -> %s" % (n, hyp_path))
    print("jsonl             %s" % jsonl_path)
    print("summary           %s" % os.path.join(outdir, "summary.json"))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
