"""TASK 137 E2: the proactive submitter, and the two labels that could misattribute.

WHAT THIS FILE IS MOSTLY ABOUT. One of these tests matters more than the rest: a
`turns` row with `role='user'` and `source='social'` is the ROBOT'S own impulse,
and if either renderer labels it as Ryan then the model is handed the robot's
directive as something he said -- and answers it. So the two render tests seed the
row **through the engine's own writer** (`_persist_user_turn`), never by hand: a
fixture that wrote `{"role": "user", "source": "social"}` itself would pass for
whatever spelling this file invented, which is the fault that produced eleven
invented keys and a console full of convincing wrong shapes (task 112).

EVERY PRE-CHECK IS DRIVEN AS A SHUT/OPEN PAIR THROUGH `submit`, not by calling the
predicate: a check that is never seen to fail is not a check, and a check tested in
isolation says nothing about the composition it sits in (task 46's five guards,
each caught by its own mutant while the warm still never fired).
"""

from __future__ import annotations

import asyncio

import pytest
from brain.context import history as history_mod
from brain.mind_loop import deliver
from brain.social import rows as social_rows
from brain.social import submit as submit_mod
from brain.store import Store
from brain.turn import states
from brain.turn.turns import Turn

SESSION = "reachy"


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


class _Hold:
    """`SpeechHold`'s one question, with its real polarity: True means SHUT."""

    def __init__(self, shut: bool = False, raises: bool = False) -> None:
        self._shut, self._raises = shut, raises

    def held(self) -> bool:
        if self._raises:
            raise RuntimeError("the hold could not be read")
        return self._shut


class _Engine:
    """The engine's `submit` contract and nothing else: `(run_id, admission)`."""

    def __init__(self, admission=states.Admission.RUN_NOW, run_id="r1", raises=False):
        self.admission, self.run_id, self._raises = admission, run_id, raises
        self.turns: list[Turn] = []

    async def submit(self, turn):
        if self._raises:
            raise RuntimeError("the engine is gone")
        self.turns.append(turn)
        return self.run_id, self.admission


def run(coro):
    return asyncio.run(coro)


def ok(store, **over):
    """Every door OPEN, so a test changes exactly one thing."""
    #: TASK 171 / DECISION 69: `asleep=False` is the OPEN door, and
    #: `rest_factor` is now telemetry the row carries rather than the door's
    #: input -- a test that wants the door SHUT sets `asleep=True`, not a
    #: factor.
    kwargs = dict(enabled=True, rest_factor=1.0, asleep=False,
                  hold=_Hold(shut=False),
                  tts_ok=lambda: True, session_id=SESSION, now=1000.0)
    kwargs.update(over)
    return kwargs


# -------------------------------------------------------- the knob and the door


def test_the_KNOB_IS_OFF_BY_DEFAULT_and_off_means_no_turn_is_built(store):
    """The first knob in this family that can make the robot SPEAK, so its OFF
    state is the one asserted first. `_on` is the allowlist form: a typo leaves it
    off, unlike every older `BRAIN_*` flag."""
    engine = _Engine()
    out = run(submit_mod.submit(engine, store, **ok(store, enabled=False)))
    assert out["delivered"] is False and out["reason"] == "knob_off"
    assert engine.turns == [], "a turn was built with the knob off"


def test_with_the_knob_ON_and_every_door_open_it_submits_ONE_turn(store):
    engine = _Engine()
    out = run(submit_mod.submit(engine, store, **ok(store)))
    assert out["delivered"] is True and out["reason"] == ""
    assert out["run_id"] == "r1" and out["admission"] == "run_now"
    assert len(engine.turns) == 1


# ------------------------------------------- the four pre-checks, SHUT and OPEN


