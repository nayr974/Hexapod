"""BRIEF 498: the read-ahead leaves the loop, an own-hand step is of the right
kind and is renewed, and interests are not doubled.

`personality.md` section 4 (goals, interests) and
`docs/rules/turn-latency-invariants.md`. The hour to 05:18Z 2026-11-16 on
gx10-1: 17 loop holds over 200 ms, 14 of them the moment's `_recent_act_term`
`store.query` read live through `ReadAhead` on the loop (214-653 ms), one
`people.record_key_for` under `perform._record_names`; the VG goal's own step a
"web" lookup of an internal log; MTG's own step used up by its finding and
Roon never given one; two VG interests saying the same thing and one interest
a goal's title. Every arm here was SEEN TO FAIL on the pre-498 tree (origin/main
d68d005a's `brain/src` and `mind/src`).

THE WIRING UNDER TEST: (1) `store.read_ahead.ReadAhead` keeps every call a
recent tick made and takes it again at each prefetch (on the worker thread
`MomentTask._tick_read_ahead` awaits); on the loop a call it holds an answer
for is answered from it -- a stale one too, refreshed at the next prefetch --
and is read live only for the tick's own writes; `perform._words` resolves the
present roster (`_record_names`) on a worker thread. (2) `goals.right_kind`:
every stored step is checked against its object and rewritten. (3)
`goals.needs_renewal` / `needs_own_step` -> `daily_step_goal` ->
`inner_life.held_wants`, the pass written from the finding
(`prepare_next_from_finding`, `apply_daily_step` -> `record_next_from_finding`)
and priced on its own stamp (`OWN_ASKED_AT_FIELD`). (4) `interests.feed` ->
`subject_entry` (479's content-word match) and `interests.minted_refusal`; the
merge (`interests.merge_duplicates`, on every `save`).

DOUBLES ONLY: a real `Store` under tmp_path (never the live one), 490's
read spy (the loop thread, BRIEF 521), 492's reading-pass and Tier B
doubles. Every instant derives from a ledger row this file seeds (no date
literal).
"""

from __future__ import annotations

import ast
import asyncio
import inspect
import types
from pathlib import Path
from typing import Any

import pytest
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from mind.common import iso

from mind import goals, interests
from tests.contract.test_490_periodic_ticks_hold_no_loop import ReadSpy
from tests.rules.test_492_a_goal_step_is_carried_out import (
    MTG,
    Gateway,
    Web,
    _jobs,
    _ledger,
    seeded_wall,
)
from tests.rules.test_495_a_goal_can_begin_the_day_it_is_wanted import _faculty, _held

OWN_STEP = goals.OWN_STEP_FIELD
PRESSING_Q = "Ask Ryan what his favorite pressing is when he next plays a record."
RECORDS = "Explore Ryan's audiophile music library in Roon"
LOOK = ("Look up which pressings of Kind of Blue audiophiles rate best online, "
        "before he next sits down.")
RECALL = ("Recall what he said about Roon and his records from my memory, "
          "before he next sits at the desk.")
NOT_OWN = "Think quietly about pressings for a while"
FOUND = "Audiophiles rate the 1959 six-eye Columbia pressing of Kind of Blue highest."
VG_GOAL = "Work out who Ryan means by VG"
VG_Q = "Ask Ryan who VG is when he next mentions them."
#: The live VG pair, verbatim (`state.mind.interests`, 05:18Z).
VG_A = 'Is Ryan\'s "VG" abbreviation used for the same person on 2026-10-31 and 2026-11-1'
VG_B = "Ryan's abbreviation VG identity consistency across two dates"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-498.db") as handle:
        yield handle


def _social(store: Any, payload: dict[str, Any]) -> int:
    return store.append("ledger", {"source": rows.SOURCE, "json": payload}, writer="test")


# ------------------------------------------------- (1) the read-ahead


