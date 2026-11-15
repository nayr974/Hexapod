"""TASK 158 D3: "is it worth raising now", consumed at the one site L4 job 1 runs.

Brief 158 step 5 and step 8's knob-off arm. Every decision here is a REAL
`Gate.decide` dict put through `MomentTask._decide`, from a REAL agenda row
through `agenda.to_candidate`, and the conversation reading is built by
`scene.conversation_block` -- because a hand-written decision would carry the
keys this file imagines and the whole question is whether the four things D3
needs (`subject`, `origin`, `agenda_id`, `candidate`) actually arrive at the act
site. A dict typed here could not fail that way (the fixture-built-by-the-writer
rule).

**THE KNOB-OFF ARM IS THE FIRST TEST AND IT ASSERTS ZEROES**, not that nothing
broke: no call on the opener, no row in the ledger, and the act identical to
today's. With `BRAIN_DECIDE_WORTH` off the decider is never even constructed on
the real box, but it is constructed here and asked anyway, because the knob is
the guard and a guard is driven once in the state it exists for.
"""

from __future__ import annotations

import asyncio
import json
import random

import pytest
from brain.decision import client as dc
from brain.decision import questions as dq
from brain.social import decide as decide_mod
from brain.social import moment as moment_mod
from brain.social import perform as perform_mod
from brain.social import rows as social_rows
from brain.social import scene as scene_mod
from brain.store import Store

from mind import agenda

SESSION = "reachy"
BASE_WALL = 1_791_000_000.0
SUBJECT = "the kitchen tap"
ORIGIN = "curiosity"


# ---------------------------------------------------------------- the doubles


class _Resp:
    def __init__(self, payload):
        self._b = json.dumps(payload).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Opener:
    """A stub opener that records every body, so "no call" is assertable."""

    def __init__(self, payload=None, raises=None):
        self.payload, self.raises, self.bodies = payload, raises, []

    def open(self, req, timeout=None):
        self.bodies.append(req.data)
        if self.raises is not None:
            raise self.raises
        return _Resp(self.payload)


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
    """E2's engine contract plus the terminal the run leaves (the l4 suite's)."""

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


def run(coro):
    return asyncio.run(coro)


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _env(**kw):
    """An env reader with the shape `app.py` hands the knob helpers."""
    def get(name, default=""):
        return kw.get(name, default)
    return get


def _client(*, probs=None, raises=None, payload=None):
    opener = _Opener(payload=(payload if payload is not None
                              else {"answers": {"worth": {"probabilities": probs}}}),
                     raises=raises)
    return dc.DecisionClient("http://x:8020", "k", opener=opener), opener


def _scene(store, *, speaking=False, since=90.0):
    """The scene row, BUILT BY `scene`'s own writers."""
    block = scene_mod.conversation_block(
        runs_in_flight=0, speaking=speaking, onset_busy=False,
        since_last_turn_end_s=since, muted=False)
    row = scene_mod.scene_row(
        people=[{"who": "id:Ryan", "attentive": True}], conversation=block,
        ts="2026-10-13T09:00:00.000Z")
    store.set("state", social_rows.SCENE_STATE, {"json": row},
              writer="brain.social.scene")
    return row


def _agenda_decision(store, *, obligation=False, rung=None):
    """A real decision for a real agenda item, through the real producers.

    `MomentTask._decide` is what puts `subject`, `origin`, `agenda_id` and the
    CANDIDATE on a decision, so it is what builds the fixture: this is the seam
    under test and a dict typed here would agree with whatever this file
    believes rather than with what the tick produces.
    """
    now = [1000.0]

    def wall() -> float:
        return BASE_WALL + now[0] - 1000.0

    moment = moment_mod.Moment(store, rest=_Rest(0.0), clock=lambda: now[0],
                              wall=wall)
    gate = moment_mod.Gate(store, moment, clock=lambda: now[0], wall=wall,
                           rng=random.Random(7))
    task = moment_mod.MomentTask(store, moment, gate=gate, clock=lambda: now[0])

    item = agenda.Item(subject=SUBJECT, origin=ORIGIN, target="id:Ryan",
                       value_asked=40.0,
                       must_by=(wall() + 600.0 if obligation else None))
    state = agenda.add(agenda.empty_state(), item, now=wall())
    agenda.save(store, state)
    row = (agenda.load(store)["items"])[0]
    candidate = agenda.to_candidate(row, now=wall())
    assert candidate is not None
    if rung is not None:
        from dataclasses import replace as _replace
        candidate = _replace(candidate, lowest_rung=rung)

    decision = task._decide(candidate, episode="e1", present=["id:Ryan"],
                            opening={"kind": "attentive"}, speaking=False)
    assert decision is not None and decision["act"] is True, decision
    assert decision["rung"] in (social_rows.RUNG_WORDS, social_rows.RUNG_OPEN), decision
    return decision, task, moment


