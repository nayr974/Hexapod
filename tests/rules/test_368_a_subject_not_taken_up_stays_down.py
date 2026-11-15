"""BRIEF 368: a subject brought up and not taken up stays down.

`personality.md` 3.4 (the agenda: an item raised and not taken up), on Ryan's
report ("The robot still seems to bring up topics over and over again"). Built
on 369 (amendment 17:11Z): THE FAMILY IS 369's TOPIC KEY -- the curiosity row,
through its `merged_into` pointers -- for every origin that carries one.

* ONCE PER DAY PER FAMILY, not per wording;
* RAISED IN WORDS AND NOT TAKEN UP: down for 1, then 2, 4, 8 and 14 days;
* RAISED IN WORDS AND TAKEN UP (355's take-up of a spoken act, or 310's reply
  inside the window): down for 14 days, unless a new piece of work on the
  topic is named;
* RAISED BUT NEVER SPOKEN (a want-less glance his turn happened to follow) is
  not a take-up; nor is a raise met with silence;
* an obligation, and an origin with no topic key, keep their own identity;
* a pre-368 state loads and is keyed on first touch; no row is deleted;
* amendment 19:00Z: an IDEA's routing text after the pipe is not content.

Every stamp is DERIVED from `NOW` (local noon of the collection day), never a
date literal; `make test-clock` walks it.
"""

from __future__ import annotations

import datetime as _dt
import math
import time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop import deliver
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.social import last_bid, rows
from brain.social import perform as perform_mod
from brain.store import Store
from mind.common import iso, local_date

from mind import agenda, cooling, loom, residents, reverie, topics

TZ = "America/Vancouver"
DAY = 86400.0
SESSION = "reachy"
HIS = ("voice", "web")
QUESTION = ("Atlas Sound put out Octoberland, Bradford Cox's first single under "
            "that name in fifteen years, and it is not in his library.")


def _noon(at: float) -> float:
    """Local noon of `at`'s own day: a day boundary is then twelve hours away."""
    zone = ZoneInfo(TZ)
    day = _dt.datetime.fromtimestamp(at, zone).date()
    return _dt.datetime.combine(day, _dt.time(12, 0), tzinfo=zone).timestamp()


NOW = _noon(time.time())


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def _topic(store, *, at: float, question: str = QUESTION, arm: str = "loom-368a") -> str:
    """A live topic worked twice on two passes: raisable, as 369 builds one."""
    key = residents.arm_curiosity(
        store, now=at, faculty="loom", kind="loom", arm_id=arm, question=question,
        watch_terms=["atlas"], refractory_s=600.0, expires_in_s=120 * DAY)
    for n, text in enumerate(("Octoberland is three and a half minutes, on 4AD.",
                              "His first show in seven years was at Making Time.")):
        assert topics.note_work(store, key, text, kind=topics.KIND_DETAIL,
                                now=at + n, pass_id=f"p{n}") == topics.STATE_WORK
    return key


def _collect(store, at: float) -> dict[str, Any]:
    return agenda.collect(store, now=at, writers=[topics], tz=TZ, his_sources=HIS)


def _due(store, at: float) -> list[dict[str, Any]]:
    return agenda.due(agenda.load(store), now=at, moment=agenda.MOMENT_ATTENTIVE, tz=TZ)


def _ident(store, origin: str = topics.ORIGIN) -> str:
    return next(r["id"] for r in agenda.load(store)["items"] if r["origin"] == origin)


def _speak(store, ident: str, *, at: float) -> None:
    """THE RAISE IN WORDS: `perform`'s own mark, under its `spoke` gate."""
    assert perform_mod._mark_raised(store, {"agenda_id": ident, "origin": "x"},
                                    at=at, session_id=SESSION)


def _legacy_row(item: agenda.Item, *, at: float) -> dict[str, Any]:
    """An item row as a pre-368 build wrote it: no `family` field."""
    row = item.as_row(now=at)
    row.pop(agenda.FAMILY_FIELD, None)
    return row


