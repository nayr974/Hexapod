"""BRIEF 328: a falling edge belongs to the run that rose.

**327's FINDING 6, AND THE CHAIN IS WHAT MAKES IT A FAULT.** The speaking
writer is ONE PER PROCESS (`speaking_state.WRITER`, and its own docstring says
why: the Pi opens one socket per reply and the mic socket runs for the
session's life, so a per-socket writer would race its own predecessor's
falling edge onto the next reply's rising one), while the gateway's
`_finish_turn` runs PER SOCKET. So a socket closing while ANOTHER socket of
the session is mid-reply writes a falling edge for a reply that is still
speaking. Before 327 that edge said `reply_drained` and OPENED 326's outcome
window in the middle of the robot's own speech; since 327 it says
`socket_closed` and WITHDRAWS, which is the conservative wrong answer -- a
real raise earns no outcome row at all, and the scene gist and the gaze read
the robot as silent while it talks.

**THE DISCRIMINATOR WAS ALREADY ON THE WIRE.** `note` has taken `run_id` on
every edge since task 75 B.2 and stamps it on the row; nothing remembered it
across the pair. This brief remembers the RISING edge's run and refuses a
falling edge that cannot name it.

**AND THE REFUSAL NEEDS A SUBJECT, WHICH IS THE ONE PLACE THE BRIEF'S WORDING
HAD TO BE READ CAREFULLY.** "A falling edge whose run id is ABSENT or
DIFFERENT" is about a rising edge that NAMED a run: with nothing remembered
there is no discriminator, and skipping then would be the worse failure in the
same direction as the one this brief removes -- the row would stay busy to the
180 s ceiling and the speech-end hook would never fire. Five arms of
`tests/rules/test_social_addressing_producers.py` drive exactly that pair
(`note(True, "enqueue")` / `note(False, "drained")`, no run id at all) and
they are the suite's record that the no-run pair is a real shape.

**THE MANDATORY CEILING IS UNTOUCHED.** `CEILING_S` is still 180 s, still on
every row as `deadline_wall`, and is still the way back when the owning socket
never writes its edge -- which is now also the way back for a run whose only
falling edge was refused here. The arm below asserts it on the very row a
refusal leaves standing.

**ONE PREMISE OF THE BRIEF IS CORRECTED BY MEASUREMENT, NOT BY REASONING.**
The brief expects `skipped_foreign_run` to read 1 after the second socket
closes. It reads 2, and the arm asserts the measured number with the two
writer calls named: `aclose` reaches `_finish_turn` (which writes the falling
edge) and then `_cancel_tts` (which writes a second one), and before this
brief the second was swallowed by `note`'s change test because the first had
already moved the state. With both refused, both are counted -- which is the
unit `skipped_unchanged` already counts in, and the LOG is what the brief
holds to once per run.

**EACH ARM NAMES THE MUTATION THAT REDS IT AND WHICH LEVEL IT PROVES.**
"""

from __future__ import annotations

import asyncio
import logging
import pathlib
import time

import pytest
from brain.gateway_voice.driven import RunObserver
from brain.social import rows
from brain.speaking_state import CEILING_S, SpeakingWriter
from brain.store import Store
from brain.turn import SpeechProgress

from brain import row_keys as rk
from brain import speaking_state as speaking_mod
from tests.rules.test_326_a_raise_is_an_act_that_gets_an_outcome import SESSION
from tests.rules.test_327_the_decider_reads_the_same_window_the_outcome_does import (
    REPLY,
    Rig327,
    _bound_writer,
    _gateway_socket,
)

#: The run the first socket is speaking, and the run the second socket names.
RUN_SPEAKING = "rA"
RUN_OTHER = "rB"

WALL = 1_760_000_000.0