def _decider(store, moment, *, client, on=True, min_p=""):
    env = {decide_mod.KNOB_WORTH: "1" if on else "0"}
    if min_p != "":
        env[decide_mod.KNOB_WORTH_MIN_P] = min_p
    return decide_mod.WorthDecider(client=client, get=_env(**env), store=store,
                                   moment=moment)


def _store_at(tmp_path, name):
    return Store.open(tmp_path / f"{name}.db")


def _arm(store, *, knob):
    """One act on its own store. `knob=None` is `decider=None`, the pre-change code."""
    _scene(store)
    decision, _task, moment = _agenda_decision(store)
    if knob is None:
        decider = None
    else:
        client, _opener = _client(probs={"raise": 0.0, "hold": 1.0, "drop": 0.0})
        decider = _decider(store, moment, client=client, on=knob)
    return _perform(store, decision, decider)


def _decision_rows(store):
    return [r["json"] for r in store.query(
        "ledger", where={"source": "social"}, order="id")
        if r["json"].get("event") == "social.decision"]


def _perform(store, decision, decider, *, said="I keep thinking about that tap."):
    engine = _SubmitEngine(store, said)
    out = run(perform_mod.perform(decision, store=store, engine=engine,
                                  speech_enabled=True, tts_ok=lambda: True,
                                  session_id=SESSION, opening="op1",
                                  decider=decider, now=BASE_WALL))
    return out, engine


# ------------------------------------------------------------ step 8: knob off


def test_THE_KNOB_OFF_ASKS_NOBODY_WRITES_NO_ROW_AND_LEAVES_THE_ACT_AS_TODAYS(store):
    _scene(store)
    decision, _task, moment = _agenda_decision(store)
    client, opener = _client(probs={"raise": 0.01, "hold": 0.98, "drop": 0.01})
    decider = _decider(store, moment, client=client, on=False)

    out, engine = _perform(store, decision, decider)

    #: The act is today's: the words ran and the act row says so. A `hold` at 0.98
    #: was sitting on the wire and changed nothing, which is the whole assertion.
    assert out["performed"] is True and out["reason"] == ""
    assert len(engine.turns) == 1
    #: ZERO sockets and ZERO rows, asserted as numbers.
    assert opener.bodies == []
    assert client.calls == 0
    assert _decision_rows(store) == []
    assert decider.asked == 0 and decider.rows == 0


def test_THE_KNOB_OFF_IS_THE_SAME_ACT_AS_NO_DECIDER_AT_ALL(tmp_path):
    """The pre-change path, driven beside the knob-off path on one fixture.

    `decider=None` IS the code before this landing -- the parameter defaults to
    it -- so these two runs are the before and after of step 5 with the knob
    off, and they must be indistinguishable in every field of the act row.
    """
    #: TWO STORES, ONE ACT EACH. A second act against the same store is not the
    #: same measurement -- the first one leaves an assistant turn and a run
    #: behind it, and `l4.words` reads the store. The arms are independent in
    #: the INPUT, which is where independence has to be.
    off, _e1 = _arm(_store_at(tmp_path, "off"), knob=False)
    none, _e2 = _arm(_store_at(tmp_path, "none"), knob=None)

    assert off["performed"] == none["performed"] is True
    assert off["reason"] == none["reason"] == ""
    for key in ("kind", "rung", "delivered", "clients", "openness"):
        assert off["act"][key] == none["act"][key], key


