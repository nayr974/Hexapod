"""BRIEF 394: a spoken remark to him is aimed at him. 3.2, 2.3 and 7.1.

The read of 2026-11-07 17:26Z on gx10-1 (read-only): the robot's want-less
remark (run r3ff1af64ba9a, turn 19415, "[EMOTION:thinking] [LOOK:ryan] I've
been thinking about that whole 'a week' thing ...") was a `social.act` with
`who` null (ledger 5100123), so its window opened closed -> opening by
`remark` with `who` null (5100124). He was the one known face present
(person.enter 17:25:52, identity known 17:26:07, n_present 1). His reply
14.8 s on (turn 19416, "Or the fact that we ha talked like a minute ago.")
was refused `addressing:no_who` (5100262) under decision 138 and stored
overheard as `speaker_1`, with `speaker_epoch` NULL, because the binder runs
only on the run path.

So: a spoken act's window carries the person it was for -- the item's
person, else the one known person present, else the person its LOOK names --
and the row says which; nobody known is still `who` null and 138 refuses as
written; a wordless act opens nothing; an overheard line of his is labelled
by the binder and opens nothing; `/health.social.windows.who` counts the
sources. Every arm was run on origin/main 3a6a46d18 before the change and
failed there. The store is never named `hexapod.db`.
"""

from __future__ import annotations

import time

import pytest
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import Admission, Turn
from brain.turn import binder as binder_mod

from tests.rules.test_383_transcript_as_model_sees_it import room_saw
from tests.rules.test_385_a_window_opens_on_speech import Acts, _glance, _words
from tests.rules.test_speaker_binder import EPOCH, engine_for, face, write_feed

RYAN = "id:Ryan"
ANA = "id:Ana"
STRANGER = "anon:450ed9"
#: The live line's shape: the tags lead, the words follow.
LIVE_LINE = ("[EMOTION:thinking] [LOOK:ryan] I've been thinking about that whole "
             "\"a week\" thing from earlier.")
PLAIN_LINE = "[EMOTION:thinking] I've been thinking about that whole week thing."


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-394.db") as handle:
        yield handle


async def remark(acts: Acts, *, target: str | None, text: str) -> None:
    """A want-less spoken remark through `MomentTask._perform`, the production
    caller, with `perform` returning delivered words."""
    acts.result = _words(text)
    await acts.rig.task._perform({"target": target, "rung": social_rows.RUNG_WORDS,
                                  "act": True, "why": "topic"})


def last_window(acts: Acts) -> dict:
    rows = acts.rig.transitions()
    assert rows, "no window row was written"
    return rows[-1]


# ================================================ (1) a spoken act has a who


@pytest.mark.asyncio
async def test_a_remark_with_one_known_person_present_opens_on_him_and_his_reply_is_answered(
        store, monkeypatch):
    """The 17:26Z case: no item person, him the one known face, no LOOK in the
    words. The window carries him, the row says `known_present`, and his
    reply 15 s later is admitted as `reply` and answered."""
    acts = Acts(store, monkeypatch, present=(RYAN,))
    await remark(acts, target=None, text=PLAIN_LINE)

    assert acts.state == social_rows.ADDRESSING_OPENING
    assert acts.rig.stack.addressing.who == RYAN
    row = last_window(acts)
    assert (row["reason"], row["who"]) == (social_rows.ADDRESSING_BY_REMARK, RYAN)
    assert row["who_source"] == social_rows.WHO_SOURCE_KNOWN_PRESENT

    acts.rig.advance(15.0)
    assert await acts.rig.say("Or the fact that we talked a minute ago.") \
        is Admission.RUN_NOW
    assert acts.rig.gateway.calls == 1, "his reply was not answered"
    assert last_window(acts)["reason"] == social_rows.ADDRESSING_BY_REPLY
    assert "overheard" not in acts.rig.sources()
    assert acts.rig.stack.addressing_counts()["reply_refused_no_who"] == 0


@pytest.mark.asyncio
async def test_the_items_person_comes_first(store, monkeypatch):
    acts = Acts(store, monkeypatch, present=(RYAN, ANA))
    await remark(acts, target=ANA, text=LIVE_LINE)
    row = last_window(acts)
    assert (row["who"], row["who_source"]) == (ANA, social_rows.WHO_SOURCE_ITEM)


@pytest.mark.asyncio
async def test_with_two_known_present_the_look_names_him(store, monkeypatch):
    """Two known faces: neither is THE one known person, so the LOOK decides,
    matched against the roster's own key and never minted from the tag."""
    acts = Acts(store, monkeypatch, present=(ANA, RYAN))
    await remark(acts, target=None, text=LIVE_LINE)
    row = last_window(acts)
    assert (row["who"], row["who_source"]) == (RYAN, social_rows.WHO_SOURCE_LOOK)

    acts.rig.advance(10.0)
    assert await acts.rig.say("yes") is Admission.RUN_NOW


