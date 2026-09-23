"""Does the HEAD HOLD lose SOUND on a cancel that lands while the head is held?

One clause, section 4's path, cancelled at t seconds after the `tts` frame,
with the head hold ON and OFF. The quantity is AUDIBLE SAMPLES ON THE SOCKET:
if the hold ever delivers fewer than no-hold does at the same cancel instant,
the hold has swallowed sound a cancel would otherwise have let out.
"""
from __future__ import annotations
import asyncio, importlib.util, json, os, sys, time
from array import array
from pathlib import Path

REPO = Path("/home/ryan/Repos/Hexapod"); sys.path.insert(0, str(REPO))
spec = importlib.util.spec_from_file_location("H", REPO / "tests/rules/test_tool_turn_lookahead.py")
H = importlib.util.module_from_spec(spec); spec.loader.exec_module(H)
from brain.gateway_voice import StubSttEngine, VoiceConfig
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.tts import CLAUSE_TRIM_ENV, CLAUSE_TRIM_HEAD_ENV
from brain.gateway_voice.anchors import ANCHORS
from brain.gateway_voice.playback import PLAYBACK

FLOOR = H.TRIM_FLOOR_PEAK

def aud(data):
    s = array("h"); s.frombytes(data)
    return sum(1 for v in s if v > FLOOR or v < -FLOOR)

class Sink(H.RealTimeSink):
    # The base class counts `audible` itself now; do not double it.
    pass

async def one(head: bool, cancel_at: float, reason: str):
    ANCHORS.clear(); PLAYBACK.clear()
    os.environ[CLAUSE_TRIM_ENV] = "1"
    os.environ[CLAUSE_TRIM_HEAD_ENV] = "1" if head else "0"
    events = []; tts = H.TtfbTts(events); sink = Sink(events)
    produced = {"bytes": 0, "audible": 0}
    _stream = tts.stream
    async def stream(text, instruct=None):
        async for p in _stream(text, instruct):
            produced["bytes"] += len(p); produced["audible"] += aud(p)
            yield p
    tts.stream = stream
    rows = []
    s = VoiceSession(send_json=sink.json, send_bytes=sink.bytes,
                     config=VoiceConfig(clause_lookahead=1),
                     stt_engine=StubSttEngine(), tts_engine=tts,
                     ledger=rows.append, session_id="reachy")
    cancels = []
    _cancel = s._cancel_tts
    async def cancel_tts(*, notify, reason="tts_cancel"):
        cancels.append({"reason": reason, "notify": notify,
                        "t": round(time.monotonic() - t0, 4),
                        "sink_audible": sink.audible, "sink_bytes": sink.total})
        return await _cancel(notify=notify, reason=reason)
    s._cancel_tts = cancel_tts
    t0 = time.monotonic()
    await s.on_tts({"type": "tts", "text": H.FILLER.strip(), "flush": True})
    if cancel_at is not None:
        await asyncio.sleep(max(0.0, cancel_at - (time.monotonic() - t0)))
        if reason == "barge":
            await s._cancel_tts(notify=True, reason="barge_in")
            s._finish_turn("barge_in")
        else:
            await s.on_json({"type": "tts_cancel"})
    for _ in range(4000):
        if not s._speech_pending():
            break
        await asyncio.sleep(0.002)
    out = {"head": head, "cancel_at": cancel_at, "reason": reason,
           "produced_bytes": produced["bytes"], "produced_audible": produced["audible"],
           "sink_bytes": sink.total, "sink_audible": sink.audible,
           "first_pcm": None if sink.first_pcm_at is None else round(sink.first_pcm_at - t0, 4),
           "first_audible": None if sink.first_audible_at is None else round(sink.first_audible_at - t0, 4),
           "frames": sink.kinds(), "cancels": cancels,
           "cancel_rows": [str(r)[:220] for r in rows if "cancel" in str(r)]}
    await s.aclose()
    ANCHORS.clear(); PLAYBACK.clear()
    return out

async def main():
    res = []
    for reason in ("tts_cancel", "barge"):
        for t in (None, 0.10, 0.20, 0.30, 0.35, 0.40, 0.50, 0.70, 1.00):
            for head in (True, False):
                r = await one(head, t, reason)
                res.append(r); print(json.dumps(r), flush=True)
    Path("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/cancel_sweep.json").write_text(json.dumps(res, indent=1))

asyncio.run(main())
