"""TASK 48 PART B: the route, the merge, and the barge that drops the queue.

The first test is **results 48 Part C.0's run of eight, replayed from its own
rows**. C.0 was written 2026-09-19 08:41Z with no route, no merge and no barge
change on disk, precisely so it could not be fitted to whatever got built;
this file satisfies it rather than restating it.

Everything here runs offline: a real SQLite store in `tmp_path`, a scripted
gateway, and `ManualClock`, so the 12.0 s merge window is crossed in
microseconds.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.store import Store
from brain.turn import (
    Admission,
    DropEveryTurn,
    ManualClock,
    RunEngine,
    RunState,
    Turn,
)
from brain.turn.engine import BARGE_DROP_REASON, MERGE_REASON
from brain.turn.rows import (
    DROPPED_EMPTY_REASON,
    QUEUED_DROPPED_EVENT,
    TURN_ADMITTED_EVENT,
    TURN_COALESCED_EVENT,
    TURN_DROPPED_EVENT,
    TURN_MERGED_EVENT,
)
from brain.turn.turn_route import (
    MERGE_MAX_CHARS,
    MERGE_WINDOW_S,
    Route,
    RouteInputs,
    is_empty_final,
    merge_veto,
    route_final,
)
from brain.turn.why import LEDGER_SOURCE

pytestmark = pytest.mark.asyncio


# --------------------------------------------------------------------- doubles


class HeldGateway:
    """Parks every stream on one event, then speaks. A run is therefore ACTIVE
    from `submit` until `release` is set, which is what the eight finals of
    Part C.0's run need: each one lands mid-reply."""

    def __init__(self, reply: str = "Yes, that is what he was going to say.") -> None:
        self.release = asyncio.Event()
        self.reply = reply
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        from brain.gateway import TextDelta

        await self.release.wait()
        yield TextDelta(text=self.reply)

    async def aclose(self) -> None:
        pass


class Sink:
    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, dict(frame)))

    def of(self, kind: str) -> list[dict]:
        return [f for _, f in self.frames if f["type"] == kind]


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


def make_engine(store, gateway, clock, **kw):
    sink = Sink()
    return RunEngine(store=store, gateway=gateway, broadcast=sink,
                     clock=clock, **kw), sink


def ledger(store, event: str) -> list[dict]:
    rows = store.query("ledger", where={"source": LEDGER_SOURCE}, order="id asc")
    out = []
    for row in rows:
        payload = row.get("json") if isinstance(row, dict) else None
        if isinstance(payload, dict) and payload.get("event") == event:
            out.append(payload)
    return out


def turns_of(store, role: str) -> list[dict]:
    return [r for r in store.query("turns", order="id asc") if r.get("role") == role]


# =====================================================================
# 1. PART C.0's RUN OF EIGHT, REPLAYED FROM ITS ROWS
# =====================================================================

#: 08:10:53.996 -> 08:11:11.090Z, eight finals in 17.09 s (results 48 Part A,
#: session `reachy`), verbatim, in order. All eight carry `speaker_1`,
#: `split=false`, `majority_fraction=1.0`, one socket; four of the five
#: committed turns are face-bound to `Ryan` at 0.939-0.983.
C0_FINALS = [
    ("Reggie Reggie Reggie", 0.000),
    ("Screen", 2.100),
    ("I'm on top", 4.300),
    ("I'm mine in the morning. Is that", 6.900),
    ("That's what he was gonna say", 9.400),
    ("I mean that's not a bad", 11.700),
    ("", 13.900),                       # the empty final, position 7
    ("Not", 17.094),
]


