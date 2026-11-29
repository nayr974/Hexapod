"""Brief 692: a reply is never his own line read back.

Bench 633 (`bench/633/amend`): on turn 43662 he said "Oh it's cluttered." and
the reply was "Ryan: Oh it's cluttered."; on turn 43943 he said "No, I'm not
good." and the reply was "Ryan: No, I'm not good." -- his words under his
label, the shape `ContextAssembler.build` gives his line
(`f"{speaker}: {user_text}"`), copied back. gx10-1 has two of them in
fourteen days, one spoken ("Ryan: Just a transcript.", `r60331b032a9f`).

Such a reply is not spoken: the guard (`echo.ReadBackGuard`, the echo
guard's family, judged against HIS turn) holds the opening of a reply of his
while it could still be `label:`, and drops the label and every sentence of
his words after it, before a byte reaches the voice. A turn left with
nothing spoken gets 676's one answer step, and no third try.

No date literal, no sleep, no model: doubles ordered by events.
"""

from __future__ import annotations

import pytest
from brain.gateway import TextDelta
from brain.store import Store
from brain.turn import ManualClock, Turn

from tests.rules import test_680_the_reply_is_written_in_one_request as t680
from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
    SESSION,
    Gateway,
    engine_for,
    judged,
    judgement_done,
    memory_tool,
    spoken,
)
from tests.rules.test_decode_pacing import BurstGateway

pytestmark = pytest.mark.asyncio

#: Literals, so an arm fails by assertion and not by import on the old tree.
ANSWER_NOW = "Nothing you wrote reached him"
STEP_EVENT = "silent_answered"
ROW_EVENT = "read_back_dropped"

#: Turn 43662 (2026-11-26T22:51:04.055Z), bench 633 twenty-after-2.
HIS_43662 = "Oh it's cluttered."
READ_BACK_43662 = "Ryan: Oh it's cluttered."
#: The same turn, pairs-after2: the read-back, then an answer of its own.
READ_BACK_THEN_43662 = ("ryan: Oh it's cluttered.\n\n[EMOTION:happy] [LOOK:ryan] Fair, I'll "
                        "stand by it then. Cluttered with purpose, mostly Star Trek and mugs.")
#: Turn 43943 (2026-11-27T05:06:28.390Z), bench 633 twenty-before-1.
HIS_43943 = "No, I'm not good."
READ_BACK_43943 = "Ryan: No, I'm not good."
ANSWER = "[EMOTION:sad] [LOOK:ryan] Want to talk about it, or just want company?"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-692.db") as handle:
        yield handle


def events(store, name: str) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"})
            if isinstance(r["json"], dict) and r["json"].get("event") == name]


def words(text: str) -> list[TextDelta]:
    """Word by word, as a live stream arrives."""
    return [TextDelta(text=w) for w in text.replace(" ", "\0 ").split("\0")]


def rig(store, passes):
    gateway = Gateway(passes, judge=judged())
    engine, sink = engine_for(store, gateway, [memory_tool([], [])])
    engine.history_gate = lambda sid: judgement_done(engine)
    return engine, sink, gateway


async def his(engine, text: str, speaker: str = "Ryan") -> None:
    await engine.submit(Turn(text=text, session_id=SESSION, via="voice", speaker=speaker))
    await engine.settle()


def deltas(sink) -> list[str]:
    return [f["text"] for f in sink.of("assistant_delta")]


def assistant_rows(store) -> list[str]:
    return [str(r.get("text") or "") for r in store.query("turns", where={"role": "assistant"})]


# ======================================================================
# the read-back is not spoken, and the answer step runs
# ======================================================================


async def test_43662_read_back_is_not_spoken_and_the_answer_step_runs(store):
    engine, sink, gateway = rig(store, [words(READ_BACK_43662), [TextDelta(text=ANSWER)]])
    await his(engine, HIS_43662)
    assert "cluttered" not in spoken(sink).lower(), deltas(sink)
    assert not any(d.strip().lower().startswith("ryan") for d in deltas(sink)), deltas(sink)
    assert len(gateway.requests) == 2, "676's one answer step"
    step = gateway.requests[1]
    assert not step.tools
    assert step.messages[-1]["role"] == "user" and ANSWER_NOW in step.messages[-1]["content"]
    assert spoken(sink) == ANSWER
    (row,) = events(store, STEP_EVENT)
    assert row["cause"] == "read_back" and row["spoke"] is True
    (dropped,) = events(store, ROW_EVENT)
    assert dropped["label"] == "Ryan" and dropped["followed"] is False
    assert dropped["dropped_chars"] == len(READ_BACK_43662)
    #: Off the record too: the history the next turn is shown never carries it.
    assert all("cluttered" not in t.lower() for t in assistant_rows(store))


