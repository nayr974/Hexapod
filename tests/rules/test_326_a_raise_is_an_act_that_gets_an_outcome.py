"""BRIEF 326: a raise is an act that gets an outcome.

**WHAT WAS WRONG, MEASURED ON THE LIVE STORE RATHER THAN REASONED.** gx10-1,
2026-10-30, read-only: all 2,489 `social.outcome` rows are rung 0 (47) or rung 2
(2,442), because only `bid.answer` and `bid.initiate` ever put an act on the
outcome window; the 351 rung-4 act rows that carry a real agenda origin (loom
214, reverie 111, inner_life 26) had no outcome row at all, because the raise
path writes its act row straight to the ledger. So 325's motive gains read
`held` at 1.0 for every origin for ever, and receptivity's `initiated`
posterior (141) had never seen the robot's own remarks, only its glances.

**ONE CORRECTION TO THE BRIEF'S PREMISE, FROM THE SAME READ.** The brief says
those rows "carry `origin: \"\"`". They do not: `json_type(json,'$.origin')` is
null on 2,489 of 2,489 -- the key is ABSENT. 325 landed at the 12:38:41Z
restart and the newest outcome row is 08:12:58Z, so no row has yet been written
by the code that carries the field. A window spanning the landing branches on
KEY PRESENCE and never on `""`.

**THE FOUR CLAUSES, AND THE ONE EACH ARM BELOW IS ABOUT.** (1) a DELIVERED
rung-4/5 raise registers through `Answerer.register` as `initiated`, carrying
the raise's `origin`; an undelivered one registers nothing. (2) the window opens
at the SPEECH's END and not the act's start -- the window was 4 s, sized
for a glance, and a remark runs twenty, so an act-start window would score the
robot's own talking as the answer; a `reply_cancelled` edge withdraws it. (3) a
voice turn of HIS inside the window is positive whatever the attentive level
says. (4) nothing else moves.

Each arm names the MUTATION that reds it, which is the only thing that makes a
green here mean something.

BRIEF 329 MOVED THE SPEECH-END WINDOW TO `rows.SPOKEN_OUTCOME_WINDOW_S`
(10.0 s, Ryan's decision 127); a FRAME's is still `OUTCOME_WINDOW_S` at 4.0.
Every arm below that advances past a speech end advances by the spoken one, and
the frame arms by the frame's -- which is what keeps this file's rung-0/2
byte-pin about a frame.
"""

from __future__ import annotations

import asyncio
import pathlib
import random

import pytest
from brain.social import bid as bid_mod
from brain.social import moment as moment_mod
from brain.social import perform as perform_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.speaking_state import SpeakingWriter
from brain.store import Store
from mind.candidates import Candidate

from brain import row_keys as rk

SESSION = "reachy"
BASE_WALL = 1_791_000_000.0
RUN = "r326000000ab"


# =========================================================== the tree under test
#
# **A BARE `make test` FROM A WORKTREE WITHOUT `PYTHONPATH` TESTS THE LIVE
# TREE** (CLAUDE.md, THE LIVE TREE), and the two trees differ by exactly this
# brief. The assertion is RELATIVE -- this file's own repository root against
# the module's -- because a spelled worktree root can only ever pass in the tree
# that wrote it (`tests/test_no_worktree_root_is_spelled.py`, and brief 324's
# landing, which reded origin's suite on the other box).

ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("module", [bid_mod, perform_mod, rows])
def test_the_EDITED_MODULES_RESOLVED_INSIDE_THIS_TREE(module):
    """MUTATION: run this file with no `PYTHONPATH` from a worktree and it reds,
    naming the live tree's path -- which is the whole of the fault it guards."""
    source = pathlib.Path(module.__file__).resolve()
    assert source.is_relative_to(ROOT), f"{module.__name__} came from {source}"
    assert pathlib.Path(__file__).resolve().is_relative_to(ROOT)


# ======================================================================= the rig


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


@pytest.fixture()
def store2(tmp_path):
    """A SECOND store for a second raise, because the gate's refusals are real.

    `acted_this_episode` and `l4`'s cap and spacing are read out of the store,
    so a second raise in one episode is correctly refused -- which is the gate
    working, not a fixture problem, and the arm that needs two raises gets two
    stores rather than a knob turned off.
    """
    return Store.open(tmp_path / "second.db")


def _Rest(depth: float = 0.0):  # noqa: N802 - the double's name; see 171
    from tests.conftest import rest_scalar_at

    return rest_scalar_at(depth)


class _Hub:
    """`broadcast_robot` -> (queued, dropped), as the answer suite's double is."""

    def __init__(self, clients: int = 1) -> None:
        self.clients = clients
        self.frames: list = []

    def broadcast_robot(self, session_id, frame):
        self.frames.append(frame)
        return (self.clients, 0)

    def robot_clients(self, session_id):
        return ["c"] * self.clients


class _Relay:
    def __init__(self) -> None:
        self.policies: list = []

    def set_policy(self, policy, *, now=None) -> bool:
        self.policies.append(policy)
        return True


class _SubmitEngine:
    """E2's engine contract plus the terminal the run leaves (the l4 suite's)."""

    def __init__(self, store, said: str, *, state: str = "FINAL", run_id: str = RUN):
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