async def test_c0_the_run_of_eight(store, clock):
    gateway = HeldGateway()
    engine, sink = make_engine(store, gateway, clock)
    admissions = []
    last = 0.0
    for i, (text, offset) in enumerate(C0_FINALS):
        clock.advance(offset - last)
        last = offset
        admissions.append(
            await engine.submit(Turn(
                text=text, session_id="reachy", speaker="speaker_1",
                speaker_epoch="e1", trigger="voice", via="voice",
                client_msg_id=f"m{i}")))
        await asyncio.sleep(0)
    gateway.release.set()
    await engine.drain()

    terminals = sink.of("run_state")
    aborted = [t for t in terminals if t["state"] == RunState.ABORTED.wire]
    spoken = [t for t in terminals if t["state"] == RunState.FINAL.wire]
    merged = ledger(store, TURN_MERGED_EVENT)
    user_rows = turns_of(store, "user")
    assistant_rows = turns_of(store, "assistant")

    # POINT 2: **SIX aborted runs and one spoken reply, where C.0 predicted
    # seven and one -- and the difference is C.0's OWN point 6.** Seven counts
    # one abort per arriving final, the empty one included; point 6 says that
    # final "must not create or extend a turn". Both cannot hold. Point 6 is
    # the one with a reason behind it, so the empty final aborts nothing and
    # the eight finals produce 7 runs: 1 opened + 6 merged, 6 aborted, 1
    # spoken. Reported as a discrepancy, not assumed away.
    assert len(aborted) == 6, [t["reason"] for t in aborted]
    assert {t["reason"] for t in aborted} == {MERGE_REASON}
    assert len(spoken) == 1

    # POINT 3: zero promoted replies -- no `runs` PENDING row behind an abort.
    assert not [a for a in admissions if a[1] is Admission.QUEUED]
    assert not [a for a in admissions if a[1] is Admission.COALESCED]

    # POINT 4: zero replies to overtaken turns. One assistant row exists and
    # it belongs to the run that survived; `_finalize` writes no assistant row
    # for a `superseded-merge` abort ("its half-reply stub is noise").
    assert len(assistant_rows) == 1
    assert assistant_rows[0]["run_id"] == spoken[0]["run_id"]

    # POINT 5: the joined text holds all seven spoken fragments in order,
    # under the 800-char cap.
    final_text = user_rows[-1]["text"]
    assert len(final_text) < MERGE_MAX_CHARS
    cursor = -1
    for fragment, _ in C0_FINALS:
        if not fragment:
            continue
        found = final_text.find(fragment, cursor + 1)
        assert found > cursor, (fragment, final_text)
        cursor = found

    # POINT 6: the empty final created no turn and joined no empty segment.
    assert admissions[6] == (None, Admission.DROPPED)
    assert "  " not in final_text
    assert len(merged) == 6, "one merge per non-empty fragment after the first"
    assert [m["fragment_seq"] for m in merged] == [1, 2, 3, 4, 5, 6]

    # POINT 1: one turn. **PARTIAL, AND SAID SO RATHER THAN ASSERTED AWAY.**
    # The eight finals produce ONE conversational turn -- one reply, one
    # assistant row, one joined text -- and `merged_fragments` on the
    # surviving turn counts the six fragments folded into it. They do NOT
    # produce one `turns` USER row: `turns` is append-only in the store
    # contract and RRRobot's "revise the one row in place" needs an UPDATE
    # this store has only for `speech_outcome`. The superseded rows are
    # identifiable (each names the run a `run_aborted` row marks
    # `superseded-merge`), so the turn is reconstructable, and closing the gap
    # is a store-contract change, not a route change.
    assert len(user_rows) == 7
    assert ledger(store, TURN_ADMITTED_EVENT)[-1]["merged_fragments"] == 6


# =====================================================================
# 2. the veto: the inverted speaker test, case by case
# =====================================================================


def _inputs(**kw) -> RouteInputs:
    base = dict(phase_idle=False, inflight_text="I'm mine in the morning. Is that",
                inflight_age_s=2.4, text="That's what he was gonna say")
    base.update(kw)
    return RouteInputs(**base)


def test_a_bound_name_difference_refuses_the_merge():
    """Witness 1, authoritative: two faces, two names, two people."""
    i = _inputs(inflight_bound_name="Ryan", bound_name="Sam",
                inflight_speaker="speaker_1", speaker="speaker_1",
                inflight_epoch="e1", speaker_epoch="e1", n_present=2)
    assert merge_veto(i) == "bound-name:Ryan!=Sam"
    assert route_final(i) is Route.SUPERSEDE


