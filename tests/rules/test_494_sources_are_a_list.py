"""BRIEF 494: a finding's sources are a list, and the null-run record leaves the loop.

`personality.md` section 4 (goals, research) and
`docs/rules/turn-latency-invariants.md`.

(1) The live `goals.lookup` row of 2026-11-16T01:33:33Z carried
`"sources": ["<a> + <b>", "<c> + <b>"]`: the reading pass's DETAIL grammar
(`deliver.parse_self_effect`, `DETAIL <key> | <text> | <source>`) keeps the
model's source slot whole, the model wrote two pages into it joined by " + ",
and `goals.record_lookup` stored each slot as one source. Now the finding's
`sources` is a flat, de-duplicated list of URLs, and a reader of an old joined
row (`goals.finding_sources`, `goals.finding_note`) gets the list.

(2) The live loop watch (BRIEF_LOOP_LAG_MS 200) caught
`gates._record_null_run -> why.find_turn_marks_id -> store.query` holding the
loop 209-283 ms about every seven minutes. The lookup and the row's write now
run in `asyncio.to_thread`, awaited inside `decide`, so the row still precedes
`decide`'s return.

DOUBLES ONLY: a real `Store` on tmp_path, a spy front on it; never the live one.

BRIEF 521 (planning's ruling, 2026-11-17): (2) used to prove "off the loop" by
a duration (a 0.25 s sleep per `ledger` read under a 200 ms ticker bound), a
timing fuse on a loaded box; it now asserts that no `ledger` read ran on the
loop's thread (`read_ahead._on_loop`, 521's seam).
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest
from brain.social import rows
from brain.store import Store
from brain.store.read_ahead import _on_loop, _stack
from brain.turn import ManualClock, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, VOICE_PRESENCE_GRACE_S, GateConfig, GateStack
from brain.turn.why import NULL_RUN_EVENT
from mind.common import epoch

from mind import goals

#: The live row's three pages, verbatim.
A = "https://mythicshuffle.com/accessories/best-sleeves-for-foil-cards-across-tcgs/"
B = "https://www.tabletopmeta.com/blog/best-magic-the-gathering-sleeves-2026"
C = "https://mythicshuffle.com/magic/how-to-stop-mtg-foils-curling-sleeves/"
LIVE_SOURCES = [f"{A} + {B}", f"{C} + {B}"]
TITLE = "Investigate anti-static solutions for MTG matte sleeves"
STEP = ("Search the web for 'best anti-static sleeves for MTG foils' and share a "
        "concise finding with Ryan when he next mentions the sleeves.")



@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-494.db") as handle:
        yield handle


def seeded_wall(store) -> float:
    store.append("ledger", {"source": rows.SOURCE, "json": {"event": "bench.494.seed"}},
                 writer="test.494")
    got = store.query("ledger", order="id desc", limit=1)
    at = epoch(got[0].get("ts"))
    assert at is not None
    return float(at)


def _goal(store, at: float) -> dict:
    state = goals.load(store)
    goal = goals.mint(state, title=TITLE, now=at, next_step=STEP)
    assert goal is not None and goal["next_step"] == STEP
    goals.save(store, state, now=at)
    return goal


def _lookup_rows(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", order="id")
            if (r.get("json") or {}).get("event") == goals.EVENT_LOOKUP]


def test_a_two_source_finding_round_trips_as_two_urls(store) -> None:
    at = seeded_wall(store)
    goal = _goal(store, at)
    got = {"found": [
        {"kind": "DETAIL", "text": "Matte sleeves hold less static than glossy ones.",
         "source": f"{A} + {B}"},
        {"kind": "DETAIL", "text": "Foils curl from humidity; double-sleeve them.",
         "source": f"{C} + {B}"}]}
    out = goals.record_lookup(store, goal["id"], got, now=at + 1.0, by="test")
    assert out["advanced"], out

    live = goals.find(goals.load(store), goal["id"])
    finding = live[goals.FINDINGS_FIELD][-1]
    assert finding[goals.SOURCES_FIELD] == [A, B, C], "one URL per element, no repeat"
    row = _lookup_rows(store)[-1]
    assert row["sources"] == [A, B, C], "the goals.lookup row's sources too"
    assert " + " not in goals.finding_note(store, goals.finding_key(goal["id"], 1))


def test_an_old_joined_row_reads_as_a_list(store) -> None:
    at = seeded_wall(store)
    goal = _goal(store, at)
    state = goals.load(store)
    live = goals.find(state, goal["id"])
    #: The live row's shape, as 492 stored it.
    live[goals.FINDINGS_FIELD] = [{
        "n": 1, "at": goals.iso(at), "step": STEP,
        "text": f"Matte sleeves hold less static. (source: {A} + {B})",
        goals.SOURCES_FIELD: list(LIVE_SOURCES),
        goals.READ_FIELD: [{"from": "web", "kind": "DETAIL", "text": "x",
                            "source": s} for s in LIVE_SOURCES]}]
    goals.save(store, state, now=at)

    finding = goals.find(goals.load(store), goal["id"])[goals.FINDINGS_FIELD][0]
    assert goals.finding_sources({goals.SOURCES_FIELD: [f"{A} + {B}"]}) == [A, B], (
        "one joined element reads as two")
    assert goals.finding_sources(finding) == [A, B, C]
    note = goals.finding_note(store, goals.finding_key(goal["id"], 1))
    assert A in note and B in note and " + " not in note, note


class LedgerSpy:
    """The real store; a `ledger` query on the loop's thread records its stack."""

    def __init__(self, real: Any) -> None:
        self._real = real
        self.reads = 0
        self.on_loop: list[str] = []

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)

    def query(self, table: str, *args: Any, **kwargs: Any) -> Any:
        if table == "ledger":
            self.reads += 1
            if _on_loop():
                self.on_loop.append(_stack())
        return self._real.query(table, *args, **kwargs)


@pytest.mark.asyncio
async def test_the_null_run_record_does_not_hold_the_loop(store) -> None:
    wall_at = seeded_wall(store)
    store.set("state", "room_now", {"json": {"ts": wall_at, "camera_ok": True,
                                             "people": 0, "unknowns": 0}},
              writer="perception.room")
    stack = GateStack(
        config=dataclasses.replace(GateConfig(), rest_mode=MODE_OFF,
                                   floor_mode=MODE_OFF, addressing_mode=MODE_ENFORCE),
        store=store, gateway=None, clock=ManualClock(1_000.0),
        wall_clock=lambda: wall_at,
        #: 652d: up past its buffer -- an empty room here is evidence
        started_at=wall_at - VOICE_PRESENCE_GRACE_S - 1.0)
    spy = LedgerSpy(store)
    stack.store = spy

    decision = await stack.decide(Turn(text="hello", speaker="ryan", session_id="reachy"))

    assert not decision.admit and decision.which == "addressing:nobody-visible"
    nulls = [r for r in store.query("ledger", order="id")
             if (r.get("json") or {}).get("event") == NULL_RUN_EVENT]
    assert len(nulls) == 1, "the row is written before decide returns"
    assert spy.reads, "decide read no ledger row, so the arm has no subject"
    assert not spy.on_loop, f"a ledger read ran on the loop thread: {spy.on_loop}"