class Rig:
    """The real `Answerer`, the real `perform`, and a MANUAL MONOTONIC CLOCK
    beside the REAL WALL CLOCK.

    The two clocks are not one: `_pending`'s deadline is monotonic (the test
    drives it) and the reply read is bounded on the store's own ISO `ts` (the
    test cannot drive it, and a typed stamp against a stored one is this
    repository's two-clock fault). So a seeded turn lands inside the window by
    being appended in the same breath as the edge, never by arithmetic.
    """

    def __init__(self, store, *, clients: int = 1):
        import time as _time

        self.store = store
        self.now = [1000.0]
        self.hub = _Hub(clients)
        self.relay = _Relay()
        self.moment = moment_mod.Moment(
            store, relay=self.relay, rest=_Rest(0.0), clock=lambda: self.now[0],
            wall=_time.time)
        self.answerer = bid_mod.Answerer(
            store, self.moment, hub=self.hub, relay=self.relay,
            session_id=SESSION, clock=lambda: self.now[0], wall=_time.time)

    def advance(self, seconds: float) -> None:
        self.now[0] += float(seconds)

    def decision(self, *, rung: int, origin: str = "", value: float = 40.0):
        """A REAL decision, composed by the production composer.

        **`Gate.decide` IS NOT THE WHOLE OF IT AND THAT MATTERS HERE.** The gate
        writes 26 keys and `origin` is not one of them: `MomentTask._decide`
        overlays the candidate's `meta` -- `agenda_id`, `subject`, `origin`,
        `store_key` -- onto the gate's dict, and `origin` is the field this
        brief's row carries. A dict assembled in this file would be the
        invented-shape fault at the one seam it would do the most damage.
        """
        gate = moment_mod.Gate(self.store, self.moment,
                               clock=lambda: self.now[0], wall=lambda: BASE_WALL,
                               rng=random.Random(7))
        task = moment_mod.MomentTask(self.store, self.moment,
                                     answerer=self.answerer, gate=gate)
        out = task._decide(
            Candidate(source="agenda", target="id:Ryan", value=value,
                      lowest_rung=rung, why="agenda",
                      meta={"origin": origin, "agenda_id": ""} if origin else {}),
            episode="e1", present=["id:Ryan"], opening=None, speaking=False)
        assert out is not None and out["act"] is True, out
        assert out["rung"] == rung
        assert str(out.get("origin") or "") == origin, out.get("origin")
        return out

    def raise_once(self, said: str, *, origin: str = "loom",
                   rung: int = rows.RUNG_WORDS, now: float = BASE_WALL,
                   run_id: str = RUN) -> dict:
        """BRIEF 327: `now` and `run_id` are OPTIONAL and default to 326's.

        Every arm in this file passes neither, so their acts are stamped and
        keyed exactly as they were. 327 needs an act whose `ts` is a known
        distance BEHIND the store's own clock -- the whole of its clause 1 is
        that the decider stopped reading from that instant -- and an act keyed
        to the run a real gateway socket is speaking.
        """
        engine = _SubmitEngine(self.store, said, run_id=run_id)
        out = asyncio.run(perform_mod.perform(
            self.decision(rung=rung, origin=origin), store=self.store,
            engine=engine, answerer=self.answerer, speech_enabled=True,
            tts_ok=lambda: True, session_id=SESSION, opening=None,
            now=now))
        assert out.get("act") is not None, out
        return out

    def speech_ends(self, *, reason: str = rk.SPEAKING_REASON_DRAINED,
                    run_id: str = RUN) -> bool:
        """The FALLING EDGE, through the production object and its binding."""
        from brain.app import Brain

        writer = SpeakingWriter(self.store, now=lambda: BASE_WALL)
        brain = Brain.__new__(Brain)
        brain.gates = None
        brain.social_answerer = self.answerer
        brain._bind_speech_edges(writer)
        writer.note(True, rk.SPEAKING_REASON_ENQUEUE, session_id=SESSION,
                    run_id=run_id)
        before = self.answerer.speech_end_opened
        writer.note(False, reason, session_id=SESSION, run_id=run_id)
        return self.answerer.speech_end_opened > before

    def his_turn(self, text: str = "Oh, that one.", *, source: str = "voice") -> None:
        """One turn of HIS, on the live session, stamped by the store."""
        self.store.append("turns", {"session_id": SESSION, "turn_seq": 9,
                                    "role": rk.TURN_ROLE_HIS, "text": text,
                                    "source": source},
                          writer="brain.turn.engine")

    def score(self, *, attentive=None, decider=None) -> list[dict]:
        return self.answerer.score(attentive=attentive or {}, decider=decider)

    def outcomes(self) -> list[dict]:
        return [r["json"] for r in self.store.query(
            "ledger", where={"source": rows.SOURCE}, order="id asc", limit=200)
            if r["json"].get("event") == rows.OUTCOME]


# ================================================= clause 1: the registration


