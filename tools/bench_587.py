#!/usr/bin/env python3
"""BRIEF 587's bench: 583's scripted turns, and each reply spoken by the real TTS.

`tools/bench_582.py` sends the 61 scripted turns of his to the engine the way
`first_clause_hold` does. This adds the half that bench never had: every
content delta, as it arrives, goes through the DRIVEN SESSION'S OWN TEXT PATH
(`gateway_voice/session.py` `_on_delta` / `_consume_delta` / `_speak_clause`:
the tag carry, `parse_delta`, the `EmotionSpan`, a `ClauseCutter` configured as
`_begin_reply` configures it, `shape_text`, the span's `instruct`), and each
clause is synthesised IN ORDER, one at a time, by the brain's own
`Qwen3TtsEngine` against the TTS service the live brain uses -- exactly the
session's worker. Nothing is played: the PCM is counted and dropped.

What it records per turn, all on this process's monotonic clock:
* `to_clause_ms`: the first content delta -> the first clause cut;
* `tts_first_byte_ms`: clause 0 handed to the engine -> its first PCM byte
  (`tts_trace`'s `t_engine_first_byte_ms - t_request_ms`);
* per clause: audio seconds (bytes / 2 / rate), wall from request to last byte,
  and so its real-time factor (audio s per wall s, `audio_s_per_wall_s`);
* for each later clause: `text_wait_ms` (the engine sat idle waiting for the
  model's text: request i - end of clause i-1, when positive) and `backlog_ms`
  (the text was ready and waited on the engine: end of i-1 - cut of i);
* `dry_ms`: a playout from clause 0's first byte at real time, with the
  session's pauses -- how far each later clause's first byte came after the
  audio ahead of it ran out (0 when it did not). Computed from the stamps
  above; no device is involved.
A `cut` step (his barge-in) speaks only clause 0, as a barge would stop it.

The TTS service's URL, voice, model and key come from the brain's env file
through the brain's own non-executing parser (`brain.app.load_env_file`); only
the URL is printed. `--tts-url` overrides the URL alone. Calls are bounded by
`--tts-max-calls` (later clauses past it are counted, not sent).

A live TTS request in the same seconds shares the engine's lock and makes a
bench first byte slow, so the summary reads the live store's `tts_trace` rows
(`?mode=ro`) over the run and counts the bench clauses that overlapped one.

    git archive w587 | tar -x -C /tmp/bench587 && cd /tmp/bench587
    PYTHONPATH=brain/src:mind/src:body/src:perception/src \\
      /home/ryan/Repos/Hexapod/.venv/bin/python tools/bench_587.py \\
      --engine http://127.0.0.1:18300 --out /tmp/bench587/out --shapes 583 \\
      --no-render --block 1600 --first-min-chars 21 --max-minutes 25
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import pathlib
import sqlite3
import statistics
import sys
import threading
import time
from collections.abc import Mapping, Sequence
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import bench_582  # noqa: E402

SESSION = "bench-587"
ENV_FILE = pathlib.Path("~/.config/hexapod/brain.env").expanduser()
DEFAULT_MAX_CALLS = 400
WAIT_S = 120.0


def _stats(values: Sequence[float | None]) -> dict[str, Any]:
    vals = sorted(float(v) for v in values if v is not None)
    if not vals:
        return {"n": 0}
    return {"n": len(vals), "median": round(statistics.median(vals), 3),
            "p90": round(vals[min(len(vals) - 1, int(0.9 * len(vals)))], 3),
            "max": round(vals[-1], 3)}


class TtsBench:
    """One TTS engine and one event loop for the whole run; `begin` per turn."""

    def __init__(self, *, url: str, voice: str, model: str, key: str, sample_rate: int,
                 cutter: Mapping[str, int], max_calls: int, live_db: str) -> None:
        from brain.gateway_voice.tts import Qwen3TtsEngine

        self.url = url
        self.sample_rate = sample_rate
        self.cutter = dict(cutter)
        self.max_calls = max_calls
        self.live_db = live_db
        self.calls = 0
        self.skipped = 0
        self.started_wall = time.time()
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()
        self.engine = Qwen3TtsEngine(url=url, voice=voice, model=model,
                                     sample_rate=sample_rate, api_key=key)

    def meta(self) -> dict[str, Any]:
        return {"url": self.url, "sample_rate": self.sample_rate, "cutter": self.cutter,
                "max_calls": self.max_calls, "session": SESSION}

    def begin(self, name: str, kind: str) -> TurnSpeech:
        return TurnSpeech(self, name, kind)

    def close(self) -> None:
        asyncio.run_coroutine_threadsafe(self.engine.aclose(), self.loop).result(10)
        self.loop.call_soon_threadsafe(self.loop.stop)

    # ------------------------------------------------------------ summary

    def live_overlaps(self, rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        """Bench clauses whose request..end overlapped a live `tts_trace` clause."""
        start = dt.datetime.fromtimestamp(self.started_wall - 60, dt.UTC)
        try:
            conn = sqlite3.connect(f"file:{self.live_db}?mode=ro", uri=True)
            found = conn.execute(
                "select json from ledger where source='gateway' and "
                "json_extract(json,'$.event')='tts_trace' and ts>=?",
                (start.isoformat(timespec="milliseconds").replace("+00:00", "Z"),)).fetchall()
            conn.close()
        except sqlite3.Error as exc:
            return {"error": str(exc)}
        live: list[tuple[float, float]] = []
        for (raw,) in found:
            d = json.loads(raw)
            if not d.get("t0_ts"):
                continue
            t0 = dt.datetime.fromisoformat(d["t0_ts"].replace("Z", "+00:00")).timestamp()
            for c in d.get("clauses") or ():
                if c.get("t_request_ms") is not None and c.get("t_end_ms") is not None:
                    live.append((t0 + c["t_request_ms"] / 1000, t0 + c["t_end_ms"] / 1000))
        hit = 0
        first_hit = 0
        for r in rows:
            for c in (r.get("tts") or {}).get("clauses") or ():
                a, b = c.get("wall_request"), c.get("wall_end")
                if a is None or b is None:
                    continue
                if any(x < b and a < y for x, y in live):
                    hit += 1
                    first_hit += c["index"] == 0
                    c["live_overlap"] = True
        return {"live_tts_rows": len(found), "live_clauses": len(live),
                "bench_clauses_overlapping": hit, "of_them_clause0": first_hit}

    def summary(self, rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        spoken = [r for r in rows if r.get("tts")]
        overlap = self.live_overlaps(spoken)
        clean = [r for r in spoken
                 if not any(c.get("live_overlap") for c in r["tts"].get("clauses") or ())]
        t = [r["tts"] for r in clean]
        later = [c for x in t for c in x.get("clauses", [])[1:] if c.get("rtf") is not None]
        return {
            "tts_calls": self.calls, "tts_calls_skipped_at_cap": self.skipped,
            "turns_spoken": len(spoken), "turns_clean": len(clean), "live_overlap": overlap,
            "errors": [f"{x['name']}: {x['error']}" for x in (r["tts"] for r in spoken)
                       if x.get("error")],
            "ttft_ms": _stats([r.get("ttft_ms") for r in clean]),
            "to_clause_ms": _stats([x.get("to_clause_ms") for x in t]),
            "clause0_queue_ms": _stats([x.get("clause0_queue_ms") for x in t]),
            "tts_first_byte_ms": _stats([x.get("tts_first_byte_ms") for x in t]),
            "clause0_spoken_chars": _stats([x.get("clause0_chars") for x in t]),
            "clause0_audio_s": _stats([x.get("clause0_audio_s") for x in t]),
            "clause0_rtf": _stats([x.get("clause0_rtf") for x in t]),
            "later_rtf": _stats([c["rtf"] for c in later]),
            "later_text_wait_ms": _stats([c.get("text_wait_ms") for c in later]),
            "later_text_wait_over_5ms": sum(1 for c in later if (c.get("text_wait_ms") or 0) > 5),
            "later_backlog_ms": _stats([c.get("backlog_ms") for c in later]),
            "later_dry_ms": _stats([c.get("dry_ms") for c in later]),
            "later_dry_over_0": sum(1 for c in later if (c.get("dry_ms") or 0) > 0),
            "later_clauses": len(later),
            "model_cont_tok_s": _stats([x.get("cont_tok_s") for x in t]),
            "model_chars_per_s_after_clause0": _stats([x.get("model_chars_s") for x in t]),
            "speech_chars_per_audio_s": _stats([x.get("speech_chars_s") for x in t]),
        }


class TurnSpeech:
    """One reply on one driven socket: the session's text path, then the worker."""

    def __init__(self, bench: TtsBench, name: str, kind: str) -> None:
        from brain.context.emotion_tags import EmotionSpan
        from brain.gateway_voice.tts import ClauseCutter

        self.bench = bench
        self.name = name
        self.kind = kind
        self.t_begin = time.monotonic()
        self.t_first_delta: float | None = None
        self.t_terminal: float | None = None
        self.tag_carry = ""
        self.at_head = True
        self.span = EmotionSpan()
        self.cutter = ClauseCutter(**bench.cutter)
        self.clauses: list[dict[str, Any]] = []
        self.spoken_chars = 0
        self.queue: asyncio.Queue | None = None
        ready = threading.Event()

        def make() -> None:
            self.queue = asyncio.Queue()
            ready.set()

        bench.loop.call_soon_threadsafe(make)
        ready.wait(5)
        self.done = asyncio.run_coroutine_threadsafe(self._worker(), bench.loop)

    # ---------------------------------------------------- the text path

    def feed(self, text: str) -> None:
        """`VoiceSession._on_delta`: the tag carry, then `_consume_delta`."""
        from brain.gateway_voice.tts import open_tag_at

        if self.t_first_delta is None:
            self.t_first_delta = time.monotonic()
        text = self.tag_carry + (text or "")
        self.tag_carry = ""
        start = open_tag_at(text)
        if start is not None:
            self.tag_carry, text = text[start:], text[:start]
        self._consume(text)

    def _consume(self, text: str) -> None:
        from brain.context.emotion_tags import parse_delta

        speech, tags, _brackets = parse_delta(text, head=self.at_head)
        if text.strip():
            self.at_head = False
        for tag in tags:
            if tag.is_emotion:
                self.span.arm(tag.param)
        for clause in self.cutter.feed(speech):
            self._speak(clause)

    def terminal(self) -> None:
        """`_on_terminal`: the carry, the cutter's flush, then the queue's end."""
        from brain.gateway_voice.tts import EMIT_END_OF_STREAM

        carry, self.tag_carry = self.tag_carry, ""
        if carry:
            self._consume(carry)
        for clause in self.cutter.flush(EMIT_END_OF_STREAM):
            self._speak(clause)
        self.t_terminal = time.monotonic()
        assert self.queue is not None
        self.bench.loop.call_soon_threadsafe(self.queue.put_nowait, None)

    def _speak(self, clause: str) -> None:
        """`_speak_clause` + `_enqueue`: instruct, span step, shape, queue."""
        from brain.gateway_voice.tts import emit_reason_of, pause_ms_for, shape_text

        instruct = self.span.instruct()
        self.span.advance(clause)
        shaped = shape_text(clause)
        if not shaped:
            return
        index = len(self.clauses)
        item = {"index": index, "chars": len(shaped), "emit_reason": emit_reason_of(clause),
                "pause_ms": pause_ms_for(clause), "instruct": bool(instruct),
                "t_cut": time.monotonic()}
        self.clauses.append(item)
        self.spoken_chars += len(shaped)
        if self.kind == "cut" and index > 0:
            item["skipped"] = "barged"
            return
        assert self.queue is not None
        self.bench.loop.call_soon_threadsafe(self.queue.put_nowait, (item, shaped, instruct))

    # -------------------------------------------------------- the worker

    async def _worker(self) -> None:
        from brain.gateway_voice.tts import TtsError

        assert self.queue is not None
        while True:
            job = await self.queue.get()
            if job is None:
                return
            item, text, instruct = job
            if self.bench.calls >= self.bench.max_calls:
                self.bench.skipped += 1
                item["skipped"] = "cap"
                continue
            self.bench.calls += 1
            item["t_request"] = time.monotonic()
            item["wall_request"] = time.time()
            nbytes = 0
            try:
                async for pcm in self.bench.engine.stream(text, instruct):
                    if "t_first_byte" not in item:
                        item["t_first_byte"] = time.monotonic()
                    nbytes += len(pcm)
            except TtsError as exc:
                item["error"] = str(exc)[:300]
            item["t_end"] = time.monotonic()
            item["wall_end"] = time.time()
            item["bytes"] = nbytes

    # ---------------------------------------------------------- the row

    def wait(self, result: Mapping[str, Any]) -> dict[str, Any]:
        try:
            self.done.result(WAIT_S)
            error = None
        except Exception as exc:  # noqa: BLE001 - recorded on the row, never raised
            error = f"{type(exc).__name__}: {exc}"[:300]
        rate = self.bench.sample_rate
        out_clauses = []
        for c in self.clauses:
            row: dict[str, Any] = {k: c.get(k) for k in (
                "index", "chars", "emit_reason", "pause_ms", "instruct", "skipped", "error",
                "wall_request", "wall_end", "bytes")}
            if "t_request" in c:
                audio_s = (c.get("bytes") or 0) / (2.0 * rate)
                wall = c["t_end"] - c["t_request"]
                row.update(
                    queue_ms=round((c["t_request"] - c["t_cut"]) * 1000, 1),
                    first_byte_ms=(round((c["t_first_byte"] - c["t_request"]) * 1000, 1)
                                   if "t_first_byte" in c else None),
                    audio_s=round(audio_s, 3), wall_s=round(wall, 3),
                    rtf=round(audio_s / wall, 3) if wall > 0 and audio_s else None)
            out_clauses.append(row)
        spoken_items = [c for c in self.clauses if "t_request" in c]
        # The playout: clause 0's first byte starts real-time audio; each
        # later clause's first byte is due when the audio (and pauses) ahead
        # of it run out.
        if spoken_items and "t_first_byte" in spoken_items[0]:
            due = spoken_items[0]["t_first_byte"]
            prev = None
            for c, row in zip(self.clauses, out_clauses, strict=True):
                if "t_request" not in c:
                    continue
                if prev is not None:
                    pc, prow = prev
                    due += (prow.get("audio_s") or 0) + (pc.get("pause_ms") or 0) / 1000
                    row["text_wait_ms"] = round(max(0.0, c["t_request"] - pc["t_end"]) * 1000, 1)
                    row["backlog_ms"] = round(max(0.0, pc["t_end"] - c["t_cut"]) * 1000, 1)
                    if "t_first_byte" in c:
                        row["dry_ms"] = round(max(0.0, c["t_first_byte"] - due) * 1000, 1)
                prev = (c, row)
        first = out_clauses[0] if out_clauses else {}
        c0 = self.clauses[0] if self.clauses else {}
        reqs = result.get("requests") or []
        cont = reqs[1] if len(reqs) > 1 else None
        cont_tok_s = None
        if cont and (cont.get("usage") or {}).get("completion_tokens") and cont.get("ms") \
                and cont.get("ttft_ms") is not None and cont["ms"] > cont["ttft_ms"]:
            cont_tok_s = round(cont["usage"]["completion_tokens"]
                               / ((cont["ms"] - cont["ttft_ms"]) / 1000), 1)
        model_chars_s = None
        if c0 and self.t_terminal and len(self.clauses) > 1 \
                and self.t_terminal > c0["t_cut"]:
            model_chars_s = round((self.spoken_chars - c0["chars"])
                                  / (self.t_terminal - c0["t_cut"]), 1)
        audio = sum(r.get("audio_s") or 0 for r in out_clauses)
        said = sum(r["chars"] for r in out_clauses if "audio_s" in r)
        return {
            "name": self.name, "kind": self.kind, "error": error,
            "clauses": out_clauses, "calls": len(spoken_items),
            "to_clause_ms": (round((c0["t_cut"] - self.t_first_delta) * 1000, 1)
                             if c0 and self.t_first_delta else None),
            "clause0_queue_ms": first.get("queue_ms"),
            "tts_first_byte_ms": first.get("first_byte_ms"),
            "clause0_chars": first.get("chars"), "clause0_audio_s": first.get("audio_s"),
            "clause0_rtf": first.get("rtf"), "cont_tok_s": cont_tok_s,
            "model_chars_s": model_chars_s,
            "speech_chars_s": round(said / audio, 1) if audio else None,
        }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--tts-url", default=None)
    parser.add_argument("--tts-env", default=str(ENV_FILE))
    parser.add_argument("--tts-max-calls", type=int, default=DEFAULT_MAX_CALLS)
    parser.add_argument("--live-db", default=str(bench_582.LIVE_DB))
    ours, rest = parser.parse_known_args(argv)
    from brain.app import load_env_file
    from brain.gateway_voice.config import VoiceConfig
    from brain.turn.pacing import PacingConfig

    env = load_env_file(pathlib.Path(ours.tts_env).expanduser())
    voice = VoiceConfig.from_env(env)
    pacing = PacingConfig.from_env(env)
    url = ours.tts_url or voice.tts_url
    cutter = {"first_max_chars": voice.tts_first_cut_chars,
              "later_max_chars": voice.tts_later_cut_chars,
              "first_min_words": voice.tts_first_min_words,
              "first_min_chars": pacing.first_cut_min_chars(voice.tts_first_cut_min_chars,
                                                            driven=True)}
    print(f"tts {url} (key {'set' if voice.tts_key else 'unset'}); cutter {cutter}; "
          f"pacing {pacing.mode}; session {SESSION}; at most {ours.tts_max_calls} calls")
    bench_582.SESSION = SESSION
    bench_582.WRITER = "tools.bench_587"
    tts = TtsBench(url=url, voice=voice.tts_voice, model=voice.tts_model, key=voice.tts_key,
                   sample_rate=voice.tts_sample_rate, cutter=cutter,
                   max_calls=ours.tts_max_calls, live_db=ours.live_db)
    try:
        return bench_582.main(rest + ["--live-db", ours.live_db], tts=tts)
    finally:
        tts.close()


if __name__ == "__main__":
    sys.exit(main())
