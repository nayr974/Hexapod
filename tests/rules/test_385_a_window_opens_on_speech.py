"""BRIEF 385: a window opens on speech, not on a glance. 3.2 and 2.3.

The evening read of 2026-11-07 (gx10-1, origin 6b58acbc): 26 of the 33 flag
windows since 17:20:53Z were PHANTOMS -- `social.addressing` closed -> opening
by `remark` with chars 0, 95 s each, opened by a `social.initiate` decided 1
whose act said nothing: eight at a glance, some with no act at all, one on an
empty room. The cause is one line's position: `MomentTask._note_spoke` ran
BEFORE `perform`, on the DECISION's rung, so a refused rung-4 decision, a
remark whose reply came back as a glance (`instead` to rung 2, `overlong` to
rung 0), a `stay_silent` and a mull each opened a window. 378's flag logic
then acted on them, and its hold re-armed about once a second (167 arms to 25
releases), some arms with the flag closed (`left_s` 814).

So: a remark window opens only on delivered words to a room with somebody in
it; the hold arms once per window and releases once at its close, never with
the flag closed; `/health.social.windows` counts what opened them.

Every arm below was run against origin/main 3a20c14b before the change and
failed there. The decision path is driven through `MomentTask._perform`, the
production caller, with `perform` replaced by what it returns for each case
(its own return shape, `perform.py`). The store is never named `hexapod.db`.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from brain.body.gaze_policy import Follow
from brain.body.gaze_relay import GazeRelay
from brain.body.hub import Hub
from brain.social import perform as perform_mod
from brain.social import rows as social_rows
from brain.store import Store

from brain import row_keys
from tests.rules.test_359_a_glance_waits_only_for_the_one_it_was_aimed_at import (
    Rig as AddressingRig,
)
from tests.rules.test_social_conversation_hold import KEY, LABEL
from tests.rules.test_social_conversation_hold import Rig as HoldRig
from tests.rules.test_social_focus_raise import (  # noqa: F401 - the fixtures
    _singletons,
    roster_entry,
    run_row,
    write_room,
)

WHO = "id:Ryan"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-385.db") as handle:
        yield handle


# ====================================================== (1) what opens a window


class Acts:
    """359's addressing rig with the act driven through `MomentTask._perform`."""

    def __init__(self, store, monkeypatch, *, present=(WHO,)) -> None:
        self.rig = AddressingRig(store)
        task = self.rig.task
        task.performed = 0
        task._store = store
        task._engine = task._answerer = task._decider = task._muller = None
        task._speech = lambda: True
        task._hold = task._tts_ok = None
        task._in_conversation = False
        task._present_keys = list(present)
        task._moment = SimpleNamespace(rest_factor=lambda: 1.0, asleep=lambda: False,
                                       quiet=lambda: False,
                                       openness="", _wall=lambda: 0.0)
        self.result: dict = {}
        self.seen: list[str] = []

        async def fake_perform(decision, **_kw):
            #: What the gate's state was while `perform` ran: the window must
            #: not be open before a word exists.
            self.seen.append(self.rig.stack.addressing.state)
            return dict(self.result)

        monkeypatch.setattr(perform_mod, "perform", fake_perform)

    async def act(self, *, rung: int, act: bool = True, result: dict) -> None:
        self.result = result
        await self.rig.task._perform({"target": WHO, "rung": rung, "act": act,
                                      "why": "act" if act else "cost"})

    @property
    def state(self) -> str:
        return self.rig.stack.addressing.state

    def flag(self):
        return self.rig.stack.conversation_open()

    def windows(self) -> dict:
        return self.rig.stack.windows_health()


def _words(text: str, *, reason: str = "") -> dict:
    """`perform`'s rung-4 return: `performed` is admitted with reason ""."""
    spoke = reason == ""
    return {"performed": spoke, "reason": reason, "rung": social_rows.RUNG_WORDS,
            "act": {"event": social_rows.ACT, "rung": social_rows.RUNG_WORDS,
                    "delivered": spoke, "parts": []},
            "words": {"admitted": True, "reason": reason,
                      "text": text if spoke else ""}}


def _glance(rung: int) -> dict:
    return {"performed": True, "reason": "", "rung": rung,
            "act": {"event": social_rows.ACT, "rung": rung, "delivered": True,
                    "parts": [social_rows.ACT_GLANCE]}}


