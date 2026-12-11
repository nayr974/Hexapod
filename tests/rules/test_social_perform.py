"""TASK 138 E3.1: the hand-off — a gate decision performed at whichever rung it chose.

**WHAT THESE TESTS DO NOT CLAIM.** Nothing calls `Gate.decide` in production, so no
decision reaches `perform` outside this file, and that is still true after it exists:
the initiate path -- what drains the candidates and asks the gate at an opening -- is
task 139. These drive the hand-off DIRECTLY with a real gate decision, which is the
most that can be driven today, and results 138 § 4a is narrowed to say so rather than
struck.

THE FOUR SEQUENCES the brief names are each a real `Gate.decide` dict put through
`perform`: words spoken; `STAY_SILENT`; `INSTEAD: 1` routed to rung 1; and muted,
reaching the words job -- because mute is a damper and not a veto (RYAN-DECISIONS 27).
"""

from __future__ import annotations

import asyncio
import random

import pytest
from brain.social import moment as moment_mod
from brain.social import perform as perform_mod
from brain.social import rows as social_rows
from brain.store import Store
from mind.candidates import Candidate

SESSION = "reachy"
BASE_WALL = 1_791_000_000.0


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


#: TASK 171: the double is GONE and this is the REAL `RestScalar`, sunk to a
#: depth (`tests/conftest.py`, `rest_scalar_at`). Eleven files carried a
#: `class _Rest` with a bare `depth`; `RestScalar.asleep` arrived in 171, no
#: double had it, and three tests named for refusing an act while resting
#: went green over a `Moment` that read `asleep` as False.
def _Rest(depth: float = 0.0):  # noqa: N802 - the double's name, kept so the
    #: call sites do not all move in the same commit as the behaviour change.
    from tests.conftest import rest_scalar_at

    return rest_scalar_at(depth)


class _SubmitEngine:
    """E2's engine contract plus the terminal the run leaves, as in the l4 suite."""

    def __init__(self, store, said: str, *, state: str = "FINAL", run_id: str = "r1"):
        self.store, self.said, self.state, self.run_id = store, said, state, run_id
        self.turns: list = []

    async def submit(self, turn):
        from brain.turn.states import Admission

        self.turns.append(turn)
        for st in ("PENDING", self.state):
            self.store.append("runs", {"run_id": self.run_id, "session_id": SESSION,
                                       "state": st}, writer="brain.turn.engine")
        if self.said:
            self.store.append("turns", {"session_id": SESSION, "turn_seq": 2,
                                        "role": "assistant", "text": self.said,
                                        "run_id": self.run_id},
                              writer="brain.turn.engine")
        return self.run_id, Admission.RUN_NOW


class _Answerer:
    """`bid.Answerer.initiate`'s signature; records what rung it was asked for."""

    def __init__(self, acts=True):
        self.acts, self.calls = acts, []

    def initiate(self, *, rung, who, why, valence=0.0, beeps=True,
                 speaking=False, in_conversation=False,
                 want="", subject_chars=0, origin="", agenda_id="",
                 cause=None, opening=None, bid_key=None, look_at=None):
        #: TASK 164 added `in_conversation` at this call site. A double that did
        #: not mirror it would raise TypeError INSIDE the caller's own
        #: `except Exception`, and the arm would read `act_failed` rather than
        #: a crash -- the scheduler-double fault of task 136 D2, where nine
        #: registrations went into an except and the count came out wrong. It is
        #: RECORDED, not merely accepted, so the threading is assertable here.
        self.calls.append({"rung": rung, "who": who, "why": why,
                           "in_conversation": in_conversation})
        return {"event": social_rows.ACT, "rung": rung, "who": who} if self.acts else None


def run(coro):
    return asyncio.run(coro)


def gate_decision(store, *, rung: int, value: float = 40.0, muted: bool = False):
    """A REAL `Gate.decide` dict, not a hand-written one.

    The whole point of this file is the hand-off between two real pieces, so the thing
    handed over is the gate's own output: a dict this file invented could carry a key
    the gate does not write, which is the invented-shape fault at the seam it would do
    the most damage.
    """
    now = [1000.0]

    def wall() -> float:
        return BASE_WALL + now[0] - 1000.0

    moment = moment_mod.Moment(store, rest=_Rest(0.0), clock=lambda: now[0], wall=wall)
    gate = moment_mod.Gate(store, moment, clock=lambda: now[0], wall=wall,
                           rng=random.Random(7))
    decision = gate.decide(
        Candidate(source="agenda", target="id:Ryan", value=value, lowest_rung=rung,
                  why="agenda"),
        episode="e1", present=["id:Ryan"], muted=muted)
    assert decision["act"] is True, decision
    assert decision["rung"] == rung
    return decision