# =========================================================== the tree under test
#
# **A BARE `make test` FROM A WORKTREE WITHOUT `PYTHONPATH` TESTS THE LIVE
# TREE** (CLAUDE.md, THE LIVE TREE). RELATIVE, because a spelled worktree root
# can only ever pass in the tree that wrote it
# (`tests/test_no_worktree_root_is_spelled.py`).

ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_the_EDITED_MODULE_RESOLVED_INSIDE_THIS_TREE():
    """MUTATION: run this file with no `PYTHONPATH` from a worktree and it reds,
    naming the live tree's path -- which is the whole of the fault it guards.

    LEVEL: the import system. It proves nothing about the brief and everything
    about whether the arms below are about this tree.
    """
    source = pathlib.Path(speaking_mod.__file__).resolve()
    assert source.is_relative_to(ROOT), f"speaking_state came from {source}"
    assert pathlib.Path(__file__).resolve().is_relative_to(ROOT)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


# ================================ clause 1: a foreign falling edge is no change


def _second_socket(store, writer, *, run_id: str | None):
    """Another of the session's sockets, sharing the PROCESS's writer.

    `run_id` None is the ABSENT half of the brief's test -- a socket that never
    spoke, whose `_speech_run_id()` has neither a turn run, an audio run nor an
    observer to fall back on. A string is the DIFFERENT half, named by its own
    observer exactly as the first socket's is.
    """
    observer = None
    if run_id is not None:
        observer = RunObserver(hub=None, session_id=SESSION)
        observer.progress = SpeechProgress()
    socket = _gateway_socket(observer, store, speaking=writer, delay_s=0.005)
    return socket, observer


@pytest.mark.parametrize("other_run", [RUN_OTHER, None],
                         ids=["a_different_run", "no_run_at_all"])
