"""TASK 138 E3: L4's two built jobs, their hourly caps, and what they refuse.

THE CAPS ARE DRIVEN AS SEQUENCES, not as predicates (the brief's own requirement,
and task 46's lesson: five guards each caught by their own mutant while the warm
still never fired in the case that ordered it). Six calls inside an hour admitted
and the seventh refused; the hour crossed and the seventh admitted; a RESTART
between the fifth and sixth reloading five from rows rather than zero.

EVERY STAMP IS DERIVED FROM `now`. The cap reads a window off each row's own `ts`,
so a literal stamp here is the shape `make test-clock` exists to catch -- and the
rows are written by calling the writer (`l4`'s own jobs), never hand-built, so a
row shape this file invented could not pass.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.social import l4
from brain.social import rows as social_rows
from brain.store import Store

SESSION = "reachy"


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


class _Engine:
    """`complete_json`'s contract and a call counter. Nothing else."""

    def __init__(self, reply=None, raises=None):
        self.reply = reply if reply is not None else {"kind": "settled_in", "note": "ok"}
        self.raises, self.calls = raises, 0

    async def complete_json(self, request):
        self.calls += 1
        self.request = request
        if self.raises is not None:
            raise self.raises
        return self.reply


def run(coro):
    return asyncio.run(coro)


SCENE = {
    "event": social_rows.SCENE_STATE,
    "ts": "2026-10-03T04:00:00.000Z",
    "people": [{"who": "id:Ryan", "attentive": True}, {"who": "anon:ab"}],
    "conversation": {"state": "quiet", "ended": True},
    social_rows.SCENE_ACTIVITY: "reading",
}


# ------------------------------------------------------------------- the cap


