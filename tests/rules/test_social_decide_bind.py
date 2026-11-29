"""TASK 158 step 8: the knobs, and the BIND that makes the two consumers reachable.

**THIS FILE EXISTS BECAUSE OF THE 799 REMARKS.** Task 143 item 1: four keyword
arguments bound inside `_lifespan`, which no test in this tree drives, left
`tts_ok=None` asserted by nobody, and the robot refused 799 consecutive rung-4
remarks `tts_down` over eighteen hours with the voice box answering. D3 and D2
have the same shape -- both consumers default to None, and None is exactly the
robot's behaviour today -- so a bind that silently did not happen is
indistinguishable from the knobs being off. `Brain._bind_social_deciders` is
driven here against a real `MomentTask`, and the knob-by-knob reader census is
what tells "declared" from "wired".
"""

from __future__ import annotations

import pathlib
import time
import types

import pytest
from brain.app import Brain
from brain.social import decide as decide_mod
from brain.social import moment as moment_mod
from brain.store import Store

SRC = pathlib.Path(__file__).resolve().parents[2]


#: TASK 171: the double is GONE and this is the REAL `RestScalar`, sunk to a
#: depth (`tests/conftest.py`, `rest_scalar_at`). Eleven files carried a
#: `class _Rest` with a bare `depth`; `RestScalar.asleep` arrived in 171, no
#: double had it, and three tests named for refusing an act while resting
#: went green over a `Moment` that read `asleep` as False.
def _Rest(depth: float = 0.0):  # noqa: N802 - the double's name, kept so the
    #: call sites do not all move in the same commit as the behaviour change.
    from tests.conftest import rest_scalar_at

    return rest_scalar_at(depth)


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _task(store):
    now = [1000.0]
    moment = moment_mod.Moment(store, rest=_Rest(0.0), clock=lambda: now[0],
                               wall=time.time)
    return moment_mod.MomentTask(store, moment, clock=lambda: now[0]), moment


class _Brain:
    """Only what `_bind_social_deciders` reads off `self`. Driven, not asserted."""

    def __init__(self, store, moment, env):
        self.store = store
        self.social_moment = moment
        self._env = env

    def _decision_env(self, name, default=""):
        return self._env.get(name, default)


def _bind(store, moment, task, env):
    Brain._bind_social_deciders(_Brain(store, moment, env), task)


# ------------------------------------------------------------------- the bind


def test_A_FRESH_TASK_HAS_NO_DECIDERS_AND_THAT_IS_TODAYS_ROBOT(store):
    task, _moment = _task(store)
    assert task._decider is None
    assert task._response_decider is None


def test_THE_BIND_IS_WHAT_MAKES_EITHER_CONSUMER_REACHABLE(store):
    """A `MomentTask` nobody binds asks nobody, whatever the knobs say."""
    task, moment = _task(store)
    _bind(store, moment, task, {decide_mod.KNOB_WORTH: "1",
                                decide_mod.KNOB_RESPONSE: "1",
                                "BRAIN_DECISION_URL": "http://x:8020",
                                "BRAIN_DECISION_KEY": "k"})
    assert isinstance(task._decider, decide_mod.WorthDecider)
    assert isinstance(task._response_decider, decide_mod.ResponseDecider)
    assert task._decider.on() is True
    assert task._response_decider.on() is True


def test_ONE_CLIENT_SERVES_BOTH_QUESTIONS(store):
    """Two clients would be two connections to one service and two fallback counts."""
    task, moment = _task(store)
    _bind(store, moment, task, {"BRAIN_DECISION_URL": "http://x:8020",
                                "BRAIN_DECISION_KEY": "k"})
    assert task._decider._client is not None
    assert task._decider._client is task._response_decider._client


def test_NO_ADDRESS_IS_NO_CLIENT_AND_THE_CONSUMERS_ARE_STILL_BUILT(store):
    """The row that tells "armed" from "answering" can only be written by a consumer.

    `DecisionClient.from_env` returns None and logs why rather than raising, so a
    brain with no service configured boots. If the consumers were skipped with
    it, a knob left ON would pass silently and the fallback count would be zero
    for the one reason that is not success.
    """
    task, moment = _task(store)
    _bind(store, moment, task, {decide_mod.KNOB_WORTH: "1"})
    assert task._decider is not None and task._response_decider is not None
    assert task._decider._client is None
    assert task._response_decider._client is None