def test_A_SECOND_SOCKET_CLOSING_MID_REPLY_IS_NOT_A_FALLING_EDGE(store, other_run):
    """**THE WHOLE OF THE BRIEF, DRIVEN THROUGH TWO REAL SOCKETS.** The first
    socket is really mid-reply with the production rising edge accepted under
    `rA`; the second socket of the same session really closes. The row must stay
    busy under `rA`, the refusal must be counted, no `socket_closed` row may be
    written, and the `Answerer` registration for the first's raise must be
    NEITHER opened NOR withdrawn. Then the first socket's OWN drain writes
    `reply_drained` with `rA` and opens the window.

    PRE-328 the second socket's close writes `socket_closed`, 326's consumer
    withdraws, `speech_end_closed` reads 1 and the raise earns no row even when
    the reply it registered for is spoken in full.

    MUTATION: delete the foreign-run branch from `SpeakingWriter.note` (the
    pre-328 code exactly) and this reds four ways -- the row's `busy`, its
    `reason`, `skipped_foreign_run` at 0 and `speech_end_closed` at 1.

    LEVEL: two real `VoiceSession`s, a real `RunObserver`, the real
    `SpeakingWriter`, the real `Brain._bind_speech_edges` and the real
    `Answerer` -- and no double between them. Only the STT and TTS engines are
    stubs, and neither can decide a reason or a run.
    """
    rig = Rig327(store)
    rig.raise_once("I keep thinking about that window.", run_id=RUN_SPEAKING,
                   now=time.time())
    assert rig.answerer.describe()["awaiting"] == 1, "the raise has to be waiting"

    writer = _bound_writer(store, rig.answerer, at=rig.wall[0])

    async def drive() -> None:
        observer = RunObserver(hub=None, session_id=SESSION)
        observer.progress = SpeechProgress()
        #: A SLOW ENGINE, so the reply is provably still in flight when the
        #: second socket goes (327's own arm, and for its reason).
        speaking = _gateway_socket(observer, store, speaking=writer, delay_s=5.0)
        await observer.on_frame({"type": "user_message_ack",
                                 "run_id": RUN_SPEAKING})
        await speaking.attach_driven()
        await observer.on_frame({"type": "assistant_delta",
                                 "run_id": RUN_SPEAKING, "text": REPLY})
        #: THE RISING EDGE IS THE GATEWAY'S OWN, under the run that rose.
        assert writer.last[rk.SPEAKING_BUSY] is True
        assert writer.last[rk.SPEAKING_REASON] == rk.SPEAKING_REASON_ENQUEUE
        assert writer.last[rk.SPEAKING_RUN_ID] == RUN_SPEAKING
        assert speaking._speech_pending() is True, \
            "the reply must still be in flight, or this is not a MID-reply close"
        writes_before = writer.writes
        #: **AND THE UNCHANGED COUNTER'S VALUE IS TAKEN HERE AND NOT ASSUMED
        #: ZERO.** `_enqueue` runs once per clause and this reply is three, so
        #: the rising edges after the first are already UNCHANGED edges -- the
        #: class docstring's "a reply costs two writes and not two per clause".
        #: What the arm asserts is that the foreign close moves NEITHER of them.
        unchanged_before = writer.describe()["skipped_unchanged"]
        assert unchanged_before > 0, \
            "the clauses after the first are unchanged rising edges"

        #: ANOTHER SOCKET OF THE SAME SESSION CLOSES, mid-reply, and it is not
        #: the one speaking.
        other, other_observer = _second_socket(store, writer, run_id=other_run)
        if other_observer is not None:
            await other_observer.on_frame({"type": "user_message_ack",
                                           "run_id": other_run})
        assert other._speech_run_id() == other_run, \
            "the premise of this arm is which run the closing socket names"
        await other.aclose()

        #: THE ROW DID NOT MOVE: still busy, still `rA`, still the enqueue.
        assert writer.writes == writes_before, "a refused edge writes no row"
        assert writer.last[rk.SPEAKING_BUSY] is True
        assert writer.last[rk.SPEAKING_REASON] == rk.SPEAKING_REASON_ENQUEUE
        assert writer.last[rk.SPEAKING_RUN_ID] == RUN_SPEAKING
        #: AND THE CEILING IS STILL ON THAT ROW AND IS STILL THE WAY BACK.
        assert (writer.last[rk.SPEAKING_DEADLINE_WALL]
                - writer.last[rk.SPEAKING_WRITTEN_WALL]) == CEILING_S

        #: **TWO REFUSALS AND NOT ONE, MEASURED.** `aclose` writes the falling
        #: edge twice -- `_finish_turn` and then `_cancel_tts` -- and before
        #: this brief the second was swallowed by the change test the first had
        #: already satisfied. The counter's unit is the EDGE, as
        #: `skipped_unchanged`'s is.
        assert writer.describe()["skipped_foreign_run"] == 2
        assert writer.describe()["skipped_unchanged"] == unchanged_before, \
            "the two counters are DISJOINT: a foreign edge is not an unchanged one"
        assert writer.ended_fired == 0, "no hook may hear a foreign edge"

        #: AND THE FIRST SOCKET'S OWN DRAIN STILL WORKS, under its own run.
        await speaking.aclose()

    asyncio.run(drive())

    #: `aclose` on the speaking socket IS `socket_closed` and not `drained` --
    #: 327's word, and the arm above it is the one that pins it. What matters
    #: here is that the edge was ACCEPTED: it named the run that rose.
    assert writer.last[rk.SPEAKING_BUSY] is False
    assert writer.last[rk.SPEAKING_RUN_ID] == RUN_SPEAKING
    assert writer.ended_fired == 1, "the owning socket's edge reached the hook"

    #: 326's consumer saw ONE edge for this run, which is what 326 and 327 both
    #: assume, and it was the owning socket's.
    counts = rig.answerer.describe()
    assert counts["speech_end_closed"] == 1
    assert counts["speech_end_withdrawn"] == 0
    assert counts["awaiting"] == 0