# ------------------------------------------------------- the four sequences


def test_SEQUENCE_the_gate_picks_RUNG_4_and_the_WORDS_ARE_SPOKEN(store):
    engine = _SubmitEngine(store, "I keep thinking about that window.")
    decision = gate_decision(store, rung=social_rows.RUNG_WORDS)
    out = run(perform_mod.perform(decision, store=store, engine=engine,
                                  speech_enabled=True, tts_ok=lambda: True,
                                  session_id=SESSION, opening="op1",
                                  now=BASE_WALL))
    assert out["performed"] is True and out["reason"] == ""
    assert len(engine.turns) == 1

    #: THE ACT ROW, written here because `l4.words` writes only its deliberation row.
    act = out["act"]
    assert act["event"] == social_rows.ACT
    assert act["kind"] == social_rows.ACT_WORDS == "remark"
    assert act["rung"] == 4 and act["delivered"] is True
    assert act["parts"] == ["r1"], "the words job's run id is the join to its l4 row"
    #: NO SENTENCE on the row: the words are the robot's own conversation and the
    #: `social` source carries kinds, times and counts.
    assert "window" not in str(act)
    #: `clients` is 0 and means nothing for a remark -- it is `broadcast_robot`'s
    #: queued count for a FRAME, and a remark is a turn.
    assert act["clients"] == 0
    assert set(act) == social_rows.ACT_KEYS

    #: And both rows are on the record, joinable by the run id.
    found = [r["json"] for r in store.query(
        "ledger", where={"source": social_rows.SOURCE}, order="id")]
    acts = [r for r in found if r.get("event") == social_rows.ACT]
    l4s = [r for r in found if r.get("event") == social_rows.L4]
    assert len(acts) == 1 and len(l4s) == 1
    assert l4s[0]["run_id"] == acts[0]["parts"][0]


def test_SEQUENCE_STAY_SILENT_leaves_an_UNDELIVERED_act_row(store):
    """The robot chose to speak and then chose not to. Both are facts: the act row
    says it tried and `delivered` is False, and the `social.l4` row says why."""
    engine = _SubmitEngine(store, "STAY_SILENT")
    decision = gate_decision(store, rung=social_rows.RUNG_WORDS)
    out = run(perform_mod.perform(decision, store=store, engine=engine,
                                  speech_enabled=True, tts_ok=lambda: True,
                                  now=BASE_WALL))
    assert out["performed"] is False and out["reason"] == "stay_silent"
    assert out["act"]["delivered"] is False and out["act"]["rung"] == 4
    l4_row = [r["json"] for r in store.query(
        "ledger", where={"source": social_rows.SOURCE}, order="id")
        if r["json"].get("event") == social_rows.L4][0]
    assert l4_row["reason"] == "stay_silent"


def test_SEQUENCE_INSTEAD_1_is_ROUTED_to_rung_1(store):
    """"answer with a lower rung" honoured all the way through: the gate chose 4, the
    model asked for 1, and `bid` performed 1. The act row for the smaller act is
    `bid`'s own -- it composed it -- which is why `perform` writes none here."""
    engine = _SubmitEngine(store, "INSTEAD: 1")
    answerer = _Answerer()
    decision = gate_decision(store, rung=social_rows.RUNG_WORDS)
    out = run(perform_mod.perform(decision, store=store, engine=engine,
                                  answerer=answerer, speech_enabled=True,
                                  tts_ok=lambda: True, now=BASE_WALL))
    assert out["reason"] == "instead"
    assert out["act"]["rung"] == 4 and out["act"]["delivered"] is False
    #: `l4.words` routes the lower rung; the answerer it uses is the one IT was given,
    #: so `perform` passes none and the reroute is recorded as `instead` with the rung
    #: on the l4 row. The act performed at rung 1 is `bid`'s to write when a caller
    #: hands it an answerer -- asserted here as the l4 row's rung rather than invented.
    l4_row = [r["json"] for r in store.query(
        "ledger", where={"source": social_rows.SOURCE}, order="id")
        if r["json"].get("event") == social_rows.L4][0]
    assert l4_row["rung"] == 1