def _family(store, key: str) -> dict[str, Any]:
    return agenda.family_row(agenda.load(store), key)


def _ledger(store, event: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": "social"},
                                          order="id asc")
            if (r.get("json") or {}).get("event") == event]


# ---------------------------------------------- (1) the family is the topic


def test_two_WRITERS_on_one_topic_share_a_family_and_the_second_is_not_due_the_next_day(store):
    """A pre-368 loom item and 369's topic item on ONE curiosity: one family.
    The loom wording is raised in words and met with silence; the topic's item
    -- another ident, another writer -- is not due six hours on, because its
    family is cooling (BRIEF 486: pressure halving every 12 h; was one day).
    Before 368 it was due."""
    key = _topic(store, at=NOW - 600.0)
    state = agenda.load(store)
    legacy = agenda.Item(subject=key, origin="loom", store_key=key,
                         best_moment=agenda.MOMENT_ATTENTIVE,
                         topic_key=cooling.topic_key("a different wording of it"))
    state["items"].append(_legacy_row(legacy, at=NOW - 600.0))
    agenda.save(store, state)
    _collect(store, NOW - 300.0)
    rows_now = {r["origin"]: r for r in agenda.load(store)["items"]}
    assert rows_now["loom"][agenda.FAMILY_FIELD] == key
    assert rows_now[topics.ORIGIN][agenda.FAMILY_FIELD] == key
    _speak(store, legacy.ident(), at=NOW)
    _collect(store, NOW + 400.0)                     # the window closed: silence
    later = NOW + 6 * 3600.0
    assert [r["origin"] for r in _due(store, later)] == []
    assert _family(store, key)["step"] == 1
    #: BRIEF 486: and past the step's half-life it is due again
    assert [r["origin"] for r in _due(store, NOW + 13 * 3600.0)] == [topics.ORIGIN]


def test_an_INNER_LIFE_item_and_a_REVERIE_item_on_one_curiosity_share_it_through_merged_into(store):
    """Two writers, and a duplicate row merged into the topic: one family."""
    key = _topic(store, at=NOW)
    dup = residents.arm_curiosity(
        store, now=NOW, faculty="reverie", kind="reverie", arm_id="reverie-368b",
        question="Octoberland by Atlas Sound, a single he does not have.",
        watch_terms=["octoberland"], refractory_s=600.0, expires_in_s=DAY)
    raw = residents._raw(store, dup)
    raw[topics.MERGED_INTO_FIELD] = key
    residents._write(store, dup, raw)
    state = agenda.load(store)
    for origin, ref in (("inner_life", key), ("reverie", dup)):
        state["items"].append(_legacy_row(agenda.Item(
            subject=f"{origin} {ref}", origin=origin, store_key=ref), at=NOW))
    assert agenda.stamp_families(store, state) == 2
    assert {r["origin"]: r[agenda.FAMILY_FIELD] for r in state["items"]} == {
        "inner_life": key, "reverie": key}


def test_an_ORIGIN_with_no_topic_key_keeps_its_own_identity_and_an_OBLIGATION_is_exempt(store):
    """THE STATED RULE: intention, relief, deliberation, a make goal's offer --
    no curiosity, no family, their per-item mark as before. A must-by on the
    topic's own key is exempt: due while its family cools."""
    key = _topic(store, at=NOW - 600.0)
    _collect(store, NOW - 300.0)
    for origin in ("intention", "relief", "deliberation", "goal", "becoming"):
        assert agenda.family_for(store, agenda.Item(subject="tap", origin=origin)) == ""
    promise = agenda.Item(subject="tell him about the single", origin="intention",
                          store_key=key, best_moment=agenda.MOMENT_ATTENTIVE,
                          must_by=NOW + 30 * DAY)
    assert agenda.family_for(store, promise) == ""
    state = agenda.load(store)
    agenda.add(state, promise, now=NOW - 200.0)
    agenda.save(store, state)
    _speak(store, _ident(store), at=NOW)
    _collect(store, NOW + 400.0)
    due = [r["origin"] for r in _due(store, NOW + 2 * 3600.0)]
    assert due == ["intention"], due