def test_THE_OWNING_SOCKETS_DRAIN_OPENS_THE_WINDOW_AFTER_A_FOREIGN_CLOSE(store):
    """**THE OTHER HALF OF CLAUSE 1, AND THE ONE THE RAISE CARES ABOUT.** The
    foreign close is refused and then the reply really drains: `reply_drained`
    under `rA`, the window OPENS, and the raise earns its outcome row.

    **AND THE ROUTE PRE-328 TAKES TO "NO OUTCOME ROW" IS NOT THE ONE 327
    NAMED, MEASURED HERE AND NOT REASONED.** 327's finding says the spurious
    edge WITHDRAWS the registration. It does not, for a foreign run: the
    `Answerer` is keyed by run id and refuses an empty one, so
    `note_speech_end("rB")` pops nothing and `speech_end_closed` stays 0. What
    the spurious edge takes is the CHANGE -- the row is already not-busy when
    the owning socket drains, so `note`'s change test swallows the real edge,
    `_note_ended` never fires for `rA`, and the registration is STARVED to
    `_abandon_stale` rather than withdrawn. Measured pre-328 on this arm's own
    objects: `awaiting` 1, `speech_end_opened` 0, 0 outcome rows. The
    consequence the brief states is the one that happens; the route is the
    other one, and a reader chasing `speech_end_closed` for it would find a
    zero and call the fault absent.

    MUTATION: delete the foreign-run branch from `SpeakingWriter.note` (the
    pre-328 code exactly) and this reds with `speech_end_opened == 0`, the
    owning drain counted `skipped_unchanged`, and no outcome row.

    LEVEL: `Answerer.note_speech_end` and `_open_at_speech_end` through the
    production `SpeakingWriter` bind and `Brain._bind_speech_edges`; the two
    sockets are the arm above.
    """
    rig = Rig327(store)
    rig.raise_once("One.", run_id=RUN_SPEAKING, now=time.time())
    writer = _bound_writer(store, rig.answerer, at=rig.wall[0])

    #: The rising edge of the reply that is speaking.
    writer.note(True, rk.SPEAKING_REASON_ENQUEUE, session_id=SESSION,
                run_id=RUN_SPEAKING)
    #: Another socket's close, mid-reply.
    writer.note(False, rk.SPEAKING_REASON_CLOSED, session_id=SESSION,
                run_id=RUN_OTHER)
    #: NEITHER OPENED NOR WITHDRAWN, which reads the same in both codes and is
    #: said here so the arm's force is not mistaken for it.
    assert rig.answerer.describe()["awaiting"] == 1, "still waiting for its own edge"
    assert rig.answerer.describe()["speech_end_closed"] == 0

    #: **THE REPLY'S OWN DRAIN, AND THIS IS THE FAULT.** Pre-328 the row has
    #: already fallen, so this edge is UNCHANGED and the hook never hears it.
    writer.note(False, rk.SPEAKING_REASON_DRAINED, session_id=SESSION,
                run_id=RUN_SPEAKING)
    counts = rig.answerer.describe()
    assert counts["speech_end_opened"] == 1, \
        "the owning socket's drain must reach 326's consumer"
    assert counts["speech_end_closed"] == 0 and counts["awaiting"] == 0
    assert writer.ended_fired == 1 and writer.skipped_unchanged == 0
    assert writer.describe()["skipped_foreign_run"] == 1

    rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
    written = rig.score(attentive={"id:Ryan": True})
    assert len(written) == 1, "the raise earns its row"
    assert written[0]["window_from"] == rows.OUTCOME_FROM_SPEECH_END


# ===================================== clause 2: a matching edge is unchanged