def test_SEQUENCE_MUTED_reaches_the_words_job(store):
    """**Mute is a damper, not a veto** (RYAN-DECISIONS 27, and 138's struck
    carry-over). A muted robot's rung-4 decision reaches the words job and speaks."""
    engine = _SubmitEngine(store, "Something I meant to say.")
    decision = gate_decision(store, rung=social_rows.RUNG_WORDS, muted=True)
    assert decision["damper_why"] == "muted"
    out = run(perform_mod.perform(decision, store=store, engine=engine,
                                  speech_enabled=True, tts_ok=lambda: True,
                                  now=BASE_WALL))
    assert out["performed"] is True and len(engine.turns) == 1


# --------------------------------------------------------- the knob and the rest


def test_the_KNOB_OFF_records_SPEECH_OFF_and_changes_nothing_else(store):
    """A decision the robot made and did not perform is worth counting: `speech_off`
    says the gate chose to speak on a box that cannot, which is what the first week of
    an arming wants to know. No turn, no call, no act row."""
    engine = _SubmitEngine(store, "words")
    decision = gate_decision(store, rung=social_rows.RUNG_WORDS)
    out = run(perform_mod.perform(decision, store=store, engine=engine,
                                  speech_enabled=False, tts_ok=lambda: True,
                                  now=BASE_WALL))
    assert out["performed"] is False and out["reason"] == "speech_off"
    assert engine.turns == []
    assert "act" not in out
    assert [r for r in store.query("ledger", where={"source": social_rows.SOURCE})
            if r["json"].get("event") in (social_rows.ACT, social_rows.L4)] == []


def test_RUNGS_0_TO_3_go_to_BID_and_perform_writes_no_row(store):
    """`bid.initiate` composed those acts and writes their row; a second row from here
    would be two records of one act."""
    for rung in (social_rows.RUNG_GLANCE, social_rows.RUNG_EMOTION,
                 social_rows.RUNG_COMPOSED, social_rows.RUNG_VALENCE):
        answerer = _Answerer()
        decision = gate_decision(store, rung=rung)
        out = run(perform_mod.perform(decision, store=store, answerer=answerer,
                                      speech_enabled=True, now=BASE_WALL))
        assert out["performed"] is True, rung
        assert answerer.calls[-1]["rung"] == rung
        assert [r for r in store.query("ledger", where={"source": social_rows.SOURCE})
                if r["json"].get("event") == social_rows.ACT
                and r["json"].get("parts")] == []


def test_a_REFUSED_decision_is_NOT_PERFORMED_and_keeps_the_GATES_OWN_reason(store):
    """This module has no opinion about the economics, and a second opinion would be a
    second decider."""
    now = [1000.0]
    moment = moment_mod.Moment(store, rest=_Rest(1.0), clock=lambda: now[0],
                              wall=lambda: BASE_WALL)
    gate = moment_mod.Gate(store, moment, clock=lambda: now[0],
                           wall=lambda: BASE_WALL, rng=None)
    refused = gate.decide(
        Candidate(source="agenda", target="id:Ryan", value=40.0,
                  lowest_rung=social_rows.RUNG_WORDS, why="agenda"),
        episode="e1", present=["id:Ryan"])
    assert refused["act"] is False and refused["why"] == "resting"
    out = run(perform_mod.perform(refused, store=store, speech_enabled=True,
                                  now=BASE_WALL))
    assert out["performed"] is False
    assert out["reason"] == "not_chosen" and out["gate_reason"] == "resting"


def test_NO_ANSWERER_at_a_wordless_rung_is_a_REASON_not_a_crash(store):
    decision = gate_decision(store, rung=social_rows.RUNG_COMPOSED)
    out = run(perform_mod.perform(decision, store=store, speech_enabled=True,
                                  now=BASE_WALL))
    assert out["performed"] is False and out["reason"] == "no_answerer"


def test_the_KIND_comes_from_ONE_MAP_and_rung_5_is_not_rung_4(store):
    """`perform` writes a row for an act it did not compose, so it must not invent the
    name: `rows.KIND_FOR_RUNG` is the one place the mapping lives."""
    assert social_rows.KIND_FOR_RUNG[social_rows.RUNG_WORDS] == "remark"
    assert social_rows.KIND_FOR_RUNG[social_rows.RUNG_OPEN] == "open"
    assert set(social_rows.KIND_FOR_RUNG) == set(social_rows.BUILT_RUNGS)
    assert set(social_rows.KIND_FOR_RUNG.values()) <= set(social_rows.ACT_KINDS)

    engine = _SubmitEngine(store, "Why do you think that is?")
    decision = gate_decision(store, rung=social_rows.RUNG_OPEN)
    out = run(perform_mod.perform(decision, store=store, engine=engine,
                                  speech_enabled=True, tts_ok=lambda: True,
                                  now=BASE_WALL))
    assert out["act"]["kind"] == "open" and out["act"]["rung"] == 5