# ------------------------------------------------- (2) the cooling steps


def test_NOT_TAKEN_UP_cools_1_2_4_8_then_14_and_14_days_on_a_driven_clock(store):
    """BRIEF 486: each step is pressure (`COOL_WEIGHTS`, doubling as the days
    did) halving every `FAMILY_HL_S`; `until` is when a plain want clears."""
    key = _topic(store, at=NOW - 600.0)
    _collect(store, NOW - 300.0)
    at = NOW
    for step, weight in enumerate((*agenda.COOL_WEIGHTS, agenda.COOL_WEIGHTS[-1]), start=1):
        _collect(store, at - 60.0)
        assert [r["origin"] for r in _due(store, at)] == [topics.ORIGIN], (step, weight)
        _speak(store, _ident(store), at=at)
        _collect(store, at + 400.0)
        fam = _family(store, key)
        assert (fam["step"], fam["state"]) == (step, "cooling"), fam
        clears = at + agenda.FAMILY_HL_S * math.log2(weight)
        assert fam["until"] == pytest.approx(clears, abs=0.01)
        _collect(store, clears - 120.0)
        assert _due(store, clears - 60.0) == [], (step, weight)
        #: half a half-life more: the item's own raise pressure (485) and 310's
        #: cooled want have both let it through by then
        at = clears + agenda.FAMILY_HL_S / 2
    #: ONE ROW A DAY for the suppressed item, never one per collect.
    cooled = [r for r in _ledger(store, cooling.EVENT_COOLED) if r.get("family") == key]
    assert len(cooled) == len({local_date(r["at"], TZ) for r in cooled}) >= 6
    assert all(r["suppressed"] >= 1 and r["until"] for r in cooled)


# ----------------------------------------------------- (3) taken up


def _spoken_act(store, ident: str, *, at: float, rung: int) -> None:
    act = {"delivered": True, "want": "the Atlas Sound single", "rung": rung,
           "ts": iso(at), "kind": "remark", "who": "id:Ryan", "origin": "topic"}
    assert last_bid.record(store, act, at=at, agenda_id=ident, said="Atlas Sound")


def _his_turn(store, run_id: str) -> None:
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "oh, nice",
                           "source": "voice", "run_id": run_id},
                 writer="brain.turn.engine")


def test_a_SPOKEN_raise_he_ANSWERED_is_taken_up_for_14_days_and_NEW_WORK_reopens_it(store):
    """355's take-up of a spoken act, on the family. Stamps are the store's own
    turn stamps, so `at` is the wall clock here, and every later instant is
    derived from it."""
    at = time.time() - 30.0
    key = _topic(store, at=at - 600.0)
    _collect(store, at - 300.0)
    ident = _ident(store)
    _speak(store, ident, at=at)
    _spoken_act(store, ident, at=at, rung=rows.RUNG_WORDS)
    _his_turn(store, "r-368-up")
    assert last_bid.take_up_run(store, "r-368-up", session_id=SESSION)
    fam = _family(store, key)
    assert (fam["state"], fam["step"]) == ("taken_up", 0), fam
    _collect(store, at + 400.0)                 # 310's reply reading agrees
    assert _family(store, key)["state"] == "taken_up"
    #: BRIEF 486: the take-up is pressure (`TAKEN_UP_W`), held two days on
    _collect(store, at + 2 * DAY)
    assert _due(store, at + 2 * DAY + 60.0) == []
    #: A NEW PIECE OF WORK, NAMED: due again, and the row says which piece.
    assert topics.note_work(store, key, "A second single, Lantern, is due in March.",
                            kind=topics.KIND_DETAIL, now=at + 2 * DAY + 120.0,
                            pass_id="p-new") == topics.STATE_WORK
    _collect(store, at + 2 * DAY + 180.0)
    fam = _family(store, key)
    assert fam["state"] == "reopened" and fam["reopened_by"]["pass"] == "p-new", fam
    assert [r["origin"] for r in _due(store, at + 2 * DAY + 240.0)] == [topics.ORIGIN]
    assert [r["family"] for r in _ledger(store, agenda.EVENT_REOPENED)] == [key]