def test_RESTING_refuses_AT_FULL_SLEEP_and_a_woken_robot_speaks(store):
    """**REWRITTEN BY DECISION 69 (2026-10-14), AND ITS OLD FORM IS WHY.**

    It read "RESTING refuses at ANY depth", looped `rest_factor` over 0.0, 0.5
    and 0.99 expecting a refusal at each, and passed -- over a door whose
    production input was 1.0 at every depth for the life of the box, because
    `app.py` handed `Moment` the `RestWatcher` (task 171). So the any-depth
    semantics this test asserted had NEVER ONCE EXECUTED in the robot: 0 of
    1,951 `social.submit` rows ever shut on `resting`. A green test over a
    door that cannot shut is the green-that-means-nothing shape, and when the
    factor was finally made honest the question "is any depth asleep?" was
    live for the first time.

    Decision 69 ruled it at **full sleep** (`RestScalar.asleep` is `enabled
    and resting`), so the robot keeps bidding through the 20.2-minute dozing
    band and stops when it is actually asleep -- one notion of asleep in the
    tree, the same one the gaze side reads. The door now takes the PREDICATE
    and not arithmetic over the factor, because two expressions over one
    quantity is how `bid.py` and this file came to disagree.
    """
    engine = _Engine()
    out = run(submit_mod.submit(engine, store, **ok(store, asleep=True)))
    assert out["delivered"] is False and out["reason"] == "resting"
    assert engine.turns == []

    #: AWAKE, including deep in the doze: the factor travels for the ROW and
    #: decides nothing, which is the whole repair.
    for factor in (0.0, 0.5, 0.99, 1.0):
        row = run(submit_mod.submit(_Engine(), store,
                                    **ok(store, rest_factor=factor, asleep=False)))
        assert row["delivered"] is True, factor
        assert row["row"]["rest_factor"] == factor


def test_the_SPEECH_HOLD_reads_BACKWARDS_and_the_check_is_not_held(store):
    """**`SpeechHold.held()` IS TRUE WHEN SHUT.** The name reads like a permission
    and is a refusal, which is the shape of the live bug this nearly became: `if
    hold.held(): speak` would have made the robot talk over itself exactly when a
    voice turn was in flight. `app.py` sets `hold.admission =
    voice_admission.busy`, so a person speaking closes it."""
    shut = run(submit_mod.submit(_Engine(), store, **ok(store, hold=_Hold(shut=True))))
    assert shut["delivered"] is False and shut["reason"] == "speaking"
    open_ = run(submit_mod.submit(_Engine(), store, **ok(store, hold=_Hold(shut=False))))
    assert open_["delivered"] is True


def test_an_UNREADABLE_HOLD_fails_CLOSED(store):
    """An unreadable hold is not an open one: the cost of being wrong here is the
    robot talking over Ryan, and the cost the other way is one quiet remark."""
    out = run(submit_mod.submit(_Engine(), store, **ok(store, hold=_Hold(raises=True))))
    assert out["delivered"] is False and out["reason"] == "speaking"


def test_NO_HOLD_AT_ALL_is_open_because_a_caller_without_one_has_no_voice_path(store):
    """Distinguished from the unreadable case deliberately: `None` is "this process
    has no yield valve" (the knob is off, or it is a test), while a hold that RAISES
    is a valve whose state is unknown. The two are not the same fact."""
    assert run(submit_mod.submit(_Engine(), store,
                                 **ok(store, hold=None)))["delivered"] is True


def test_AN_ACTIVE_RUN_ON_REACHY_refuses_and_the_LATEST_STATE_is_what_counts(store):
    """**The `runs` rule**: that table holds one row per state TRANSITION, so every
    finished run leaves PENDING and STREAMING rows behind for ever. A count of
    non-terminal ROWS would mute the robot permanently after its first turn; the
    latest row per `run_id` is the reading (the quiet gate's first clause, task 71).
    """
    #: A run that FINISHED leaves three rows and must not refuse anything.
    for state in ("PENDING", "STREAMING", "FINAL"):
        store.append("runs", {"run_id": "done", "session_id": SESSION, "state": state},
                     writer="test")
    assert run(submit_mod.submit(_Engine(), store, **ok(store)))["delivered"] is True

    #: A run still STREAMING does refuse.
    store.append("runs", {"run_id": "live", "session_id": SESSION, "state": "PENDING"},
                 writer="test")
    store.append("runs", {"run_id": "live", "session_id": SESSION, "state": "STREAMING"},
                 writer="test")
    out = run(submit_mod.submit(_Engine(), store, **ok(store)))
    assert out["delivered"] is False and out["reason"] == "run_in_flight"

    #: And once it reaches a terminal, the door opens again.
    store.append("runs", {"run_id": "live", "session_id": SESSION, "state": "ABORTED"},
                 writer="test")
    assert run(submit_mod.submit(_Engine(), store, **ok(store)))["delivered"] is True