def test_THE_LIFESPAN_CALLS_THE_BIND_BESIDE_THE_SPEECH_BIND(store):
    """ASSERTED ON THE SOURCE, and that is the WEAKER check, as this tree says.

    `Brain.start()` opens the store and spends `/tokenize` POSTs on the live
    engine, and the lifespan starts the scheduler on top of it, so no test here
    drives `_lifespan`. The bind itself is driven above; what the source check
    adds is that the lifespan calls it at all -- which is the half that was
    missing when `tts_ok=None` went unnoticed for eighteen hours.
    """
    text = (SRC / "brain/src/brain/app.py").read_text()
    assert "self._bind_social_deciders(self.social_moment_task)" in text
    speech = text.index("self._bind_social_speech(self.social_moment_task)")
    deciders = text.index("self._bind_social_deciders(self.social_moment_task)")
    created = text.index('name="social-moment"')
    assert speech < deciders < created, "bound before the task's loop starts"


# ------------------------------------------------------------------ the knobs


def test_EVERY_KNOB_THE_BRIEF_NAMES_IS_DECLARED_ONCE(store):
    assert decide_mod.KNOBS == (
        "BRAIN_DECIDE_WORTH", "BRAIN_DECIDE_WORTH_MIN_P",
        "BRAIN_DECIDE_RESPONSE", "BRAIN_DECIDE_RESPONSE_MIN_P",
        "BRAIN_DECIDE_ADDRESSED", "BRAIN_DECIDE_ADDRESSED_MIN_P")
    assert len(set(decide_mod.KNOBS)) == len(decide_mod.KNOBS)
    assert set(decide_mod.WIRED_KNOBS) < set(decide_mod.KNOBS)


@pytest.mark.parametrize("knob", ["BRAIN_DECIDE_WORTH", "BRAIN_DECIDE_RESPONSE"])
def test_A_KNOB_IS_OFF_BY_DEFAULT_AND_A_TYPO_LEAVES_IT_OFF(store, knob):
    """The allowlist form. A denylist knob read a misspelling as enabled once."""
    task, moment = _task(store)
    consumers = {}
    for value in ("", "0", "false", "no", "off", "yse", "ON ", "TRUE"):
        _bind(store, moment, task, {knob: value})
        consumer = (task._decider if knob == "BRAIN_DECIDE_WORTH"
                    else task._response_decider)
        consumers[value] = consumer.on()
    assert consumers[""] is False, "off in code, with no env at all"
    for off in ("0", "false", "no", "off", "yse"):
        assert consumers[off] is False, off
    #: And the yesses it DOES take, so "off by default" is not "never on".
    for on in ("ON ", "TRUE"):
        assert consumers[on] is True, on