def test_TAKEN_UP_without_new_work_is_due_again_only_after_14_days(store):
    at = time.time() - 30.0
    key = _topic(store, at=at - 600.0)
    _collect(store, at - 300.0)
    ident = _ident(store)
    _speak(store, ident, at=at)
    _spoken_act(store, ident, at=at, rung=rows.RUNG_OPEN)
    _his_turn(store, "r-368-14")
    assert last_bid.take_up_run(store, "r-368-14", session_id=SESSION)
    #: BRIEF 486: until the take-up's pressure clears a plain want (was 14 d)
    clears = _family(store, key)["until"]
    assert clears - at < 3 * DAY
    _collect(store, clears - 120.0)
    assert _due(store, clears - 60.0) == []
    _collect(store, clears + 60.0)
    assert [r["origin"] for r in _due(store, clears + 120.0)] == [topics.ORIGIN]
    assert _family(store, key)["state"] == "taken_up"


def test_a_raise_NEVER_SPOKEN_is_not_taken_up_though_his_turn_fell_in_its_window(store):
    """A want-less glance (rung 0) his turn happened to follow: 355 clears its
    line and spends its day, and the FAMILY IS NOT TAKEN UP -- tomorrow it is
    due, not in fourteen days."""
    at = time.time() - 30.0
    key = _topic(store, at=at - 600.0)
    _collect(store, at - 300.0)
    ident = _ident(store)
    _spoken_act(store, ident, at=at, rung=rows.RUNG_GLANCE)
    _his_turn(store, "r-368-glance")
    assert last_bid.take_up_run(store, "r-368-glance", session_id=SESSION)
    fam = _family(store, key)
    assert fam.get("state") != "taken_up" and fam.get("taken_up_ts") is None, fam
    assert fam["day"] == local_date(time.time(), TZ)
    _collect(store, at + DAY + 60.0)
    assert [r["origin"] for r in _due(store, at + DAY + 120.0)] == [topics.ORIGIN]


def test_a_SPOKEN_raise_met_with_SILENCE_is_not_taken_up(store):
    key = _topic(store, at=NOW - 600.0)
    _collect(store, NOW - 300.0)
    _speak(store, _ident(store), at=NOW)
    _collect(store, NOW + 400.0)
    fam = _family(store, key)
    assert fam["state"] == "cooling" and fam.get("taken_up_ts") is None, fam
    assert [r["family"] for r in _ledger(store, agenda.EVENT_STEPPED)] == [key]


# ------------------------------------------------ (4) existing state, /health


def test_a_PRE_368_state_loads_and_is_keyed_on_first_touch_and_no_row_is_deleted(store):
    key = _topic(store, at=NOW - 600.0)
    item = agenda.Item(subject=key, origin="loom", store_key=key,
                       best_moment=agenda.MOMENT_ATTENTIVE)
    other = agenda.Item(subject="the kettle", origin="becoming")
    old = {"version": 1, "items": [_legacy_row(item, at=NOW - 600.0),
                                   _legacy_row(other, at=NOW - 600.0)],
           "raised": {other.ident(): local_date(NOW - DAY, TZ)},
           cooling.STATE_KEY: {}, cooling.PENDING_KEY: []}
    store.set("state", agenda.STATE, {"json": old}, writer=agenda.WRITER)
    loaded = agenda.load(store)
    assert loaded[agenda.FAMILIES_KEY] == {}
    assert all(agenda.FAMILY_FIELD not in r for r in loaded["items"])
    _collect(store, NOW - 300.0)
    after = {r["id"]: r for r in agenda.load(store)["items"]}
    assert {item.ident(), other.ident()} <= set(after)
    assert after[item.ident()][agenda.FAMILY_FIELD] == key
    assert after[other.ident()][agenda.FAMILY_FIELD] == ""


