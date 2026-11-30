"""BRIEF 693c (re-scoped by planning): a correction finishes its own turn under the mute.

Ryan's words: "mute usually means there's someone else and the robot can't
handle a multi-person conversation… not understanding there are people that
may be talking to each-other and not it". So the mute damps what the robot
STARTS. A CORRECTION of the reply it has just spoken starts nothing: it
finishes the turn that reply began.

THE LIVE SHAPE (gx10-1, 11-29 23:42:09Z, run r3405532901e8): a correction
(value 11) was offered after a 16.6 s reply and refused at the decider under
the mic's mute damper (10). That left a drive of 1 against rung 4's floor of
5, so it was refused on cost.

THE RULE (`moment.Gate.price`, `corrects_its_own_reply`): an afterthought
CORRECTION offered on the reply's OWN exchange (`afterthought.
of_its_own_exchange`: its reply is still the latest exchange) does not take
the mute and post-unmute arms of the dampers. An addition, a question, an
undone act, a correction left over from an OLDER exchange, and every other
want keep them. The decision row (`mute_exempt`) and the chat log's
afterthought line both say why.

No sleep, no model, temp-file stores only.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.console import asides
from brain.social import moment, rows
from brain.store import Store
from brain.turn import afterthought as at_mod

from mind import agenda
from tests.rules import test_social_initiate as si
from tests.rules.test_646_after_a_reply_it_may_add_one_thing import Hold, Wall

ORIGIN = agenda.AFTERTHOUGHT_ORIGIN
MUTE = ("state", "mute")
SESSION = "reachy"
REPLY_RUN = "r3405532901e8"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-693c.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _clean():
    names = ("_KINDS", "_REPLY", "_SPOKEN", "_BEARS", "_OFFER_RUN")
    tables = [getattr(at_mod, name, {}) for name in names]
    for table in tables:
        table.clear()
    latest = getattr(at_mod, "_LATEST_RUN", None)
    if isinstance(latest, list):
        latest[:] = [""]
    yield
    for table in tables:
        table.clear()
    if isinstance(latest, list):
        latest[:] = [""]


def _decide(store: Any, *, why: str, value: float | None = None, muted: bool = True,
            latest: str = REPLY_RUN, unmuted: bool = False):
    """One decider tick on one afterthought offer, on the reply `REPLY_RUN`,
    with `latest` the newest exchange's reply."""
    now = [1000.0]
    _m, _g, task = si.build(store, now=now, answerer=si._Answerer())
    item = agenda.Item(subject=f"the {why}", origin=ORIGIN,
                       value_asked=at_mod.VALUE_BY_KIND[why] if value is None else value,
                       why=why, event_id=REPLY_RUN,
                       event_text="The creature is an octopus otter, warm-blooded.",
                       topic_key=at_mod.topic_key())
    agenda.offer(store, item, now=si.BASE_WALL)
    at_mod._KINDS[item.ident()] = why
    at_mod._REPLY[item.ident()] = (16.55, at_mod.reply_cost(why, 16.55))
    at_mod._OFFER_RUN[item.ident()] = REPLY_RUN
    at_mod._LATEST_RUN[:] = [latest]
    if muted:
        store.set(*MUTE, {"json": True}, writer="brain.body.mute")
    if unmuted:
        store.set(*MUTE, {"json": False}, writer="brain.body.mute")
    si.scene_row(store, speaking=False)
    si.an_opening(store, kind=rows.OPENING_NOTICED)
    out = task.tick() or {}
    found = [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE},
                                            order="id")
             if r["json"].get("event") == rows.AFTERTHOUGHT_DECISION]
    acted = [d for d in (out.get("decisions") or []) if d.get("agenda_id") == item.ident()]
    return acted, found, item.ident()


def test_the_2342_shape_a_correction_under_the_mute_is_afforded(store):
    """Red on 4520693c6: refused on cost, 11 - 10 = 1 against a floor of 5."""
    acted, found, ident = _decide(store, why="correction")
    assert acted, found
    (row,) = found
    assert row["agenda_id"] == ident and row["act"] is True, row
    assert row["floor"] == 5.0 and row["value"] == 11.0, row
    assert row["dampers"] == 0.0 and row["damper_why"] != "muted", row
    assert row["mute_exempt"] == moment.MUTE_EXEMPT_WHY, row