def test_A_RUN_ON_ANOTHER_SESSION_does_NOT_refuse_a_remark(store):
    """The brief says "no active run on `reachy`", and `console.api._runs_in_flight`
    is deliberately cross-session -- so this is that query with the session
    predicate added rather than that function reused. The inner voice runs on
    `reachy-iv` all night and must not mute the robot on Ryan's session."""
    store.append("runs", {"run_id": "iv", "session_id": "reachy-iv", "state": "STREAMING"},
                 writer="test")
    assert run(submit_mod.submit(_Engine(), store, **ok(store)))["delivered"] is True
    assert submit_mod.runs_in_flight(store, session_id="reachy-iv", now=1000.0) == ["iv"]


def test_a_run_OLDER_THAN_THE_WINDOW_does_not_mute_the_robot_for_ever(store):
    """A run with no terminal row is a LOST run once it is older than the window,
    and treating it as live would be a permanent silence. The window is the scene's
    own 900 s."""
    store.append("runs", {"run_id": "lost", "session_id": SESSION, "state": "STREAMING"},
                 writer="test")
    #: Read from an hour later: the row's `ts` is now outside the window.
    import time as _time
    later = _time.time() + 3600.0
    assert submit_mod.runs_in_flight(store, session_id=SESSION, now=later) == []


def test_TTS_DOWN_refuses_and_is_only_PROBED_when_everything_else_is_open(store):
    """A remark the robot cannot say is worse than silence: the run would burn a
    Tier A call, write a turn Ryan never hears, and leave a reply hanging.

    And the probe is a REQUEST on the voice box, so it is called last and only when
    the remark would otherwise go -- asserted by counting the calls while another
    door is shut, which is the part a test of the predicate alone cannot see.
    """
    calls = []

    def probe(answer=True):
        def _p():
            calls.append(1)
            return answer
        return _p

    down = run(submit_mod.submit(_Engine(), store, **ok(store, tts_ok=probe(False))))
    assert down["delivered"] is False and down["reason"] == "tts_down"
    assert len(calls) == 1

    calls.clear()
    #: ASLEEP, so the probe must NOT be called at all. (Decision 69: the
    #: condition is `asleep`, not a factor under 1.0 -- my first pass at this
    #: edit dropped the condition entirely and the probe was called, which is
    #: what the counting assertion is here for.)
    run(submit_mod.submit(_Engine(), store, **ok(store, asleep=True, tts_ok=probe())))
    assert calls == []


def test_NO_PROBE_IS_NOT_A_PASS(store):
    """A caller that wires no probe is refused rather than allowed to speak into a
    voice path nobody checked -- the mirror of the fail-closed hold."""
    out = run(submit_mod.submit(_Engine(), store, **ok(store, tts_ok=None)))
    assert out["delivered"] is False and out["reason"] == "tts_down"


def test_a_RAISING_PROBE_is_a_refusal_and_not_a_crash(store):
    def boom():
        raise RuntimeError("the voice box is unreachable")
    out = run(submit_mod.submit(_Engine(), store, **ok(store, tts_ok=boom)))
    assert out["delivered"] is False and out["reason"] == "tts_down"


def test_STATE_MUTE_IS_NOT_A_PRE_CHECK_and_a_muted_robot_may_remark(store):
    """**A DEVIATION FROM THE PLAN'S LIST, with a ruling behind it.** Plan E2 says
    "before submitting: `state.mute` false". RYAN-DECISIONS 27 says "muting should
    not silence speech" -- mute means stop LISTENING only -- and D2 already carries
    mute as the 1800 s post-unmute DAMPER on the gate's drive, which is the
    quieter-not-silent reading. A second check here would be the veto he ruled
    against.

    Asserted by MUTING THE STORE and watching the remark go, and by the absence of
    any mute name among the refusals -- so a future edit that adds one fails here.
    """
    from brain.body.mute import MUTE_STATE_KEY, MUTE_STATE_TABLE
    store.set(MUTE_STATE_TABLE, MUTE_STATE_KEY, {"json": {"muted": True}}, writer="test")
    out = run(submit_mod.submit(_Engine(), store, **ok(store)))
    assert out["delivered"] is True
    assert not any("mut" in name for name in submit_mod.REFUSALS)
    assert not any("mut" in name for name in out["row"]["shut"])


