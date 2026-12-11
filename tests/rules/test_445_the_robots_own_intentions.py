"""BRIEF 445: the robot's own intentions, "when X, do Y", written, matched and fired.

**WHY `state.mind.intentions` WAS NEVER WRITTEN** (results 438, the live store
read with `?mode=ro` on 2026-11-12): `add` had two production callers and both
are fed only by somebody ELSE's plans. `nightly_mint` reads `mind.lived`, which
nothing writes, and returns before `add`; `reconcile_durable` promotes only the
durable rows still open, and all ten are `expired` since 2026-09-29 while the
extractor's 33 yields since 10-01 carried no deferred cue -- so the "nothing
open" branch returned before `promote_durable` every night. The robot itself
had no writer at all: its own plans went to `note_curiosity` as questions.

Every instant below is derived from a row the test seeds (the ledger's own
`ts`, or the intention's `created_ts`); there is no date literal.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from brain.mind_loop import inner_life as il
from brain.social import perform as perform_mod
from brain.social import rows as social_rows
from brain.store import Store
from brain.tools import ToolContext, ToolRegistry
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from mind.common import epoch, read_state

from mind import agenda, intentions

SESSION = "reachy"
RUN = "run-445"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "intentions-445.db") as handle:
        yield handle


def registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register_family("memory", memory_tool.build(ToolsConfig.from_env({})))
    return reg


def call(store: Any, arguments: dict[str, Any]):
    ctx = ToolContext(store=store, session_id=SESSION, run_id=RUN)
    return asyncio.run(registry().execute("intend", json.dumps(arguments), ctx))


def rows_of(store: Any) -> list[dict[str, Any]]:
    return list((read_state(store, intentions.STATE) or {}).get("intentions") or ())


def ledger_of(store: Any, source: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": source}, order="id asc")
            if isinstance(r.get("json"), dict)]


def seen(store: Any, event: str, **fields: Any) -> float:
    """One perception row, through the store's own append. Returns ITS instant."""
    ident = store.append("ledger", {"source": "perception",
                                    "json": {"event": event, **fields}},
                         writer="perception.room")
    row = store.query("ledger", where={"id": ident})[0]
    return float(epoch(row["ts"]))


def arrival(store: Any) -> float:
    return seen(store, "person.enter", key="id:Ryan", identity=None, pid="445")


def agenda_intentions(store: Any, *, now: float) -> list[dict[str, Any]]:
    agenda.collect(store, now=now, writers=(intentions,))
    return [dict(r) for r in (agenda.load(store).get("items") or ())
            if str(r.get("origin")) == "intention"]


class _SubmitEngine:
    """Writes the runs and turns rows the real engine writes."""

    def __init__(self, store: Any, said: str) -> None:
        self.store, self.said = store, said
        self.turn_id: int | None = None

    async def submit(self, turn: Any):
        from brain.turn.states import Admission

        for state in ("PENDING", "FINAL"):
            self.store.append("runs", {"run_id": RUN, "session_id": SESSION,
                                       "state": state}, writer="brain.turn.engine")
        self.turn_id = self.store.append(
            "turns", {"session_id": SESSION, "turn_seq": 2, "role": "assistant",
                      "text": self.said, "run_id": RUN}, writer="brain.turn.engine")
        return RUN, Admission.RUN_NOW


def raise_it(store: Any, ident: str, *, at: float) -> _SubmitEngine:
    item = agenda.Item(subject=ident, origin="intention", target=None,
                       best_moment=agenda.MOMENT_ANY, why="intention")
    decision = {"act": True, "rung": social_rows.RUNG_WORDS, "why": "opening",
                "agenda_id": item.ident(), "source": "agenda", "subject": ident,
                "origin": "intention", "value": 12.0, "who": None}
    engine = _SubmitEngine(store, "Can I ask what the mic is for?")
    asyncio.run(perform_mod.perform(
        decision, store=store, engine=engine, speech_enabled=True,
        rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION, now=at))
    return engine


# ------------------------------------------------------------- the boundary