def test_A_MATCHING_FALLING_EDGE_IS_BYTE_IDENTICAL_TO_BEFORE(store):
    """**THE PAIR THE WHOLE CHANNEL IS MADE OF, UNMOVED.** Rising and falling
    under one run: two writes, two rows, `seq` 1 and 2, and the falling row's
    every field is what the pre-328 writer wrote. The row is asserted WHOLE,
    not field by field, so an added or renamed key reds here.

    MUTATION: invert the foreign test (`!=` to `==`) and this reds with no
    falling row at all -- the pair the robot's whole speech channel is made of
    stops working, which is why this arm is the brief's own "byte-identical"
    clause and not a formality. The existing speaking-state suite
    (`test_260_window_base_is_the_rooms_end.py`,
    `test_social_addressing_producers.py`, `test_296_unanswered_window.py`,
    `test_326...`, `test_327...`) is the rest of that clause.

    **THIS ARM CANNOT RED ON THE PRE-328 CODE FOR A BEHAVIOURAL REASON, AND
    THAT IS WHAT IT IS FOR**: it asserts that this brief changed NOTHING on the
    accepted pair. Run against the pre-328 writer it reds only on the new
    counter's key, so its force is the named mutation above and the existing
    suite beside it, and this paragraph is here so a later reader does not read
    its green as evidence about the refusal.

    LEVEL: the real `SpeakingWriter` over a real `Store`, and the row read back
    out of `state` rather than off the object.
    """
    writer = SpeakingWriter(store, now=lambda: WALL)
    writer.note(True, rk.SPEAKING_REASON_ENQUEUE, session_id=SESSION,
                run_id=RUN_SPEAKING)
    writer.note(False, rk.SPEAKING_REASON_DRAINED, session_id=SESSION,
                run_id=RUN_SPEAKING)

    import os

    expected = {
        rk.SPEAKING_VERSION: rk.SPEAKING_SCHEMA,
        rk.SPEAKING_BUSY: False,
        rk.SPEAKING_REASON: rk.SPEAKING_REASON_DRAINED,
        rk.SPEAKING_SEQ: 2,
        rk.SPEAKING_PID: os.getpid(),
        rk.SPEAKING_WRITTEN_WALL: WALL,
        rk.SPEAKING_DEADLINE_WALL: WALL + CEILING_S,
        rk.SPEAKING_SESSION_ID: SESSION,
        rk.SPEAKING_RUN_ID: RUN_SPEAKING,
    }
    assert writer.last == expected
    #: AND OFF THE STORE, which is what perception actually reads.
    stored = store.get("state", rk.SPEAKING_STATE_KEY)
    assert stored["json"] == expected
    assert writer.describe()["writes"] == 2
    assert writer.describe()["skipped_foreign_run"] == 0
    assert writer.describe()["skipped_unchanged"] == 0
    assert writer.describe()["busy_run"] is None, \
        "there is no busy run to protect once the row has fallen"

    #: **AND THE SECOND FALLING EDGE OF THE SAME `aclose` IS STILL UNCHANGED,
    #: WHICH IS A PRODUCTION SHAPE AND NOT A CORNER.** `aclose` writes the edge
    #: twice -- `_finish_turn` then `_cancel_tts` -- and `_finish_turn` CLEARS
    #: `_turn_run_id` between them, so the second call's `_speech_run_id()` can
    #: name a different run or none at all. It must read `skipped_unchanged`:
    #: the refusal's subject is a BUSY run, and after an accepted fall there is
    #: none.
    #:
    #: ARMED BECAUSE THE SWEEP SAID SO: with the `_busy_run = None` line
    #: dropped from the accepted-fall branch, nothing in the suite moved
    #: (mutation M5 found no arm), and the counter a census reads would have
    #: carried one refusal per closing socket on every ordinary reply.
    #:
    #: MUTATION: drop that line and this reds -- `skipped_foreign_run` 1,
    #: `skipped_unchanged` 0.
    writer.note(False, rk.SPEAKING_REASON_CANCELLED, session_id=SESSION)
    assert writer.describe()["skipped_unchanged"] == 1
    assert writer.describe()["skipped_foreign_run"] == 0
    assert writer.describe()["writes"] == 2, "and it wrote no row"