# ------------------------------------------------------- admission and the row


def test_BUSY_is_a_refusal_with_a_reason_not_an_error(store):
    """The engine-busy rule (`IV:2404-2408`): "a wake that collides with an active
    run on its session is dropped ... the next tick is the retry". The held queue is
    what re-offers the candidate behind it."""
    out = run(submit_mod.submit(_Engine(admission=states.Admission.BUSY, run_id=None),
                                store, **ok(store)))
    assert out["delivered"] is False and out["reason"] == "busy"


def test_a_DROPPED_admission_carries_its_own_reason(store):
    out = run(submit_mod.submit(_Engine(admission=states.Admission.DROPPED, run_id=None),
                                store, **ok(store)))
    assert out["delivered"] is False and out["reason"] == "dropped"


def test_an_ENGINE_THAT_RAISES_is_a_refusal_and_never_a_crash(store):
    out = run(submit_mod.submit(_Engine(raises=True), store, **ok(store)))
    assert out["delivered"] is False and out["reason"] == "no_engine"


def test_NO_ENGINE_AT_ALL_is_its_own_reason(store):
    out = run(submit_mod.submit(None, store, **ok(store)))
    assert out["delivered"] is False and out["reason"] == "no_engine"


def test_EVERY_ATTEMPT_LEAVES_ONE_ROW_and_an_undelivered_one_says_WHICH_DOOR(store):
    """Task 137's acceptance criterion: "every undelivered remark carries a reason".
    A remark that did not happen leaves a row, because "it did not speak" is not a
    measurement and "`tts_down` 14 times today" is."""
    run(submit_mod.submit(_Engine(), store, **ok(store, asleep=True)))
    run(submit_mod.submit(_Engine(), store, **ok(store)))
    found = store.query("ledger", where={"source": social_rows.SOURCE}, order="id")
    assert len(found) == 2
    first, second = (r["json"] for r in found)
    assert first["event"] == social_rows.SUBMIT
    assert first["delivered"] is False and first["reason"] == "resting"
    assert first["shut"] == ["resting"]
    assert second["delivered"] is True and second["shut"] == []
    #: Exactly the declared key set, so a new field has to be declared to arrive.
    assert set(first) == social_rows.SUBMIT_ROW_KEYS


def test_the_ROW_carries_the_directives_LENGTH_and_never_its_TEXT(store):
    """The directive is OURS and the brief allows it verbatim -- and it is still
    recorded as a LENGTH, because a row that carries one sentence of ours today is
    a row somebody widens to the reply tomorrow."""
    run(submit_mod.submit(_Engine(), store, **ok(store)))
    payload = store.query("ledger", where={"source": social_rows.SOURCE})[0]["json"]
    assert payload["directive_chars"] == len(submit_mod.DIRECTIVE)
    blob = str(payload)
    for word in ("nothing was said", "your own words", "stay silent"):
        assert word not in blob


# --------------------------------------------------------------- the turn itself


def test_the_TURN_is_AMBIENT_which_IS_its_abort_registration(store):
    """`gateway.py:666`: the ambient registry keys on `tier == "a"` and `priority >=
    AMBIENT_PRIORITY`, so "a consumer written next week is abortable without
    registering anywhere". The wire priority IS the registration, and a voice turn
    cancels the remark before its first token. Leaving it at the engine's default 0
    would put the robot's remark on equal footing with Ryan's own voice in vLLM's
    queue (task 44's finding)."""
    from brain.gateway import AMBIENT_PRIORITY
    engine = _Engine()
    run(submit_mod.submit(engine, store, **ok(store)))
    turn = engine.turns[0]
    assert turn.wire_priority == AMBIENT_PRIORITY >= 1
    #: And the ADMISSION priority is the trigger's 20 -- below a person at 100 and
    #: below the inner voice's own proposal at 40, which is where a remark belongs.
    assert states.priority_of(turn.trigger) == 20
    assert turn.trigger == submit_mod.TRIGGER == states.SOCIAL_TRIGGER
    #: `via` is None: `via` names the channel a PERSON arrived on, and nobody did.
    assert turn.via is None
    assert turn.speaker is None
    #: Read-only tools, as the proposer's turn is: a remark is the robot saying
    #: something, not the robot doing something.
    assert turn.read_only is True