def test_an_absent_label_permits_the_merge():
    """**THE INVERSION.** RRRobot's `same_speaker` requires both labels truthy
    AND equal, so an absent label fell through to SUPERSEDE -- which is why the
    original route would have failed this very case. 12 of the 35 plausibly-
    one-utterance pairs have no usable label on one side."""
    i = _inputs(inflight_speaker=None, speaker="speaker_2",
                inflight_epoch="e1", speaker_epoch="e1", n_present=3)
    assert merge_veto(i) is None
    assert route_final(i) is Route.MERGE


def test_the_cluster_differs_but_the_name_matches_0816_01z():
    """The 08:16:01Z case: the cluster label flipped mid-conversation while
    the person did not, and the binding says `Ryan` at 0.916 on both sides.
    A cluster-EQUALITY gate would have wrongly refused both of these pairs."""
    i = _inputs(inflight_bound_name="Ryan", bound_name="Ryan",
                inflight_speaker="speaker_1", speaker="speaker_2",
                inflight_epoch="e1", speaker_epoch="e1", n_present=2)
    assert merge_veto(i) is None
    assert route_final(i) is Route.MERGE


def test_a_cluster_difference_alone_is_not_a_veto():
    """Witness 2 needs its second witness: `n_present` > 1. The label flipped
    on the same person twice in 35 pairs, so alone it is not evidence."""
    solo = _inputs(inflight_speaker="speaker_1", speaker="speaker_2",
                   inflight_epoch="e1", speaker_epoch="e1", n_present=1)
    assert route_final(solo) is Route.MERGE
    room = _inputs(inflight_speaker="speaker_1", speaker="speaker_2",
                   inflight_epoch="e1", speaker_epoch="e1", n_present=2)
    assert route_final(room) is Route.SUPERSEDE
    assert merge_veto(room).startswith("cluster:")


def test_a_differing_epoch_disqualifies_the_witness_it_does_not_veto():
    """RRRobot vetoes on an epoch mismatch; here it only makes the cluster
    labels incomparable, because a reconnect renumbers from `speaker_0`."""
    i = _inputs(inflight_speaker="speaker_1", speaker="speaker_2",
                inflight_epoch="e1", speaker_epoch="e2", n_present=4)
    assert merge_veto(i) is None
    assert route_final(i) is Route.MERGE


def test_the_window_and_the_cap():
    assert route_final(_inputs(inflight_age_s=MERGE_WINDOW_S - 0.01)) is Route.MERGE
    assert route_final(_inputs(inflight_age_s=MERGE_WINDOW_S)) is Route.SUPERSEDE
    assert route_final(_inputs(inflight_text="x" * MERGE_MAX_CHARS)) is Route.SUPERSEDE
    assert route_final(_inputs(inflight_age_s=30.0), window_s=60.0) is Route.MERGE


def test_idle_is_new_and_empty_is_DROP_whatever_the_phase():
    """This test used to be `test_idle_and_empty_are_both_new`, and its NAME
    was the defect (results 111 next-slice 26).

    "Both new" was true of the function and false of the system: the engine read
    NEW inside its in-flight branch as "drop it" and on its idle branch as
    "start a run", so one answer meant two opposite things and the branch that
    starts runs never asked. Emptiness does not depend on the phase, so it is
    now asked first and answered `DROP` in both.
    """
    assert route_final(_inputs(phase_idle=True)) is Route.NEW
    assert route_final(_inputs(phase_idle=False, text="   ")) is Route.DROP
    assert route_final(_inputs(phase_idle=True, text="   ")) is Route.DROP, (
        "the case that was answered NEW without its text being looked at"
    )
    #: And the predicate both readers share, at its edges.
    assert is_empty_final("") and is_empty_final("   ") and is_empty_final(None)
    assert not is_empty_final("x") and not is_empty_final("...")


# =====================================================================
# 3. the barge: it drops the queue, writes a row, and does not promote
# =====================================================================


