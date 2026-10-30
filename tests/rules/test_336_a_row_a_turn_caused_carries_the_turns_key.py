"""TASK 336: a row a turn caused carries that turn's key.

RESULTS 334 FINDING 3, MEASURED ON gx10-1. The rows the gate chain writes
BECAUSE of a voice turn could not be joined to that turn by key:
`turn_id`/`run_id` were json-null on 1,276 of 1,276 `social.decision` rows,
and `social.addressing` is a TRANSITION row -- 2,117 of them over the span,
with only 91 of 1,276 asks holding one within two seconds. So "what was the
addressing verdict for this turn" had to be answered by a two-second time
window, and 333 showed a time join picks a different population than a key
join (21 outside against 6). These arms make the join a key join.

**THE THREE STATES, AND THE ARM THAT KEEPS THEM APART.** A key on a row is
one of three things and a test that cannot tell them apart passes over the
defect:

1. KNOWN -- the gate chain is running for a turn, so the turn's key is in
   hand. `run_id`, below, after `RunEngine.submit` mints it before the gate.
2. GENUINELY UNKNOWABLE AT WRITE TIME -- `turns.id`. The `turns` row for an
   admitted turn is written when the run drives, and a DROPPED turn gets no
   `turns` row at all, so no gate-chain writer can ever carry a `turn_id`.
   `test_THE_TURNS_ROW_DOES_NOT_EXIST_YET...` establishes that by OBSERVING
   the table at the instant the row is written, rather than by writing a null
   and moving on. That is why no `turn_id` key is added to the addressing
   row: a column that is null in production is worse than no column, because
   a later reader joins on it and gets silence.
3. SHOULD KNOW AND DOES NOT BECAUSE NOBODY PASSED IT -- the defect.
   `decision.rows.decision_row` has taken `run_id=` since 158 and
   `gates._addressed_row` never passed one, which is why the live rows are
   null. Every arm here drives the PRODUCTION path (`RunEngine.submit` with a
   real `GateStack`) and not the builder, because a builder test cannot tell
   state 3 from state 1.

**AND A TRANSITION NO TURN CAUSED KEEPS A NULL**, which is the honest value:
the key answers "which turn caused this row", not "which run id was in scope
at the writer". The robot's own speech edges carry a `run_id` argument, and
`test_A_TRANSITION_NO_TURN_CAUSED...` is the arm that refuses to let it leak
onto a row it does not describe.
"""

from __future__ import annotations

import dataclasses

import pytest
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import Admission, ManualClock, RunEngine, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack
from brain.turn.rows import build_turn_dropped_row

from brain import row_keys as bk

NAMES = ("Reggie", "Reachy")

#: An utterance with no wake name in it, said into a closed conversation: the
#: population 334 is about (1,049 of 1,276 live `not_robot` answers).
ROOM_TALK = "did you see the game last night"
#: The same, named -- opener 1.
NAMED = "reggie what time is it"


class WallClock:
    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.t = float(start)

    def __call__(self) -> float:
        return self.t


class ScriptedGateway:
    """Streams one delta, so an admitted turn becomes a real run."""

    def __init__(self, text: str = "hi") -> None:
        self.calls = 0
        self.text = text

    def stream_turn(self, request):
        self.calls += 1
        return self._run()

    async def _run(self):
        from brain.gateway import TextDelta

        if self.text:
            yield TextDelta(text=self.text)

    async def complete_json(self, request):
        return {"verdict": None}


class Sink:
    def __init__(self) -> None:
        self.frames: list[dict] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append(dict(frame))


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


@pytest.fixture
def wall():
    return WallClock()


def write_room(store, wall, *, n_people=1):
    store.set(
        "state", "room_now",
        {"json": {"ts": wall(), "camera_ok": True, "people": n_people,
                  "unknowns": 0}},
        writer="perception.room",
    )


def make_engine(store, clock, wall, **knobs):
    """The addressing gate enforcing and the other three off, with the shadow
    ask ON -- 255's knob, which is what writes the `social.decision` row."""
    knobs.setdefault("presence_mode", MODE_OFF)
    knobs.setdefault("rest_mode", MODE_OFF)
    knobs.setdefault("floor_mode", MODE_OFF)
    knobs.setdefault("addressing_mode", MODE_ENFORCE)
    knobs.setdefault("addressed_shadow", True)
    knobs.setdefault("wake_names", NAMES)
    knobs.setdefault("wake_aliases", ())
    knobs.setdefault("floor_classifier", False)
    gateway = ScriptedGateway()
    stack = GateStack(
        config=dataclasses.replace(GateConfig(), **knobs),
        store=store, gateway=gateway, clock=clock, wall_clock=wall,
    )
    engine = RunEngine(
        store=store, gateway=gateway, broadcast=Sink(), clock=clock, gate=stack
    )
    return engine, gateway, stack


def ledger_rows(store, event, source):
    out = []
    for row in store.query("ledger", where={"source": source}, order="id asc"):
        payload = row.get("json") or {}
        if payload.get("event") == event:
            out.append(payload)
    return out