@pytest.mark.parametrize("when", ["at 5pm", "17:00", "tomorrow morning", "in an hour"])
def test_intend_with_a_CLOCK_trigger_is_refused_and_writes_nothing(store, when):
    """Openings, not clocks: a time is not something the robot can perceive."""
    result = call(store, {"do": "ask him what the mic is for", "when": when})
    assert result.result.get("ok") is False, result
    assert "clock" in str(result.result.get("error")), result.result
    assert rows_of(store) == []
    assert ledger_of(store, intentions.LEDGER_SOURCE) == []


@pytest.mark.parametrize("do", ["", "wonder about the mic", "remember the mic"])
def test_intend_with_an_UNDOABLE_act_is_refused(store, do):
    result = call(store, {"do": do, "when": "he_arrives"})
    assert result.result.get("ok") is False, result
    assert rows_of(store) == []


def test_a_valid_intend_WRITES_THE_STATE_ROW_AND_ITS_LEDGER_ROW(store):
    result = call(store, {"do": "ask him what the mic is for", "when": "he_arrives"})
    assert result.error is None and result.result.get("ok") is True, result

    rows = rows_of(store)
    assert len(rows) == 1, rows
    row = rows[0]
    assert row["status"] == "open" and row["origin"] == "self"
    assert row["trigger"]["on"] == "he_arrives"
    assert row["created_by"] == f"turn:{RUN}"
    adds = [r for r in ledger_of(store, intentions.LEDGER_SOURCE) if r.get("event") == "add"]
    assert len(adds) == 1 and adds[0]["id"] == row["id"], adds
    assert adds[0]["source"] == f"turn:{RUN}", adds


# ------------------------------------------------------------- the matcher


def test_a_seeded_ARRIVAL_fires_the_matching_intention_ONCE(store):
    call(store, {"do": "ask him what the mic is for", "when": "he_arrives"})
    ident = rows_of(store)[0]["id"]
    #: Nothing is armed and nothing is offered before the event lands.
    created = float(rows_of(store)[0]["created_ts"])
    assert intentions.arm(store, now=created) == []
    assert agenda_intentions(store, now=created) == []

    at = arrival(store)
    assert intentions.arm(store, now=at) == [ident]
    items = agenda_intentions(store, now=at)
    assert [i["subject"] for i in items] == [ident], items

    engine = raise_it(store, ident, at=at)
    row = rows_of(store)[0]
    assert row["status"] == "fired" and row["fired_count"] == 1, row
    assert row["last_fired_ts"] == at
    assert engine.turn_id is not None and row["closed_turn"] == engine.turn_id, row
    assert agenda_intentions(store, now=at + 1.0) == []

    #: A second arrival finds the intention closed: nothing arms, nothing fires.
    again = arrival(store)
    assert intentions.arm(store, now=again) == []
    assert agenda_intentions(store, now=again) == []
    assert rows_of(store)[0]["fired_count"] == 1


def test_the_REFRACTORY_stops_a_second_arrival_arming_a_recurring_intention(store):
    first = arrival(store)
    row = intentions.add(store, intentions.intention_for(
        "say hello", "he_arrives", now=first, source="turn:seed", fire_mode="recurring"))
    #: The first scan only starts the cursor: the arrival before it is history.
    assert intentions.arm(store, now=first) == []
    at = arrival(store)
    assert intentions.arm(store, now=at) == [row["id"]]
    raise_it(store, row["id"], at=at)
    assert rows_of(store)[0]["status"] == "open"

    second = arrival(store)
    assert intentions.arm(store, now=second) == [], "the refractory did not hold"
    assert agenda_intentions(store, now=second) == []

    lapsed = second + intentions.DEFAULT_REFRACTORY_S + 1.0
    seen(store, "person.leave", key="id:Ryan", identity="Ryan", pid="445")
    third = arrival(store)
    assert intentions.arm(store, now=max(third, lapsed)) == [row["id"]]


def test_a_STRANGERS_arrival_arms_nothing(store):
    call(store, {"do": "ask him what the mic is for", "when": "he_arrives"})
    at = seen(store, "person.enter", key="anon:9f1", identity=None, pid="9f1")
    assert intentions.arm(store, now=at) == []