def test_HEALTH_lists_the_families_held_down_with_step_and_next_eligible_time(store):
    key = _topic(store, at=NOW - 600.0)
    _collect(store, NOW - 300.0)
    _speak(store, _ident(store), at=NOW)
    _collect(store, NOW + 400.0)
    later = NOW + 6 * 3600.0                        # BRIEF 486: inside the half-life
    got = agenda.health(store, now=later, tz=TZ)
    assert set(got) == set(agenda.HEALTH_KEYS)
    assert got["families"] == [{"family": key, "state": "cooling", "step": 1,
                                "until": iso(NOW + agenda.FAMILY_HL_S)}], got
    mind = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, tz=TZ), clock=lambda: later)
    assert mind.health()["agenda"] == got


# ------------------------------------- (5) the passes are shown what was raised


def test_LOOM_REVERIE_and_the_INNER_LIFE_are_shown_what_was_raised_and_whether_taken_up(store):
    """Amendment 17:03Z, the part 369 did not build: each pass's prompt carries
    the families raised in words in the last 14 days, marked."""
    key = _topic(store, at=NOW - 600.0)
    _collect(store, NOW - 300.0)
    _speak(store, _ident(store), at=NOW)
    _collect(store, NOW + 400.0)
    block = agenda.raised_block(store, now=NOW + 3600.0)
    assert block.startswith(agenda.RAISED_HEAD)
    assert "- already raised, not taken up: Atlas Sound put out Octoberland" in block
    for n in range(4):
        residents.admit_moment(store, f"he played a record, side {n}",
                               now=NOW + 3000.0 + n, source="felt_unnamed")
    for spec in (loom.LOOM, reverie.REVERIE):
        pass_ = loom.prepare(store, NOW + 3600.0, spec)
        assert pass_ is not None and pass_.user.endswith(block), spec.name
    life = il.InnerLife.__new__(il.InnerLife)
    life.store = store
    life.now = lambda: NOW + 3600.0
    assert life._raised_block() == block
    assert agenda.raised_block(store, now=NOW + 15 * DAY) == ""
    del key


# ------------------------------------ (6) amendment 19:00Z: routing is not content


def test_an_IDEAs_ROUTING_TEXT_is_not_content_the_same_thought_twice_is_ONE_piece_of_work(store):
    """The same thought with two routing hints after the pipe. Before 368 each
    hint's words counted as new content, so the second line was a second piece
    of work and the topic was raisable on routing alone."""
    key = residents.arm_curiosity(
        store, now=NOW, faculty="loom", kind="loom", arm_id="loom-368r",
        question="Atlas Sound has a new single out", watch_terms=["atlas"],
        refractory_s=600.0, expires_in_s=DAY)
    thought = "Atlas Sound's Octoberland single, Bradford Cox's first in fifteen years"
    for n, routing in enumerate((
            "next time Ryan is in the room and not mid-call, say it flat in one line",
            "when he has the headphones off, is loose tonight and not deep in a task, "
            "lead with asking whether he knows it")):
        _r, effects, _p, _t = deliver.parse_output(f"IDEA {thought} | {routing}",
                                                   effect_re=deliver.INNER_LIFE_RE)
        il.apply_effects(store, effects, now=NOW + n * 3600.0)
    row = residents._raw(store, key)
    assert topics.work_count(row) == 1, row.get(topics.WORK_FIELD)
    assert row.get(topics.REDERIVED_FIELD) == 1 and row.get(topics.JOINED_FIELD) == 2
    assert not topics.raisable(row)
