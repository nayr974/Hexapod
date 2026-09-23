"""Task 74: drive tests/rules/test_tool_turn_lookahead.py's harness at the LIVE
state (BRAIN_CLAUSE_TRIM_HEAD=1, BRAIN_FIRST_CLAUSE_RELEASE=event) and measure
whether the filler's SOUND is ever lost."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import sys
import time
import traceback
from array import array
from dataclasses import replace
from pathlib import Path

REPO = Path("/home/ryan/Repos/Hexapod")
sys.path.insert(0, str(REPO))

spec = importlib.util.spec_from_file_location(
    "tool_turn_harness", REPO / "tests/rules/test_tool_turn_lookahead.py"
)
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)

from brain.turn.pacing import MODE_FIRST_CLAUSE_HOLD, PacingConfig, RELEASE_EVENT, RELEASE_POLL
from brain.gateway_voice.tts import (
    CLAUSE_TRIM_ENV, CLAUSE_TRIM_HEAD_ENV, CLAUSE_TRIM_PREROLL_MS,
    CLAUSE_TRIM_TAIL_MAX_MS, CLAUSE_TRIM_HEAD_MAX_MS,
)
from brain.gateway_voice.anchors import ANCHORS
from brain.gateway_voice.playback import PLAYBACK

FLOOR = H.TRIM_FLOOR_PEAK


def audible_samples(data: bytes) -> int:
    s = array("h")
    s.frombytes(data)
    return sum(1 for v in s if v > FLOOR or v < -FLOOR)


class CountingTts(H.TtfbTts):
    """Section 1's engine, counting what it PRODUCED, per request."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.produced: list[dict] = []

    async def stream(self, text, instruct=None):
        rec = {"text": text, "bytes": 0, "audible": 0, "t_first": None}
        self.produced.append(rec)
        async for piece in super().stream(text, instruct):
            if rec["t_first"] is None:
                rec["t_first"] = time.monotonic()
            rec["bytes"] += len(piece)
            rec["audible"] += audible_samples(piece)
            yield piece


class CountingSink(H.RealTimeSink):
    # `RealTimeSink` counts `self.audible` itself since 2026-09-23 (the
    # harness edit this file's finding produced), so this subclass must NOT
    # count it again: it did for one run and read exactly 2x on every arm.
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.t0 = None


