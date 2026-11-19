"""BRIEF 557c: a read whose argument is first known mid-tick is held ahead.

`personality.md` section 3 (the social layer). Since 557b the guard on
gx10-1 named three reads still made on the loop inside `serving()`, each said
once per site per boot (so each was a call no earlier tick had made, the
first time its argument came up):

1. `get state` <- `residents._raw` <- `note_for_key` <- `Gate._offer_words`
   <- `_subject_pressure` <- `price`: a curiosity's own row, under the key the
   candidate carries (`meta.store_key`);
2. `get state` <- `common.read_state` <- `receptivity._counts_for` <-
   `posterior` <- `_welcome_params` <- `price`: `mind.people`, read only when
   a priced person is a named one;
3. `query turns` <- `decide.first_utterance_in_window` <- `Answerer.
   _utterances` <- `_replied_in` <- `score` <- `tick`: his turns in a spoken
   act's reply window, read only when such a window closes.

THE CLASS: a read 557 left to 498's keep (`KEEP_TICKS`: a call a recent tick
made is taken ahead), so its first making is on the loop. Price and score
decide in the tick they read, so nothing here is deferred: each is HELD
AHEAD, by one of two means --

* a fixed call (2, 3, and `note_for_key`'s fixed rows) is held at
  construction: `hold_tick_reads`, `Answerer.__init__`;
* a call keyed by a member of a keyed table (1, and the person's `entities`
  row the price resolves) is answered from a held SCAN of the table that
  contains every such member (`ReadAhead.hold_scan`): the curiosity rows,
  every `person` entity.

THE CLASS TEST runs whole ticks with 498's keep switched off, so a call is
answered only if something HOLDS it: any new read of this class raises
`ReadOnTheLoop` there, on whichever tick first makes it.

DOUBLES ONLY: a real `Store` under tmp_path (never the live one), 490's read
spy. Every assertion is about the thread a read ran on, never a duration.
Every instant derives from a row this file seeds or the rig's own clock.
"""

from __future__ import annotations

import types
from typing import Any

import pytest
from brain.social import bid as bid_mod
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from brain.store import read_ahead as ra
from brain.store.read_ahead import ReadAhead
from mind.candidates import Candidate

from tests.contract.test_490_periodic_ticks_hold_no_loop import ReadSpy
from tests.rules.test_557_the_social_moment_reads_the_store_off_the_loop import (
    SESSION,
    WHO,
    _built,
    _his_turn,
    _parts,
    _plain_gate,
)

CURIOSITY_KEY = "curiosity.loom-557c"
STRANGER = "id:Mara"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-557c.db") as handle:
        yield handle


@pytest.fixture()
def drained():
    """The loop reads a tick provokes, kept out of the suite's autouse check
    (`tests/conftest.py`) so the arm can name them. Every arm asserts it empty."""
    ra.LOOP_READS.clear()
    yield ra.LOOP_READS
    ra.LOOP_READS.clear()


def _curiosity(store: Any) -> None:
    store.set("state", CURIOSITY_KEY, {"json": {
        "question": "why does the loom hum when it rains", "status": "open"}},
        writer="test")


def _person(store: Any, key: str, name: str, *, wins: float, losses: float) -> None:
    """A named person's `entities` row, and a `mind.people` record carrying
    an initiated posterior past `PER_PERSON_ROWS`, so the price reads both."""
    from mind import people, receptivity

    store.set("entities", key, {"kind": "person", "label": name}, writer="perception")
    got = store.get("state", people.STATE)
    state = dict((got or {}).get("json") or {"people": {}})
    rows_n = wins + losses
    state.setdefault("people", {})[people.slug(name)] = {"receptivity": {
        receptivity.KIND_INITIATED: {"wins": wins, "losses": losses, "rows": rows_n,
                                     "cells": {}}}}
    store.set("state", people.STATE, {"json": state}, writer=people.WRITER)
    assert receptivity.posterior(store, key, receptivity.KIND_INITIATED) != (
        receptivity.PRIOR_ALPHA, receptivity.PRIOR_BETA), "the posterior was not earned"


def _words(target: str | None, **meta: Any) -> Candidate:
    return Candidate(source="agenda", target=target, value=6.0,
                     lowest_rung=rows.RUNG_WORDS, why="intention",
                     meta={"origin": "intention", "agenda_id": "",
                           "subject": "the thing", **meta})


