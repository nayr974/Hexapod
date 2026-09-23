"""**The per-clause gap, both ways, with no engine and no robot.**

Task 71 Part A. The tests in `tests/rules/test_clause_lookahead.py` assert the
ORDER of events; this asserts the QUANTITY, because "clause N+1's request goes
out earlier" is only worth a publish if the hole in the byte stream closes.

Invariant 8b's gap is *clause N's last byte handed to the socket* to *clause
N+1's first byte handed to the socket*, and its measured value is the TTS
engine's time to first byte: 574.5 ms median over 588 boundaries on five
nights, 558.6 to 575.4 ms by night. So the two things this needs are a TTS
engine with a time to first byte and a socket that takes audio at the rate a
speaker plays it.

**The real-time sink is the part that is easy to get wrong and it is the whole
measurement.** A sink that takes a frame the instant it is offered -- which is
what every other test in this tree uses, and what a websocket to a healthy Pi
looks like from inside this process -- drains both pipelines as fast as they
can produce, and the gap comes out near zero on BOTH. That is not the fix
working; it is the instrument measuring the gateway's own loop instead of the
stream the Pi consumes.

**WHAT THIS DOES NOT SHOW.** It measures the hole in the byte stream, which is
what invariant 8b measures and names in the same words: `t_end_ms` is "handed
to the socket", not "played". Whether a hole of this size is HEARD depends on
the lead the Pi is running when it opens, which results 70 modelled running
out 8.0 % of the time and did not measure on the Pi. Nothing here measures
playback, and the arms below must not be read as "12.4 % of speaking time
became silence" or as "the robot now sounds continuous". They say the gateway
stops leaving the hole. Part B.2 reads the ledger on Ryan's own turns, and
Part B.4 asks him whether the pauses he heard are gone; those are the claims
about sound.

The serial arm is also the instrument's own control: if it does not come back
at the engine's time to first byte, this file is not measuring invariant 8b's
quantity and neither arm means anything. `main` asserts that before it
asserts anything about the fix.

Run (no network, no engine, nothing installed):

    uv run python bench/71/gx10-1/gap_demo.py

It prints one row per arm and exits non-zero if the lookahead arm does not
close the gap. `--ttfb` and `--clauses` are there so the numbers can be
re-derived at another engine's speed without editing the file.
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import sys
import time

from brain.gateway_voice import StubSttEngine, VoiceConfig
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.tts import TTS_FRAME_MS, shape_text

RATE = 24000
FRAME_BYTES = RATE * 2 * TTS_FRAME_MS // 1000
FRAME_S = TTS_FRAME_MS / 1000.0
#: Five clauses of about a second and a half each -- the shape of one of
#: Ryan's replies, and four boundaries to measure per arm.
CLAUSES = [
    "The first clause of the reply goes here. ",
    "The second one follows right behind it. ",
    "A third clause keeps the reply going. ",
    "The fourth is much the same as the third. ",
    "And the fifth one finishes the thought.",
]


class TtfbTts:
    """A TTS engine with a time to first byte. Nothing else is modelled.

    `ms_per_char` is `StubTtsEngine`'s 60.0, so a clause of forty characters
    is about 2.4 s of audio -- longer than the time to first byte, which is
    the condition under which one clause of lookahead can hide the whole of
    it. When a clause is SHORTER than the engine's TTFB the hole shrinks but
    does not close, and the arm prints that rather than hiding it.
    """

    sample_rate = RATE

    def __init__(self, ttfb_s: float, ms_per_char: float = 60.0) -> None:
        self.ttfb_s = ttfb_s
        self.ms_per_char = ms_per_char
        self.requests: list[str] = []

    async def health(self) -> dict:
        return {"status": "ok"}

    async def stream(self, text: str, instruct: str | None = None):
        self.requests.append(text)
        await asyncio.sleep(self.ttfb_s)
        total = int(self.sample_rate * len(text) * self.ms_per_char / 1000.0)
        frame = max(1, self.sample_rate * TTS_FRAME_MS // 1000)
        sent = 0
        while sent < total:
            n = min(frame, total - sent)
            yield b"\x00\x00" * n
            sent += n

    async def aclose(self) -> None:
        return None


class RealTimeSink:
    """A socket that takes 20 ms of audio every 20 ms, on an absolute clock.

    Absolute and not `sleep(0.02)` per frame, so the sink cannot drift slower
    than real time and flatter the arm by making the gateway look ahead of a
    consumer that is itself late. If the gateway falls behind, the sink waits
    -- and the waiting is the gap.
    """

    def __init__(self) -> None:
        self.frames: list[dict] = []
        self.total = 0
        self.sends: list[tuple[float, int]] = []
        self._next: float | None = None

    async def json(self, frame) -> None:
        self.frames.append(frame)

    async def bytes(self, data: bytes) -> None:
        now = time.monotonic()
        if self._next is None:
            self._next = now
        if self._next > now:
            await asyncio.sleep(self._next - now)
        self._next += FRAME_S * (len(data) / FRAME_BYTES)
        self.total += len(data)
        self.sends.append((time.monotonic(), self.total))


def clause_bytes(text: str, ms_per_char: float) -> int:
    return 2 * int(RATE * len(shape_text(text)) * ms_per_char / 1000.0)


async def arm(lookahead: int, ttfb_s: float, clauses: list[str]) -> dict:
    sink = RealTimeSink()
    tts = TtfbTts(ttfb_s)
    try:
        config = VoiceConfig(clause_lookahead=lookahead)
    except TypeError:  # a tree without task 71: the serial path is all there is
        config = VoiceConfig()
    session = VoiceSession(
        send_json=sink.json, send_bytes=sink.bytes, config=config,
        stt_engine=StubSttEngine(), tts_engine=tts, session_id="task71-gap",
    )
    session.driven = True
    session._turn_run_id = "r71gap"
    try:
        for text in clauses:
            await session._on_delta(text)
        await session._on_terminal("final")
        deadline = time.monotonic() + 120.0
        while time.monotonic() < deadline:
            if "audio.end" in [f.get("type") for f in sink.frames]:
                break
            await asyncio.sleep(0.005)
        else:
            raise RuntimeError("the reply never ended")
    finally:
        await session.aclose()

    # Each clause's boundary: the last frame at or below its own byte total,
    # and the first frame past it. `_send_clause` sends the trailing pause
    # through the same counter, so the boundary is taken at the pause's end --
    # which is where the NEXT clause's first byte belongs.
    edges, running = [], 0
    for text in clauses:
        running += clause_bytes(text, tts.ms_per_char) + 2 * int(RATE * 0.200)
        edges.append(running)
    gaps = []
    for edge in edges[:-1]:
        before = [t for t, n in sink.sends if n <= edge]
        after = [t for t, n in sink.sends if n > edge]
        if before and after:
            gaps.append((after[0] - before[-1]) * 1000.0)
    return {
        "lookahead": lookahead,
        "requests": len(tts.requests),
        "boundaries": len(gaps),
        "gap_ms_median": round(statistics.median(gaps), 1) if gaps else None,
        "gap_ms_max": round(max(gaps), 1) if gaps else None,
        "reply_wall_s": round(sink.sends[-1][0] - sink.sends[0][0], 3) if sink.sends else None,
        "audio_s": round(sink.total / (2.0 * RATE), 3),
    }


async def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--ttfb", type=float, default=0.5745,
                   help="the engine's time to first byte, seconds (invariant 8b: 0.5745)")
    p.add_argument("--clauses", type=int, default=len(CLAUSES))
    args = p.parse_args()
    clauses = CLAUSES[: max(2, args.clauses)]

    serial = await arm(0, args.ttfb, clauses)
    ahead = await arm(1, args.ttfb, clauses)
    for row in (serial, ahead):
        print(("serial  " if row["lookahead"] == 0 else "lookahead"), row)

    ok = True
    if serial["gap_ms_median"] is None or ahead["gap_ms_median"] is None:
        print("FAIL: no boundaries measured"); return 1
    # The serial arm must reproduce the finding, or the instrument is not
    # measuring the thing invariant 8b is about and neither arm means anything.
    if not (args.ttfb * 1000 * 0.8 <= serial["gap_ms_median"] <= args.ttfb * 1000 * 1.4):
        print(f"FAIL: the serial arm's gap is {serial['gap_ms_median']} ms, not the "
              f"{args.ttfb * 1000:.1f} ms time to first byte it is supposed to be")
        ok = False
    if ahead["gap_ms_median"] > 0.1 * args.ttfb * 1000:
        print(f"FAIL: the lookahead arm still has a {ahead['gap_ms_median']} ms gap")
        ok = False
    if ahead["requests"] != serial["requests"]:
        print("FAIL: the two arms did not speak the same clauses")
        ok = False
    print("OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