@pytest.mark.asyncio
async def test_a_store_read_under_the_read_ahead_runs_off_the_loop_thread(
        store) -> None:
    """The moment's tick as `MomentTask._tick_read_ahead` runs it, over a store
    whose every read records its thread. Tick one reads `_recent_act_term`'s
    query (the record); tick two does not (a decide that never reached the
    rung); tick three does again, after someone else's `social` row landed
    between the prefetch and the read. The loop is not held: the answer comes
    from the read-ahead (stale by that row), and the next prefetch brings it.
    RED on pre-498 code: tick three's read was live on the loop (a call the
    last tick did not make was not taken ahead, and a stale one was re-read)."""
    from brain.social import bid as bid_mod
    from brain.store.read_ahead import ReadAhead

    seeded = _social(store, {"event": "bench.498"})
    wall = moment_mod._epoch(store.query("ledger", where={"id": seeded})[0]["ts"])
    _social(store, bid_mod.act_row(
        ts=moment_mod._iso(wall - 10.0), kind="glance", rung=rows.RUNG_GLANCE,
        who="id:Ryan", why="test", opening=None, delivered=True, clients=1,
        openness="open", f=None))
    slow = ReadSpy(store, armed=False)
    ahead = ReadAhead(slow)
    gate = types.SimpleNamespace(_store=ahead, _wall=lambda: wall)
    plan = {"read": True, "other": False}

    def tick() -> float | None:
        if plan["other"]:
            #: Someone else's row of the same source, after the prefetch.
            _social(store, {"event": "bench.498.other"})
        if not plan["read"]:
            return None
        return moment_mod.Gate._recent_act_term(gate, "id:Ryan", rows.RUNG_GLANCE)

    #: BRIEF 557: the gate holds its reads at construction (this rig has no
    #: gate), so even the first tick is served off the loop.
    moment_mod.hold_tick_reads(ahead)
    task = types.SimpleNamespace(_store=ahead, tick=tick)
    first = await moment_mod.MomentTask._tick_read_ahead(task)       # the record
    plan["read"] = False
    await moment_mod.MomentTask._tick_read_ahead(task)               # not read
    plan["read"], plan["other"] = True, True
    slow.arm()
    again = await moment_mod.MomentTask._tick_read_ahead(task)
    assert first > 0.0 and again == pytest.approx(first)
    assert slow.reads, "the prefetch read on its worker thread"
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"
    assert ahead.describe().get("stale", 0) >= 1, ahead.describe()


def test_a_stale_answer_is_served_and_refreshed_behind(store) -> None:
    """Someone else's write after the prefetch: the tick is answered from what
    was fetched (no read on the loop), and the next prefetch fetches it again.
    The tick's own write to what it reads is still read live (read your own
    writes). RED on pre-498 code: the stale read was live."""
    from brain.store.read_ahead import ReadAhead

    store.set("state", "a", {"json": 1}, writer="test")
    ahead = ReadAhead(store)
    with ahead.serving():
        assert ahead.get("state", "a")["json"] == 1          # the record
    ahead.prefetch()
    store.set("state", "a", {"json": 2}, writer="test")      # someone else's
    live = ahead.live
    with ahead.serving():
        assert ahead.get("state", "a")["json"] == 1          # stale, not waited for
    assert ahead.live == live, ahead.describe()
    ahead.prefetch()
    with ahead.serving():
        assert ahead.get("state", "a")["json"] == 2          # refreshed behind
        ahead.set("state", "a", {"json": 3}, writer="test")  # the tick's own
        patched = ahead.patched
        assert ahead.get("state", "a")["json"] == 3
    #: BRIEF 557: the tick reads its own write from the row the write left
    #: (`Store.last_set`), not by a read on the loop.
    assert ahead.live == live and ahead.patched == patched + 1, ahead.describe()


def test_the_ritual_raise_resolves_the_roster_off_the_loop() -> None:
    """`perform._words`' ritual branch: `_record_names` (`people.record_key_for`,
    an `entities` query per present key) is handed to `asyncio.to_thread`.
    RED on pre-498 code: it was called inline on the loop."""
    from brain.social import perform

    tree = ast.parse(Path(inspect.getsourcefile(perform)).read_text(encoding="utf-8"))
    (words,) = [n for n in ast.walk(tree)
                if isinstance(n, ast.AsyncFunctionDef) and n.name == "_words"]
    inline, threaded = 0, 0
    for call in ast.walk(words):
        if not isinstance(call, ast.Call):
            continue
        if ast.unparse(call.func) == "_record_names":
            inline += 1
        if ast.unparse(call.func) == "asyncio.to_thread" and call.args \
                and ast.unparse(call.args[0]) == "_record_names":
            threaded += 1
    assert threaded >= 1 and inline == 0, (threaded, inline)


# ------------------------------------------------- (2) the right kind


def _goal(store, at: float, title: str, step: str = "", **extra: Any) -> dict:
    state = goals.load(store)
    goal = goals.mint(state, title=title, now=at, next_step=step)
    assert goal is not None
    goal["cites"] = ["t1"]
    goal.update(extra)
    state["focus_id"] = state.get("focus_id") or goal["id"]
    goals.save(store, state, now=at)
    return goal