def _assert_no_window(acts: Acts, none: str) -> None:
    """`none` is the constant's NAME, read after the behaviour is asserted, so
    the pre-385 red is the window and not a missing name."""
    assert acts.state == social_rows.ADDRESSING_CLOSED, "a window opened"
    assert acts.flag() is False, "the flag was raised"
    assert acts.rig.transitions() == []
    assert acts.windows()["none"][getattr(social_rows, none)] >= 1
    assert acts.windows()["opened"][social_rows.ADDRESSING_BY_REMARK] == 0


@pytest.mark.asyncio
async def test_A_RUNG_2_GLANCE_OPENS_NO_WINDOW_AND_RAISES_NO_FLAG(store, monkeypatch):
    """The eight glance windows: a remark decision whose reply came back
    `instead` as a rung-2 glance, and its `overlong` twin at rung 0. Red before
    385: the rung-4 decision opened `remark` before `perform` ran."""
    acts = Acts(store, monkeypatch)
    instead = _words("", reason="instead")
    instead["words"]["rung"] = social_rows.RUNG_COMPOSED
    await acts.act(rung=social_rows.RUNG_WORDS, result=instead)
    _assert_no_window(acts, "WINDOW_NONE_UNDELIVERED")

    await acts.act(rung=social_rows.RUNG_WORDS, result=_words("", reason="overlong"))
    #: and 359's own case, a rung-2 bid decided as one, still opens nothing.
    await acts.act(rung=social_rows.RUNG_COMPOSED, result=_glance(social_rows.RUNG_COMPOSED))
    _assert_no_window(acts, "WINDOW_NONE_BID")
    assert acts.windows()["none"][social_rows.WINDOW_NONE_UNDELIVERED] == 2
    assert acts.rig.stack.addressing_counts()["bid_no_window"] == 1


@pytest.mark.asyncio
async def test_A_DECIDED_BUT_UNDELIVERED_INITIATE_OPENS_NONE(store, monkeypatch):
    """`social.initiate` decided 1 with no act: a refused decision (`act`
    false still reaches `_perform`), speech off, a `stay_silent`, a submit
    refusal, and a mull. Red before 385: each opened `remark`, chars 0."""
    acts = Acts(store, monkeypatch)
    await acts.act(rung=social_rows.RUNG_WORDS, act=False,
                   result={"performed": False, "reason": "not_chosen",
                           "rung": social_rows.RUNG_WORDS})
    _assert_no_window(acts, "WINDOW_NONE_REFUSED")
    for reason in ("speech_off", "stay_silent", "speaking"):
        result = (_words("", reason=reason) if reason != "speech_off"
                  else {"performed": False, "reason": reason,
                        "rung": social_rows.RUNG_OPEN})
        await acts.act(rung=social_rows.RUNG_OPEN, result=result)
    _assert_no_window(acts, "WINDOW_NONE_UNDELIVERED")
    assert acts.windows()["none"][social_rows.WINDOW_NONE_UNDELIVERED] == 3
    await acts.act(rung=social_rows.RUNG_MULL,
                   result={"performed": True, "reason": "",
                           "rung": social_rows.RUNG_MULL, "pass": {}})
    _assert_no_window(acts, "WINDOW_NONE_WORDLESS")


@pytest.mark.asyncio
async def test_AN_EMPTY_ROOM_OPENS_NONE(store, monkeypatch):
    """W28, 02:53Z: a remark delivered to nobody. Red before 385."""
    acts = Acts(store, monkeypatch, present=())
    await acts.act(rung=social_rows.RUNG_WORDS, result=_words("Quiet in here."))
    _assert_no_window(acts, "WINDOW_NONE_EMPTY_ROOM")