def test_D1s_KNOBS_HAVE_EXACTLY_ONE_READER_AND_IT_CONSUMES_NOTHING(store):
    """**THIS PIN WENT RED ON PURPOSE AT 255 STEP 1, AND HERE IS WHY.**

    It used to assert that NOTHING in `brain/src` read D1's two knob names --
    the pin for an unreachable rule, written so the absence was a recorded
    state rather than an oversight, and written to go red "the day a consumer
    lands". A consumer has NOT landed. What landed is the SHADOW ASK: 255 step
    1 puts `addressed` on every voice turn and writes its row, and nothing
    reads the answer.

    RYAN-DECISIONS 61, his words: *"sounds good, we can start without 'is he
    talking to me' until we do some baseline measurements"*. The baseline
    measurement is the thing that never existed -- `addressed` has been asked
    zero times on either box -- so step 1 DISCHARGES his ruling rather than
    crossing it, and the pin becomes a narrower one: exactly one reader, and
    `consumed` is a literal `False` at the row.

    The day a real consumer lands, THAT literal is what changes, and the
    assertion below is what fails.
    """
    import ast
    import warnings

    #: **THE SCAN IS OVER THE AST AND IT USED TO BE OVER THE TEXT, WHICH IS
    #: THE SAME FAULT THIS TASK IS ABOUT.** The old version matched the knob's
    #: LITERAL STRING in a line, so its subject was "does any line spell
    #: `BRAIN_DECIDE_ADDRESSED`" and not "does anything read the knob". The
    #: reader that landed at step 1 reads it through the declared constant --
    #: `_decide_mod().KNOB_ADDRESSED`, which is the whole point of declaring
    #: it -- and the text scan saw nothing at all. A real reading, correctly
    #: populated, whose subject is not the question's: results 253 section
    #: 7.6's shape (c), in the pin written to catch exactly this absence.
    #: Caught here only because the pin was expected to go red and did not.
    names = {decide_mod.KNOB_ADDRESSED, decide_mod.KNOB_ADDRESSED_MIN_P}
    aliases = {"KNOB_ADDRESSED", "KNOB_ADDRESSED_MIN_P"}
    #: THE DECLARATION IS FOUR ASSIGNMENTS AND NOT TWO: the two names, and the
    #: two TUPLES `decide.py` gathers them into so a reader of the results
    #: file works from one list rather than six strings typed in six places.
    #: Listing itself is not reading it.
    declaring = aliases | {"KNOBS", "WIRED_KNOBS"}
    readers = []
    for path in sorted((SRC / "brain/src").rglob("*.py")):
        with warnings.catch_warnings():
            #: The scan compiles files the interpreter imported from cache, so
            #: it re-raises their escape-sequence warnings; they belong to
            #: those files and not to this pin.
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(path.read_text(), filename=str(path))
        #: `Assign` AND `AnnAssign`: `KNOBS` carries `tuple[str, ...]`, so the
        #: first version of this set missed it and reported the declaration
        #: as a reader -- one more field whose subject was narrower than the
        #: name suggested.
        declared = set()
        for node in ast.walk(tree):
            targets = (node.targets if isinstance(node, ast.Assign)
                       else [node.target] if isinstance(node, ast.AnnAssign)
                       else [])
            if node_value := (getattr(node, "value", None) if targets else None):
                if any(isinstance(t, ast.Name) and t.id in declaring
                       for t in targets):
                    declared |= {id(sub) for sub in ast.walk(node_value)}
        for node in ast.walk(tree):
            if id(node) in declared:
                continue
            if isinstance(node, ast.Constant) and node.value in names:
                readers.append(f"{path.name}:{node.lineno}")
            elif (isinstance(node, ast.Attribute) and node.attr in aliases) or (
                    isinstance(node, ast.Name) and node.id in aliases
                    and not isinstance(node.ctx, ast.Store)):
                readers.append(f"{path.name}:{node.lineno}")
    #: ONE FILE, two lines: `GateConfig.from_env` reads both names.
    assert {r.split(":", 1)[0] for r in readers} == {"gates.py"}, readers
    assert len(readers) == 2, readers

    #: **AND THE ASK IS NOT A CONSUMER.** `consume` is the only way an answer
    #: becomes an action (`questions.consume`'s own docstring), so the pin is
    #: that no call to it anywhere in `brain/src` mentions `ADDRESSED`.
    spends = []
    for path in sorted((SRC / "brain/src").rglob("*.py")):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            if name != "consume":
                continue
            if "ADDRESSED" in ast.dump(node):
                spends.append(f"{path.name}:{node.lineno}")
    assert spends == [], f"D1 has a CONSUMER now, not just an ask: {spends}"

    #: And what IS built is still built, so "deferred" does not rot into "gone".
    from brain.decision import questions as dq

    assert dq.ADDRESSED.kind == "addressed"
    assert dq.ADDRESSED_ROBOT not in dq.ADDRESSED_SUPPRESSING
    #: **THIS LINE WAS WRITTEN TO GO RED AT STEP 3 AND IT HAS NOT**, which is
    #: the finding rather than the assertion. 0.9 still stands for
    #: `addressed` because step 3 could not set it from a distribution: the
    #: shadow knob is unset on both boxes, so the question step 1 wired has
    #: been asked by nobody. The number is unchanged and its STATUS is not --
    #: `NOT_USABLE` now records why, which is a different fact from the
    #: other two questions' flatness.
    assert dq.DEFAULT_MIN_P[dq.ADDRESSED.kind] == 0.9
    assert dq.ADDRESSED.kind in dq.NOT_USABLE
    #: Was `"never asked" in ...`, which pinned a constant string's claim
    #: about the shadow knob's state; see 255 §8.15 and the longer note in
    #: tests/rules/test_social_dismissal.py. The reason now names what is
    #: permanently true in this tree -- nothing spends this answer -- and the
    #: live half belongs to `/health.social.decision`'s `asked`.
    assert "no consumer" in dq.NOT_USABLE[dq.ADDRESSED.kind]
    assert dq.ADDRESSED_LIVE_NOT_ROBOT not in dq.ADDRESSED.options


# -------------------------------------------------- the mull bind (task 202)