def test_a_DELIVERED_RUNG_4_RAISE_WITH_ORIGIN_loom_EARNS_ONE_OUTCOME_ROW(store):
    """The whole of clause 1 and the shape of clause 2's row.

    MUTATION: delete the `_register_outcome(...)` line from `perform._words`
    (the pre-326 code exactly) and this reds with 0 rows -- which is the state
    the live store is in, 2,489 rows and not one of them a remark's.
    """
    rig = Rig(store)
    out = rig.raise_once("I keep thinking about that window.")
    assert out["performed"] is True and out["act"]["delivered"] is True
    assert out["act"]["rung"] == rows.RUNG_WORDS
    assert out["act"]["origin"] == "loom"
    #: Registered and NOT YET on the window: clause 2.
    assert rig.answerer.describe()["awaiting"] == 1
    assert rig.answerer.describe()["pending"] == 0

    assert rig.speech_ends() is True
    assert rig.answerer.describe()["awaiting"] == 0
    rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
    written = rig.score(attentive={"id:Ryan": True})

    assert len(written) == 1, written
    row = written[0]
    assert row["origin"] == "loom", "325's field, carried from the act row"
    assert row["posterior"] == rows.POSTERIOR_INITIATED
    assert row["rung"] == rows.RUNG_WORDS
    assert row["kind"] == rows.ACT_WORDS
    assert row["window_from"] == rows.OUTCOME_FROM_SPEECH_END
    assert row["verdict_by"] == rows.OUTCOME_BY_LEVEL
    assert row["verdict"] == rows.OUTCOME_POSITIVE
    assert set(row) == rows.OUTCOME_KEYS
    #: And it is ON THE RECORD, under the social source, exactly once.
    assert [r["origin"] for r in rig.outcomes()] == ["loom"]


def test_an_UNDELIVERED_raise_REGISTERS_NOTHING(store):
    """`STAY_SILENT`: the robot chose to speak and then chose not to. The act row
    stands with `delivered: false` and there is no outcome to score.

    MUTATION: drop `_register_outcome`'s `row.get("delivered") is not True`
    guard and this reds -- and that is the 325-shaped trap this brief warns
    about, because `delivered` is a KEY ON EVERY ACT ROW: a predicate reading
    "there is a delivered field" would be true on all 3,055 of them.
    """
    rig = Rig(store)
    out = rig.raise_once("STAY_SILENT")
    assert out["performed"] is False and out["reason"] == "stay_silent"
    assert out["act"]["delivered"] is False
    assert rig.answerer.describe()["awaiting"] == 0
    #: Not even an edge for that run can produce one.
    assert rig.speech_ends() is False
    rig.advance(rows.OUTCOME_WINDOW_S + 0.1)
    assert rig.score(attentive={"id:Ryan": True}) == []
    assert rig.outcomes() == []


def test_the_FIELD_delivered_IS_A_DISCRIMINATOR_ON_THE_LIVE_POPULATION():
    """The 325-shaped check, made explicitly rather than trusted.

    gx10-1's store, 2026-10-30: 3,055 act rows at rung 4 or 5, 294 with
    `delivered: true` and 2,761 without; `parts` (the run id) non-empty on 294
    of the 294 delivered and on 56 of the 2,761. So neither half of the
    predicate this brief adds is constant over the rows the live path writes.

    MUTATION: there is none to make here -- this arm is a RECORD of the read,
    pinned to the writer so it cannot drift, and what it asserts is that the two
    fields the registration branches on are the ones the writer emits.
    """
    assert "delivered" in rows.ACT_KEYS and "parts" in rows.ACT_KEYS
    #: And `rows_act` is what sets them for a raise: `delivered` from the run's
    #: own outcome and `parts` from the words job's run id.
    built = perform_mod.rows_act(
        rung=rows.RUNG_WORDS, who=None, why="gate", opening=None,
        delivered=True, decision={"origin": "loom"}, run_id=RUN, at=BASE_WALL)
    assert built["delivered"] is True and built["parts"] == [RUN]
    assert perform_mod.rows_act(
        rung=rows.RUNG_WORDS, who=None, why="gate", opening=None,
        delivered=False, decision={}, run_id=None, at=BASE_WALL)["parts"] == []