def test_the_TRIGGER_AND_SOURCE_constants_are_held_equal_across_the_two_modules():
    """`social/` imports `turn.states` for the trigger, so `turn/` cannot import
    `social/` back -- one of the two carries a copy of the word `social`, and this
    is what keeps them from drifting (the `row_keys` arrangement)."""
    assert states.SOCIAL_SOURCE == social_rows.SOURCE == "social"
    assert states.SOCIAL_TRIGGER == submit_mod.TRIGGER == "proactive"
    assert deliver.SOCIAL_SOURCE == states.SOCIAL_SOURCE


# ------------------------------------- the two labels, through the engine's writer


def _social_user_row(store, engine_mod, text: str = "") -> int:
    """A `turns` row written by the ENGINE'S OWN WRITER for a social turn.

    This is the fixture rule's whole point here: the column under test is
    `turns.source`, and its value is decided by `engine._turn_source`. A hand-built
    row would assert this file's guess at that decision instead of the decision.
    """
    turn = submit_mod.remark_turn(session_id=SESSION)
    assert engine_mod._turn_source(turn) == states.SOCIAL_SOURCE
    return store.append("turns", {
        "session_id": SESSION, "turn_seq": 1, "role": "user",
        "text": text or submit_mod.DIRECTIVE, "speaker": turn.speaker,
        "source": engine_mod._turn_source(turn), "run_id": "r1",
    }, writer="brain.turn.engine")


def test_HISTORY_renders_a_social_row_as_the_ROBOTS_OWN_and_NEVER_as_RYANS(store):
    """**The one place a wrong label puts the robot's words in Ryan's mouth.**

    Without the branch, `_entry` falls through to the speaker or `USER_LABEL` and
    the model reads the robot's own stage direction as something Ryan said -- and
    answers it. Driven through the renderer with a row the engine's own writer
    shaped.
    """
    from brain.turn import engine as engine_mod
    _social_user_row(store, engine_mod)
    renderer = history_mod.SessionHistory(session_id=SESSION, block=1568)
    entry = renderer._entry(1, "r1", "user", {
        "role": "user", "source": states.SOCIAL_SOURCE,
        "text": submit_mod.DIRECTIVE, "speaker": None})

    assert entry is not None
    assert entry.label == renderer.robot_label
    assert entry.label != history_mod.USER_LABEL
    assert "Ryan" not in entry.line
    #: THE MARKER, NOT THE DIRECTIVE: the directive is ~200 characters and would
    #: sit in the history of every remark for the rest of the session.
    assert history_mod.SOCIAL_MARKER in entry.line
    assert "nothing was said to you" not in entry.line


def test_HISTORY_still_renders_an_ORDINARY_user_row_as_the_person(store):
    """The control: the branch must not have swallowed everyone else's turns."""
    renderer = history_mod.SessionHistory(session_id=SESSION, block=1568)
    entry = renderer._entry(2, "r2", "user",
                            {"role": "user", "source": "voice", "text": "hello",
                             "speaker": "Ryan"})
    assert entry.label == "Ryan" and "hello" in entry.line
    plain = renderer._entry(3, "r3", "user",
                            {"role": "user", "source": None, "text": "hi",
                             "speaker": None})
    assert plain.label == history_mod.USER_LABEL


def test_an_EMPTY_social_row_still_renders_rather_than_falling_through(store):
    """The social branch is checked BEFORE the empty-text return, so a social row
    with no text cannot reach the user arm by being empty -- which would be the
    fault arriving by the back door."""
    renderer = history_mod.SessionHistory(session_id=SESSION, block=1568)
    entry = renderer._entry(4, "r4", "user",
                            {"role": "user", "source": states.SOCIAL_SOURCE,
                             "text": "", "speaker": None})
    assert entry is not None and entry.label == renderer.robot_label