def _live(store, ident: str) -> dict:
    goal = goals.find(goals.load(store), ident)
    assert goal is not None
    return goal


def _web_log_step(at: float) -> str:
    """The live step's shape, its day the seeded row's."""
    return f"Look something up on the web to find the log entry for {iso(at)[:10]}"


@pytest.mark.parametrize("writer", ["own_ask", "from_finding", "first_step"])
def test_a_web_step_whose_object_is_a_log_is_stored_as_recall(store, writer):
    """What he said or what the robot did is `recall`, not `web`: the step a
    writer answers with ("look something up on the web to find the log entry
    for <day>") is rewritten to a recall step before it is stored, and the
    `goals.step_written` row says so. RED on pre-498 code: stored as a web
    lookup (`kind: web`)."""
    wall = seeded_wall(store)
    asked = _web_log_step(wall)
    if writer == "own_ask":
        goal = _goal(store, wall, VG_GOAL, VG_Q)
        goals.record_first_step(store, goal["id"], "", now=wall, own=asked, own_only=True)
        stored = _live(store, goal["id"]).get(OWN_STEP)
    elif writer == "from_finding":
        goal = _goal(store, wall, VG_GOAL, VG_Q, **{OWN_STEP: RECALL})
        goals.record_lookup(store, goal["id"], {"run_id": "r-498", "found": [
            {"kind": "DETAIL", "key": "k", "text": "He said VG twice.", "source": "turn 9"}]},
            now=wall)
        goals.record_next_from_finding(store, goal["id"], {
            "thought": "", "done": False, "next_step": asked, "came_to": "",
            "further": "", "own_step": "", "only_he_knows": False}, now=wall + 1.0)
        stored = _live(store, goal["id"]).get(OWN_STEP)
    else:
        goal = _goal(store, wall, VG_GOAL)
        goals.record_first_step(store, goal["id"], asked, now=wall)
        stored = _live(store, goal["id"])["next_step"]

    assert stored and goals.own_kind(stored) == goals.OWN_RECALL, stored
    assert "log entry" in stored and not goals.looks_up(stored), stored
    row = _ledger(store, goals.EVENT_STEP_WRITTEN)[-1]
    assert row.get("kind") == goals.OWN_RECALL and row.get("rekinded_from") == goals.OWN_WEB, row


def test_the_right_kind_leaves_a_step_whose_object_is_the_world():
    """A web lookup of what the world knows stays a web lookup; a watch of
    the desk stays a watch; a step on the desk asked as a web lookup becomes
    a watch. Pure."""
    assert goals.right_kind(LOOK) == (LOOK, goals.OWN_WEB, "")
    watch = "Watch the desk through my camera when he next sits down"
    assert goals.right_kind(watch) == (watch, goals.OWN_WATCH, "")
    text, kind, was = goals.right_kind(
        "Search online for what cards are on the desk right now, when he next sits down")
    assert (kind, was) == (goals.OWN_WATCH, goals.OWN_WEB) and goals.own_kind(text) == kind


# ------------------------------------------------- (3) renewed


def _mull(store, wall: float, web: Web, *replies: dict, ident: str = ""
          ) -> tuple[dict, Gateway]:
    gateway = Gateway(*replies)
    jobs = _jobs(store, wall, web, gateway)
    wants = [k for k, v in _held(store, wall) if v > 0.0]
    assert not ident or any(ident in w for w in wants), ("the goal is not held", wants)
    got = asyncio.run(_faculty(store, wall, jobs, engine=object()).mull(
        "act", now=wall, wants=wants))
    return {"got": got, "wants": wants}, gateway