def test_THE_GATE_AND_PERFORM_ARE_CALLED_BY_EXACTLY_ONE_SITE_EACH():
    """**THE TRIPWIRE FIRED, AND THIS IS WHAT IT WAS FOR.**

    Written at E3.1 to assert that NOTHING called the gate or `perform`, so that the
    claim "the words path is unreachable" would stop being true loudly rather than
    quietly. Task 139 wired the initiate path and this test failed on its first run
    with `['moment.py', 'moment.py']` -- which is the whole value of having written it:
    the narrowing in results 138 § 4a could not be left stale, because a green suite
    was impossible until somebody updated it.

    It now asserts the opposite and keeps the same job: ONE caller each, both in
    `moment.py`. A second caller of either would mean two deciders or two performers,
    which is the thing every knob in this layer exists to prevent one of -- and it
    would fail here.
    """
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parents[2]
    gate_callers: list[str] = []
    perform_callers: list[str] = []
    for path in sorted((root / "brain" / "src").rglob("*.py")):
        text = path.read_text()
        if "social" in str(path):
            gate_callers += [path.name] * len(
                re.findall(r"self\._gate\.decide\(|gate\.decide\(", text))
        perform_callers += [path.name] * len(
            re.findall(r"perform_mod\.perform\(", text))
    assert gate_callers == ["moment.py"], (
        f"the gate must have exactly one caller, `MomentTask._decide`: {gate_callers}")
    assert perform_callers == ["moment.py"], (
        f"`perform` must have exactly one caller, `MomentTask._perform`: "
        f"{perform_callers}")


def test_THE_REMARK_ACT_ROW_CARRIES_THE_OPENNESS_BAND_AND_NOT_A_BLANK(store):
    """results 158 §3.2: `rows_act` read an `openness` key a decision never has.

    gx10-1's census of its own store measured the consequence exactly: 2,274 of
    2,274 `kind=remark` rows empty, against every one of 1,448 `composed` and 452
    `glance` rows set, 2026-10-04T21:51:19Z to 2026-10-13T07:54:32Z. The two
    working kinds go through `bid.initiate`, which reads `self._moment.openness`;
    this path had no moment to read.

    **FIRST, the assertion that flips**: the band is on the row. A key-set check
    would pass on a blank and tell nobody.
    """
    engine = _SubmitEngine(store, "I keep thinking about that window.")
    decision = gate_decision(store, rung=social_rows.RUNG_WORDS)
    assert "openness" not in decision, "the premise: a gate decision has no such key"

    out = run(perform_mod.perform(decision, store=store, engine=engine,
                                  speech_enabled=True, tts_ok=lambda: True,
                                  session_id=SESSION, opening="op1",
                                  openness=social_rows.OPENNESS_AVAILABLE,
                                  now=BASE_WALL))
    assert out["act"]["openness"] == social_rows.OPENNESS_AVAILABLE
    assert out["act"]["openness"] != ""
    assert set(out["act"]) == social_rows.ACT_KEYS


def test_A_CALLER_THAT_PASSES_NO_OPENNESS_GETS_A_BLANK_AND_NOT_AN_INVENTED_BAND(store):
    """The default is honest. Inventing `available` would be the worse failure."""
    engine = _SubmitEngine(store, "mm.")
    decision = gate_decision(store, rung=social_rows.RUNG_WORDS)
    out = run(perform_mod.perform(decision, store=store, engine=engine,
                                  speech_enabled=True, tts_ok=lambda: True,
                                  now=BASE_WALL))
    assert out["act"]["openness"] == ""


def test_THE_MOMENT_TASK_IS_WHAT_PASSES_THE_OPENNESS(store):
    """ASSERTED ON THE SOURCE: the band has to come from the one object that holds it.

    The repair is only real if the live caller passes it, and `_perform` is that
    caller. `bid.initiate` reads the same attribute for rungs 0 to 3, which is
    why those rows were right all along.
    """
    import pathlib
    src = (pathlib.Path(__file__).resolve().parents[2]
           / "brain/src/brain/social/moment.py").read_text()
    assert "openness=self._moment.openness," in src
    bid = (pathlib.Path(__file__).resolve().parents[2]
           / "brain/src/brain/social/bid.py").read_text()
    #: BRIEF 452: `scene_glance` and `music_start` are the third and fourth
    #: act-row writers and read it too.
    assert bid.count("openness=self._moment.openness,") == 4


