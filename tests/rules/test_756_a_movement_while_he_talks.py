"""BRIEF 756: a movement while he talks (the follower design's F3, 3.6).

The slim pass names one wordless act on a stable partial of his speech;
`brain.social.react.Reactor` puts it to the one decider at a wordless rung
and performs it at once. F3's row: `none` yields no act; a second act in one
utterance prices above the first; no audio is played while he speaks. And:
an act named on a partial at 2 s of a 6 s utterance is performed before he
finishes; his looking away raises the price.

Every instant is derived from a row this file seeds; no date literal.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.social import bid as bid_mod
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from mind.common import append_ledger, epoch

from .test_452_the_room_gets_a_wordless_answer import _Hub, _Relay

WHO = "id:Ryan"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-756.db") as handle:
        yield handle


def _seeded_now(store) -> float:
    append_ledger(store, "route", {"event": "bench.756.seed"}, writer="test")
    got = store.query("ledger", order="id desc", limit=1)
    ts = epoch(got[0].get("ts"))
    assert ts is not None
    return float(ts)


def _bench(store):
    from brain.social import react

    onset = _seeded_now(store)
    box = [onset]
    moment = moment_mod.Moment(store, relay=_Relay(), clock=lambda: box[0],
                               wall=lambda: box[0])
    gate = moment_mod.Gate(store, moment, clock=lambda: box[0], wall=lambda: box[0],
                           rng=None)
    hub = _Hub()
    relay = _Relay()
    ans = bid_mod.Answerer(store, moment, hub=hub, relay=relay, session_id="reachy",
                           clock=lambda: box[0], wall=lambda: box[0])
    task = moment_mod.MomentTask(store, moment, answerer=ans, gate=gate,
                                 clock=lambda: box[0])
    reactor = react.Reactor(task, ans, present=lambda: [WHO])
    return reactor, gate, hub, relay, box, onset


def _act(act: str, at: float, *, emotion: str = "curious", uid: str = "u1") -> dict[str, Any]:
    return {"act": act, "emotion": emotion, "at_partial_s": at, "utterance_id": uid}


def _acts(store) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE},
                                           order="id")
            if (r.get("json") or {}).get("event") == rows.ACT]


def test_none_yields_no_act(store):
    reactor, gate, hub, relay, _box, _ = _bench(store)
    seen: list[Any] = []
    real = gate.decide
    gate.decide = lambda c, **kw: seen.append(c) or real(c, **kw)
    got = reactor.act(_act("none", 2.0, emotion=""), who=WHO)
    assert (got["act"], got["why"]) == (False, "none")
    assert seen == [] and hub.frames == [] and relay.policies == [] and _acts(store) == []


def test_an_invalid_act_is_refused_and_moves_nothing(store):
    reactor, _gate, hub, relay, _box, _ = _bench(store)
    for bad in ({"act": "laugh", "emotion": "", "at_partial_s": 1.0, "utterance_id": "u"},
                _act("tilt", -1.0), _act("tilt", 1.0, emotion="surprised"),
                _act("tilt", 1.0, uid=""), "tilt", None):
        assert reactor.act(bad, who=WHO)["why"] == "invalid", bad
    assert hub.frames == [] and relay.policies == []


def test_an_act_on_a_partial_at_2s_of_a_6s_utterance_is_performed_before_he_finishes(store):
    """WHAT REDS THIS (pre-756): nothing performed an act named on a partial;
    a wordless act was only offered at a pause after his speech."""
    reactor, _gate, hub, relay, box, onset = _bench(store)
    utterance_end = onset + 6.0
    box[0] = onset + 2.0
    got = reactor.act(_act("look", 2.0), who=WHO)
    assert got["act"] is True, got
    assert got["rung"] == rows.RUNG_GLANCE and relay.policies, got
    #: Performed on the call, at the partial's instant, not at his pause.
    act = _acts(store)[-1]
    assert epoch(act["ts"]) == pytest.approx(onset + 2.0, abs=0.01)
    assert epoch(act["ts"]) < utterance_end
    box[0] = onset + 3.0
    tilt = reactor.act(_act("tilt", 3.0), who=WHO)
    assert tilt["rung"] == rows.RUNG_EMOTION
    if tilt["act"]:
        frame = [f for f in hub.frames if f.get("type") == "emotion"][-1]
        assert frame["tag"] == "curious"


def test_a_second_act_in_the_utterance_prices_above_the_first(store):
    reactor, _gate, _hub, _relay, box, onset = _bench(store)
    box[0] = onset + 1.0
    first = reactor.act(_act("tilt", 1.0), who=WHO)
    assert first["act"] is True, first
    box[0] = onset + 2.5
    second = reactor.act(_act("antenna", 2.5, emotion="happy"), who=WHO)
    assert second["floor"] > first["floor"], (first, second)
    assert second["react_term"] > first["react_term"] == 0.0
    #: A new utterance starts its count again.
    box[0] = onset + 30.0
    third = reactor.act(_act("tilt", 0.5, uid="u2"), who=WHO)
    assert third["react_term"] == 0.0


def test_his_looking_away_raises_the_price(store):
    reactor, gate, _hub, _relay, _box, _ = _bench(store)
    from brain.social import react

    facing = gate.price(react.candidate(react.parse(_act("tilt", 1.0)), who=WHO,
                                        prior_acts=0, looking_away=False),
                        episode="react:u1", present=[WHO])
    away = gate.price(react.candidate(react.parse(_act("tilt", 1.0)), who=WHO,
                                      prior_acts=0, looking_away=True),
                      episode="react:u1", present=[WHO])
    assert away["floor"] > facing["floor"]
    assert away["react_term"] == pytest.approx(moment_mod.REACT_AWAY_W)


def test_no_audio_is_played_while_he_speaks(store):
    """No rung that carries a sound is reachable, and no frame sent is one."""
    from brain.social import react

    assert react.REACT_RUNGS <= {rows.RUNG_GLANCE, rows.RUNG_EMOTION}
    assert rows.RUNG_COMPOSED not in react.REACT_RUNGS
    assert react.REACT_SOURCE == moment_mod.REACT_SOURCE
    reactor, _gate, hub, _relay, box, onset = _bench(store)
    for i, name in enumerate(("look", "tilt", "antenna", "tilt")):
        box[0] = onset + 1.0 + i * 0.7
        reactor.act(_act(name, 1.0 + i * 0.7), who=WHO)
    kinds = {f.get("type") for f in hub.frames}
    assert "sfx" not in kinds and not any("audio" in str(k) for k in kinds), kinds
    assert all(a.get("render") is None for a in _acts(store))


def test_his_turn_damper_does_not_hold_an_act_on_his_own_turn(store):
    """A turn of his committed a moment ago damps what the robot STARTS; an act
    on his words is his turn still going."""
    from brain.social import react

    _reactor, gate, _hub, _relay, _box, _ = _bench(store)
    store.append("turns", {"session_id": "reachy", "role": "user", "source": "voice",
                           "text": "so I was saying"}, writer="test")
    got = gate.price(react.candidate(react.parse(_act("tilt", 1.0)), who=WHO,
                                     prior_acts=0, looking_away=False),
                     episode="react:u1", present=[WHO])
    assert got["damper_why"] != "his_turn", got


def test_a_slim_pass_act_reaches_social_react_through_the_one_decider(store):
    """WHAT REDS THIS (the combined tree before the wiring): 751's slim pass
    handed its act to `LateContext.reacted`, which nothing set, so no act
    named on a partial ever reached `social.react` or the one decider."""
    import asyncio
    import inspect

    from brain.app import Brain
    from brain.social import react
    from brain.turn import late_context as lc

    sink_of = getattr(react, "late_sink", None)
    assert sink_of is not None, "no late_sink: the slim pass's act reaches no performer"
    reactor, gate, _hub, _relay, box, onset = _bench(store)
    box[0] = onset + 2.0
    decided: list[Any] = []
    real = gate.decide
    gate.decide = lambda c, **kw: decided.append(c) or real(c, **kw)
    store.set("state", rows.SCENE_STATE,
              {"json": {"people": [{"who": WHO, "attentive": True}]}},
              writer="brain.social.scene")

    class _Gateway:
        async def complete_json(self, req: Any) -> dict[str, Any]:
            return {"web_query": "", "memory_query": "",
                    "react": {"act": "tilt", "emotion": "curious"}}

    async def _tools(name: str, arguments_json: str) -> Any:
        return {"ok": True, "hits": []}

    async def run() -> None:
        late = lc.LateContext(_Gateway())
        late.reacted = sink_of(reactor, lambda: store.get("state", rows.SCENE_STATE)["json"])
        late.partial("bench-756", "and then the dog ran off with it,", execute=_tools)
        for _ in range(8):
            await asyncio.sleep(0)
        #: The act is performed through `perform` on its own task (the one
        #: funnel), so the bench waits for it to be done.
        await asyncio.gather(*reactor.pending)

    asyncio.run(run())
    (cand,) = decided
    assert cand.source == react.REACT_SOURCE and cand.lowest_rung == rows.RUNG_EMOTION
    assert cand.meta["emotion"] == "curious" and cand.meta["utterance_id"] == "bench-756:1"
    assert cand.meta["at_partial_s"] >= 0.0 and cand.meta[react.META_AWAY] is False
    assert len(_acts(store)) == 1
    #: And the brain wires it, onto the one gate and answerer it built.
    wire = getattr(Brain, "_wire_late_react", None)
    assert wire is not None and "late_sink(" in inspect.getsource(wire)
    assert "_wire_late_react(" in inspect.getsource(Brain)


def test_a_reaction_to_his_own_words_is_listening_not_interrupting(store):
    """Planning's ruling: AVAILABILITY_FOCUSED prices interrupting him; a
    wordless act on his own turn while he speaks is listening and takes 1.0.
    WHAT REDS THIS (pre-ruling): in the high focus band the glance paid 3.0
    and was refused `cost`. The same act with another origin, or a 756
    candidate at rung 4, still pays 3.0."""
    import dataclasses

    from brain.social import react

    reactor, gate, _hub, _relay, box, onset = _bench(store)
    task = reactor._task
    moment = task._moment
    moment.focus_of = lambda who, now=None: 1.0
    assert moment_mod.band(moment.focus_of(WHO)) == rows.FOCUS_BAND_HIGH
    look = react.candidate(react.parse(_act("look", 2.0)), who=WHO, prior_acts=0,
                           looking_away=False)
    assert task._penalty_for(look) == rows.AVAILABILITY_IDLE
    other = dataclasses.replace(look, source=moment_mod.WORDLESS_SOURCE)
    assert task._penalty_for(other) == rows.AVAILABILITY_FOCUSED
    spoken = dataclasses.replace(look, lowest_rung=rows.RUNG_WORDS)
    assert task._penalty_for(spoken) == rows.AVAILABILITY_FOCUSED
    #: It clears at 1.0, through the one decider, in the high band.
    box[0] = onset + 2.0
    got = reactor.act(_act("look", 2.0), who=WHO)
    assert got["act"] is True and got.get("penalty", 1.0) == rows.AVAILABILITY_IDLE, got
    #: The other origin at the same value pays 3.0 and is refused on it.
    refused = task.decide_reaction(other, episode="react:other", present=[WHO], who=WHO)
    assert refused.get("penalty") == rows.AVAILABILITY_FOCUSED, refused
    assert refused["act"] is False and refused.get("why") == "cost", refused
