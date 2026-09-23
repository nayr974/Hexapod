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

**THE TAKE TABLE (2026-09-23).** With the feature live the measured
per-boundary gap was 566.4 ms p50 -- the serial path's number -- and every
clause's request went out 0.4 to 1.9 ms after the previous clause's last sent
frame, which is what a producer that never ran ahead looks like AND what a
producer with nothing to run ahead with looks like. `_produce_queue` can block
at exactly two lines, `_await_lookahead_room()` (no ROOM) and `_queue.get()`
(no TEXT), so each arm below now prints one row per clause saying which line
it waited at and for how long at each, read off the same `tts_trace` ledger
payload the robot writes. This file's own divergence from the live path is
that it calls `_on_delta` once per whole clause, so its text queue is never
empty: the lookahead arm here should wait at `neither` or briefly at `room`,
and a live row waiting at `text` would mean the boundary is decode-bound and
there was nothing to run ahead with.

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
    #: THE CONTROL FOR THE LIVE ROWS. `trace=True` plus a list for a ledger is
    #: the same `tts_trace` payload `_finish_turn` writes to the store on the
    #: robot -- the same builder, the same clause dicts, the same `take`
    #: record from the same three lines of `_produce_queue`. Nothing here
    #: re-implements the instrument, because an instrument re-implemented for
    #: the harness would be a third behaviour and could not be read beside
    #: the live rows at all.
    ledger_rows: list = []
    try:
        config = VoiceConfig(clause_lookahead=lookahead)
    except TypeError:  # a tree without task 71: the serial path is all there is
        config = VoiceConfig()
    session = VoiceSession(
        send_json=sink.json, send_bytes=sink.bytes, config=config,
        stt_engine=StubSttEngine(), tts_engine=tts, session_id="task71-gap",
        ledger=ledger_rows.append, trace=True,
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

    # The clause rows of this arm's `tts_trace` payload, in order. The take
    # record is `null` on the serial arm's rows: `_run_queue` has no producer
    # and no gate, so there is no line for it to have waited at.
    trace_clauses = [
        clause
        for row in ledger_rows
        if isinstance(row, dict) and row.get("event") == "tts_trace"
        for clause in row.get("clauses", [])
    ]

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
        "clause_rows": trace_clauses,
        "boundaries": len(gaps),
        "gap_ms_median": round(statistics.median(gaps), 1) if gaps else None,
        "gap_ms_max": round(max(gaps), 1) if gaps else None,
        "reply_wall_s": round(sink.sends[-1][0] - sink.sends[0][0], 3) if sink.sends else None,
        "audio_s": round(sink.total / (2.0 * RATE), 3),
    }


def print_takes(name: str, row: dict) -> None:
    """One line per clause: where the producer waited, and what it found.

    The same fields as the live rows, in the same order, so a live
    `tts_trace` row and this table are read side by side without a mapping.
    `gap_ms` is the previous clause's `t_last_sent_ms` to this one's
    `t_first_sent_ms`, which is how the live rows are read -- and it carries
    the previous clause's `pause_ms` inside it, because `_send_clause` sends
    the trailing silence AFTER the last chunk that stamped `t_last_sent_ms`.
    `pause_ms` is therefore printed beside it rather than subtracted: the
    arms' own gap figures above are taken from the sink's byte stream, where
    the pause is part of the audio and not part of the hole.

    The serial arm's rows print `-` for the take and `None` for both sent
    stamps: `_run_queue` has no producer to wait anywhere, and task 71 put
    `clause_first_sent`/`clause_last_sent` in `_send_clause`, which only the
    lookahead path has. That is the control for reading a live row: a live
    row with no `take` was produced by the serial loop.
    """
    print(f"-- {name}: the producer's take, one row per clause")
    print("    " + "  ".join((
        "idx", "waited_on", "wait_room_ms", "wait_text_ms", "room_blk", "txt_empty",
        "ahead", "look", "held_b", "budget_b", "room_set",
        "t_request_ms", "t_first_sent_ms", "t_last_sent_ms", "pause_ms", "gap_ms",
    )))
    prev_last_sent = None
    for clause in row.get("clause_rows", []):
        take = clause.get("take")
        gap = (
            None
            if prev_last_sent is None or clause.get("t_first_sent_ms") is None
            else round(clause["t_first_sent_ms"] - prev_last_sent, 1)
        )
        fields = (
            [clause.get("index"), "-", "-", "-", "-", "-", "-", "-", "-", "-", "-"]
            if take is None
            else [
                clause.get("index"), take["waited_on"], take["wait_room_ms"],
                take["wait_text_ms"], take["room_blocked"], take["text_empty"],
                take["ahead"], take["lookahead"], take["held_bytes"],
                take["budget_bytes"], take["room_set"],
            ]
        )
        fields += [clause.get("t_request_ms"), clause.get("t_first_sent_ms"),
                   clause.get("t_last_sent_ms"), clause.get("pause_ms"), gap]
        print("    " + "  ".join(str(f) for f in fields))
        if clause.get("t_last_sent_ms") is not None:
            prev_last_sent = clause["t_last_sent_ms"]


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
        summary = {k: v for k, v in row.items() if k != "clause_rows"}
        print(("serial  " if row["lookahead"] == 0 else "lookahead"), summary)
    for name, row in (("serial", serial), ("lookahead", ahead)):
        print_takes(name, row)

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