# ------------------------------------------------------------- the mull (202)


class _Muller:
    """`InnerLife.mull`'s signature, recording what it was asked.

    The signature is MIRRORED from the real method rather than invented, and
    `test_the_MULLER_DOUBLE_carries_the_method_the_REAL_FACULTY_has` below
    asserts that -- 136 D2's scheduler double accepted a call it should have
    refused and nine registrations vanished into an `except`, and `perform`
    has exactly such an `except` around this call.
    """

    def __init__(self, result=None, raises: bool = False):
        self.result = result if result is not None else {
            "trigger": "quiet_pressure", "run_id": "iv1", "state": "FINAL",
            "effects": {}, "ms": 900, "discharged": True}
        self.raises = raises
        self.calls: list = []

    async def mull(self, why: str = "", *, now: float | None = None,
                   topic: str = "", wants=(), goal: str = "", exploring=None):
        #: 354: `topic` mirrors the real method's (the subject a relief
        #: deliberation chose); `perform` never passes it. BRIEF 481: `wants`,
        #: the keys of what raised the mull, passed when the candidate has any.
        #: BRIEF 920 (a): `goal`, the goal a step's reading pass is run for;
        #: `perform` never passes it.
        self.calls.append({"why": why, "now": now, **({"topic": topic} if topic else {}),
                           **({"wants": list(wants)} if wants else {})})
        if self.raises:
            raise RuntimeError("the engine fell over")
        return self.result


def mull_decision(store, *, value: float = 40.0):
    """A REAL `Gate.decide` dict at rung 6, untargeted as a mull always is."""
    now = [1000.0]

    def wall() -> float:
        return BASE_WALL + now[0] - 1000.0

    moment = moment_mod.Moment(store, rest=_Rest(0.0), clock=lambda: now[0], wall=wall)
    gate = moment_mod.Gate(store, moment, clock=lambda: now[0], wall=wall,
                           rng=random.Random(7))
    decision = gate.decide(
        Candidate(source="mull", target=None, value=value,
                  lowest_rung=social_rows.RUNG_MULL, why="the stimulation need"),
        episode="e1", present=["id:Ryan"])
    assert decision["act"] is True, decision
    assert decision["rung"] == social_rows.RUNG_MULL
    #: UNTARGETED, so the gain is 0 by construction and the whole of what
    #: cleared the floor is the value. Asserted because the arms below read as
    #: "a rung 6 decision acts" and would read the same if a target had crept in.
    assert decision["who"] is None and decision["gain"] == 0.0
    return decision


def test_A_DECIDED_MULL_REACHES_THE_INNER_LIFE_AND_NOT_THE_WORDS_JOB(store):
    """202: rung 6 is performed by the pass, with no answerer and no engine.

    The two Nones are the assertion as much as the call is: a mull says nothing
    and moves nothing, so a path that reached `_words` or `bid.initiate` would
    raise or refuse with somebody else's reason.
    """
    muller = _Muller()
    answerer = _Answerer()
    got = run(perform_mod.perform(mull_decision(store), store=store, engine=None,
                                  answerer=answerer, speech_enabled=True,
                                  muller=muller, now=BASE_WALL))
    assert got["performed"] is True and got["reason"] == ""
    assert got["rung"] == social_rows.RUNG_MULL
    assert got["pass"]["run_id"] == "iv1"
    assert answerer.calls == [], "a mull went to the act composer"
    #: THE GATE'S OWN `why` TRAVELS, so the pass's row can be joined to the
    #: decision that bought it.
    assert muller.calls == [{"why": "act", "now": BASE_WALL}]


def test_A_CALLABLE_MULLER_IS_RESOLVED_AT_THE_ACT_AND_NOT_CAPTURED(store):
    """The app binds a lambda because the faculty is registered later.

    Driven as the app wires it: the resolver answers `None` first (the mind has
    not registered its jobs) and the faculty second, and the SAME `perform`
    path gives two different answers -- which a captured object could not.
    """
    box: list = [None]
    decision = mull_decision(store)
    first = run(perform_mod.perform(decision, store=store,
                                    muller=lambda: box[0], now=BASE_WALL))
    assert first == {"performed": False, "reason": "no_muller",
                     "rung": social_rows.RUNG_MULL}
    box[0] = _Muller()
    second = run(perform_mod.perform(decision, store=store,
                                     muller=lambda: box[0], now=BASE_WALL))
    assert second["performed"] is True