# ------------------------------------------------------------- step 5: consumed


def test_A_CONSUMED_HOLD_PUTS_THE_CANDIDATE_BACK_AND_THE_WORDS_NEVER_RUN(store):
    """The option that needed the candidate to travel. It is the whole point.

    Before this landing `perform` had no candidate -- `tick` discarded them --
    so a `hold` could only have been served as a `drop` or ignored. Here the
    held queue grows by exactly one and the engine is never called.
    """
    _scene(store)
    decision, _task, moment = _agenda_decision(store)
    assert decision["candidate"] is not None, "the candidate must reach the act site"
    client, opener = _client(probs={"raise": 0.05, "hold": 0.90, "drop": 0.05})
    decider = _decider(store, moment, client=client)

    out, engine = _perform(store, decision, decider)

    assert out["performed"] is False
    assert out["reason"] == perform_mod.REFUSAL_WORTH_HOLD
    assert out["worth"] == dq.WORTH_HOLD
    #: NOT SPOKEN, and the words job was never entered: no turn and no act row.
    assert engine.turns == []
    assert "act" not in out
    assert len(opener.bodies) == 1, "exactly one question was asked"
    #: THE CANDIDATE IS BACK ON THE QUEUE, read through the queue's own flush.
    held = moment.flush_held()
    assert len(held) == 1
    from mind.candidates import from_row as _from_row
    back = _from_row(held[0])
    assert back is not None and back.source == "agenda"
    assert back.value == 40.0 and back.lowest_rung == social_rows.RUNG_WORDS
    #: **AND IT COMES BACK CARRYING ITS JOIN AS AN OPAQUE REF.** The held row
    #: stores `agenda_ref`, a hash, and never the ident -- the ident is
    #: `origin:target:slug(subject)` and carries the subject as readable text,
    #: and this row is persisted under the `social` source. The flush site
    #: resolves the ref against the agenda's own state, so a RE-OFFERED want is
    #: decided with its real id on it; see test_social_candidates for the
    #: allowlist and the round trip.
    assert set(back.meta) == {"agenda_ref"}
    assert back.meta["agenda_ref"] and len(back.meta["agenda_ref"]) == 16
    assert SUBJECT not in str(held[0]), "no word of the subject reaches the row"

    row = _decision_rows(store)[0]
    assert row["kind"] == "worth" and row["chosen"] == dq.WORTH_HOLD
    assert row["consumed"] is True
    assert row["live_answer"] == decide_mod.LIVE_NOT_RUN
    assert row["fallback"] is False and row["fallback_reason"] is None
    assert decider.held == 1 and decider.consumed == 1 and decider.unhonoured == 0


def test_A_CONSUMED_DROP_RETIRES_THE_ITEM_THROUGH_THE_AGENDAS_OWN_SAME_DAY_RULE(store):
    """`drop` is `agenda.mark_raised`, under the ident `due` checks with.

    Asserted through `agenda.due` and not through the `raised` dict: the claim is
    that the item does not come back today, and `due` is what decides that. A
    private "dropped" set here would pass an assertion on itself.
    """
    _scene(store)
    decision, _task, moment = _agenda_decision(store)
    before = agenda.due(agenda.load(store), now=BASE_WALL, moment=agenda.MOMENT_ANY,
                        present=["id:Ryan"])
    assert len(before) == 1, "the item is raisable before the drop"

    client, _opener = _client(probs={"raise": 0.02, "hold": 0.03, "drop": 0.95})
    decider = _decider(store, moment, client=client)
    out, engine = _perform(store, decision, decider)

    assert out["reason"] == perform_mod.REFUSAL_WORTH_DROP
    assert engine.turns == []
    #: BRIEF 485 (3): the drop spends the item's turn as a RAISE PRESSURE, not
    #: a day: retired while its want is under it. This item asks 40, over
    #: four times its origin's, so it would clear; at its origin's own value
    #: it is retired.
    spent = agenda.load(store)
    assert agenda.raise_pressure(spent, spent["items"][0], now=BASE_WALL) == agenda.RAISE_W
    spent["items"] = [{**r, "value": None} for r in spent["items"]]
    after = agenda.due(spent, now=BASE_WALL, moment=agenda.MOMENT_ANY, present=["id:Ryan"])
    assert after == [], "the item is retired while the pressure holds"
    #: And it is the SAME-DAY rule and not a deletion: the item is still there.
    assert len(agenda.load(store)["items"]) == 1
    assert agenda.spent_today(agenda.load(store),
                                 decision["agenda_id"], now=BASE_WALL) is True
    assert decider.dropped == 1