# ------------------------------------------------------------- the inner life


def test_a_WONDER_of_when_X_do_Y_LANDS_IN_INTENTIONS_and_not_in_curiosity(store):
    at = arrival(store)
    effects = [{"kind": "WONDER", "text": "when he's next free, ask about the mic",
                "rests": {"on": "guess"}}]  # BRIEF 957: the field
    il.apply_effects(store, effects, now=at, run_id="pass-445")

    rows = rows_of(store)
    assert len(rows) == 1, rows
    assert rows[0]["do"] == "ask about the mic"
    assert rows[0]["trigger"]["on"] == "conversation_ends"
    assert rows[0]["created_by"] == "inner_life:pass-445"
    curiosities = [r["key"] for r in store.query("state")
                   if str(r["key"]).startswith("curiosity.")]
    assert curiosities == [], curiosities


def test_a_plain_WONDER_is_still_a_curiosity(store):
    at = arrival(store)
    #: BRIEF 697c (2): with its line to him.
    il.apply_effects(store, [{"kind": "WONDER", "text": "what is the mic for?",
                              "to_him": "What is the mic for?", "rests": {"on": "guess"}}],
                     now=at, run_id="pass-445")
    assert rows_of(store) == []
    assert any(str(r["key"]).startswith("curiosity.") for r in store.query("state"))


# ------------------------------------------------------------- the wiring


def test_the_RESIDENTS_SPIN_arms_and_puts_the_intention_on_the_agenda_at_once(store):
    """`MindLoop.tick_residents` runs the matcher every spin (10 s), and an
    armed row goes onto the agenda then, not at the next ten-minute collect."""
    from brain.mind_loop.loop import MindConfig, MindLoop

    call(store, {"do": "ask him what the mic is for", "when": "he_arrives"})
    at = arrival(store)
    loop = MindLoop(store=store, gateway=None,
                    config=MindConfig(enabled=True, prompts_root="prompts",
                                      intent_enabled=False, social_speech=True),
                    clock=lambda: at)
    got = asyncio.run(loop.tick_residents())
    assert got["intentions"] == {"armed": 1, "offered": 1}, got
    items = [r for r in (agenda.load(store).get("items") or ())
             if str(r.get("origin")) == "intention"]
    assert [r["subject"] for r in items] == [rows_of(store)[0]["id"]], items


# ------------------------------------------------------------- step (7)


def test_a_NOTE_CURIOSITY_of_an_open_questions_words_REARMS_it(store):
    """443's overlap check on the tool's path: a near-duplicate re-arms the
    open row (`times` + 1) and returns `rearmed`; no sibling is minted."""
    ctx = ToolContext(store=store, session_id=SESSION, run_id=RUN)
    reg = registry()
    first = asyncio.run(reg.execute("note_curiosity", json.dumps(
        {"question": "what is the microphone on the desk used for", "rests_on": "guess"}),
        ctx)).result
    assert first["ok"] is True, first
    before = [r["key"] for r in store.query("state") if str(r["key"]).startswith("curiosity.")]
    times = store.get("state", first["key"])["json"].get("times")

    again = asyncio.run(reg.execute("note_curiosity", json.dumps(
        {"question": "what is the desk microphone used for", "rests_on": "guess"}),
        ctx)).result
    assert again["ok"] is True and again.get("status") == "rearmed", again
    assert again["key"] == first["key"], again
    after = [r["key"] for r in store.query("state") if str(r["key"]).startswith("curiosity.")]
    assert after == before, after
    row = store.get("state", first["key"])["json"]
    assert int(row["times"]) > int(times or 1), row


def test_curiosity_ADD_rearms_a_near_duplicate_instead_of_minting(store):
    from mind import curiosity

    at = arrival(store)
    made = curiosity.add(store, "what is the microphone on the desk used for", now=at)
    assert made["action"] == "added", made
    again = curiosity.add(store, "what is the desk microphone used for", now=at + 1.0)
    assert again == {"action": "rearmed", "key": made["key"]}, again