def test_an_addition_of_the_same_value_under_the_mute_is_still_refused(store):
    acted, found, _ident = _decide(store, why="addition", value=11.0)
    assert not acted
    (row,) = found
    assert row["act"] is False and row["damper_why"] == "muted", row
    assert row["dampers"] == pytest.approx(moment.POST_UNMUTE_DAMPER), row
    assert not row.get("mute_exempt"), row


def test_a_correction_on_an_older_exchange_keeps_the_damper(store):
    """Its reply is no longer the latest exchange: it would START a turn."""
    acted, found, _ident = _decide(store, why="correction", latest="r-a-newer-reply")
    assert not acted
    (row,) = found
    assert row["act"] is False and row["damper_why"] == "muted", row
    assert not row.get("mute_exempt"), row


def test_a_correction_with_no_mute_carries_no_exemption(store):
    acted, found, _ident = _decide(store, why="correction", muted=False)
    assert acted
    assert not found[0].get("mute_exempt"), found[0]


def test_a_correction_just_after_the_unmute_is_exempt_from_that_damper_too(store):
    acted, found, _ident = _decide(store, why="correction", muted=False, unmuted=True)
    assert acted, found
    assert found[0]["damper_why"] != "post_unmute", found[0]
    assert found[0]["mute_exempt"] == moment.MUTE_EXEMPT_WHY


def test_an_addition_just_after_the_unmute_keeps_that_damper(store):
    acted, found, _ident = _decide(store, why="addition", value=11.0, muted=False,
                                   unmuted=True)
    assert not acted
    assert found[0]["damper_why"] == "post_unmute", found[0]


@pytest.mark.asyncio
async def test_the_offer_is_of_its_own_exchange_until_the_next_reply(store):
    """The registry the rule reads is kept by the faculty itself: the offer
    names its reply, and the next FINAL reply moves the latest exchange on."""
    hold = Hold(speaking=False)

    class Check:
        async def complete_json(self, req):
            return {"kind": "correction", "gist": "It is an octopus otter, warm-blooded.",
                    "agenda_item": False, "tool": "", "bears_on": "Made of wood, then."}

    after = at_mod.Afterthought(store, Check(), None, hold=lambda: hold,
                                in_view=lambda _w: True, now=Wall(), session_id=SESSION,
                                spoken_s=lambda _run: 16.55)
    assert after.exchange(heard="It's an octopus otter.", said="Made of wood, then.",
                          who="id:Ryan", run_id=REPLY_RUN, session_id=SESSION, final=True)
    await after.drain()
    assert after.last and after.last["outcome"] == "offered", after.last
    (offer,) = after.offers
    assert at_mod.of_its_own_exchange(offer.ident)
    after.exchange(heard="And another thing.", said="Go on.", who="id:Ryan",
                   run_id="r-next", session_id=SESSION, final=True)
    assert not at_mod.of_its_own_exchange(offer.ident)
    await after.drain()


def test_the_chat_logs_afterthought_line_says_why():
    line = asides.afterthought_line(
        {"kind": "correction", "outcome": "offered", "mute_exempt": moment.MUTE_EXEMPT_WHY},
        "said")
    assert line.endswith(moment.MUTE_EXEMPT_WHY), line
    assert "mute" not in (asides.afterthought_line(
        {"kind": "addition", "outcome": "offered"}, "said") or "")


def test_the_chat_log_entry_reads_the_decision_rows_reason(store):
    ident = "afterthought:-:the creature is an octopus otter"
    store.append("turns", {"session_id": SESSION, "role": "assistant", "run_id": REPLY_RUN,
                           "text": "Made of wood, then.", "speech_outcome": "spoken"},
                 writer="test")
    store.append("ledger", {"source": rows.SOURCE, "json": {
        "event": rows.AFTERTHOUGHT_DECISION, "agenda_id": ident, "kind": "correction",
        "act": True, "mute_exempt": moment.MUTE_EXEMPT_WHY}}, writer="test")
    store.append("ledger", {"source": at_mod.LEDGER_SOURCE, "json": {
        "event": at_mod.LEDGER_EVENT, "run_id": REPLY_RUN, "session_id": SESSION,
        "kind": "correction", "outcome": "offered", "agenda_id": ident}}, writer="test")
    (check,) = [r for r in store.query("ledger", where={"source": at_mod.LEDGER_SOURCE},
                                       order="id")
                if r["json"].get("event") == at_mod.LEDGER_EVENT]
    entry = asides.afterthought_entry(store, check)
    assert entry is not None and entry["line"].endswith(moment.MUTE_EXEMPT_WHY), entry