def test_A_CONSUMED_RAISE_RUNS_THE_CALL_AND_THE_ROW_CARRIES_THE_LIVE_ANSWER(store):
    """A cleared `raise` is CONSUMED and changes nothing. Both halves asserted."""
    _scene(store)
    decision, _task, moment = _agenda_decision(store)
    client, opener = _client(probs={"raise": 0.97, "hold": 0.02, "drop": 0.01})
    decider = _decider(store, moment, client=client)

    out, engine = _perform(store, decision, decider)

    assert out["performed"] is True and out["reason"] == ""
    assert len(engine.turns) == 1
    row = _decision_rows(store)[0]
    assert row["chosen"] == dq.WORTH_RAISE and row["consumed"] is True
    #: `live_answer` is the words job's own outcome, filled AFTER the call.
    assert row["live_answer"] == decide_mod.LIVE_SPOKE
    assert row["run_id"] == "r1"
    assert row["latency_ms"] is not None and row["state_chars"] > 0
    assert len(opener.bodies) == 1


def test_THE_LIVE_ANSWER_IS_THE_RUNS_OWN_TERMINAL_AND_NOT_THE_SUBMISSION(store):
    """`stay_silent` is a different live answer from `spoke`, on one `raise`."""
    _scene(store)
    decision, _task, moment = _agenda_decision(store)
    client, _opener = _client(probs={"raise": 0.99, "hold": 0.005, "drop": 0.005})
    out, _engine = _perform(store, decision,
                            _decider(store, moment, client=client),
                            said="STAY_SILENT")
    assert out["performed"] is False and out["reason"] == "stay_silent"
    assert _decision_rows(store)[0]["live_answer"] == decide_mod.LIVE_STAY_SILENT


def test_BELOW_THE_FLOOR_THE_CALL_RUNS_AND_THE_ROW_IS_A_SHADOW_SAMPLE(store):
    """The guard. A 0.6 `hold` is recorded and does not decide."""
    _scene(store)
    decision, _task, moment = _agenda_decision(store)
    client, _opener = _client(probs={"raise": 0.3, "hold": 0.6, "drop": 0.1})
    decider = _decider(store, moment, client=client)

    out, engine = _perform(store, decision, decider)

    assert out["performed"] is True and len(engine.turns) == 1
    row = _decision_rows(store)[0]
    #: BOTH ANSWERS ON ONE ROW: this is the labelled sample a shadow week would
    #: have produced, and it is why the floor costs nothing to have.
    assert row["chosen"] == dq.WORTH_HOLD and row["consumed"] is False
    assert row["live_answer"] == decide_mod.LIVE_SPOKE
    assert row["min_p"] == 0.8
    assert row["fallback"] is False
    assert decider.asked == 1 and decider.consumed == 0


def test_THE_FLOOR_COMES_FROM_THE_ENV_AND_AN_UNREADABLE_ONE_IS_THE_DEFAULT(store):
    """A floor that cannot be parsed must never turn the guard OFF."""
    _scene(store)
    _decision, _task, moment = _agenda_decision(store)
    client, _opener = _client(probs={"raise": 0.3, "hold": 0.6, "drop": 0.1})
    assert _decider(store, moment, client=client, min_p="0.5").min_p() == 0.5
    for bad in ("", "nought point five", "-1", "1.5"):
        assert _decider(store, moment, client=client,
                        min_p=bad).min_p() == pytest.approx(0.8), bad