class Arm(H.ToolTurn):
    def __init__(self, tmp_path, *, lookahead, sink_rate, trim_head, ttft_s,
                 release, env, req1_ttft_s=0.0):
        self.events = []
        self.tool_calls = []
        self.tool_at = None
        from brain.body import Hub
        from brain.gateway_voice import StubSttEngine, VoiceConfig
        from brain.gateway_voice.driven import RunObservers
        from brain.gateway_voice.session import VoiceSession
        from brain.store import Store
        from brain.tools import ToolRegistry
        from brain.turn import RunEngine

        self.hub = Hub()
        self.observers = RunObservers(self.hub)
        self.tts = CountingTts(self.events)
        self.sink = CountingSink(self.events, rate=sink_rate)
        self.rows = []
        env[CLAUSE_TRIM_HEAD_ENV] = "1" if trim_head else "0"
        env[CLAUSE_TRIM_ENV] = "1"
        for k, v in env.items():
            os.environ[k] = v
        self.session = VoiceSession(
            send_json=self.sink.json,
            send_bytes=self.sink.bytes,
            config=VoiceConfig(clause_lookahead=lookahead),
            stt_engine=StubSttEngine(),
            tts_engine=self.tts,
            hub=self.hub,
            observers=self.observers,
            ledger=self.rows.append,
            session_id="reachy",
        )
        self.req_at: list[float] = []

        # `ScriptedGateway` takes `req1_ttft_s` natively since 2026-09-23; an
        # earlier version of this script carried its own subclass for it, and
        # the new INSTANCE attribute shadowed that subclass's CLASS attribute,
        # so three arms silently ran at request-1 zero and read identical to
        # the arms they were meant to differ from.
        self.gateway = H.ScriptedGateway(
            [
                H.words(H.FILLER) + [5.0],
                [H.ToolCallDelta(id="c1", name="weather", arguments_json="{}")],
                H.words(" " + H.TAIL),
            ],
            self.events,
            ttft_s=ttft_s,
            req1_ttft_s=req1_ttft_s,
        )
        self.store = Store.open(tmp_path / "hexapod.db")
        self.engine = RunEngine(
            store=self.store,
            gateway=self.gateway,
            broadcast=self.hub.broadcast,
            tools=ToolRegistry([self._tool()]),
            pacing=PacingConfig(
                mode=MODE_FIRST_CLAUSE_HOLD, hold_max_s=4.0, hold_release=release
            ),
            speech_progress=H.PROGRESS.get,
        )
        # --- instrumentation -------------------------------------------
        self.clauses: list[dict] = []
        self.cancels: list[dict] = []
        self.marks: dict[str, float] = {}
        g = self.gateway
        _stream_turn = g.stream_turn

        def stream_turn(req):
            self.req_at.append(time.monotonic())
            return _stream_turn(req)

        g.stream_turn = stream_turn
        s = self.session
        _send_clause = s._send_clause
        _cancel = s._cancel_tts
        _begin = s._begin_audio

        async def send_clause(start):
            text = getattr(start.item, "text", None)
            rec = {
                "text": (text or "")[:34],
                "t_in": time.monotonic(),
                "bytes_before": self.sink.total,
                "audible_before": self.sink.audible,
            }
            self.clauses.append(rec)
            try:
                return await _send_clause(start)
            finally:
                rec["t_out"] = time.monotonic()
                rec["bytes"] = self.sink.total - rec["bytes_before"]
                rec["audible"] = self.sink.audible - rec["audible_before"]

        async def cancel_tts(*, notify, reason="tts_cancel"):
            stack = [f"{fr.filename.rsplit('/',1)[-1]}:{fr.lineno}:{fr.name}"
                     for fr in traceback.extract_stack()[-6:-1]]
            self.cancels.append({
                "t": time.monotonic(), "reason": reason, "notify": notify,
                "held_pcm_bytes": s._held_pcm_bytes,
                "sink_bytes": self.sink.total, "stack": stack,
            })
            return await _cancel(notify=notify, reason=reason)

        async def begin_audio():
            self.marks.setdefault("audio_start", time.monotonic())
            return await _begin()

        s._send_clause = send_clause
        s._cancel_tts = cancel_tts
        s._begin_audio = begin_audio

    def _tool(self):
        from brain.tools import Tool

        async def weather(args, ctx):
            self.tool_calls.append("weather")
            self.tool_at = time.monotonic()
            self.events.append(("tool_ran", len(self.tool_calls)))
            await asyncio.sleep(0.05)
            return "nineteen degrees, wind from the north"

        return Tool(
            name="weather", description="the weather tool",
            parameters={"type": "object", "properties": {}, "additionalProperties": False},
            executor=weather, timeout_s=5.0, family="demo", read_only=True,
        )

    async def run(self):
        from brain.turn import Turn
        self.t0 = time.monotonic()
        self.sink.t0 = self.t0
        await self.engine.submit(Turn(text="what is the weather"))
        await self.engine.settle()
        await self.drain()