def addressing_rows(store):
    return ledger_rows(store, social_rows.ADDRESSING_EVENT, social_rows.SOURCE)


def decision_rows(store):
    return ledger_rows(store, bk.DECISION_EVENT, bk.DECISION_SOURCE)


def dropped_rows(store):
    return ledger_rows(store, bk.TURN_DROPPED_EVENT, "gateway")


def turns_of(store, session_id="reachy"):
    return store.query("turns", where={"session_id": session_id}, order="id asc")


# --------------------------------------------------------------------------
# 1. the addressing transition a turn caused
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_THE_TRANSITION_A_VOICE_TURN_CAUSED_CARRIES_THAT_TURNS_RUN_ID(
    store, clock, wall
):
    """OPENER 1, THE ROW 334 COULD NOT JOIN. A turn that opens the
    conversation by name writes one transition row; it now carries the run id
    of the turn that caused it, beside the token that opened it, so "what did
    the addressing layer do with this turn" is one key join and not a
    two-second window that was wrong 93% of the time."""
    engine, _gateway, _stack = make_engine(store, clock, wall)
    write_room(store, wall)

    run_id, admission = await engine.submit(
        Turn(text=NAMED, trigger="voice", speaker="id:Ryan")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert run_id, "the turn was admitted and has a run"
    rows = addressing_rows(store)
    assert len(rows) == 1, "one transition, CLOSED -> OPEN by name"
    row = rows[0]
    assert row[social_rows.ADDRESSING_REASON] == social_rows.ADDRESSING_BY_NAME
    assert row[social_rows.ADDRESSING_TOKEN] == "reggie"
    assert row[social_rows.ADDRESSING_RUN_ID] == run_id, (
        "the row a turn caused carries that turn's key"
    )
    #: AND THE KEY REALLY JOINS. A key that names no run is a time window
    #: wearing a column's name.
    runs = {r["run_id"] for r in store.query("runs", order="id asc")}
    assert run_id in runs


@pytest.mark.asyncio
async def test_A_TRANSITION_NO_TURN_CAUSED_CARRIES_A_NULL_KEY(store, clock, wall):
    """THE SECOND STATE, AND THE TRAP BESIDE IT.

    The robot opening its own conversation is a transition no turn caused, so
    the key is null -- the honest value, and the one that lets a reader count
    "transitions his turns caused" without a date arithmetic.

    THE TRAP: `note_speech_ended` is HANDED a `run_id` (the run whose audio
    just stopped). It is not this turn's key and it is not any turn's key, and
    a writer that passed it through would publish a column that joins the
    addressing layer to the wrong thing. That edge writes no transition at
    all, and this arm pins it: the speech run's id is on no addressing row.
    """
    _engine, _gateway, stack = make_engine(store, clock, wall)

    why = stack.note_robot_spoke(who="id:Ryan")
    assert why == social_rows.ADDRESSING_BY_REMARK
    rows = addressing_rows(store)
    assert len(rows) == 1, "CLOSED -> OPENING, the robot went first"
    assert social_rows.ADDRESSING_RUN_ID in rows[0], (
        "the key is on the row, declared, not absent"
    )
    assert rows[0][social_rows.ADDRESSING_RUN_ID] is None

    speech_run = "r0000deadbeef"
    stack.note_speech_ended(reason="drained", run_id=speech_run)
    after = addressing_rows(store)
    assert len(after) == 1, "a speech end re-stamps a base and writes no row"
    assert all(r[social_rows.ADDRESSING_RUN_ID] != speech_run for r in after), (
        "the run in scope at the writer is not the turn the row is about"
    )


# --------------------------------------------------------------------------
# 2. the shadow decision row
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_THE_SHADOW_DECISION_ROW_CARRIES_THE_TURNS_RUN_ID(store, clock, wall):
    """THE THIRD STATE, WHICH IS THE DEFECT. `decision_row` has taken
    `run_id=` since 158; `_addressed_row` never passed one, so the live rows
    are null on 1,276 of 1,276. Driven through `submit`, because a builder
    test would have been green all along."""
    engine, _gateway, _stack = make_engine(store, clock, wall)
    write_room(store, wall)

    run_id, admission = await engine.submit(
        Turn(text=NAMED, trigger="voice", speaker="id:Ryan")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW
    rows = [r for r in decision_rows(store)
            if r[bk.DECISION_KIND] == bk.DECISION_KIND_ADDRESSED]
    assert len(rows) == 1, "one shadow row per asked turn"
    assert rows[0]["run_id"] == run_id


# --------------------------------------------------------------------------
# 3. the dropped turn: two rows, one turn, joined by key and not by time
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_A_DROPPED_TURNS_ROW_AND_ITS_DECISION_ROW_JOIN_BY_KEY(
    store, clock, wall
):
    """THE READ 334 WANTED, ON THE POPULATION IT COULD NOT READ.

    An overheard turn is DROPPED: `submit` returns no run id, there is no
    `turns` row and there never will be one, and until now the two rows it
    left behind -- `turn_dropped` and the shadow `social.decision` -- shared
    nothing but a timestamp. They now share the turn's key, so "what did the
    addressing layer answer for the turn that was dropped at T" is a join.
    """
    engine, gateway, _stack = make_engine(store, clock, wall)
    write_room(store, wall)

    run_id, admission = await engine.submit(
        Turn(text=ROOM_TALK, trigger="voice", speaker="id:Ryan")
    )
    await engine.settle()

    assert admission is Admission.DROPPED
    assert run_id is None, "a dropped turn is acked with a null run id"
    assert gateway.calls == 0
    dropped = dropped_rows(store)
    assert len(dropped) == 1
    decisions = [r for r in decision_rows(store)
                 if r[bk.DECISION_KIND] == bk.DECISION_KIND_ADDRESSED]
    assert len(decisions) == 1

    key = dropped[0][bk.TURN_KEY_RUN_ID]
    assert key, "the dropped turn's own key, minted before the gate ran"
    assert decisions[0]["run_id"] == key, (
        "one turn, two rows, joined by key rather than by a two-second window"
    )
    #: **AND THE KEY NAMES NO RUN, WHICH IS THE TRUE READING.** The turn was
    #: refused, so nothing ran under this id; what it joins is the gate
    #: chain's own rows for this one turn.
    assert not store.query("runs", order="id asc")
    #: 228 stores the utterance the gate overheard -- AFTER the drop, which is
    #: the ordering that makes `turns.id` unknowable at the gate's writers.
    assert [t["source"] for t in turns_of(store)] == ["overheard"]


@pytest.mark.asyncio
async def test_THE_TURNS_ROW_DOES_NOT_EXIST_YET_SO_TURN_ID_STAYS_UNWRITTEN(
    store, clock, wall
):
    """THE SECOND STATE, ESTABLISHED BY OBSERVATION AND NOT BY ASSUMPTION.

    `turn_id` is the one key the brief allows "where the `turns` row's id is
    known at the writer". This arm reads the `turns` table AT THE INSTANT each
    gate-chain row is appended and finds it empty: the gate runs before
    admission, so there is no row to name. The null is therefore state 2 and
    not state 3, and the addressing row is given NO `turn_id` key, because a
    column that is null in production is worse than no column.
    """
    engine, _gateway, _stack = make_engine(store, clock, wall)
    write_room(store, wall)

    seen: list[tuple[str, int]] = []
    inner = store.append

    def spy(table, value, *, writer):
        if table == "ledger":
            payload = value.get("json") or {}
            seen.append((str(payload.get("event")), len(turns_of(store))))
        return inner(table, value, writer=writer)

    store.append = spy
    try:
        _run_id, admission = await engine.submit(
            Turn(text=NAMED, trigger="voice", speaker="id:Ryan")
        )
        await engine.settle()
    finally:
        store.append = inner

    assert admission is Admission.RUN_NOW
    at_write = {event: n for event, n in seen}
    assert at_write[social_rows.ADDRESSING_EVENT] == 0
    assert at_write[bk.DECISION_EVENT] == 0, (
        "no `turns` row existed when the gate chain wrote: `turn_id` is "
        "unknowable here, not merely unpassed"
    )
    assert bk.TURN_ID not in social_rows.ADDRESSING_ROW_KEYS
    assert not hasattr(social_rows, "ADDRESSING_TURN_ID"), (
        "no key is declared for an id this writer cannot know"
    )


# --------------------------------------------------------------------------
# 4. the declarations
# --------------------------------------------------------------------------


def test_THE_KEY_IS_DECLARED_ONCE_AND_THE_TWO_WRITERS_SHARE_IT():
    """One constant, three rows. `row_keys` names it; the addressing row
    aliases it the way `ADDRESSING_BASE_KEY` already aliases the body's."""
    assert bk.TURN_KEY_RUN_ID == "run_id"
    assert social_rows.ADDRESSING_RUN_ID == bk.TURN_KEY_RUN_ID
    assert social_rows.ADDRESSING_RUN_ID in social_rows.ADDRESSING_ROW_KEYS


def test_THE_DROPPED_ROW_DECLARES_THE_KEY_IT_WRITES():
    """`TURN_DROPPED_WRITES` is the row's declaration and the census reads it
    (`tests/rules/test_row_keys.py`); a key written and not declared is the
    fault `row_keys` exists to stop."""
    assert bk.TURN_KEY_RUN_ID in bk.TURN_DROPPED_WRITES
    row = build_turn_dropped_row(
        session_id="reachy", reason="addressing:overheard", phase_idle=True,
        text="did you see the game last night", trigger="voice", via="voice",
        client_msg_id="m1", run_id="rbeefbeefbeef")
    assert set(row) == set(bk.TURN_DROPPED_WRITES)
    assert row[bk.TURN_KEY_RUN_ID] == "rbeefbeefbeef"