def test_the_WORDS_CAP_is_DERIVED_from_the_rung4_refractory_not_typed():
    """"the rung-4 refractory's rate" is a RATE: the window over the refractory.
    Typing 6 beside a 600 would be two numbers to keep in step, and the first edit
    to one would leave the other saying the old thing."""
    assert social_rows.L4_CAPS[social_rows.L4_WORDS] == int(
        social_rows.L4_WINDOW_S // social_rows.RUNG4_REFRACTORY_S) == 6
    assert social_rows.L4_CAPS[social_rows.L4_INTERPRET] == 6
    #: The third job is NAMED and not capped here, because loom and reverie are the
    #: stream of thought and this task touches neither.
    assert social_rows.L4_THOUGHT in social_rows.L4_JOBS
    assert social_rows.L4_THOUGHT not in social_rows.L4_CAPS


def test_SIX_CALLS_AN_HOUR_ADMITTED_AND_THE_SEVENTH_REFUSED(store):
    """The sequence, through the entry point, with every row written by the job."""
    engine = _Engine()
    now = 1_791_000_000.0
    seen = []
    for index in range(7):
        out = run(l4.interpret(engine, store, enabled=True, scene=SCENE,
                               now=now + index * 60.0))
        seen.append((out["admitted"], out["reason"]))
    assert seen[:6] == [(True, "")] * 6
    assert seen[6] == (False, "capped")
    #: The seventh made NO CALL, which is what a cap is for.
    assert engine.calls == 6
    #: And the refusal is on the record with the numbers that produced it.
    last = store.query("ledger", where={"source": social_rows.SOURCE},
                       order="id desc", limit=1)[0]["json"]
    assert last["reason"] == "capped" and last["used"] == 6 and last["cap"] == 6


def test_THE_HOUR_CROSSED_and_the_seventh_is_admitted(store):
    """The window is a rolling hour off each row's own `ts`, so the first call
    leaving it frees a slot -- not a clock-aligned bucket that would let twelve
    through at :59 and :01."""
    engine = _Engine()
    now = 1_791_000_000.0
    for index in range(6):
        run(l4.interpret(engine, store, enabled=True, scene=SCENE,
                         now=now + index * 60.0))
    assert run(l4.interpret(engine, store, enabled=True, scene=SCENE,
                            now=now + 350.0))["reason"] == "capped"
    #: An hour after the FIRST call, that one has left the window.
    out = run(l4.interpret(engine, store, enabled=True, scene=SCENE,
                           now=now + social_rows.L4_WINDOW_S + 1.0))
    assert out["admitted"] is True and out["reason"] == ""
    assert engine.calls == 7


def test_a_RESTART_between_the_fifth_and_sixth_reloads_FIVE_from_rows(store):
    """**The whole reason the cap is a query.** A counter in this process would be
    forgotten here and the robot would get a fresh six every restart; the rows are
    the record, so the count survives. Driven by throwing the module's state away --
    there is none to throw, which is the point, so the assertion is that a brand-new
    read of the same store sees five."""
    engine = _Engine()
    now = 1_791_000_000.0
    for index in range(5):
        run(l4.interpret(engine, store, enabled=True, scene=SCENE,
                         now=now + index * 60.0))
    assert l4.used_this_hour(store, social_rows.L4_INTERPRET, now=now + 300.0) == 5
    #: A second Store handle on the same file is the closest thing to a restart a
    #: test can take, and it reads the same five.
    with Store.open(store.path) as reopened:
        assert l4.used_this_hour(reopened, social_rows.L4_INTERPRET,
                                 now=now + 300.0) == 5
        out = run(l4.interpret(reopened, store, enabled=True, scene=SCENE,
                               now=now + 360.0))
    assert out["admitted"] is True
    assert run(l4.interpret(engine, store, enabled=True, scene=SCENE,
                            now=now + 420.0))["reason"] == "capped"


def test_a_REFUSED_call_does_NOT_count_against_the_cap(store):
    """The row records the refusal, and counting it would make the record change the
    behaviour it records -- a capped hour would cap itself harder the more often it
    was asked."""
    engine = _Engine()
    now = 1_791_000_000.0
    for _ in range(4):
        run(l4.interpret(engine, store, enabled=False, scene=SCENE, now=now))
    assert l4.used_this_hour(store, social_rows.L4_INTERPRET, now=now) == 0
    assert store.query("ledger", where={"source": social_rows.SOURCE}) != []


def test_an_UNREADABLE_LEDGER_fails_CLOSED(store):
    """An unreadable hour is not an empty one: returning 0 would uncap the robot for
    as long as the ledger stayed unreadable, and the cost the other way is one
    deliberation."""

    class _Broken:
        class _Conn:
            def execute(self, *a, **k):
                raise RuntimeError("the ledger is gone")
        _conn = _Conn()

        def append(self, *a, **k):
            return 1

    assert l4.used_this_hour(_Broken(), social_rows.L4_INTERPRET) == 6
    gate = l4.pre_checks(_Broken(), social_rows.L4_INTERPRET, enabled=True,
                         engine=_Engine())
    assert gate["open"] is False and gate["refusal"] == "capped"


def test_the_TWO_JOBS_CAPS_ARE_INDEPENDENT(store):
    """One job exhausting its hour must not silence the other: they are different
    consumers on different tiers and the cap is per job."""
    engine = _Engine()
    now = 1_791_000_000.0
    for index in range(6):
        run(l4.interpret(engine, store, enabled=True, scene=SCENE,
                         now=now + index * 60.0))
    assert l4.used_this_hour(store, social_rows.L4_INTERPRET, now=now) == 6
    assert l4.used_this_hour(store, social_rows.L4_WORDS, now=now) == 0


# ----------------------------------------------------- the interpretation job


def test_the_PROMPT_CARRIES_COUNTS_AND_ENUMS_AND_NEVER_A_TRANSCRIPT(store):
    """**The brief's own test, and the one that matters here.** A fixture carrying
    his words in the store must not reach the prompt -- and it cannot, because
    `scene_brief` builds its own dict of counts and enums rather than copying the
    row through. Asserted by the KEY LIST, not by searching the prose for a word
    that happens to be absent."""
    text, keys = l4.scene_brief(SCENE, {"kind": "attentive_episode", "episode_s": 4.0},
                                now=1_791_000_000.0)
    assert set(keys) == {"people", "attentive", "activity", "conversation",
                         "conversation_ended", "scene_age_s", "opening", "episode_s"}
    assert keys["people"] == 2 and keys["attentive"] == 1
    #: A scene row with a text field bolted on cannot carry it through.
    dirty = dict(SCENE) | {"partial": "I was saying something about the kettle",
                           "transcript": "his words"}
    text2, keys2 = l4.scene_brief(dirty, None, now=1_791_000_000.0)
    assert set(keys2) == set(keys)
    assert "kettle" not in text2 and "his words" not in text2


def test_INTERRUPTIBLE_IS_DELIBERATELY_NOT_IN_THE_PROMPT():
    """Task 132 measured it agreeing with itself 3 times in 19 on byte-identical
    frames and 135 demoted it to telemetry. Feeding one model's unreproducible
    output to another as fact is how a number nobody can reproduce acquires
    authority."""
    scene = dict(SCENE) | {social_rows.SCENE_INTERRUPTIBLE: 1.0}
    text, keys = l4.scene_brief(scene, None, now=1_791_000_000.0)
    assert social_rows.SCENE_INTERRUPTIBLE not in keys
    assert "interruptible" not in text


def test_the_REQUEST_is_TIER_B_ambient_with_the_CLOSED_schema(store):
    engine = _Engine()
    run(l4.interpret(engine, store, enabled=True, scene=SCENE, now=1_791_000_000.0))
    request = engine.request
    assert request.tier == l4.INTERPRET_TIER == "b"
    assert request.priority == l4.INTERPRET_PRIORITY
    assert request.schema["properties"]["kind"]["enum"] == list(
        social_rows.INTERPRET_KINDS)
    assert request.tags == {"consumer": "social.interpret"}


def test_a_KIND_OUTSIDE_THE_VOCABULARY_is_UNPARSEABLE_not_unclear(store):
    """"the model said something we do not have" and "the model could not tell" are
    different facts, and mapping the first to the second would hide an engine that
    ignored the enum."""
    assert l4.parse_interpretation({"kind": "making_a_sandwich", "note": "x"}) == (
        None, "")
    assert l4.parse_interpretation({"kind": "unclear", "note": "x"})[0] == "unclear"
    out = run(l4.interpret(_Engine(reply={"kind": "nonsense", "note": "x"}), store,
                           enabled=True, scene=SCENE, now=1_791_000_000.0))
    assert out["admitted"] is True and out["reason"] == "unparseable"


def test_the_ROW_carries_the_notes_LENGTH_and_never_the_note(store):
    engine = _Engine(reply={"kind": "resting", "note": "he has been still a while"})
    out = run(l4.interpret(engine, store, enabled=True, scene=SCENE,
                           now=1_791_000_000.0))
    assert out["kind"] == "resting"
    payload = store.query("ledger", where={"source": social_rows.SOURCE},
                          order="id desc", limit=1)[0]["json"]
    assert payload["note_chars"] == len("he has been still a while")
    assert "still a while" not in str(payload)
    assert set(payload) == social_rows.L4_ROW_KEYS


def test_NO_SCENE_is_a_REFUSAL_WITH_A_REASON_not_an_empty_result(store):
    """131's rule in a new place: never having seen the room is not an empty room."""
    engine = _Engine()
    out = run(l4.interpret(engine, store, enabled=True, scene=None,
                           now=1_791_000_000.0))
    assert out["admitted"] is False and out["reason"] == "nothing_to_read"
    assert engine.calls == 0


def test_an_ABORT_is_named_apart_from_a_FAILURE(store):
    """An abort is the priority system working -- a person spoke and the turn path
    took the slot back -- and a census that read the robot's good manners as an
    error rate would be measuring the wrong thing."""
    from brain.gateway import AmbientAborted

    aborted = AmbientAborted("aborted_for_voice", tier="b", priority=1)
    out = run(l4.interpret(_Engine(raises=aborted), store,
                           enabled=True, scene=SCENE, now=1_791_000_000.0))
    assert out["reason"] == "aborted"
    out2 = run(l4.interpret(_Engine(raises=RuntimeError("the engine is gone")), store,
                            enabled=True, scene=SCENE, now=1_791_000_000.0))
    assert out2["reason"] == "call_failed"


def test_the_KNOB_OFF_makes_NO_CALL(store):
    engine = _Engine()
    out = run(l4.interpret(engine, store, enabled=False, scene=SCENE,
                           now=1_791_000_000.0))
    assert out["admitted"] is False and out["reason"] == "knob_off"
    assert engine.calls == 0


# --------------------------------------------------------------- parse_words


def test_STAY_SILENT_uses_DELIVERS_OWN_TOKEN_and_outranks_a_lower_rung():
    """One spelling of a decline, shared with the proposer prompt
    (`deliver.SENTINELS`). A reply carrying BOTH is declining -- the quieter reading
    of an ambiguous answer, which is the direction this layer errs in."""
    from brain.mind_loop.deliver import SENTINELS

    assert SENTINELS[0] == "STAY_SILENT"
    assert l4.parse_words("STAY_SILENT") == ("stay_silent", None)
    assert l4.parse_words("STAY_SILENT\nINSTEAD: 0") == ("stay_silent", None)
    #: An EMPTY reply is a SILENT run, which this brain persists as `""`. Silence is
    #: the decline.
    assert l4.parse_words("") == ("stay_silent", None)
    assert l4.parse_words(None) == ("stay_silent", None)


def test_INSTEAD_is_ANCHORED_and_the_rung_is_a_NUMBER():
    """The rungs are numbers because that is the vocabulary the gate, the act row
    and `bid.compose` already use; naming them in words here would be the second
    vocabulary this repo keeps paying for. Anchored to a line start so a sentence
    that happens to contain the word cannot match."""
    assert l4.parse_words("INSTEAD: 2") == ("instead", 2)
    assert l4.parse_words("  instead : 1 ") == ("instead", 1)
    assert l4.parse_words("we could go instead: 2 somewhere") == ("words", None)
    assert l4.parse_words("I was thinking about the window.") == ("words", None)


def test_a_RUNG_THE_ROBOT_CANNOT_PERFORM_reads_as_WORDS():
    """4 and 5 are speech, so "say something smaller" naming rung 4 is not smaller,
    and acting on it would be the model choosing its own ladder."""
    for rung in (4, 5):
        assert l4.parse_words(f"INSTEAD: {rung}") == ("words", None)
    for rung in (0, 1, 2, 3):
        assert l4.parse_words(f"INSTEAD: {rung}") == ("instead", rung)


# ----------------------------------------------------- the words job, one call


class _SubmitEngine:
    """The engine's `submit` contract, plus the terminal the run leaves behind.

    It writes the `runs` and `turns` rows the real engine writes, so
    `deliver.await_terminal` -- which polls those rows and is NOT stubbed here --
    reads what it would really read. A stand-in that returned the text directly
    would be testing my idea of the terminal rather than the terminal.
    """

    def __init__(self, store, said: str, *, state: str = "FINAL", run_id: str = "r1"):
        self.store, self.said, self.state, self.run_id = store, said, state, run_id
        self.turns: list = []

    async def submit(self, turn):
        from brain.turn.states import Admission

        self.turns.append(turn)
        self.store.append("runs", {"run_id": self.run_id, "session_id": SESSION,
                                   "state": "PENDING"}, writer="brain.turn.engine")
        self.store.append("runs", {"run_id": self.run_id, "session_id": SESSION,
                                   "state": self.state}, writer="brain.turn.engine")
        if self.said:
            self.store.append("turns", {"session_id": SESSION, "turn_seq": 2,
                                        "role": "assistant", "text": self.said,
                                        "run_id": self.run_id},
                              writer="brain.turn.engine")
        return self.run_id, Admission.RUN_NOW


class _Answerer:
    """`bid.Answerer.initiate`'s signature, which is what L4 routes a lower rung to."""

    def __init__(self, acts=True):
        self.acts, self.calls = acts, []

    def initiate(self, *, rung, who, why, valence=0.0, beeps=True,
                 speaking=False, in_conversation=False,
                 want="", subject_chars=0, origin="", agenda_id="",
                 cause=None, opening=None, bid_key=None):
        #: TASK 164 added `in_conversation` at this call site. A double that did
        #: not mirror it would raise TypeError INSIDE the caller's own
        #: `except Exception`, and the arm would read `act_failed` rather than
        #: a crash -- the scheduler-double fault of task 136 D2, where nine
        #: registrations went into an except and the count came out wrong. It is
        #: RECORDED, not merely accepted, so the threading is assertable here.
        self.calls.append({"rung": rung, "who": who, "why": why,
                           "in_conversation": in_conversation})
        return {"rung": rung} if self.acts else None


def words_kwargs(store, **over):
    #: TASK 171 / DECISION 69: `asleep` is the door, `rest_factor` the row's.
    kwargs = dict(enabled=True, rest_factor=1.0, asleep=False, hold=None,
                  tts_ok=lambda: True,
                  session_id=SESSION, who="id:Ryan", why="agenda",
                  now=1_791_000_000.0)
    kwargs.update(over)
    return kwargs


def test_WORDS_IS_ONE_TIER_A_CALL_and_the_runs_reply_IS_the_words(store):
    """**Ruled 2026-10-03: ONE call, not two.** The remark turn IS the deliberation
    -- E2's submitter puts it on Ryan's own session so it carries his prefix, which
    is why it is Tier A -- and the run's reply is the words. A second deliberation
    call would have cost two Tier A slots per remark, one of them possibly while he
    is mid-sentence."""
    engine = _SubmitEngine(store, "I was thinking about the window.")
    out = run(l4.words(engine, store, **words_kwargs(store)))
    assert out["admitted"] is True and out["reason"] == ""
    assert out["kind"] == "words"
    #: ONE submitted turn, and it carried L4's deliberation frame in the SYSTEM
    #: position while E2's fixed marker stayed the user-position text.
    assert len(engine.turns) == 1
    turn = engine.turns[0]
    #: TASK 213 CHANGED THIS FROM AN EQUALITY TO A BUILDER COMPARISON, and the
    #: equality going red was correct rather than collateral. `WORDS_FRAME` is now
    #: the FIXED PART of a frame that also carries the want, so the frame is read
    #: from `words_frame` -- the thing that owns the composition -- instead of
    #: being re-spelled here. Re-spelling it would make this file a second author
    #: of the prompt, which is how a reader and a writer drift.
    #:
    #: This fixture passes no subject, so the empty-want branch is the one under
    #: test, and it is asserted by NAME rather than by its text for the same
    #: reason.
    assert turn.system_context == l4.words_frame()
    assert turn.system_context.startswith(l4.WORDS_FRAME)
    assert l4.NO_WANT_FRAME in turn.system_context
    assert "STAY_SILENT" in turn.system_context and "INSTEAD" in turn.system_context
    from brain.social import submit as submit_mod
    assert turn.text == submit_mod.DIRECTIVE


def test_the_WORDS_ROW_carries_the_LENGTH_and_never_the_sentence(store):
    said = "I keep thinking about that window you mentioned."
    engine = _SubmitEngine(store, said)
    run(l4.words(engine, store, **words_kwargs(store)))
    payload = [r["json"] for r in store.query(
        "ledger", where={"source": social_rows.SOURCE}, order="id")
        if r["json"].get("event") == social_rows.L4][-1]
    assert payload["note_chars"] == len(said)
    assert "window" not in str(payload)
    assert set(payload) == social_rows.L4_ROW_KEYS


def test_STAY_SILENT_IS_HONOURED_and_the_row_says_why(store):
    """Under the one-call design `stay_silent` means the robot CHOSE not to speak,
    not that nothing was submitted: the run happened and its reply was the token.
    The row is what a census reads, so it says `stay_silent` rather than nothing."""
    engine = _SubmitEngine(store, "STAY_SILENT")
    out = run(l4.words(engine, store, **words_kwargs(store)))
    assert out["admitted"] is True and out["reason"] == "stay_silent"
    assert out["kind"] is None and out["rung"] is None


def test_a_SILENT_RUN_WITH_NO_TEXT_is_also_stay_silent(store):
    """This brain persists `""` for a SILENT run, so silence is the decline and
    needs no token at all."""
    engine = _SubmitEngine(store, "", state="SILENT")
    out = run(l4.words(engine, store, **words_kwargs(store)))
    assert out["reason"] == "stay_silent"


def test_a_LOWER_RUNG_ROUTES_TO_BID_and_the_act_carries_that_rung(store):
    """"answer with a lower rung" honoured: routed to `bid.py`'s `initiate`, which is
    the one thing that performs a rung -- it re-applies the rest clamp and the
    speaking refusal at the act's own door and writes the `social.act` row. L4 does
    not compose frames, because `compose` is the one place that knows what a rung
    IS."""
    answerer = _Answerer()
    engine = _SubmitEngine(store, "INSTEAD: 2")
    out = run(l4.words(engine, store, **words_kwargs(store, answerer=answerer)))
    assert out["reason"] == "instead" and out["rung"] == 2
    #: TASK 164: `in_conversation` is on the recorded call now, and this arm
    #: passes none, so it reads the permissive default -- the full animation,
    #: which is 156(b)'s own argument (`bid.py:299-302`) and not an oversight.
    assert answerer.calls == [{"rung": 2, "who": "id:Ryan", "why": "agenda",
                               "in_conversation": False}]


def test_a_LOWER_RUNG_THE_ACT_DECLINES_is_recorded_as_declined(store):
    """`initiate` returns None while resting or speaking. The row distinguishes "the
    model chose a smaller act" from "the smaller act happened"."""
    answerer = _Answerer(acts=False)
    engine = _SubmitEngine(store, "INSTEAD: 3")
    out = run(l4.words(engine, store, **words_kwargs(store, answerer=answerer)))
    assert out["reason"] == "instead_declined" and out["rung"] == 3


def test_the_SUBMITTERS_OWN_REFUSAL_is_carried_through_with_ITS_name(store):
    """E2's five refusals (`resting`, `speaking`, `run_in_flight`, `tts_down`,
    `busy`) are carried, not renamed: a census that had to join two vocabularies to
    count one refusal is a census nobody runs."""
    engine = _SubmitEngine(store, "words")
    out = run(l4.words(engine, store, **words_kwargs(store, asleep=True)))
    assert out["admitted"] is False and out["reason"] == "resting"
    assert engine.turns == []


def test_the_WORDS_CAP_refuses_BEFORE_the_submitter_is_asked(store):
    """The cap is L4's and runs first: a capped hour must not consume a turn slot or
    a TTS probe to find out it is capped.

    **THE SIX CALLS ARE SPACED BY `RUNG4_REFRACTORY_S`, FROM TASK 143 ITEM 1**, and
    they used to be 60 s apart. The spacing is not decoration: six remarks an hour
    is the rate the cap expresses and 600 s is the interval it is derived FROM, so
    an hour in which six were admitted is an hour of six spaced calls. At 60 s
    apart the second is now refused `too_soon` and the cap is never reached --
    which is the behaviour this file asserted, and the reason the robot could have
    said seven things in twenty seconds.
    """
    engine = _SubmitEngine(store, "words")
    now = 1_791_000_000.0
    for index in range(6):
        run(l4.words(engine, store, **words_kwargs(
            store, now=now + index * social_rows.RUNG4_REFRACTORY_S)))
    before = len(engine.turns)
    #: 100 s after the sixth: inside the hour (so `capped`) and inside the spacing
    #: (so `too_soon`), and the ORDER is what this asserts -- `capped` is checked
    #: first, because a capped hour must not pay for a spacing read.
    out = run(l4.words(engine, store, **words_kwargs(
        store, now=now + 5 * social_rows.RUNG4_REFRACTORY_S + 100.0)))
    assert out["reason"] == "capped"
    assert len(engine.turns) == before, "the capped call still submitted a turn"