async def test_43943_read_back_is_not_spoken_and_the_answer_step_runs(store):
    engine, sink, gateway = rig(store, [words(READ_BACK_43943), [TextDelta(text=ANSWER)]])
    await his(engine, HIS_43943)
    assert "not good" not in spoken(sink).lower(), deltas(sink)
    assert len(gateway.requests) == 2
    assert spoken(sink) == ANSWER
    (row,) = events(store, STEP_EVENT)
    assert row["cause"] == "read_back" and row["spoke"] is True


async def test_a_second_read_back_ends_silent_with_no_third_try(store):
    engine, sink, gateway = rig(store, [words(READ_BACK_43943), words(READ_BACK_43943),
                                        [TextDelta(text="a third try")]])
    await his(engine, HIS_43943)
    assert len(gateway.requests) == 2, "one step, never a third"
    assert spoken(sink) == ""
    assert [f["state"] for f in sink.of("run_state")] == ["silent"]
    (row,) = events(store, STEP_EVENT)
    assert row["cause"] == "read_back" and row["spoke"] is False
    (dropped,) = events(store, ROW_EVENT)
    assert dropped["pass"] == 2


async def test_an_unbound_voice_tag_is_a_label_too(store):
    """gx10-1, `r69d001b32b6b`: "speaker_1: And right the avox person..."."""
    said = "And right the avox person has maybe a cat has too. Yeah."
    engine, sink, gateway = rig(store, [words(f"speaker_1: {said}"), [TextDelta(text=ANSWER)]])
    await his(engine, said, speaker="speaker_1")
    assert "avox" not in spoken(sink)
    assert spoken(sink) == ANSWER


async def test_the_read_back_is_dropped_and_his_answer_after_it_is_spoken(store):
    engine, sink, gateway = rig(store, [words(READ_BACK_THEN_43662)])
    await his(engine, HIS_43662)
    said = spoken(sink)
    assert said.startswith("[EMOTION:happy] [LOOK:ryan] Fair, I'll stand by it then."), said
    assert "ryan:" not in said.lower() and "Oh it's" not in said
    assert len(gateway.requests) == 1, "it spoke: no step"
    assert events(store, STEP_EVENT) == []
    (dropped,) = events(store, ROW_EVENT)
    assert dropped["followed"] is True


# ======================================================================
# what is spoken
# ======================================================================


async def test_a_reply_that_quotes_him_inside_a_real_answer_is_spoken(store):
    reply = "You said it's cluttered, so I'll leave it."
    engine, sink, gateway = rig(store, [words(reply)])
    await his(engine, HIS_43662)
    assert spoken(sink) == reply
    assert len(gateway.requests) == 1
    assert events(store, ROW_EVENT) == [] and events(store, STEP_EVENT) == []


async def test_a_reply_that_begins_with_his_name_in_a_sentence_is_spoken(store):
    """A label is NAME + COLON at the start; a name and a comma is speech."""
    reply = "Ryan, it's on the shelf."
    engine, sink, gateway = rig(store, [words(reply)])
    await his(engine, "Where's the mug?")
    assert spoken(sink) == reply
    assert len(gateway.requests) == 1 and events(store, ROW_EVENT) == []


async def test_a_reply_that_begins_with_another_known_name_is_spoken(store):
    """His label is the tag, "Ryan" another known name: name and comma is speech."""
    reply = "Ryan, it's on the shelf."
    engine, sink, gateway = rig(store, [words(reply)])
    await his(engine, "Where's the mug?", speaker="speaker_2")
    assert spoken(sink) == reply


async def test_tags_are_stripped_before_judging(store):
    reply = "[EMOTION:sad] [LOOK:ryan] Ryan: [EMOTION:sad] No, I'm not good."
    engine, sink, gateway = rig(store, [words(reply), [TextDelta(text=ANSWER)]])
    await his(engine, HIS_43943)
    assert "not good" not in spoken(sink)
    assert spoken(sink) == ANSWER
    (row,) = events(store, STEP_EVENT)
    assert row["cause"] == "read_back"


async def test_an_ordinary_reply_is_released_on_its_first_delta(store):
    """The guard waits only while the opening could still be `label:`."""
    engine, sink, gateway = rig(store, [[TextDelta(text="Fair"), TextDelta(text=" enough.")]])
    await his(engine, HIS_43662)
    assert deltas(sink)[:2] == ["Fair", " enough."]


# ======================================================================
# before audio, on the live pacing (680's one request)
# ======================================================================


async def test_on_the_live_path_the_voice_is_never_handed_the_read_back(store):
    clock = ManualClock(1_000.0)
    gateway = BurstGateway([(READ_BACK_THEN_43662, 40)], prompt=1000)
    engine, sink, voice = t680.voiced_engine(store, gateway, clock, t680.live())
    await engine.submit(Turn(text=HIS_43662, session_id="reachy", via="voice",
                             speaker="Ryan", client_msg_id="m1"))
    await t680.settled(engine)
    handed = "".join(voice.requested) + voice.cutter.buffer
    assert "Oh it's" not in handed and "ryan:" not in handed.lower(), voice.requested
    assert voice.requested and "Fair" in voice.requested[0], voice.requested
    assert "Oh it's" not in t680.reply_of(sink)