class _Registrar:
    """`Answerer.register`'s signature, recording what it was asked."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def register(self, act, *, posterior, run_id=None) -> None:
        self.calls.append({"act": dict(act), "posterior": posterior,
                           "run_id": run_id})


def test_a_DELIVERED_RAISE_WITH_NO_RUN_ID_IS_NOT_REGISTERED():
    """**FOUND UNARMED BY THE MUTATION SWEEP AND ARMED HERE AT FUNCTION SCOPE.**
    Making `_register_outcome`'s `if not rid:` unreachable reded nothing,
    because no path -- live or fixture -- produces a delivered raise without a
    run id: `parts` is non-empty on 294 of 294 delivered rung-4 act rows on
    gx10-1. The branch is still the right one and has to be arm-able, so it is
    driven directly rather than left as a line nobody has ever executed.

    Registering it at the ACT's instant instead would score the remark four
    seconds into its own twenty, which is the fault clause 2 removes; the honest
    answer is no row and a line in the log.

    MUTATION: make `if not rid:` unreachable and this reds with a registration
    whose window would open at the act.
    """
    delivered = perform_mod.rows_act(
        rung=rows.RUNG_WORDS, who=None, why="gate", opening=None,
        delivered=True, decision={"origin": "loom"}, run_id=None, at=BASE_WALL)
    assert delivered["delivered"] is True and delivered["parts"] == []
    seen = _Registrar()
    assert perform_mod._register_outcome(seen, delivered, run_id=None) is False
    assert seen.calls == []
    #: And with one, it registers -- so the arm is about the MISSING id and not
    #: about the function being inert.
    assert perform_mod._register_outcome(seen, delivered, run_id=RUN) is True
    assert seen.calls[0]["run_id"] == RUN
    assert seen.calls[0]["posterior"] == rows.POSTERIOR_INITIATED


# =========================================== clause 2: the window at speech end


def test_the_WINDOW_DOES_NOT_OPEN_UNTIL_THE_RUN_S_SPEECH_ENDS(store):
    """**THE WINDOW IS SHORTER THAN A REMARK AND A REMARK RUNS TWENTY.** A
    registration
    made at the act would be scored four seconds into the robot's own sentence,
    reading its own talking as the answer.

    MUTATION: pass no `run_id` to `register` (so the window opens at the act,
    which is what every pre-326 caller does) and this reds at the first score --
    a row written while the robot is still speaking.
    """
    rig = Rig(store)
    rig.raise_once("I keep thinking about that window.")
    #: Four seconds in, and then forty: the window has not opened, because the
    #: speech has not ended.
    rig.advance(rows.OUTCOME_WINDOW_S + 0.1)
    assert rig.score(attentive={"id:Ryan": True}) == []
    rig.advance(40.0)
    assert rig.score(attentive={"id:Ryan": True}) == []
    assert rig.answerer.describe()["awaiting"] == 1
    assert rig.outcomes() == []

    #: The terminal lands. NOW the four seconds mean something.
    assert rig.speech_ends() is True
    assert rig.score(attentive={"id:Ryan": True}) == [], "the window is running"
    rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
    written = rig.score(attentive={"id:Ryan": True})
    assert len(written) == 1
    assert written[0]["window_from"] == rows.OUTCOME_FROM_SPEECH_END


def test_a_CANCELLED_TERMINAL_WITHDRAWS_THE_REGISTRATION(store, store2):
    """A reply a barge-in ended is not evidence about how he received it.

    `reply_cancelled` is one of `row_keys`' four closed `SPEAKING_REASON_*`
    words and it is NOT constant over the live population: of 294 delivered
    rung-4 acts on gx10-1, their runs' `turns.speech_outcome` reads `spoken`
    259, `cancelled` 19, `silent` 13 and none 3 (joined on the act row's run
    id, 2026-10-30).

    MUTATION: remove the `reason == SPEAKING_REASON_CANCELLED` branch from
    `_open_at_speech_end` and this reds with a row -- 19 rows in 294 that teach
    a posterior about a sentence nobody heard the end of.
    """
    rig = Rig(store)
    rig.raise_once("I keep thinking about that window.")
    assert rig.speech_ends(reason=rk.SPEAKING_REASON_CANCELLED) is False
    assert rig.answerer.describe()["speech_end_withdrawn"] == 1
    assert rig.answerer.describe()["awaiting"] == 0
    assert rig.answerer.describe()["pending"] == 0
    rig.advance(rows.OUTCOME_WINDOW_S + 100.0)
    assert rig.score(attentive={"id:Ryan": True}) == []
    assert rig.outcomes() == []
    #: And a DRAINED edge does open one, so the arm above is about the word and
    #: not about the edge being unwired.
    rig2 = Rig(store2)
    rig2.raise_once("Another thing.", origin="reverie")
    assert rig2.speech_ends(reason=rk.SPEAKING_REASON_DRAINED) is True


def test_a_RUN_WHOSE_SPEECH_NEVER_ENDS_IS_ABANDONED_AND_COUNTED(store):
    """13 of 294 delivered rung-4 acts read `speech_outcome = 'silent'` and 3
    have no mark at all: a run whose words were admitted and whose audio never
    opened never turns `_busy` True, so `SpeakingWriter.note` has no change to
    make and NO EDGE EVER FIRES. Without a horizon those 5.4% sit on the
    awaiting map for the life of the process.

    MUTATION: delete the `_abandon_stale(now)` call from `score` and this reds
    on `awaiting` staying 1 for ever -- a leak that writes no row, which is
    exactly the kind nothing else here would show.
    """
    rig = Rig(store)
    rig.raise_once("I keep thinking about that window.")
    assert rig.answerer.describe()["awaiting"] == 1
    rig.advance(rows.AWAIT_SPEECH_END_S - 1.0)
    rig.score(attentive={})
    assert rig.answerer.describe()["awaiting"] == 1, "still being spoken"
    rig.advance(2.0)
    rig.score(attentive={})
    assert rig.answerer.describe()["awaiting"] == 0
    assert rig.answerer.describe()["speech_end_abandoned"] == 1
    #: NO ROW: "the audio never happened" is not a verdict about him.
    rig.advance(rows.OUTCOME_WINDOW_S + 1.0)
    assert rig.score(attentive={}) == []
    assert rig.outcomes() == []


def test_the_FALLING_EDGE_REACHES_THE_ANSWERER_THROUGH_THE_PRODUCTION_BIND(store):
    """**AN UNWIRED PRODUCER READS EXACTLY LIKE A ROBOT THAT NEVER SPEAKS**, and
    this tree has shipped `step_tick` and `step_robot_spoke` green and
    unreachable for nine days that way. So the edge is driven through
    `SpeakingWriter` and `Brain._bind_speech_edges`, the production objects, and
    never by calling `note_speech_end` directly.

    AND 260's CONSUMER IS STILL ON THE SAME EDGE: `SpeakingWriter` keeps ONE
    callback, so a second `bind_speech_ended` would have replaced the window's
    base producer rather than joined it.

    MUTATION: drop the `answerer.note_speech_end(...)` line from
    `app._addressing_speech_ended` and this reds -- with every other arm in this
    file still green, because they reach the edge through this one.
    """
    from brain.app import Brain

    rig = Rig(store)
    rig.raise_once("I keep thinking about that window.")
    writer = SpeakingWriter(store, now=lambda: BASE_WALL)
    seen: list = []
    brain = Brain.__new__(Brain)
    brain.gates = None
    brain.social_answerer = rig.answerer
    brain._bind_speech_edges(writer)
    #: The bind took the hook this test is about, not a second one.
    assert writer._ended == brain._addressing_speech_ended
    writer.bind_speech_started(lambda reason, run_id=None: seen.append(reason))
    writer.note(True, rk.SPEAKING_REASON_ENQUEUE, session_id=SESSION, run_id=RUN)
    assert seen == [rk.SPEAKING_REASON_ENQUEUE], "the rising edge is 296's"
    writer.note(False, rk.SPEAKING_REASON_DRAINED, session_id=SESSION, run_id=RUN)
    assert rig.answerer.describe()["speech_end_opened"] == 1

    #: A Brain with no social layer built is a no-op and not an exception: the
    #: raise's lost window must never cost 260 its base.
    bare = Brain.__new__(Brain)
    bare.gates = None
    assert bare._addressing_speech_ended(rk.SPEAKING_REASON_DRAINED, RUN) is None


def test_THE_EDGE_MAY_LAND_BEFORE_THE_REGISTRATION_AND_THE_WINDOW_STILL_OPENS(store):
    """**THE ORDER IS NOT GUARANTEED, AND THE HALF IT BREAKS IS THE CANCELLED
    HALF.** `l4.words` returns at the RUN's terminal and the first PCM arrives
    0.41 to 0.59 s after it (task 75 Part B), so a reply ended at its very start
    can reach its falling edge while `perform` is still writing the agenda marks
    that precede the registration. An edge that found nothing waiting and
    forgot would leave the registration waiting for a second edge that never
    comes -- abandoned 180 s later, silently, and only for the replies the
    withdrawal is about.

    MUTATION: make `register`'s `self._ended_runs.pop(rid, None)` branch
    unreachable and this reds: `awaiting` stays 1 and no row is ever written.
    """
    rig = Rig(store)
    #: THE EDGE FIRST, with nothing registered for that run.
    assert rig.speech_ends() is False
    rig.raise_once("I keep thinking about that window.")
    assert rig.answerer.describe()["awaiting"] == 0
    assert rig.answerer.describe()["speech_end_opened"] == 1
    rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
    written = rig.score(attentive={"id:Ryan": True})
    assert len(written) == 1
    assert written[0]["window_from"] == rows.OUTCOME_FROM_SPEECH_END


def test_a_BOX_WITH_NO_ANSWERER_PERFORMS_THE_RAISE_AND_SCORES_NOTHING(store):
    """`BRAIN_SOCIAL_ANSWER` off is a real box and `perform` promises never to
    raise. The registration is the LAST thing the words path does and it is
    inside no `except` of its own caller, so a missing answerer here would come
    back as a dead moment task rather than as a missing row.

    MUTATION: remove `_register_outcome`'s `answerer is None` guard AND the
    `except Exception` around `answerer.register`. **EITHER ALONE IS COVERED BY
    THE OTHER, WHICH THE SWEEP MEASURED RATHER THAN ASSUMED**: dropping the
    guard alone reded nothing, because the `AttributeError` then lands in the
    except. The two are belt and brace and this arm is about the promise at the
    level above -- `perform` returns a reason and never raises.
    """
    rig = Rig(store)
    engine = _SubmitEngine(store, "I keep thinking about that window.")
    out = asyncio.run(perform_mod.perform(
        rig.decision(rung=rows.RUNG_WORDS, origin="loom"), store=store,
        engine=engine, answerer=None, speech_enabled=True,
        tts_ok=lambda: True, session_id=SESSION, now=BASE_WALL))
    assert out["performed"] is True and out["act"]["delivered"] is True
    assert rig.outcomes() == []


def test_THE_REAL_RESPONSE_DECIDER_DOES_NOT_CONSUME_AND_THE_REPLY_DECIDES(store):
    """**A HAND-WRITTEN DOUBLE CAN BE FAITHFUL TO THE LEVEL ABOVE AND BLIND TO
    THE LEVEL BELOW** (gx10-2, 2026-10-30, the `roon_volume` defect: all 24
    tools were entered by the suite and the fault lived one call under a
    `FakeAdapter` whose recorded tuple was byte-identical either side of the
    fix). The decider arm above proves the PRECEDENCE in `score` through a
    double; this one drives the REAL `ResponseDecider`, knob ON and no client --
    the shape every box with `BRAIN_DECIDE_RESPONSE` on and the service down is
    in -- so the "did not consume" path that hands the verdict to the reply is
    the production object's own and not the double's.

    MUTATION: read authorship off the returned string instead of the owner's
    `consumed` counter (`verdict != live` rather than the counter moving) and
    this reds `verdict_by: decider` on a decider that never decided -- which is
    `_deferred_count`'s established argument, in the field beside it.
    """
    from brain.social import decide as decide_mod

    rig = Rig(store)
    rig.raise_once("I keep thinking about that window.")
    assert rig.speech_ends() is True
    rig.his_turn("Oh, the one in the hallway.")
    rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
    real = decide_mod.ResponseDecider(
        client=None, store=store,
        get=lambda name, default="": ("1" if name == decide_mod.KNOB_RESPONSE
                                      else default))
    assert real.on() is True
    row = rig.score(attentive={"id:Ryan": False}, decider=real)[0]
    #: IT RAN -- one of its own counters moved -- and it consumed nothing.
    assert (real.no_utterance + real.blind_reads + real.rows) >= 1
    assert real.consumed == 0
    assert row["verdict"] == rows.OUTCOME_POSITIVE
    assert row["verdict_by"] == rows.OUTCOME_BY_REPLY


# ============================================== clause 3: a reply is the answer


def test_HIS_VOICE_TURN_INSIDE_THE_WINDOW_IS_POSITIVE_WHILE_THE_LEVEL_READS_INATTENTIVE(
        store):
    """**DESIGN 3.8's ANSWERED MOMENT IS THE LIVED ONE.** He replied; scoring
    that negative because the roster's attentive level read False at the
    window's close -- he looked at his screen while speaking -- teaches the
    posterior the opposite of what happened.

    MUTATION: delete the `self._replied_in(entry)` branch from `score` and this
    reds `negative` by `level`, which is the pre-326 verdict for this exact
    sequence.
    """
    rig = Rig(store)
    rig.raise_once("I keep thinking about that window.")
    assert rig.speech_ends() is True
    rig.his_turn("Oh, the one in the hallway.")
    rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)

    #: THE LEVEL SAYS INATTENTIVE, and the level is what this overrides.
    assert bid_mod.verdict_for(attentive_after=False) == rows.OUTCOME_NEGATIVE
    written = rig.score(attentive={"id:Ryan": False})
    assert len(written) == 1
    assert written[0]["verdict"] == rows.OUTCOME_POSITIVE
    assert written[0]["verdict_by"] == rows.OUTCOME_BY_REPLY
    assert written[0]["level"] is False, "the level is still on the row"
    assert rig.answerer.describe()["verdict_by_reply"] == 1


def test_a_ROLE_USER_ROW_THAT_IS_NOT_HIS_IS_NOT_A_REPLY(store):
    """**`role='user'` IS NOT "RYAN SAID THIS"** (`row_keys.HIS_TURN_SOURCES`):
    migration 0020 gives the social layer `role='user'` rows with
    `source='social'` -- the robot's own impulses -- and two readers have
    already reset his quiet timer on the robot talking to itself.

    MUTATION: widen the read to `role='user'` alone and this reds positive by
    reply off the robot's own utterance.
    """
    rig = Rig(store)
    rig.raise_once("I keep thinking about that window.")
    assert rig.speech_ends() is True
    rig.his_turn("A thing the robot said to itself.", source="social")
    rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
    written = rig.score(attentive={"id:Ryan": False})
    assert len(written) == 1
    assert written[0]["verdict"] == rows.OUTCOME_NEGATIVE
    assert written[0]["verdict_by"] == rows.OUTCOME_BY_LEVEL
    assert rk.HIS_TURN_SOURCES == ("voice", "web")


def test_NO_TURN_AND_AN_INATTENTIVE_LEVEL_SCORES_AS_TODAY_BY_LEVEL(store):
    """Clause 3's other half, and clause 4: with no turn nothing changes.

    MUTATION: make `_replied_in` return True on a blind read (`seen == 0`,
    which is NOT a silent window) and this reds positive by reply -- the
    convincing-zero fault in the one place it would reach a posterior.
    """
    rig = Rig(store)
    rig.raise_once("I keep thinking about that window.")
    assert rig.speech_ends() is True
    rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
    written = rig.score(attentive={"id:Ryan": False})
    assert len(written) == 1
    assert written[0]["verdict"] == rows.OUTCOME_NEGATIVE
    assert written[0]["verdict_by"] == rows.OUTCOME_BY_LEVEL
    assert written[0]["window_from"] == rows.OUTCOME_FROM_SPEECH_END


class _Decider:
    """158 D2's `ResponseDecider` contract, as `score` reads it: one method and
    the two COUNTERS the answerer reads rather than re-deriving (`fallbacks` for
    the deferral, `consumed` for "the engine's answer was the one written").

    BRIEF 327: `window` is the fifth keyword and it is taken, not ignored --
    this double READS it, so the arms below also prove the one read reaches
    whatever `score` hands it. A double that dropped the keyword would pass the
    level above and say nothing about the level below.
    """

    def __init__(self, answer: str | None):
        self.answer = answer
        self.fallbacks: dict[str, int] = {}
        self.consumed = 0
        self.asked: list[dict] = []
        self.windows: list[tuple[str, int]] = []

    def verdict(self, act, *, live_verdict, window_s, at, session_id, window=None):
        self.asked.append(dict(act))
        if window is not None:
            self.windows.append(window())
        if self.answer is None:
            return live_verdict
        self.consumed += 1
        return self.answer


def test_THE_DECIDER_S_ANSWER_WINS_AND_THE_ROW_SAYS_SO(store, store2):
    """**158 D2 IS UNTOUCHED, AND THAT IS WHY THE REPLY BRANCH SITS BELOW IT.**
    The one case D2 writes a row at all is an utterance inside the act's window
    -- the same read the reply branch makes -- so a reply that pre-empted D2
    would not soften it, it would kill it: every row it could ever write is a
    row the reply branch would have taken first.

    So the precedence is `decider` (consumed, above its own floor) > `reply` >
    `level`, and the row names which one spoke.

    MUTATION: put the reply branch above the decider's block and this reds with
    `verdict_by: reply` -- and D2's `consumed` counter never moves again.
    """
    rig = Rig(store)
    rig.raise_once("I keep thinking about that window.")
    assert rig.speech_ends() is True
    rig.his_turn("Oh, the one in the hallway.")
    rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
    decider = _Decider(rows.OUTCOME_NEGATIVE)
    written = rig.score(attentive={"id:Ryan": True}, decider=decider)
    assert len(written) == 1
    assert decider.consumed == 1 and len(decider.asked) == 1
    assert written[0]["verdict"] == rows.OUTCOME_NEGATIVE
    assert written[0]["verdict_by"] == rows.OUTCOME_BY_DECIDER
    assert rig.answerer.describe()["verdict_by_reply"] == 0

    #: AND A DECIDER THAT DID NOT CONSUME LEAVES THE REPLY IN CHARGE: it is the
    #: counter that says which, never the returned string, because the live
    #: verdict comes back unchanged on every path that did not consume.
    rig2 = Rig(store2)
    rig2.raise_once("Another thing.", origin="reverie")
    assert rig2.speech_ends() is True
    rig2.his_turn("Mm, go on.")
    rig2.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
    quiet = _Decider(None)
    row2 = rig2.score(attentive={"id:Ryan": False}, decider=quiet)[0]
    assert quiet.consumed == 0 and len(quiet.asked) == 1
    assert row2["verdict"] == rows.OUTCOME_POSITIVE
    assert row2["verdict_by"] == rows.OUTCOME_BY_REPLY


# ===================================================== clause 4: nothing else


def test_RUNG_0_AND_RUNG_2_ROWS_ARE_UNCHANGED_EXCEPT_THE_TWO_NEW_FIELDS(
        store, store2):
    """**THE ROW COUNT PER PERSON IS THE ONLY THING THAT MOVES** (clause 4).

    The two rows the live store is full of are rebuilt field by field from the
    act row and `verdict_for`, so this is a comparison against the pre-326
    WRITER and not against a copy of the new one's output.

    **AND A TURN OF HIS IS SEEDED INSIDE THE WINDOW ON PURPOSE.** The reply
    branch is scoped to a SPOKEN act, and the existing suite is what scoped it:
    `test_social_decide_response.py`'s
    `test_A_DECIDER_THAT_RAISES_LEAVES_THE_WRITERS_CLASS_UNTOUCHED` seeds a
    turn of his and an inattentive level on a rung-2 act and asserts NEGATIVE,
    so a reply branch over frames would have flipped a landed 158 D2
    expectation. 3.8's answered moment is a reply to something the robot SAID;
    after a glance it said nothing, and this module's own header is explicit for
    that case -- "OUTCOMES ARE SCORED ON THE LEVEL, never the edge".

    MUTATION: make `register`'s no-run-id branch stamp
    `OUTCOME_FROM_SPEECH_END`, or drop the
    `entry.window_from == OUTCOME_FROM_SPEECH_END` test from `score`'s reply
    branch, and this reds on the word or on the verdict.
    """
    for rung, expected_kind, posterior in (
            (rows.RUNG_GLANCE, rows.ACT_GLANCE, rows.POSTERIOR_ANSWERED),
            (rows.RUNG_COMPOSED, rows.ACT_COMPOSED, rows.POSTERIOR_INITIATED)):
        rig = Rig(store)
        rig.moment.tick(present=["id:Ryan"])
        if rung == rows.RUNG_GLANCE:
            act = rig.answerer.answer(scene_mod.opening_row(
                kind=rows.OPENING_ATTENTIVE, strength=1.0, detector="test",
                window_s=5.0, who="id:Ryan", ts="2026-10-02T14:00:00.000Z"))
        else:
            act = rig.answerer.initiate(rung=rung, who="id:Ryan", why="gate")
        assert act is not None and act["kind"] == expected_kind
        #: NO RUN ID, so the window opened at the ACT -- a frame is over the
        #: moment it is sent and the two instants are one.
        assert rig.answerer.describe()["awaiting"] == 0
        assert rig.answerer.describe()["pending"] == 1
        #: HIS TURN, INSIDE THE WINDOW, AND IT DECIDES NOTHING HERE.
        rig.his_turn("I was saying something else.")
        rig.advance(rows.OUTCOME_WINDOW_S + 0.1)
        written = rig.score(attentive={"id:Ryan": True})
        assert len(written) == 1
        row = written[0]
        assert row["window_from"] == rows.OUTCOME_FROM_ACT
        assert row["verdict_by"] == rows.OUTCOME_BY_LEVEL
        pre326 = {
            "event": rows.OUTCOME, "ts": row["ts"], "act": act["why"],
            "kind": act["kind"], "rung": act["rung"], "who": act["who"],
            "verdict": bid_mod.verdict_for(attentive_after=True),
            "posterior": posterior, "window_s": rows.OUTCOME_WINDOW_S,
            "level": True, "origin": "",
        }
        assert {k: v for k, v in row.items()
                if k not in ("window_from", "verdict_by", "engaged")} == pre326
        assert set(pre326) == rows.OUTCOME_KEYS - {"window_from", "verdict_by", "engaged"}
        assert rig.answerer.describe()["verdict_by_reply"] == 0

    #: AND THE SAME SEQUENCE WITH AN INATTENTIVE LEVEL STAYS NEGATIVE, which is
    #: the direction that would have moved: 158 D2's own arm is exactly this.
    rig = Rig(store2)
    rig.moment.tick(present=["id:Ryan"])
    rig.answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan", why="gate")
    rig.his_turn("I was saying something else.")
    rig.advance(rows.OUTCOME_WINDOW_S + 0.1)
    frame = rig.score(attentive={"id:Ryan": False})[0]
    assert frame["verdict"] == rows.OUTCOME_NEGATIVE
    assert frame["verdict_by"] == rows.OUTCOME_BY_LEVEL
    assert frame["window_from"] == rows.OUTCOME_FROM_ACT


def test_THE_THRESHOLD_AND_THE_PER_PERSON_FLOOR_STAND(store):
    """Clause 4, said as numbers: 326 moves neither.

    MUTATION: change either constant and this reds. They are asserted here
    because clause 4 names them, and because a brief that adds rows to a
    posterior is exactly the occasion on which somebody retunes its floor.
    """
    from mind import receptivity

    assert rows.WELCOME_PLAIN_BELOW == 0.40
    assert receptivity.PER_PERSON_ROWS == 30
    #: **AND THE WINDOW'S OWN LENGTH, FOUND UNARMED BY THE SWEEP.** Every arm
    #: in this file advances by `OUTCOME_WINDOW_S + 0.1` rather than by 4.1,
    #: which is right (a literal in a test is a fuse) and leaves the constant's
    #: VALUE untested: setting it to 40.0 reded nothing. Clause 2 of the brief
    #: reasons from "4 s, and it was sized for a glance", so the number is part
    #: of the claim and is pinned here.
    assert rows.OUTCOME_WINDOW_S == 4.0
    assert rows.AWAIT_SPEECH_END_S == 180.0


# =============================================================== the shape test


def test_OUTCOME_KEYS_EQUALS_THE_EMITTED_ROW_AND_BOTH_NEW_FIELDS_ARE_REQUIRED():
    """The shape test, widened. A key a reader names and no writer writes is the
    `pcm_sec`/`pcm_seconds` fault; a key a writer emits and `OUTCOME_KEYS` does
    not name is the parser surprise one direction over.

    MUTATION: add a key to `OUTCOME_KEYS` that the writer does not emit (or the
    reverse) and this reds on whichever side is short. Give either new parameter
    a DEFAULT and the `TypeError` arms red -- which is the point of their having
    none: a default `window_from` of `act` would silently claim a remark's
    window opened before its own speech.
    """
    emitted = bid_mod.outcome_row(
        ts="2026-10-30T13:00:00.000Z", act="gate", kind=rows.ACT_WORDS,
        rung=rows.RUNG_WORDS, who="id:Ryan", verdict=rows.OUTCOME_POSITIVE,
        level=True, window_s=rows.OUTCOME_WINDOW_S,
        posterior=rows.POSTERIOR_INITIATED, origin="loom",
        window_from=rows.OUTCOME_FROM_SPEECH_END,
        verdict_by=rows.OUTCOME_BY_REPLY)
    assert set(emitted) == rows.OUTCOME_KEYS
    assert "window_from" in rows.OUTCOME_KEYS and "verdict_by" in rows.OUTCOME_KEYS

    base = dict(ts="t", act="a", kind=rows.ACT_GLANCE, rung=0, who=None,
                verdict=rows.OUTCOME_POSITIVE, level=None,
                window_s=rows.OUTCOME_WINDOW_S,
                posterior=rows.POSTERIOR_ANSWERED)
    #: NEITHER HAS A DEFAULT.
    with pytest.raises(TypeError):
        bid_mod.outcome_row(**base, verdict_by=rows.OUTCOME_BY_LEVEL)
    with pytest.raises(TypeError):
        bid_mod.outcome_row(**base, window_from=rows.OUTCOME_FROM_ACT)
    #: And each is validated against its own closed set, as the verdict and the
    #: posterior are.
    with pytest.raises(ValueError):
        bid_mod.outcome_row(**base, window_from="whenever",
                            verdict_by=rows.OUTCOME_BY_LEVEL)
    with pytest.raises(ValueError):
        bid_mod.outcome_row(**base, window_from=rows.OUTCOME_FROM_ACT,
                            verdict_by="vibes")
    assert rows.OUTCOME_WINDOW_FROMS == ("act", "speech_end")
    assert rows.OUTCOME_VERDICT_BYS == ("reply", "level", "decider")