# ------------------------------------------------------- the counted fail-open


@pytest.mark.parametrize(("raises", "reason"), [
    (TimeoutError(), dc.REASON_TIMEOUT),
    (OSError("no route"), dc.REASON_CONNECT),
])
def test_EVERY_FAILURE_IS_THE_LIVE_PATH_AND_A_FALLBACK_ROW_NAMING_ITS_REASON(
        store, raises, reason):
    _scene(store)
    decision, _task, moment = _agenda_decision(store)
    client, _opener = _client(raises=raises)
    decider = _decider(store, moment, client=client)

    out, engine = _perform(store, decision, decider)

    assert out["performed"] is True and len(engine.turns) == 1
    row = _decision_rows(store)[0]
    assert row["fallback"] is True and row["fallback_reason"] == reason
    assert row["consumed"] is False and row["chosen"] is None
    assert row["probs"] is None
    #: The reason came from the CLIENT'S OWN counter, not from a guess here.
    assert client.fallbacks.get(reason) == 1
    assert decider.fallbacks.get(reason) == 1


def test_THE_KNOB_ON_WITH_NO_CLIENT_IS_A_ROW_AND_NOT_A_SILENT_PASS_THROUGH(store):
    """"D3 is armed" and "D3 is answering" must be different readings."""
    _scene(store)
    decision, _task, moment = _agenda_decision(store)
    decider = _decider(store, moment, client=None)

    out, engine = _perform(store, decision, decider)

    assert out["performed"] is True and len(engine.turns) == 1
    row = _decision_rows(store)[0]
    assert row["fallback"] is True
    assert row["fallback_reason"] == dc.REASON_NOT_CONFIGURED
    assert row["state_chars"] > 0, "the state was built; only the client was absent"


# ------------------------------------------- a hold that cannot be honoured


def test_AN_OBLIGATION_CANNOT_BE_HELD_AND_IS_NOT_DROPPED_INSTEAD(store):
    """`hold_candidate` returns False for an obligation, by design.

    The dangerous repair would be to treat the refusal as a `drop`: a promise
    retired for the day is the one outcome with no way back. The call runs, and
    the row says a hold was asked for and not honoured.
    """
    _scene(store)
    decision, _task, moment = _agenda_decision(store, obligation=True)
    client, _opener = _client(probs={"raise": 0.01, "hold": 0.98, "drop": 0.01})
    decider = _decider(store, moment, client=client)

    out, engine = _perform(store, decision, decider)

    assert out["performed"] is True, "the obligation was raised, not shelved"
    assert len(engine.turns) == 1
    assert moment.flush_held() == [], "nothing went onto the queue"
    #: And NOTHING was dropped: the item is still raisable today.
    #: TASK 213 CHANGED WHAT THIS CAN ASSERT, and the red was correct. This arm
    #: used to read `declined_today` on the `raised` map to mean "it was not
    #: dropped". Since 213 item 1 the speech path marks the map too, so an
    #: obligation that was RAISED is spent — by design, ivp:56 — and the map can
    #: no longer tell a raise from a decline. It never could; it only had one
    #: writer.
    #:
    #: The discriminating question moves to the LEDGER, which is what items 2
    #: and 3 are for: a raise leaves `agenda.raised` and a decline leaves
    #: `agenda.declined`, so "raised, not dropped" is now a thing a reader can
    #: actually check instead of inferring from a shared map.
    assert agenda.spent_today(agenda.load(store), decision["agenda_id"],
                              now=BASE_WALL) is True, (
        "an obligation that was raised has had its turn today")
    _events = [r["json"].get("event") for r in store.query(
        "ledger", where={"source": agenda.LEDGER_SOURCE}, order="id")
        if isinstance(r.get("json"), dict)]
    assert agenda.EVENT_DECLINED not in _events, (
        "the obligation was raised and the ledger says it was declined")

    row = _decision_rows(store)[0]
    assert row["chosen"] == dq.WORTH_HOLD, "the engine's answer is still recorded"
    assert row["consumed"] is False, "it did not decide, because it could not"
    assert row["live_answer"] == decide_mod.LIVE_SPOKE
    assert decider.unhonoured == 1 and decider.held == 0 and decider.consumed == 0