async def test_a_barge_drops_the_queued_run_and_writes_its_row(store, clock):
    """Results 48 Part A section 4: **6 of the 12 barge aborts were followed
    1 ms later by a `runs` PENDING row for the promoted queued turn**, one of
    which spoke 12,320 ms answering material five seconds overtaken."""
    gateway = HeldGateway()
    engine, sink = make_engine(store, gateway, clock)
    first, admission = await engine.submit(
        Turn(text="first", session_id="s", trigger="voice", client_msg_id="m1"))
    assert admission is Admission.RUN_NOW
    await asyncio.sleep(0)
    # Past the merge window, so the route answers SUPERSEDE and the turn takes
    # the queue -- which is the shape the barge must clear.
    clock.advance(MERGE_WINDOW_S + 1.0)
    queued_id, admission = await engine.submit(
        Turn(text="second", session_id="s", trigger="voice", client_msg_id="m2"))
    assert admission is Admission.QUEUED

    await engine.abort("s", first, reason="barge_in", promote=False,
                       drop_queued=True)
    gateway.release.set()
    await engine.drain()

    dropped = ledger(store, QUEUED_DROPPED_EVENT)
    assert len(dropped) == 1
    assert dropped[0]["dropped_run_id"] == queued_id
    assert dropped[0]["barge_run_id"] == first
    assert dropped[0]["reason"] == BARGE_DROP_REASON
    # and nothing was promoted: no run beyond the two ever streamed.
    assert not [f for f in sink.of("assistant_delta")]
    states = {(f["run_id"], f["state"]) for f in sink.of("run_state")}
    assert (queued_id, RunState.ABORTED.wire) in states
    assert (first, RunState.ABORTED.wire) in states


async def test_the_barge_does_not_promote(store, clock):
    """`promote=False` on a barge. Without it `_finalize`'s default starts the
    queued turn -- which is the line Ryan's third claim lands on."""
    gateway = HeldGateway()
    engine, sink = make_engine(store, gateway, clock)
    first, _ = await engine.submit(
        Turn(text="first", session_id="s", trigger="voice", client_msg_id="m1"))
    await asyncio.sleep(0)
    clock.advance(MERGE_WINDOW_S + 1.0)
    queued_id, admission = await engine.submit(
        Turn(text="second", session_id="s", trigger="voice", client_msg_id="m2"))
    assert admission is Admission.QUEUED
    await engine.abort("s", first, reason="barge_in", promote=False,
                       drop_queued=True)
    await asyncio.sleep(0)
    # The promoted run would be a `runs` PENDING row for `queued_id` and a
    # second stream request. There is neither.
    assert len(gateway.requests) == 1
    runs = [r for r in store.query("runs", order="id asc")
            if r.get("run_id") == queued_id]
    assert {r["state"] for r in runs} == {"PENDING", "ABORTED"}
    await engine.drain()


async def test_the_body_barge_reaches_both_flags(store, clock):
    """`body/server.py` is the caller that passed no override. The dispatcher's
    own test is `tests/rules/test_body_v2_server.py`; this one holds the
    engine's half: a barge reason clears the queue, an engine reason does not."""
    from brain.turn import why

    assert why.is_body_barge("barge_in")
    assert why.is_body_barge("user")
    assert not why.is_body_barge("queue-age-cap")
    assert not why.is_body_barge("preempt")


# =====================================================================
# 4. the instruments
# =====================================================================


async def test_the_coalesce_writes_a_row(store, clock):
    """Before this task a coalesce's only trace was the `" / "` in the text."""
    gateway = HeldGateway()
    engine, _ = make_engine(store, gateway, clock)
    await engine.submit(Turn(text="one", session_id="s", trigger="voice",
                             client_msg_id="m1"))
    await asyncio.sleep(0)
    clock.advance(MERGE_WINDOW_S + 1.0)
    await engine.submit(Turn(text="two", session_id="s", trigger="voice",
                             client_msg_id="m2"))
    _, admission = await engine.submit(Turn(text="three", session_id="s",
                                            trigger="voice", client_msg_id="m3"))
    assert admission is Admission.COALESCED
    rows = ledger(store, TURN_COALESCED_EVENT)
    assert len(rows) == 1 and rows[0]["capped"] is False
    assert rows[0]["incoming_chars"] == len("three")
    gateway.release.set()
    await engine.drain()