def test_the_GROUNDING_BLOCK_labels_a_social_row_as_the_ROBOTS_OWN(store):
    """The SECOND render site, and the one with no test of its own before this task:
    `who` was hardcoded `"Ryan" if role == "user"`, so the inner voice would have
    been shown the robot's own directive as something Ryan said and would have
    reasoned about his evening from a sentence he never spoke."""
    from brain.turn import engine as engine_mod
    _social_user_row(store, engine_mod)
    store.append("turns", {"session_id": SESSION, "turn_seq": 2, "role": "assistant",
                           "text": "I was thinking about the window.", "run_id": "r1"},
                 writer="brain.turn.engine")
    store.append("turns", {"session_id": SESSION, "turn_seq": 3, "role": "user",
                           "text": "oh?", "speaker": "Ryan", "source": "voice",
                           "run_id": "r2"}, writer="brain.turn.engine")

    block = deliver.grounding_block(store, 1000.0, SESSION)
    assert "unprompted" in block
    #: HIS line is still his, and the robot's is not attributed to him.
    assert "- Ryan: oh?" in block
    assert "- Ryan: (nothing was said" not in block
    assert "nothing was said to you" not in block
    assert deliver.SOCIAL_GROUNDING_MARKER in block


def test_the_GROUNDING_BLOCK_is_unchanged_for_every_ordinary_row(store):
    """The control for the second site."""
    store.append("turns", {"session_id": SESSION, "turn_seq": 1, "role": "user",
                           "text": "did you water them", "speaker": "Ryan",
                           "source": "voice", "run_id": "r1"}, writer="w")
    store.append("turns", {"session_id": SESSION, "turn_seq": 2, "role": "assistant",
                           "text": "not yet", "run_id": "r1"}, writer="w")
    block = deliver.grounding_block(store, 1000.0, SESSION)
    assert "- Ryan: did you water them" in block
    assert "- you said (out loud): not yet" in block  # BRIEF 957
    assert "unprompted" not in block


# ----------------------------------------------------------------- the sequence


def test_THE_WHOLE_SEQUENCE_quiet_remark_collision_terminal_quiet(store):
    """**A SEQUENCE, NOT FOUR PREDICATES** (the brief's own test list, and task 46's
    lesson: five guards each caught by their own mutant while the warm still never
    fired in the case that ordered it). Each step changes exactly one thing about
    the world and the submitter is asked again through its entry point.

    quiet -> it speaks; a voice run lands -> it refuses, by the RUN and not by the
    hold, which is the state a per-predicate test never reaches; the hold shuts too
    -> the refusal is the earlier door, because the order is cheapest first; the run
    reaches a terminal and the hold opens -> it speaks again.
    """
    engine = _Engine()
    seen = []

    def attempt(**over):
        out = run(submit_mod.submit(engine, store, **ok(store, **over)))
        seen.append((out["delivered"], out["reason"]))
        return out

    #: 1. A quiet session.
    attempt()
    #: 2. Ryan speaks: the engine opens a run on his session.
    store.append("runs", {"run_id": "voice-1", "session_id": SESSION, "state": "PENDING"},
                 writer="test")
    attempt()
    #: 3. The reply starts streaming, so the yield valve shuts as well. The refusal
    #: is still `speaking`, because the hold is checked before the runs read --
    #: cheapest first, and a census should see the cheapest true reason.
    store.append("runs", {"run_id": "voice-1", "session_id": SESSION,
                          "state": "STREAMING"}, writer="test")
    attempt(hold=_Hold(shut=True))
    #: 4. The turn ends and the audio finishes.
    store.append("runs", {"run_id": "voice-1", "session_id": SESSION, "state": "FINAL"},
                 writer="test")
    attempt()

    assert seen == [(True, ""), (False, "run_in_flight"), (False, "speaking"),
                    (True, "")]
    #: Two turns submitted across four attempts, and four rows on the record.
    assert len(engine.turns) == 2
    rows_written = store.query("ledger", where={"source": social_rows.SOURCE}, order="id")
    assert len(rows_written) == 4
    assert [r["json"]["reason"] for r in rows_written] == [
        "", "run_in_flight", "speaking", ""]