def test_A_HOLD_ON_A_DECISION_CARRYING_NO_CANDIDATE_RUNS_THE_CALL(store):
    """The pre-change decision shape, driven through the post-change code.

    A decision with no `candidate` key is exactly what `tick` produced before
    this landing, and it is what any other producer of a decision would hand
    over. The hold cannot be honoured and the call runs; it is NOT a drop.
    """
    _scene(store)
    decision, _task, moment = _agenda_decision(store)
    stripped = {k: v for k, v in decision.items() if k != "candidate"}
    client, _opener = _client(probs={"raise": 0.01, "hold": 0.98, "drop": 0.01})
    decider = _decider(store, moment, client=client)

    out, engine = _perform(store, stripped, decider)

    assert out["performed"] is True and len(engine.turns) == 1
    assert moment.flush_held() == []
    assert _decision_rows(store)[0]["consumed"] is False
    assert decider.unhonoured == 1


def test_A_DROP_ON_A_DECISION_WITH_NO_AGENDA_ID_RUNS_THE_CALL(store):
    """Only an agenda item has a same-day decline. Nothing is invented."""
    _scene(store)
    decision, _task, moment = _agenda_decision(store)
    stripped = dict(decision) | {"agenda_id": ""}
    client, _opener = _client(probs={"raise": 0.02, "hold": 0.03, "drop": 0.95})
    decider = _decider(store, moment, client=client)

    out, engine = _perform(store, stripped, decider)

    assert out["performed"] is True and len(engine.turns) == 1
    assert _decision_rows(store)[0]["chosen"] == dq.WORTH_DROP
    assert _decision_rows(store)[0]["consumed"] is False
    assert decider.unhonoured == 1 and decider.dropped == 0


# ------------------------------------------------------------------ the state


def test_THE_STATE_CARRIES_THE_FIVE_READINGS_AND_NONE_OF_HIS_WORDS(store):
    """The state is read off the wire, which is the only place it exists."""
    _scene(store, since=42.0)
    decision, _task, moment = _agenda_decision(store)
    client, opener = _client(probs={"raise": 0.9, "hold": 0.05, "drop": 0.05})
    _out, _engine = _perform(store, decision,
                             _decider(store, moment, client=client))

    sent = json.loads(opener.bodies[0].decode())
    state = sent["state"]
    assert SUBJECT in state and ORIGIN in state
    assert social_rows.CONVERSATION_IDLE in state
    assert "42" in state
    #: THE OPENNESS COMES FROM THE MOMENT AND NOT FROM THE DECISION, because a
    #: gate decision has no `openness` key -- asserted here so the next reader
    #: does not "simplify" the state builder into reading one and get `unknown`
    #: on every call. (`perform.rows_act` DOES read it off the decision, which
    #: is why every remark act row carries `openness: ""`; results 158.)
    assert "openness" not in decision
    assert moment.openness and moment.openness in state
    #: The TARGET does not travel, because `id:Ryan` is his roster key and the
    #: state is about the want.
    assert "id:Ryan" not in state
    #: And the row keeps the LENGTH and not the state.
    row = _decision_rows(store)[0]
    assert row["state_chars"] == len(state)
    assert SUBJECT not in json.dumps(row)


def test_THE_STATE_PRINTS_EVERY_FIELD_INCLUDING_THE_UNREADABLE_ONES():
    """A state whose SHAPE moves with what was readable is not one population."""
    full = decide_mod.worth_state(subject="s", origin="o", openness="open",
                                  conversation="idle", since_turn_s=12.4)
    empty = decide_mod.worth_state(subject="", origin="", openness="",
                                   conversation="", since_turn_s=None)
    assert len(full.splitlines()) == len(empty.splitlines()) == 5
    assert empty.count(decide_mod.UNKNOWN) == 5
    assert "12" in full