async def _priced(store: Any, wall: float, candidates: list[Candidate]):
    """`price` over the plain store, and inside a served tick of a task built
    as `app.py` builds it (on a worker thread, `_before_tick` before it)."""
    plain = _plain_gate(store, wall)
    want = [plain.price(c, episode="e1", present=[WHO]) for c in candidates]
    slow, ahead, moment, gate, now = await _parts(store, wall)
    task = await _built(lambda: moment_mod.MomentTask(ahead, moment, gate=gate,
                                                      clock=lambda: now[0]))
    slow.arm()
    got = await moment_mod.MomentTask._tick_read_ahead(types.SimpleNamespace(
        _store=ahead, _before_tick=task._before_tick, tick=lambda: [
            gate.price(c, episode="e1", present=[WHO]) for c in candidates]))
    return want, got, slow


def _same(got: list[dict[str, Any]], want: list[dict[str, Any]]) -> None:
    """Equal, and if not, the fields that differ."""
    assert got == want, [{k: (g.get(k), w.get(k)) for k in {*g, *w} if g.get(k) != w.get(k)}
                         for g, w in zip(got, want, strict=True)]


# --------------------------------------------- the three named stacks


@pytest.mark.asyncio
async def test_a_curiositys_note_is_read_off_the_loop_when_first_priced(
        store, drained) -> None:
    """Stack 1: `note_for_key` <- `_offer_words` <- `_subject_pressure` <-
    `price`, under the curiosity key the candidate carries. RED before 557c:
    `ReadOnTheLoop` (`get state curiosity.loom-557c`), swallowed by the
    offer's own `try` and caught in `LOOP_READS`."""
    from tests.rules.test_social_initiate import scene_row

    _his_turn(store, "what is that noise")
    store.append("turns", {"session_id": SESSION, "role": "assistant", "source": "voice",
                           "text": "the loom hums whenever it rains"}, writer="test")
    wall = _his_turn(store, "okay") + 5.0
    _curiosity(store)
    scene_row(store, who=WHO, wall=wall)
    want, got, slow = await _priced(store, wall, [_words(WHO, store_key=CURIOSITY_KEY)])
    #: Only the note carries the loom: the candidate's own subject does not.
    assert want[0]["subject_words"] and want[0]["subject_pressure"] > 0.0, (
        "the note's words never reached the price", want[0])
    _same(got, want)
    assert not drained, list(drained)
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


@pytest.mark.asyncio
async def test_a_named_persons_posterior_is_read_off_the_loop_when_first_priced(
        store, drained) -> None:
    """Stack 2: `common.read_state` <- `receptivity._counts_for` <-
    `posterior` <- `_welcome_params` <- `_welcome_for` <- `price`. RED before
    557c: `ReadOnTheLoop` (`get state mind.people`)."""
    from tests.rules.test_social_initiate import scene_row

    wall = _his_turn(store) + 30.0
    _person(store, WHO, "Ryan", wins=30.0, losses=2.0)
    scene_row(store, who=WHO, wall=wall)
    want, got, slow = await _priced(store, wall, [_words(WHO)])
    _same(got, want)
    assert not drained, list(drained)
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


@pytest.mark.asyncio
async def test_a_person_out_of_the_scene_is_resolved_off_the_loop(store, drained) -> None:
    """The same stack one read down: `people.record_key_for`'s `entities`
    query for a priced person the scene does not carry (557 held it for the
    scene's people only). RED before 557c: `ReadOnTheLoop` (`query
    entities`)."""
    from tests.rules.test_social_initiate import scene_row

    wall = _his_turn(store) + 30.0
    _person(store, STRANGER, "Mara", wins=2.0, losses=30.0)
    scene_row(store, who=WHO, wall=wall)
    want, got, slow = await _priced(store, wall, [_words(STRANGER)])
    _same(got, want)
    assert not drained, list(drained)
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


def _waiting(answerer: Any, *, from_ts: str, due: float) -> None:
    """A spoken act whose 10 s reply window opened at `from_ts` and is due."""
    act = {"ts": from_ts, "kind": "remark", "rung": rows.RUNG_WORDS, "who": WHO,
           "why": "intention", "origin": "intention"}
    answerer._pending.append(bid_mod._Waiting(
        deadline=due, act=act, posterior=rows.POSTERIOR_INITIATED,
        window_from=rows.OUTCOME_FROM_SPEECH_END, from_ts=from_ts,
        window_s=rows.SPOKEN_OUTCOME_WINDOW_S))