@pytest.mark.asyncio
async def test_with_nobody_known_who_is_null_and_138_refuses_the_reply_as_before(
        store, monkeypatch):
    """A stranger in the room and a LOOK naming somebody who is not on it:
    nothing is invented, `who` is null, and decision 138 holds exactly."""
    acts = Acts(store, monkeypatch, present=(STRANGER,))
    await remark(acts, target=None, text=LIVE_LINE)

    assert acts.state == social_rows.ADDRESSING_OPENING
    assert acts.rig.stack.addressing.who is None
    row = last_window(acts)
    assert row["who"] is None and row["who_source"] == social_rows.WHO_SOURCE_NONE

    acts.rig.advance(15.0)
    assert await acts.rig.say("is that so") is Admission.DROPPED
    assert acts.rig.gateway.calls == 0
    assert acts.rig.sources() == ["overheard"]
    assert acts.rig.stack.addressing_counts()["reply_refused_no_who"] == 1


@pytest.mark.asyncio
async def test_a_wordless_act_opens_no_window(store, monkeypatch):
    """359 / 138 unchanged: a glance at him with him present steps nothing,
    and no who source is counted for a window that was never opened."""
    acts = Acts(store, monkeypatch, present=(RYAN,))
    acts.result = _glance(social_rows.RUNG_COMPOSED)
    await acts.rig.task._perform({"target": None, "rung": social_rows.RUNG_COMPOSED,
                                  "act": True, "why": "topic"})
    assert acts.state == social_rows.ADDRESSING_CLOSED
    assert acts.rig.transitions() == []
    assert sum(acts.windows()["who"].values()) == 0


# ============================================================ (3) the counts


@pytest.mark.asyncio
async def test_health_windows_counts_who_by_source(store, monkeypatch):
    acts = Acts(store, monkeypatch, present=(RYAN,))
    assert acts.windows()["who"] == dict.fromkeys(social_rows.WHO_SOURCES, 0)
    assert set(social_rows.WHO_SOURCES) == {"item", "known_present", "look", "none"}

    await remark(acts, target=RYAN, text=PLAIN_LINE)
    await remark(acts, target=None, text=PLAIN_LINE)
    acts.rig.task._present_keys = [ANA, RYAN]
    await remark(acts, target=None, text=LIVE_LINE)
    acts.rig.task._present_keys = [STRANGER]
    await remark(acts, target=None, text=PLAIN_LINE)

    assert acts.windows()["who"] == {"item": 1, "known_present": 1, "look": 1,
                                     "none": 1}


def test_the_row_key_is_declared():
    assert social_rows.ADDRESSING_WHO_SOURCE in social_rows.ADDRESSING_ROW_KEYS


def test_health_with_no_gate_stack_says_none_for_who():
    from brain.app import _windows_health

    assert _windows_health(None)["who"] is None


# ================================================ (2) an overheard line of his


@pytest.mark.asyncio
async def test_his_overheard_line_with_his_face_in_view_is_labelled_Ryan_and_opens_nothing(
        store, monkeypatch, tmp_path):
    """The 17:27Z shape: the standing binding never set since boot (all his
    turns overheard), his face the one in view. The overheard row carries the
    epoch, the binder names it, the console's `label_for` reads Ryan, and the
    line stays overheard with no transition."""
    acts = Acts(store, monkeypatch, present=(RYAN,))
    feed = tmp_path / "faces.json"
    write_feed(feed, [face("450ed9", label="Ryan", status="known")])
    acts.rig.engine.face_binder = binder_mod.FaceSpeakerBinder(feed)

    assert await acts.rig.say("I wonder what's for dinner",
                              speaker_epoch=EPOCH) is Admission.DROPPED
    assert acts.rig.gateway.calls == 0
    assert acts.rig.transitions() == [], "a label opened a window"
    assert acts.state == social_rows.ADDRESSING_CLOSED

    (row,) = store.query("turns", where={"session_id": "reachy"})
    assert row["source"] == "overheard" and row["speaker"] == "speaker_1"
    assert row["speaker_epoch"] == EPOCH
    assert binder_mod.label_for(store, row["speaker"], row["speaker_epoch"],
                                row["turn_seq"]) == "Ryan"


@pytest.mark.asyncio
async def test_his_overheard_line_with_nobody_in_view_takes_the_standing_binding(
        store, tmp_path):
    """383's standing binding, applied on the overheard path: bound once by
    his face on a run, then nobody in view while the room holds him."""
    feed = tmp_path / "faces.json"
    write_feed(feed, [face("450ed9", label="Ryan", status="known")])
    engine = engine_for(store, feed)
    await engine.submit(Turn(text="hello", speaker="speaker_1", speaker_epoch=EPOCH,
                             via=binder_mod.VIA_VOICE))
    await engine.drain()

    room_saw(store, "Ryan", ago_s=60.0)
    write_feed(feed, [], ts=time.time())
    row_id = engine.overheard(Turn(text="the kettle", speaker="speaker_1",
                                   speaker_epoch=EPOCH, via=binder_mod.VIA_VOICE))

    (row,) = [r for r in store.query("turns", where={"session_id": "reachy"})
              if r["id"] == row_id]
    assert row["source"] == "overheard" and row["speaker_epoch"] == EPOCH
    assert binder_mod.label_for(store, "speaker_1", EPOCH, row["turn_seq"]) == "Ryan"
    bound = store.get("speaker_bindings", f"{EPOCH}:{row['turn_seq']}:speaker_1")
    assert bound["bound_by"] == binder_mod.RULE_STANDING_NOBODY