def test_AN_UNREADABLE_SCENE_IS_unknown_AND_NEVER_A_ZERO(store):
    """A zero would read to the engine as "he has only just stopped talking"."""
    decision, _task, moment = _agenda_decision(store)  # no scene row written
    client, opener = _client(probs={"raise": 0.9, "hold": 0.05, "drop": 0.05})
    _out, _engine = _perform(store, decision,
                             _decider(store, moment, client=client))
    state = json.loads(opener.bodies[0].decode())["state"]
    assert state.splitlines()[-1].endswith(decide_mod.UNKNOWN)
    assert not state.splitlines()[-1].endswith("0")


# ---------------------------------------------------- the candidate's travel


def test_THE_CANDIDATE_TRAVELS_ON_THE_DECISION_AND_REACHES_NO_ROW(store):
    """The one key on a decision that is not data, and the proof it is contained.

    `rows_act` selects by name and `tick` returns a COPY of the moment row, so
    the object cannot reach a stored row. Asserted by serialising every `social`
    row the act writes -- a `Candidate` is not JSON, so a leak would raise here
    rather than land in the store.
    """
    _scene(store)
    decision, _task, moment = _agenda_decision(store)
    from mind.candidates import Candidate

    assert isinstance(decision["candidate"], Candidate)
    assert decision["subject"] == SUBJECT and decision["origin"] == ORIGIN
    assert decision["agenda_id"]

    client, _opener = _client(probs={"raise": 0.9, "hold": 0.05, "drop": 0.05})
    _out, _engine = _perform(store, decision,
                             _decider(store, moment, client=client))
    rows_written = [r["json"] for r in store.query(
        "ledger", where={"source": social_rows.SOURCE}, order="id")]
    assert rows_written
    for row in rows_written:
        #: Would raise TypeError if a candidate had been copied into one.
        json.dumps(row)
        assert "candidate" not in row


def test_THE_MOMENT_ROWS_KEY_SET_IS_UNCHANGED_BY_THE_CANDIDATE_KEY(store):
    """`_load` refuses a moment row that carries more, so this is load-bearing."""
    _scene(store)
    decision, task, _moment = _agenda_decision(store)
    assert "candidate" in decision
    #: The decisions ride on `tick`'s RETURN and never on the row it stored.
    stored = store.get("state", social_rows.MOMENT_STATE)
    if stored is not None:
        assert "decisions" not in (stored.get("json") or {})
        assert "candidate" not in (stored.get("json") or {})
    assert task is not None


# ------------------------------------------------------------- the small maps


@pytest.mark.parametrize(("said", "expected"), [
    ({"admitted": True, "reason": ""}, decide_mod.LIVE_SPOKE),
    ({"admitted": False, "reason": "stay_silent"}, decide_mod.LIVE_STAY_SILENT),
    ({"admitted": True, "reason": "instead"}, decide_mod.LIVE_LOWER_RUNG),
    ({"admitted": True, "reason": "capped"}, decide_mod.LIVE_ABORTED),
    ({"admitted": False, "reason": ""}, decide_mod.LIVE_ABORTED),
    ({}, decide_mod.LIVE_ABORTED),
])
def test_live_answer_for_PUTS_EVERY_WORDS_OUTCOME_IN_ONE_OF_FOUR_BUCKETS(
        said, expected):
    assert decide_mod.live_answer_for(said) == expected
    assert expected in decide_mod.LIVE_ANSWERS


def test_THE_TWO_NEW_REFUSALS_ARE_DECLARED_AND_ARE_NOT_THE_GATES_WORDS():
    """A census joins one vocabulary, so a new refusal is declared, not invented."""
    assert perform_mod.REFUSAL_WORTH_HOLD in perform_mod.REFUSALS
    assert perform_mod.REFUSAL_WORTH_DROP in perform_mod.REFUSALS
    assert len(set(perform_mod.REFUSALS)) == len(perform_mod.REFUSALS)
    #: They are not any of the gate's own reasons, which pass through unchanged.
    assert "cost" not in perform_mod.REFUSALS