class _MindBrain:
    """Only what `_bind_social_mull` reads off `self`: `self.mind`."""

    def __init__(self, mind=None):
        self.mind = mind


class _Faculty:
    async def mull(self, why: str = "", *, now: float | None = None):
        return {"run_id": "iv1"}


def test_A_FRESH_TASK_HAS_NO_MULLER_AND_THAT_IS_TODAYS_ROBOT(store):
    task, _moment = _task(store)
    assert task._muller is None


def test_THE_MULL_BIND_RESOLVES_THE_FACULTY_LATE_AND_DOES_NOT_CAPTURE_IT(store):
    """**THE WHOLE POINT OF THE BIND, driven in the order the lifespan runs.**

    `inner_life.register_jobs` sets `mind.inner_life` during the scheduler
    build, which is BELOW the social block in `_lifespan`. A bind that captured
    the object would capture `None` on every box -- which is `_bind_social_
    speech`'s own hold fault, where `self.scheduler` was `None` forty lines
    above its use and a designed door read OPEN for ever.

    So: bind while the mind has no faculty, then register one, and the SAME
    bound callable answers differently.
    """
    task, _moment = _task(store)
    brain = _MindBrain(mind=types.SimpleNamespace())
    Brain._bind_social_mull(brain, task)
    assert callable(task._muller)
    assert task._muller() is None, "the faculty is not registered yet"

    faculty = _Faculty()
    brain.mind.inner_life = faculty
    assert task._muller() is faculty


def test_THE_MULL_BIND_SURVIVES_A_BOX_WITH_NO_MIND_AT_ALL(store):
    """`BRAIN_MIND_LOOP=0`: `self.mind` is None and the resolver says None.

    `getattr(None, "inner_life", None)` is the honest answer and `perform`
    turns it into the named `no_muller` refusal; an AttributeError here would
    land in `perform`'s `except` and be recorded as `mull_failed`, which says
    the wiring is broken when the knob is simply off.
    """
    task, _moment = _task(store)
    Brain._bind_social_mull(_MindBrain(mind=None), task)
    assert task._muller() is None


def test_THE_LIFESPAN_CALLS_THE_MULL_BIND_BESIDE_THE_OTHER_TWO(store):
    """ASSERTED ON THE SOURCE, for the reason the arm above it gives."""
    text = (SRC / "brain/src/brain/app.py").read_text()
    speech = text.index("self._bind_social_speech(self.social_moment_task)")
    deciders = text.index("self._bind_social_deciders(self.social_moment_task)")
    mull = text.index("self._bind_social_mull(self.social_moment_task)")
    created = text.index('name="social-moment"')
    assert speech < deciders < mull < created, "bound before the task's loop starts"


def test_THE_TASK_PASSES_THE_MULLER_THROUGH_TO_PERFORM(store):
    """A bind nothing forwards is the `box_census.sh` fault: tested, no caller.

    By AST over `MomentTask`, because the keyword is what `perform` reads and
    a substring would match this file's own prose. BRIEF 693 moved the call
    from `_perform` into `_perform_to_end`, the task `_perform` hands it to
    (the loop does not wait for a line's audio), so the census finds the call
    TO `perform` wherever the task makes it: there is one, and it forwards
    `self._muller`.
    """
    import ast
    import inspect
    import textwrap

    tree = ast.parse(textwrap.dedent(inspect.getsource(moment_mod.MomentTask)))
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute) and node.func.attr == "perform"
             and ast.unparse(node.func.value) == "perform_mod"]
    assert len(calls) == 1, f"the task calls `perform` {len(calls)} times, not once"
    passed = [kw for kw in calls[0].keywords if kw.arg == "muller"]
    assert len(passed) == 1, "the task does not forward the muller to `perform`"
    assert ast.unparse(passed[0].value) == "self._muller"


def test_BRIEF_665_THE_BIND_GIVES_THE_TASK_THE_BRAINS_RESTORE(store):
    """665: a bid awaits the warm of his prefix, and `_bind_social_mull` is
    where the task is given it. A brain that has `restore_prefix` hands that
    very callable over; one without it (the stub above) binds nothing."""
    task, _moment = _task(store)

    async def restore():
        return {"ok": True}

    brain = _MindBrain(mind=types.SimpleNamespace())
    brain.restore_prefix = restore
    Brain._bind_social_mull(brain, task)
    assert task._restore is restore

    bare, _m = _task(store)
    Brain._bind_social_mull(_MindBrain(mind=None), bare)
    assert getattr(bare, "_restore", None) is None