@pytest.mark.asyncio
async def test_a_spoken_acts_reply_window_is_read_off_the_loop(store, drained) -> None:
    """Stack 3: `decide.first_utterance_in_window` <- `Answerer._utterances`
    <- `_WindowRead` <- `_replied_in` <- `score` <- `tick`, the first time a
    spoken act's window closes. The row scored is the row a plain answerer
    scores (his reply inside the window: `verdict_by: reply`). RED before
    557c: `ReadOnTheLoop` (`query turns`)."""
    at = _his_turn(store, "oh, the one in the hallway")
    opened = moment_mod._iso(at - 2.0)
    wall = at + 20.0
    plain = bid_mod.Answerer(store, None, session_id=SESSION, clock=lambda: 50.0,
                             wall=lambda: wall)
    _waiting(plain, from_ts=opened, due=10.0)
    want = plain.score(attentive={})
    assert [r["verdict_by"] for r in want] == [rows.OUTCOME_BY_REPLY], want
    slow, ahead, moment, gate, now = await _parts(store, wall)
    answerer = await _built(lambda: bid_mod.Answerer(
        ahead, moment, session_id=SESSION, clock=lambda: 50.0, wall=lambda: wall))
    _waiting(answerer, from_ts=opened, due=10.0)
    slow.arm()
    got = await moment_mod.MomentTask._tick_read_ahead(types.SimpleNamespace(
        _store=ahead, _before_tick=lambda: None,
        tick=lambda: answerer.score(attentive={})))
    assert got == want
    assert not drained, list(drained)
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


@pytest.mark.asyncio
async def test_a_reaction_deferred_by_his_turn_is_noted_off_the_loop(store, drained) -> None:
    """Found by 557c's census, the same class: `common.read_state` <-
    `MomentTask._reactions_row` <- `_note_reactions_deferred` <- `_initiate`
    <- `tick`, reached only when his turn defers an immediate reaction. RED
    before 557c: `ReadOnTheLoop` (`get state mind.social.reactions`)."""
    from mind.common import write_state

    write_state(store, moment_mod.REACTIONS_STATE, {"deferred": ["agenda:a"], "done": []},
                writer="test")
    slow, ahead, moment, gate, now = await _parts(store, _his_turn(store))
    task = await _built(lambda: moment_mod.MomentTask(ahead, moment, gate=gate,
                                                      clock=lambda: now[0]))
    slow.arm()
    await moment_mod.MomentTask._tick_read_ahead(types.SimpleNamespace(
        _store=ahead, _before_tick=task._before_tick,
        tick=lambda: task._note_reactions_deferred(["agenda:a", "agenda:b"])))
    got = store.get("state", f"mind.{moment_mod.REACTIONS_STATE}")["json"]
    assert got["deferred"] == ["agenda:a", "agenda:b"], got
    assert not drained, list(drained)
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


# ------------------------------------------------ the scan's own arms


def test_a_scan_answers_its_member_exactly_and_nothing_else(store) -> None:
    """`ReadAhead.hold_scan`: a `get` of a key under a held prefix scan, and
    a keyed `query` whose other filters are the scan's, are answered from the
    scan's rows -- the row a live read returns, None or [] for a key with no
    row -- and a read the scan does not contain is not."""
    _curiosity(store)
    store.set("entities", WHO, {"kind": "person", "label": "Ryan"}, writer="perception")
    store.set("entities", "obj:kettle", {"kind": "object", "label": "kettle"},
              writer="perception")
    ahead = ReadAhead(store)
    ahead.hold_scan("c", "state", where={"key": {"like": "curiosity.%"}}, order="key")
    ahead.hold_scan("p", "entities", where={"kind": "person"})
    ahead.prefetch()
    person = {"where": {"key": WHO, "kind": "person"}, "limit": 1}
    with ahead.serving():
        assert ahead.get("state", CURIOSITY_KEY) == store.get("state", CURIOSITY_KEY)
        assert ahead.get("state", "curiosity.none") is None
        assert ahead.query("entities", **person) == store.query("entities", **person)
        assert ahead.query("entities", where={"key": "id:nobody", "kind": "person"},
                           limit=1) == []
        assert ahead.query("entities", where={"key": WHO, "kind": "person"},
                           limit=0) == store.query("entities", where={
                               "key": WHO, "kind": "person"}, limit=0) == []
        assert ahead.query("entities", where={"key": "obj:kettle", "kind": "person"},
                           limit=1) == []
    assert ahead.scanned == 6 and ahead.live == 0, ahead.describe()
    with ahead.serving():
        #: Not the scan's: another prefix, another filter, an order.
        ahead.get("state", "mind.mood")
        ahead.query("entities", where={"key": "obj:kettle", "kind": "object"}, limit=1)
        ahead.query("entities", where={"key": WHO, "kind": "person"}, order="key", limit=1)
    assert ahead.scanned == 6 and ahead.live == 3, ahead.describe()