def test_A_FALLING_EDGE_WHOSE_RISING_EDGE_NAMED_NO_RUN_IS_STILL_A_CHANGE(store):
    """**A REFUSAL NEEDS A SUBJECT.** With no run remembered there is no
    discriminator, so the falling edge is taken -- whether it names a run or
    not. Skipping here would leave the row busy to the 180 s ceiling and fire
    no speech-end hook, which is the same failure this brief removes, one
    direction worse.

    MUTATION: drop the `owner` test and refuse whenever the ids differ
    (`str(run_id or "") != self._busy_run` unconditionally) and this reds on
    both parametrised halves -- and so do five arms of
    `tests/rules/test_social_addressing_producers.py`, which drive the no-run
    pair as the production shape it is.

    PRE-328 this arm reds only on the new counter's key, as the arm above does
    and for its reason: what it pins is a shape this brief must not break.

    LEVEL: the real `SpeakingWriter`; the no-run pair is the one the mic socket
    and the undriven path produce.
    """
    for falling_run in (None, RUN_OTHER):
        writer = SpeakingWriter(store, now=lambda: WALL)
        writer.note(True, rk.SPEAKING_REASON_ENQUEUE, session_id=SESSION)
        assert writer.last[rk.SPEAKING_RUN_ID] is None
        writer.note(False, rk.SPEAKING_REASON_DRAINED, session_id=SESSION,
                    run_id=falling_run)
        assert writer.last[rk.SPEAKING_BUSY] is False, falling_run
        assert writer.describe()["skipped_foreign_run"] == 0, falling_run
        assert writer.describe()["writes"] == 2, falling_run


# ====================== clause 3: a rising edge replaces the remembered run


def test_A_RISING_EDGE_FROM_A_SECOND_RUN_WHILE_BUSY_REPLACES_THE_RUN(store):
    """**THE NEWER REPLY OWNS THE STATE**, as the gateway's own ordering
    implies: the next reply's first clause is enqueued before the last one's
    socket has finished draining. The second rising edge is still an UNCHANGED
    edge -- no row, `skipped_unchanged` moves, exactly as today -- and what it
    changes is which run the writer will accept a falling edge from.

    MUTATION: update the remembered run only on the ACCEPTED rising edge (after
    the change test) and this reds: `rB`'s own drain is refused as foreign, the
    row never falls, and the reply that is really speaking gets no end at all
    until the 180 s ceiling. That is the mutation this arm exists for, because
    it is the one a reader would write.

    LEVEL: the real `SpeakingWriter`; the two-replies-overlapping order is the
    session's and is asserted one arm up through the real sockets.
    """
    writer = SpeakingWriter(store, now=lambda: WALL)
    writer.note(True, rk.SPEAKING_REASON_ENQUEUE, session_id=SESSION,
                run_id=RUN_SPEAKING)
    writer.note(True, rk.SPEAKING_REASON_ENQUEUE, session_id=SESSION,
                run_id=RUN_OTHER)

    #: A RISING EDGE WHILE BUSY IS UNCHANGED, and that has not moved.
    assert writer.describe()["skipped_unchanged"] == 1
    assert writer.describe()["writes"] == 1
    assert writer.last[rk.SPEAKING_RUN_ID] == RUN_SPEAKING, \
        "no row was written, so the row still names the first run"

    #: THE FIRST RUN IS NOW THE FOREIGN ONE.
    writer.note(False, rk.SPEAKING_REASON_DRAINED, session_id=SESSION,
                run_id=RUN_SPEAKING)
    assert writer.last[rk.SPEAKING_BUSY] is True
    assert writer.describe()["skipped_foreign_run"] == 1

    #: AND THE SECOND RUN'S OWN EDGE IS ACCEPTED.
    writer.note(False, rk.SPEAKING_REASON_DRAINED, session_id=SESSION,
                run_id=RUN_OTHER)
    assert writer.last[rk.SPEAKING_BUSY] is False
    assert writer.last[rk.SPEAKING_RUN_ID] == RUN_OTHER
    assert writer.describe()["writes"] == 2


