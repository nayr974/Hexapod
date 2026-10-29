"""296 step 2: replay the recorded exchange against WHATEVER TREE is on the
PYTHONPATH, and print what the gate did with his reply.

Run on the PRE-FIX tree it prints the live rows of results 296 (a close by
`unanswered` at base + 30.936 s and `addressing:overheard` on his answer);
run on the FIXED tree it prints no close and an admitted turn. It is the same
five instants `tests/rules/test_296_unanswered_window.py` drives, written
without the new API so that one file runs on both trees -- the rising-edge
bind is taken with `getattr`, which is ABSENT pre-fix and is the whole fix.

    PYTHONPATH=<tree>/brain/src:<tree>/body/src:<tree>/mind/src:\
<tree>/perception/src uv run python bench/296/replay_exchange.py

Offsets are seconds from the base in force at the close -- the drained end of
the robot's PREVIOUS reply, 2026-10-29T03:50:14.955Z (results 296 §5.4).
"""

from __future__ import annotations

import asyncio
import dataclasses
import sys
import tempfile
from pathlib import Path

from brain.social import rows as social_rows
from brain.speaking_state import SpeakingWriter
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack

T0 = 1_000.0
START_S = -5.0
WALL = 1_761_000_000.0

HIS_ASK_S = 5.087
REPLY_AUDIO_S = 10.149
THE_TICK_S = 30.936
GATEWAY_DRAIN_S = 40.196
HIS_REPLY_S = 48.787

RUN_PREV = "r" + format(0x5763, "012x")
RUN_MUSIC = "r" + format(0x2807, "012x")


async def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="bench296-"))
    with Store.open(tmp / "hexapod.db") as store:
        store.set("state", "room_now",
                  {"json": {"ts": WALL, "people": ["id:Ryan"], "n_present": 1}},
                  writer="perception.room")
        clock = ManualClock(T0 + START_S)
        stack = GateStack(
            config=dataclasses.replace(
                GateConfig(), presence_mode=MODE_OFF, rest_mode=MODE_OFF,
                floor_mode=MODE_OFF, addressing_mode=MODE_ENFORCE),
            store=store, clock=clock, wall_clock=lambda: WALL)
        speaking = SpeakingWriter(store, now=lambda: WALL)
        speaking.bind_speech_ended(stack.note_speech_ended)
        started = getattr(speaking, "bind_speech_started", None)
        print(f"rising-edge hook present: {started is not None}")
        if started is not None:
            started(stack.note_speech_started)

        def at(offset: float) -> None:
            clock.advance(max(0.0, (T0 + offset) - clock.now()))

        async def he_says(text: str) -> bool:
            out = await stack.decide(
                Turn(text=text, trigger="voice", speaker="speaker_1"))
            return bool(out.admit)

        at(START_S)
        await he_says("hey robot")
        speaking.note(True, "enqueue", session_id="reachy", run_id=RUN_PREV)
        at(0.0)
        speaking.note(False, "drained", session_id="reachy", run_id=RUN_PREV)
        print(f"base after the previous reply: spoke_at-T0="
              f"{stack.addressing.spoke_at - T0:.3f} state={stack.addressing.state}")

        at(HIS_ASK_S)
        print(f"his music ask at +{HIS_ASK_S}: admitted="
              f"{await he_says('can you try putting some music on again')}")

        at(REPLY_AUDIO_S)
        speaking.note(True, "enqueue", session_id="reachy", run_id=RUN_MUSIC)

        at(THE_TICK_S)
        why = stack.note_tick(present=True)
        print(f"the tick at +{THE_TICK_S}: why={why!r} "
              f"state={stack.addressing.state}")

        at(GATEWAY_DRAIN_S)
        speaking.note(False, "drained", session_id="reachy", run_id=RUN_MUSIC)

        at(HIS_REPLY_S)
        out = await stack.decide(Turn(
            text="thank you. can you give me more details on that",
            trigger="voice", speaker="speaker_1"))
        print(f"his reply at +{HIS_REPLY_S}: admit={out.admit} "
              f"verdict={getattr(out, 'why', None) or out}")

        closes = [r["json"] for r in store.query("ledger", order="id asc")
                  if r["json"].get("event") == social_rows.ADDRESSING_EVENT
                  and r["json"].get("to") == social_rows.ADDRESSING_CLOSED]
        print(f"closes written: {[(c['reason'], c['overheard']) for c in closes]}")
        print("VERDICT:", "TAKEN" if out.admit else "REFUSED")
        return 0 if out.admit else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