def test_a_scan_does_not_answer_a_key_the_tick_itself_wrote(store) -> None:
    """The tick's own `set` of a member is read as 557 reads it (the row its
    write left), never the scan's copy taken before the write."""
    _curiosity(store)
    ahead = ReadAhead(store)
    ahead.hold_scan("c", "state", where={"key": {"like": "curiosity.%"}}, order="key")
    ahead.prefetch()
    with ahead.serving():
        ahead.set("state", CURIOSITY_KEY, {"json": {"question": "moved"}}, writer="test")
        assert ahead.get("state", CURIOSITY_KEY)["json"] == {"question": "moved"}
    assert ahead.scanned == 0, ahead.describe()


# ------------------------------------------------- the class test


class _Declining(bid_mod.Answerer):
    """The REAL answerer (its session the bench's: its scoring and its reply
    window are production's), declining every opening as the suite's double
    does, so the opening's candidates reach the gate's price."""

    def answer(self, opening: dict[str, Any], **_kw: Any) -> None:
        return None

    def scene_glance(self, arming: Any, **_kw: Any) -> None:
        return None

    def music_start(self, scrobble: Any, **_kw: Any) -> None:
        return None


async def _whole_rig(store: Any):
    """`app.py`'s parts over one read-ahead: the moment, the gate, the
    answerer and the task, built on a worker."""
    from tests.rules import test_social_initiate as si

    now = [1000.0]
    base = _his_turn(store, "the loom hums when it rains")

    def wall() -> float:
        return base + now[0] - 1000.0

    slow = ReadSpy(store, armed=True)
    ahead = ReadAhead(slow)

    def build():
        moment = moment_mod.Moment(ahead, rest=si._Rest(0.0), clock=lambda: now[0],
                                   wall=wall)
        gate = moment_mod.Gate(ahead, moment, clock=lambda: now[0], wall=wall, rng=None)
        answerer = _Declining(ahead, moment, session_id=SESSION,
                              clock=lambda: now[0], wall=wall)
        task = moment_mod.MomentTask(ahead, moment, answerer=answerer, gate=gate,
                                     clock=lambda: now[0])
        return task, answerer

    task, answerer = await _built(build)
    return si, slow, ahead, task, answerer, now, wall


@pytest.mark.asyncio
async def test_with_the_keep_off_every_tick_reads_only_what_is_held(
        store, drained, monkeypatch) -> None:
    """THE CLASS: 498's keep switched off, so a call is answered only when a
    hold or a held scan names it, as on the first tick after boot. Whole
    ticks over a named person in the scene and one out of it, a curiosity
    and two intentions on the agenda (one carrying the curiosity's key to
    the price), an opening each tick, and a spoken act's reply window closing:
    no tick reads on the loop. A new read whose call is only known mid-tick
    raises here (`ReadOnTheLoop`, in `LOOP_READS`) on the tick that first
    makes it. RED before 557c: the three stacks above, and `entities`."""
    from mind import agenda

    monkeypatch.setattr(ReadAhead, "_keep", lambda self, made: None)
    si, slow, ahead, task, answerer, now, wall = await _whole_rig(store)
    _curiosity(store)
    _person(store, WHO, "Ryan", wins=30.0, losses=2.0)
    _person(store, STRANGER, "Mara", wins=2.0, losses=30.0)
    si.an_agenda_intention(store, wall=wall())
    state = agenda.load(store)
    agenda.add(state, agenda.Item(subject="the thing", origin="intention", target=WHO,
                                  store_key=CURIOSITY_KEY), now=wall())
    agenda.save(store, state)
    si.scene_row(store, wall=wall())
    store.append("turns", {"session_id": SESSION, "role": "assistant", "source": "voice",
                           "text": "the loom hums whenever it rains"}, writer="test")
    for n in range(4):
        si.an_opening(store, wall=wall())
        if n == 2:
            reply = _his_turn(store, "oh, the one in the hallway")
            _waiting(answerer, from_ts=moment_mod._iso(reply - 2.0), due=now[0] - 1.0)
        slow.arm()
        await task._tick_read_ahead()
        assert not drained, f"tick {n}: {list(drained)}"
        assert not slow.on_loop, f"tick {n}: a store read ran on the loop: {slow.on_loop}"
        now[0] += 300.0
        si.scene_row(store, wall=wall())
    assert task.decided >= 1, "no candidate was priced"
    assert answerer.verdict_by_reply == 1, "the reply window was never scored"
    assert ahead.scanned >= 1, ahead.describe()