def test_THE_REFUSAL_IS_LOGGED_ONCE_PER_RUN_AT_DEBUG(store, caplog):
    """The brief's own bound on the log, and it is a bound and not a nicety: a
    line per refused edge on a session whose sockets churn would be the
    `rate-over-an-edge-driven-writer` fault in `brain.log`, which carries his
    words and is read as counts.

    MUTATION: log unconditionally and this reds at 2 lines for one run; log at
    INFO and it reds on the level, because this file's default is read at INFO.

    LEVEL: the real writer's own logger.
    """
    writer = SpeakingWriter(store, now=lambda: WALL)
    writer.note(True, rk.SPEAKING_REASON_ENQUEUE, session_id=SESSION,
                run_id=RUN_SPEAKING)
    with caplog.at_level(logging.DEBUG, logger=speaking_mod.log.name):
        writer.note(False, rk.SPEAKING_REASON_CLOSED, session_id=SESSION,
                    run_id=RUN_OTHER)
        writer.note(False, rk.SPEAKING_REASON_CANCELLED, session_id=SESSION,
                    run_id=None)
    lines = [r for r in caplog.records
             if r.name == speaking_mod.log.name and "brief 328" in r.getMessage()]
    assert len(lines) == 1, [r.getMessage() for r in lines]
    assert lines[0].levelno == logging.DEBUG
    assert RUN_SPEAKING in lines[0].getMessage()
    assert writer.describe()["skipped_foreign_run"] == 2, \
        "both edges are counted; it is the LOG that is once per run"

    #: **ONCE PER RUN MEANS A SECOND RUN GETS ITS OWN LINE**, which is the half
    #: a "log only the first ever" implementation satisfies silently: the bound
    #: would then be once per PROCESS and the next overlap of the day would be
    #: unreadable in `brain.log` with the counter the only trace.
    #:
    #: ARMED BECAUSE THE SWEEP SAID SO: with the `_foreign_logged = None` reset
    #: dropped from the rising-edge branch, nothing in the suite moved
    #: (mutation M6 found no arm).
    #:
    #: MUTATION: drop that reset and this reds at 1 line for two runs.
    writer.note(True, rk.SPEAKING_REASON_ENQUEUE, session_id=SESSION,
                run_id="rC")
    with caplog.at_level(logging.DEBUG, logger=speaking_mod.log.name):
        writer.note(False, rk.SPEAKING_REASON_CLOSED, session_id=SESSION,
                    run_id=RUN_OTHER)
    again = [r for r in caplog.records
             if r.name == speaking_mod.log.name and "brief 328" in r.getMessage()]
    assert len(again) == 2, [r.getMessage() for r in again]
    assert "rC" in again[1].getMessage()


# ================================================== clause 4: the health key


def test_HEALTH_VOICE_SPEAKING_CARRIES_skipped_foreign_run(store):
    """The counter is READABLE, through `Brain.health()` and not off the object
    -- `SpeakingWriter.describe()` had exactly one caller in `brain/` before
    this brief (`social/scene.py`, for `busy` alone), so every one of its ten
    counters was written, correct and readable nowhere.

    MUTATION: drop the `speaking` key from the voice block and this reds; drop
    `skipped_foreign_run` from `describe` and it reds naming it.

    LEVEL: the real `Brain.health()` over the real process writer.
    """
    import tests.test_health_social_block as hs

    held = speaking_mod.WRITER
    speaking_mod.WRITER = SpeakingWriter(store, now=lambda: WALL)
    try:
        speaking_mod.WRITER.note(True, rk.SPEAKING_REASON_ENQUEUE,
                                 session_id=SESSION, run_id=RUN_SPEAKING)
        speaking_mod.WRITER.note(False, rk.SPEAKING_REASON_CLOSED,
                                 session_id=SESSION, run_id=RUN_OTHER)
        block = hs._brain().health()["voice"]["speaking"]
    finally:
        speaking_mod.WRITER = held

    assert block["skipped_foreign_run"] == 1, block
    #: BESIDE, not instead of: the writer's existing counters are all there.
    for name in ("busy", "seq", "writes", "write_errors", "skipped_unchanged",
                 "ended_bound", "ended_fired", "started_fired", "ceiling_s"):
        assert name in block, sorted(block)
    assert block["ceiling_s"] == CEILING_S == 180.0, \
        "the mandatory ceiling is untouched by this brief"