async def one_arm(name, tmp, *, lookahead, sink_rate, trim_head, ttft_s, release, req1_ttft_s=0.0):
    ANCHORS.clear(); PLAYBACK.clear()
    saved = dict(os.environ)
    arm = Arm(tmp, lookahead=lookahead, sink_rate=sink_rate, trim_head=trim_head,
              ttft_s=ttft_s, release=release, req1_ttft_s=req1_ttft_s,
              env={"BRAIN_FIRST_CLAUSE_RELEASE": release})
    err = None
    try:
        await arm.start()
        await arm.run()
    except Exception as exc:  # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
    t0 = getattr(arm, "t0", None)
    ev = arm.events

    def idx(kind, nth=1):
        seen = 0
        for i, (k, _v) in enumerate(ev):
            if k == kind:
                seen += 1
                if seen == nth:
                    return i
        return None

    tool_i = idx("tool_ran")
    out = {
        "arm": name, "error": err,
        "lookahead": lookahead, "sink_rate": sink_rate, "trim_head": trim_head,
        "ttft_s": ttft_s, "release": release, "req1_ttft_s": req1_ttft_s,
        "t_audio_start": None if "audio_start" not in arm.marks else round(arm.marks["audio_start"] - t0, 4),
        "t_first_pcm": None if arm.sink.first_pcm_at is None else round(arm.sink.first_pcm_at - t0, 4),
        "t_first_audible": None if arm.sink.first_audible_at is None else round(arm.sink.first_audible_at - t0, 4),
        "t_requests": [round(t - t0, 4) for t in arm.req_at],
        "t_tool_ran": None,
        "tool_calls": list(arm.tool_calls),
        "tts_requests": [t[:34] for t in arm.tts.requests],
        "produced": [{k: (round(v - t0, 4) if k == "t_first" and v else v)
                      for k, v in p.items() if k != "text"} | {"text": p["text"][:34]}
                     for p in arm.tts.produced],
        "clauses": [{k: (round(v - t0, 4) if k in ("t_in", "t_out") else v)
                     for k, v in c.items() if k not in ("bytes_before", "audible_before")}
                    for c in arm.clauses],
        "sink_total_bytes": arm.sink.total,
        "sink_audible_samples": arm.sink.audible,
        "sink_peak": arm.sink.peak,
        "cancels": [{**c, "t": round(c["t"] - t0, 4)} for c in arm.cancels],
        "frames": arm.sink.kinds(),
        "order_tts1_lt_tool": None,
        "order_frame1_lt_tool": None,
        "order_pcm1_lt_tool": None,
    }
    # wall clock of tool_ran: find it via the tool's own stamp
    if tool_i is not None:
        out["order_tts1_lt_tool"] = (idx("tts_request") is not None
                                     and idx("tts_request") < tool_i)
        out["order_frame1_lt_tool"] = (idx("frame") is not None and idx("frame") < tool_i)
        out["order_pcm1_lt_tool"] = (idx("pcm") is not None and idx("pcm") < tool_i)
    out["t_tool_ran"] = None if arm.tool_at is None else round(arm.tool_at - t0, 4)
    out["speech_cancelled_rows"] = [
        r for r in (json.loads(x["json"]) if isinstance(x.get("json"), str) else x.get("json", {})
                    for x in arm.rows)
        if isinstance(r, dict) and r.get("event") == "speech_cancelled"
    ]
    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in arm.store.query("ledger", order="id asc") if r["source"] == "gateway"]
    out["pacing_rows"] = [
        r for r in rows if r.get("event") in ("decode_pacing",)
    ][:6]
    try:
        out["tool_loop"] = arm.tool_loop_row()
    except Exception as exc:  # noqa: BLE001
        out["tool_loop"] = f"ERR {exc}"
    await arm.close()
    os.environ.clear(); os.environ.update(saved)
    ANCHORS.clear(); PLAYBACK.clear()
    return out


ARMS = [
    # name, lookahead, sink_rate, trim_head, ttft, release
    ("LIVE head=1 event ttft=0.563 la=1 live-socket", 1, H.LIVE_SINK_RATE, True, 0.563, RELEASE_EVENT),
    ("LIVE head=1 event ttft=0.977 la=1 live-socket", 1, H.LIVE_SINK_RATE, True, 0.977, RELEASE_EVENT),
    ("LIVE head=1 event ttft=0.563 la=1 slow-sink", 1, H.SLOW_SINK_RATE, True, 0.563, RELEASE_EVENT),
    ("LIVE head=1 event ttft=0.977 la=1 slow-sink", 1, H.SLOW_SINK_RATE, True, 0.977, RELEASE_EVENT),
    ("LIVE head=1 event ttft=0.563 la=0 live-socket", 0, H.LIVE_SINK_RATE, True, 0.563, RELEASE_EVENT),
    ("LIVE head=1 event ttft=0.977 la=0 live-socket", 0, H.LIVE_SINK_RATE, True, 0.977, RELEASE_EVENT),
    ("CTRL head=0 event ttft=0.563 la=1 live-socket", 1, H.LIVE_SINK_RATE, False, 0.563, RELEASE_EVENT),
    ("R1 head=1 event ttft=0.563 la=1 req1=0.30", 1, H.LIVE_SINK_RATE, True, 0.563, RELEASE_EVENT, 0.30),
    ("R1 head=1 poll  ttft=0.563 la=1 req1=0.30", 1, H.LIVE_SINK_RATE, True, 0.563, RELEASE_POLL, 0.30),
    ("R1 head=1 event ttft=0.977 la=1 req1=0.30", 1, H.LIVE_SINK_RATE, True, 0.977, RELEASE_EVENT, 0.30),
    ("CTRL head=1 poll  ttft=0.563 la=1 live-socket", 1, H.LIVE_SINK_RATE, True, 0.563, RELEASE_POLL),
]


async def main():
    import tempfile
    out = []
    only = sys.argv[1:] 
    for i, spec_ in enumerate(ARMS):
        name, la, rate, head, ttft, rel = spec_[:6]
        r1 = spec_[6] if len(spec_) > 6 else 0.0
        if only and str(i) not in only:
            continue
        with tempfile.TemporaryDirectory(dir="/dev/shm") as d:
            r = await one_arm(name, Path(d), lookahead=la, sink_rate=rate,
                              trim_head=head, ttft_s=ttft, release=rel,
                              req1_ttft_s=r1)
        out.append(r)
        print(json.dumps(r), flush=True)
    Path("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/arms.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