async def test_n_present_and_the_commit_time_reach_the_row(store, clock):
    """Instruments 3 and 4. `n_present` was on no row after 01:57Z and a turn
    row's `ts` is its admission time (31 of 147 >150 ms from any final)."""
    import time as _time

    from brain.turn.committed import COMMITS

    gateway = HeldGateway()
    engine, _ = make_engine(store, gateway, clock)
    COMMITS.clear()
    committed = _time.time() - 0.4
    await engine.submit(Turn(text="hello", session_id="s", trigger="voice",
                             client_msg_id="m1", committed_at=committed))
    gateway.release.set()
    await engine.drain()
    rows = ledger(store, TURN_ADMITTED_EVENT)
    assert len(rows) == 1
    assert rows[0]["commit_source"] == "body"
    assert rows[0]["commit_to_admit_ms"] >= 0
    assert rows[0]["n_present"] == 1          # no gate stack: the solo bypass
    assert rows[0]["n_present_fresh"] is False
    assert rows[0]["turn_id"] == turns_of(store, "user")[0]["id"]


# =====================================================================
# 6. the empty final, on the path that has NOTHING in flight
# =====================================================================
#
# Results 111 next-slice 26. `route_final` refuses an empty final -- "must not
# create or extend a turn, and must not be joined as an empty segment" -- but
# only where a run is ALREADY in flight, because `phase_idle` returns NEW
# before the empty-text check is ever reached, and because the engine's idle
# path does not call `route_final` at all: `submit` goes straight to
# `_start_run`, which has no opinion about text.
#
# So an empty final arriving into a quiet session buys a whole run. On the
# VOICE path `has_speech` withholds the `chat.send` upstream and it never gets
# here, which is exactly why this went unnoticed -- a prose qualifier standing
# in for a check, on a function every other submitter also reaches.


async def test_an_empty_final_into_a_quiet_session_buys_no_run(store, clock):
    """**THE DEFECT.** Nothing in flight, an empty final, and today a run.

    The assertion is on the ADMISSION and on the store, not on the route: what
    matters is that no run was started and no turn was written, which is the
    same outcome point 6 already gives an empty final that arrives while a run
    is live.
    """
    gateway = HeldGateway()
    engine, sink = make_engine(store, gateway, clock)

    run_id, admission = await engine.submit(
        Turn(text="   ", session_id="s", trigger="voice", client_msg_id="m1"))

    assert admission is Admission.DROPPED, "an empty final must not buy a run"
    assert run_id is None
    #: The same amount of driving the control test below gets, so the empty
    #: store here is a store that HAD the chance to be written and was not,
    #: rather than one nobody has reached yet.
    await asyncio.sleep(0)
    assert turns_of(store, "user") == [], "and it must not create a turn"
    #: The caller still gets its ack, which is the shape contract 4.1 gives a
    #: gated turn and the same one point 6's in-flight branch sends.
    acks = [f for f in sink.of("user_message_ack")]
    assert len(acks) == 1 and acks[0]["client_msg_id"] == "m1"


def test_NEW_is_structurally_unreachable_where_a_run_is_in_flight():
    """The engine's in-flight branch depends on this and cannot state it.

    `_route_for` always passes `phase_idle=False` (`engine.py:866`), so with the
    empty final now answering DROP there is no input left that returns NEW from
    that call site -- and the branch below `if route is Route.DROP` queues
    anything that is not MERGE, which would be the wrong thing to do with a NEW.
    The assumption is asserted here rather than left to be read off two files.
    """
    from itertools import product

    for text, veto, age, cap in product(
        ("x", "hello there"),
        (("Ryan", "Sam"), (None, None)),
        (0.0, MERGE_WINDOW_S + 1.0),
        ("", "y" * MERGE_MAX_CHARS),
    ):
        got = route_final(_inputs(
            phase_idle=False, text=text, inflight_text=cap,
            inflight_bound_name=veto[0], bound_name=veto[1],
        ) if age == 0.0 else _inputs(
            phase_idle=False, text=text, inflight_text=cap, inflight_age_s=age,
            inflight_bound_name=veto[0], bound_name=veto[1],
        ))
        assert got is not Route.NEW, (text, veto, age, len(cap))