@pytest.mark.parametrize("arm", ["spent", "empty"])
def test_a_goal_with_a_spent_or_empty_own_step_has_a_new_one_after_its_next_mull(store, arm):
    """MTG's case (`spent`): a question goal's own step is carried out and
    found something, and the pass after it named no step it can take; at the
    following mull the goal is held again and given its next own step,
    written from the finding. Roon's (`empty`): a question goal whose step was
    just written, with no own step; the following mull gives it one. RED on
    pre-498 code: the first-step ask's 12 h pressure held both. BRIEF 590:
    the next mull is the first past the set's shared step pressure."""
    wall = seeded_wall(store)
    if arm == "spent":
        goal = _goal(store, wall, RECORDS, PRESSING_Q, **{OWN_STEP: LOOK})
        web = Web([{"kind": "DETAIL", "key": "curiosity.pressing", "text": FOUND,
                    "source": "https://records.example/kind-of-blue"}])
        _mull(store, wall, web, {"thought": "", "done": False, "next_step": NOT_OWN,
                                 "came_to": "", "further": "", "own_step": "",
                                 "only_he_knows": False}, ident=goal["id"])
        live = _live(store, goal["id"])
        assert live["findings"] and not live.get(OWN_STEP), live
    else:
        goal = _goal(store, wall, RECORDS, PRESSING_Q,
                     **{goals.STEP_ASKED_AT_FIELD: iso(wall)})
    #: BRIEF 590: past the set's one shared step pressure (was an hour).
    later = wall + goals.SET_STEP_HL_S + 60.0

    held, gateway = _mull(store, later, Web(),
                          {"thought": "", "done": False, "next_step": RECALL,
                           "came_to": "", "further": "", "own_step": RECALL,
                           "only_he_knows": False}, ident=goal["id"])

    assert any(goal["id"] in w for w in held["wants"]), held
    live = _live(store, goal["id"])
    assert live.get(OWN_STEP) == RECALL and live["next_step"] == PRESSING_Q, live
    if arm == "spent":
        (request,) = gateway.calls
        assert FOUND in request.messages[1]["content"], "not written from the finding"


# ------------------------------------------------- (4) interests


def _seed(store, at: float, *entries: tuple[str, float]) -> None:
    state = interests.load(store)
    state["interests"] = [{"topic": t, "charge": c, "last": iso(at), "evidence": [f"e:{t}"],
                           "status": "active", "meta": False, "created": iso(at)}
                          for t, c in entries]
    interests.save(store, state, now=at)


def test_a_second_interest_on_the_same_subject_feeds_the_first(store):
    """A live interest; a finding on a subject saying the same thing in fewer
    words feeds it, by content words (479's match: half the newcomer's
    content words, at least two, are the live one's), and mints nothing. RED on pre-498 code: a
    second interest was minted."""
    wall = seeded_wall(store)
    live = "Star Trek MTG starter set rules and decks"
    _seed(store, wall, (live, 0.3))

    got = interests.feed(store, "Star Trek card game", ref="r:1", now=wall)

    assert got["topic"] == live and got["result"] == interests.REINFORCED, got
    names = [e["topic"] for e in interests.entries(interests.load(store), status=None)]
    assert names == [live], names


def test_a_goal_title_is_refused_as_an_interest(store):
    """The live MTG goal names no subject; its finding fed an interest named
    by its title. Now a goal's title (or any task) is never an interest: with
    no interest to match, nothing is minted and the fed row says why. RED on
    pre-498 code: the title was minted as an interest."""
    wall = seeded_wall(store)
    goal = _goal(store, wall, MTG, LOOK)

    goals.record_lookup(store, goal["id"], {"run_id": "r-498", "found": [
        {"kind": "DETAIL", "key": "k", "text": FOUND, "source": "https://x.example/a"}]},
        now=wall)

    assert interests.entries(interests.load(store), status=None) == []
    (fed,) = _ledger(store, interests.FED_EVENT)
    assert fed["result"] == interests.REFUSED and fed.get("why"), fed
    assert interests.feed(store, MTG, ref="r:2", now=wall)["result"] == interests.REFUSED


def test_the_two_vg_interests_are_merged_with_no_row_deleted(store):
    """The live pair: the weaker is retired INTO the stronger (faded, with
    `merged_into`), its evidence carried over, both entries still in the row;
    a later feed of the weaker's words reaches the stronger. RED on pre-498
    code: both stood active."""
    wall = seeded_wall(store)
    _seed(store, wall, (VG_A, 0.3), (VG_B, 0.15))

    state = interests.load(store)
    interests.save(store, state, now=wall + 1.0)

    state = interests.load(store)
    every = {e["topic"]: e for e in interests.entries(state, status=None)}
    assert set(every) == {VG_A, VG_B}, every
    assert every[VG_A]["status"] == interests.ACTIVE
    assert every[VG_B]["status"] == interests.FADED
    assert every[VG_B].get("merged_into") == VG_A, every[VG_B]
    assert f"e:{VG_B}" in every[VG_A]["evidence"], every[VG_A]
    assert [e["topic"] for e in interests.entries(state)] == [VG_A]
    got = interests.feed(store, VG_B, ref="r:3", now=wall + 2.0)
    assert got["topic"] == VG_A, got