@pytest.mark.asyncio
async def test_A_SPOKEN_REMARK_OPENS_ONE(store, monkeypatch):
    """Delivered words to a room with him in it open one `remark` window, and
    only once `perform` has returned. Red before 385: the window was open
    while `perform` ran, and `/health.social.windows` did not exist."""
    acts = Acts(store, monkeypatch)
    await acts.act(rung=social_rows.RUNG_WORDS, result=_words("Nice light today."))
    assert acts.seen == [social_rows.ADDRESSING_CLOSED], \
        "the window was open before a word existed"
    assert acts.state == social_rows.ADDRESSING_OPENING
    assert acts.rig.stack.addressing.opened_by == social_rows.ADDRESSING_BY_REMARK
    assert acts.flag() is True
    assert [t["reason"] for t in acts.rig.transitions()] == [
        social_rows.ADDRESSING_BY_REMARK]
    windows = acts.windows()
    assert windows["opened"][social_rows.ADDRESSING_BY_REMARK] == 1
    assert set(windows["opened"]) >= set(social_rows.WINDOW_OPENERS)
    assert set(windows["none"]) == set(social_rows.WINDOW_NONE_REASONS)
    assert sum(windows["none"].values()) == 0


# ======================================================== (2) the hold, per window


def _hold_rig(store, tmp_path, flag: dict, rows: list) -> HoldRig:
    write_room(store, roster=[roster_entry(key=KEY, identity=LABEL, attentive=False)])
    rig = HoldRig(store, tmp_path)
    rig.relay.conversation = lambda: flag["open"]
    rig.relay.ledger = rows.append
    return rig


def _edges(rows: list) -> list[str]:
    return [r[row_keys.GAZE_HOLD_EDGE] for r in rows
            if r.get("event") == row_keys.BODY_GAZE_HOLD_EVENT]


def test_ONE_ARM_AND_ONE_RELEASE_PER_WINDOW(store, tmp_path):
    """A window held through his level's decay past its own expiry, ticked once
    a second, is ONE arm; the close is ONE release; a second window is one more
    of each. Red before 385: once `hold_window_s(level)` lapsed every tick was
    a fresh arm (02:34:00-18Z, 14 arms)."""
    flag = {"open": True}
    rows: list = []
    rig = _hold_rig(store, tmp_path, flag, rows)
    run_row(rig.store, state="STREAMING")
    rig.tick()
    run_row(rig.store, state="FINAL")
    assert _edges(rows) == [row_keys.GAZE_HOLD_ARM]
    #: Past the level's own window (814 s from 1.0), the flag still open.
    rig.clock.advance(900.0)
    for _ in range(20):
        rig.tick()
        rig.clock.advance(1.0)
    assert _edges(rows) == [row_keys.GAZE_HOLD_ARM], _edges(rows)
    assert rig.relay.counters.hold_rearms >= 1
    assert rig.relay.conversant() == KEY
    assert rig.policy == Follow(who=KEY) or rig.relay.conversation_flag()

    flag["open"] = False
    for _ in range(5):
        rig.tick()
        rig.clock.advance(1.0)
    assert _edges(rows) == [row_keys.GAZE_HOLD_ARM, row_keys.GAZE_HOLD_RELEASE]

    flag["open"] = True
    run_row(rig.store, run_id="r2", state="STREAMING")
    rig.tick()
    rig.tick()
    assert _edges(rows) == [row_keys.GAZE_HOLD_ARM, row_keys.GAZE_HOLD_RELEASE,
                            row_keys.GAZE_HOLD_ARM]
    hold = [r for r in rows if r.get("event") == row_keys.BODY_GAZE_HOLD_EVENT]
    assert [r[row_keys.GAZE_HOLD_EPISODE] for r in hold] == [1, 1, 2]


def test_AN_ARM_WITH_THE_FLAG_CLOSED_IS_REFUSED(store, tmp_path):
    """His turn in flight (the scene not idle, `left_s` 814) and the flag
    CLOSED: no arm, no row, no hold. Red before 385 at both doors."""
    hub = Hub()
    hub.register("reachy", "robot")
    rows: list = []
    relay = GazeRelay(hub, session_id="reachy", path=tmp_path / "gaze.json",
                      clock=lambda: 1000.0, conversation=lambda: False,
                      ledger=rows.append)
    assert relay.hold_head(who=WHO, until=1814.0) is False
    assert relay.hold.who is None
    assert _edges(rows) == []
    assert relay.counters.hold_refused_closed == 1

    flag = {"open": False}
    rows2: list = []
    rig = _hold_rig(store, tmp_path, flag, rows2)
    run_row(rig.store, state="STREAMING")
    rig.tick()
    rig.tick()
    assert _edges(rows2) == []
    assert rig.relay.hold.who is None
    assert rig.task.hold_episodes == 0