def test_AN_UNWIRED_MULLER_AND_AN_UNFIT_ONE_ARE_DIFFERENT_ANSWERS(store):
    """Decision 67's lesson at a new seam: a wrong object must not read as absent.

    `app.py:2575` handed `Moment` a `RestWatcher` where a `RestScalar` was
    meant and `getattr(..., "depth", 0.0)` read the wrong object exactly as it
    read a missing one, so the resting door never shut and the robot spoke 88.5
    s after Ryan put it to sleep. Here `None` is a box with the knob off, which
    is normal, and an object that cannot `mull` is a wiring fault.
    """
    decision = mull_decision(store)
    absent = run(perform_mod.perform(decision, store=store, muller=None,
                                     now=BASE_WALL))
    unfit = run(perform_mod.perform(decision, store=store, muller=object(),
                                    now=BASE_WALL))
    assert absent["reason"] == "no_muller"
    assert unfit["reason"] == "mull_failed" and unfit["detail"] == "object"
    assert absent["reason"] != unfit["reason"]
    #: AND BOTH ARE IN THE DECLARED VOCABULARY, so a census joins one list.
    for d in (absent, unfit):
        assert d["reason"] in perform_mod.REFUSALS


def test_A_RAISING_FACULTY_IS_A_REASON_AND_NOT_A_CRASH(store):
    """`perform` never raises: one failed thought is not a dead moment task."""
    got = run(perform_mod.perform(mull_decision(store), store=store,
                                  muller=_Muller(raises=True), now=BASE_WALL))
    assert got == {"performed": False, "reason": "mull_failed",
                   "rung": social_rows.RUNG_MULL}


def test_A_REFUSED_ENGINE_CALL_IS_NOT_A_PERFORMED_MULL(store):
    """198's class: the faculty answered, the engine did not.

    `performed` is the RUN and not the call, because step 3's discharge rule
    rests on exactly this distinction: a refused call discharges nothing, and
    reporting it as performed would make the one difference invisible to a
    census of the first day's mulls by outcome.
    """
    refused = _Muller(result={"trigger": "quiet_pressure",
                              "admission": "TierUnavailable", "discharged": False})
    got = run(perform_mod.perform(mull_decision(store), store=store,
                                  muller=refused, now=BASE_WALL))
    assert got["performed"] is False
    assert got["reason"] == "TierUnavailable"
    assert got["pass"]["discharged"] is False


def test_the_MULLER_DOUBLE_carries_the_method_the_REAL_FACULTY_has():
    """The double mirrors `InnerLife.mull`, parameter for parameter.

    A double one keyword short raises `TypeError` inside `perform`'s own
    `except Exception`, so every arm above would read `mull_failed` and pass
    for the wrong reason -- 136 D2's nine swallowed registrations, in a file
    whose subject is a swallow-and-name-it handler.
    """
    import inspect

    from brain.mind_loop.inner_life import InnerLife

    real = inspect.signature(InnerLife.mull)
    double = inspect.signature(_Muller.mull)
    assert list(real.parameters) == list(double.parameters)
    for name, param in real.parameters.items():
        assert double.parameters[name].kind == param.kind, name


def test_RUNG_6_IS_ROUTED_BEFORE_THE_WORDS_BRANCH_AND_BY_ITS_CONSTANT(store):
    """The routing is on `rows.RUNG_MULL`, not on a literal 6, BY AST.

    A literal here would be a second spelling of the rung whose own comment
    says the number is an identity that may move; and the mull branch must sit
    ABOVE the `if rung in (RUNG_WORDS, RUNG_OPEN)` test, because the branch
    below it is an if/else over everything else and an unrouted rung 6 would
    fall through to `answerer.initiate` -- a correct refusal under the wrong
    name.
    """
    import ast
    import inspect
    import textwrap

    src = textwrap.dedent(inspect.getsource(perform_mod.perform))
    tree = ast.parse(src)
    mull_line = words_line = None
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        text = ast.unparse(node.test)
        if "RUNG_MULL" in text:
            mull_line = node.lineno
        elif "RUNG_WORDS" in text:
            words_line = node.lineno
    assert mull_line is not None, "nothing in `perform` tests for RUNG_MULL"
    assert words_line is not None and mull_line < words_line
    assert "rows.RUNG_MULL" in src and "rung == 6" not in src