async def test_a_non_empty_final_into_a_quiet_session_still_runs(store, clock):
    """The fix must not over-reach: an ordinary first turn is untouched."""
    gateway = HeldGateway()
    engine, _ = make_engine(store, gateway, clock)

    run_id, admission = await engine.submit(
        Turn(text="hello reachy", session_id="s", trigger="voice",
             client_msg_id="m1"))

    assert admission is Admission.RUN_NOW
    assert run_id is not None
    await asyncio.sleep(0)
    assert [r["text"] for r in turns_of(store, "user")] == ["hello reachy"], (
        "the control: the turn row IS written by this much driving, which is "
        "what makes the empty case's empty store mean something"
    )
    assert ledger(store, TURN_DROPPED_EVENT) == [], "and nothing was dropped"


async def test_each_drop_path_writes_its_own_row(store, clock):
    """**A DROP THAT LEAVES NO ROW CANNOT BE COUNTED**, and none of them did.

    Every drop path emitted the null-run ack and nothing else, and that ack goes
    to the one client over a websocket -- so "how often is a turn dropped, and
    why" had no query on any path. `phase_idle` is what separates the two
    empty-final drops, which is the distinction that made next-slice 26
    invisible: the in-flight path refused an empty final from the start, the
    idle path started a run for one, and neither left a trace.
    """
    gateway = HeldGateway()
    engine, _ = make_engine(store, gateway, clock)

    # 1. the IDLE path: nothing in flight.
    _, admission = await engine.submit(
        Turn(text="  ", session_id="s", trigger="voice", client_msg_id="m1"))
    assert admission is Admission.DROPPED

    # 2. the IN-FLIGHT path: a live run, then an empty final.
    run_id, admission = await engine.submit(
        Turn(text="hello", session_id="s", trigger="voice", client_msg_id="m2"))
    assert admission is Admission.RUN_NOW
    await asyncio.sleep(0)
    _, admission = await engine.submit(
        Turn(text="", session_id="s", trigger="voice", client_msg_id="m3"))
    assert admission is Admission.DROPPED

    rows = ledger(store, TURN_DROPPED_EVENT)
    assert len(rows) == 2, rows
    assert [r["phase_idle"] for r in rows] == [True, False], (
        "the two paths are distinguishable in the row, which is the whole point"
    )
    assert {r["reason"] for r in rows} == {DROPPED_EMPTY_REASON}
    assert [r["client_msg_id"] for r in rows] == ["m1", "m3"]
    #: LENGTHS, NEVER THE TEXT: a dropped turn is still Ryan speaking.
    assert [r["text_chars"] for r in rows] == [2, 0]
    assert all("text" not in r for r in rows)


async def test_the_gate_drop_writes_one_too_and_names_the_gate(store, clock):
    """The THIRD drop path, and the one that has been silent the longest.

    A gate drop has emitted the null-run ack since it was written and recorded
    nothing, so the three gates' own refusal rate -- voice-presence, the rest
    name-gate, the floor -- was not a query either. The reason carries the
    gate's own name rather than `empty`, which is what makes one query separate
    "he said nothing" from "the robot decided not to answer".
    """
    gateway = HeldGateway()
    engine, _ = make_engine(store, gateway, clock, gate=DropEveryTurn())

    _, admission = await engine.submit(
        Turn(text="hello reachy", session_id="s", trigger="voice",
             client_msg_id="m1"))
    assert admission is Admission.DROPPED

    rows = ledger(store, TURN_DROPPED_EVENT)
    assert len(rows) == 1, rows
    assert rows[0]["reason"] != DROPPED_EMPTY_REASON, (
        "a gate drop is not an empty final, and the row has to say which"
    )
    assert rows[0]["text_chars"] == len("hello reachy")
    assert rows[0]["client_msg_id"] == "m1"
