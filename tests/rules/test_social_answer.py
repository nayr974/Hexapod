"""TASK 135 PART A, plan C2: answering a person's bid at rung 0 or 1.

**THE OPENINGS ARE BUILT BY CALLING B1's WRITER** (`scene.opening_row`), not
hand-written, so the kinds, the keys and the habituation are the ones the scene
really publishes. C2 fires on those rows and never on `person.attentive_flip`
(deviation 3): the flip is ~100 an hour with a p25 dwell of 6.6 s (results 130
s1), and the hold that makes an opening worth answering lives upstream in 131.
"""

from __future__ import annotations

import pytest
from brain.social import bid as bid_mod
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store

BASE_WALL = 1_760_000_000.0


#: TASK 171: the double is GONE and this is the REAL `RestScalar`, sunk to a
#: depth (`tests/conftest.py`, `rest_scalar_at`). Eleven files carried a
#: `class _Rest` with a bare `depth`; `RestScalar.asleep` arrived in 171, no
#: double had it, and three tests named for refusing an act while resting
#: went green over a `Moment` that read `asleep` as False.
def _Rest(depth: float = 0.0):  # noqa: N802 - the double's name, kept so the
    #: call sites do not all move in the same commit as the behaviour change.
    from tests.conftest import rest_scalar_at

    return rest_scalar_at(depth)


class _Relay:
    def __init__(self) -> None:
        self.policies: list = []

    def set_policy(self, policy, *, now=None) -> bool:
        self.policies.append(policy)
        return True


class _Hub:
    """`broadcast_robot` -> (queued, dropped). `clients=0` is a robot nobody is
    listening to, which is the case `delivered` exists to tell apart."""

    def __init__(self, clients: int = 1) -> None:
        self.clients = clients
        self.frames: list = []

    def broadcast_robot(self, session_id, frame):
        self.frames.append(frame)
        return (self.clients, 0)

    def robot_clients(self, session_id):
        return ["c"] * self.clients


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def build(store, *, clock, clients: int = 1, rest=None):
    hub = _Hub(clients)
    relay = _Relay()
    m = moment_mod.Moment(store, relay=relay, rest=rest, clock=clock,
                          wall=lambda: BASE_WALL + clock() - 1000.0)
    answerer = bid_mod.Answerer(store, m, hub=hub, relay=relay,
                                session_id="reachy", clock=clock,
                                wall=lambda: BASE_WALL + clock() - 1000.0)
    return m, answerer, hub, relay


def opening(kind: str, *, who: str | None = "id:Ryan", ts: str | None = None):
    """A real `social.opening`, from B1's own builder."""
    return scene_mod.opening_row(
        kind=kind, strength=1.0, detector="test", window_s=5.0, who=who,
        ts=ts or "2026-10-02T14:00:00.000Z")


# --------------------------------------------------------- the two bids


def test_a_held_look_is_answered_with_a_GLANCE_at_rung_0(store):
    now = [1000.0]
    m, answerer, hub, relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    row = answerer.answer(opening(rows.OPENING_ATTENTIVE))
    assert row is not None
    assert row["rung"] == rows.RUNG_GLANCE and row["kind"] == rows.ACT_GLANCE
    assert row["delivered"] is True
    assert set(row) == rows.ACT_KEYS
    assert any(p.__class__.__name__ == "Glance" for p in relay.policies)


def test_an_episode_of_two_seconds_earns_RUNG_1_and_the_curious_frame(store):
    """Design 3.4: "antennas at rung 1 if the episode lasts >= 2 s"."""
    now = [1000.0]
    m, answerer, hub, relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    row = answerer.answer(opening(rows.OPENING_ATTENTIVE), episode_s=2.0)
    assert row["rung"] == rows.RUNG_EMOTION and row["kind"] == rows.ACT_EMOTION
    assert hub.frames[-1]["type"] == "emotion"
    assert hub.frames[-1]["tag"] == bid_mod.RUNG1_TAG
    assert hub.frames[-1]["intensity"] == pytest.approx(bid_mod.RUNG1_INTENSITY)


def test_an_episode_length_of_NONE_is_not_a_short_one(store):
    """`None` is "the opening row did not say", so it declines rung 1 rather than
    guessing short -- the null-is-not-zero rule in C2's field."""
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    row = answerer.answer(opening(rows.OPENING_ATTENTIVE), episode_s=None)
    assert row["rung"] == rows.RUNG_GLANCE


def test_a_glance_is_SKIPPED_when_the_head_is_already_following(store):
    """"if the policy is not already `follow`, a `glance`" -- a glance at someone
    the head is already on is a no-op nobody can see, and an act row for it would
    put undeliverable acts in the census."""
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.note("id:Ryan", rows.FOCUS_RAISED_ADDRESSED)
    m.tick(present=["id:Ryan"])
    assert m.describe()["policy"] == "follow"
    assert answerer.answer(opening(rows.OPENING_ATTENTIVE)) is None
    assert answerer.declined == 1


def test_the_rooms_talk_is_answered_once_and_the_HABITUATION_IS_UPSTREAM(store):
    """Three ambient rows in five minutes -> ONE glance, and the reason is that
    B1's `AmbientGateWindow` already suppressed the other two before they became
    openings. C2 answering every opening it is given is correct BECAUSE the
    scene decides how often the room's talk is worth a look -- one place, not two.
    """
    window = scene_mod.AmbientGateWindow()
    admitted = [window.admit(t) for t in (0.0, 60.0, 120.0)]
    assert admitted == [True, False, False], "B1's habituation moved"

    now = [1000.0]
    m, answerer, _hub, relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    answered = 0
    for admit in admitted:
        if admit:                                   # only an admitted gate is a row
            answered += answerer.answer(opening(rows.OPENING_AMBIENT_GATE)) is not None
    assert answered == 1


# ------------------------------------------------- the refusals, each its own


def test_no_act_while_the_robot_is_SPEAKING(store):
    now = [1000.0]
    m, answerer, hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    assert answerer.answer(opening(rows.OPENING_ATTENTIVE), speaking=True) is None
    assert hub.frames == []
    assert answerer.acts == 0


def test_no_act_while_RESTING_and_it_is_read_from_the_scalar(store):
    """The same in-process scalar C1 reads, never the `body.rest` row."""
    now = [1000.0]
    rest = _Rest(1.0)
    m, answerer, hub, _relay = build(store, clock=lambda: now[0], rest=rest)
    m.tick(present=["id:Ryan"])
    assert answerer.answer(opening(rows.OPENING_ATTENTIVE)) is None
    #: TASK 171: `depth` is a property on the real scalar; `w` is what moves.
    from tests.conftest import rest_sink_to

    rest_sink_to(rest, 0.0)
    #: BRIEF 459: `quiet` is LATCHED, so W moving back up is not enough --
    #: the doors reopen only on a wake.
    assert answerer.answer(opening(rows.OPENING_ATTENTIVE)) is None
    rest.wake("voice")
    assert answerer.answer(opening(rows.OPENING_ATTENTIVE)) is not None


def test_a_second_look_inside_the_cooldown_is_not_answered_again(store):
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    assert answerer.answer(opening(rows.OPENING_ATTENTIVE)) is not None
    assert answerer.answer(opening(rows.OPENING_ATTENTIVE)) is None, "no refractory"
    now[0] += rows.ACT_COOLDOWN_S + 1.0
    assert answerer.answer(opening(rows.OPENING_ATTENTIVE)) is not None


@pytest.mark.parametrize("kind", ["departure", "social.opening", ""])
def test_a_kind_C2_does_not_answer_is_IGNORED_rather_than_answered(store, kind):
    """The vocabulary is closed, so a later task's new opening kind is declined
    rather than answered as if it were a look. `activity_change` left this list
    at BRIEF 452: the room changing is answered wordlessly now (a glance, or the
    antennas when it is one named person's), in
    `test_452_the_room_gets_a_wordless_answer.py`."""
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    assert answerer.answer({"event": rows.OPENING, "kind": kind,
                            "who": "id:Ryan"}) is None


# ------------------------------------------- delivery, and outcomes on LEVEL


def test_an_act_with_NO_ROBOT_CLIENT_is_undelivered_and_gets_no_outcome(store):
    """The plan's own test. A robot with no client takes every decision and
    reaches nobody; an outcome scored on that would be scoring the brain's own
    intention. The act row is still written -- the decision happened, and the row
    says it reached nothing."""
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0], clients=0)
    m.tick(present=["id:Ryan"])
    row = answerer.answer(opening(rows.OPENING_ATTENTIVE), episode_s=3.0)
    assert row is not None and row["delivered"] is False and row["clients"] == 0
    now[0] += rows.OUTCOME_WINDOW_S + 1.0
    assert answerer.score(attentive={"id:Ryan": True}) == []
    assert answerer.outcomes == 0


def test_an_outcome_on_a_HELD_gaze_reads_positive_on_the_LEVEL(store):
    """On the LEVEL and not the edge: a held gaze reads positive for as long as it
    is held. The mutant the plan names scores the edge, which misses the
    behaviour entirely -- so the reading is taken at the window's close from the
    roster's CURRENT attentiveness, not from anything remembered at the act."""
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    answerer.answer(opening(rows.OPENING_ATTENTIVE), episode_s=3.0)
    assert answerer.score(attentive={"id:Ryan": True}) == [], "scored before the window"
    now[0] += rows.OUTCOME_WINDOW_S + 0.1
    written = answerer.score(attentive={"id:Ryan": True})
    assert len(written) == 1
    row = written[0]
    assert row["verdict"] == rows.OUTCOME_POSITIVE
    assert row["posterior"] == rows.POSTERIOR_ANSWERED
    assert set(row) == rows.OUTCOME_KEYS


def test_a_person_who_LOOKED_AWAY_reads_negative_and_an_ABSENT_one_neutral(store):
    """An absent reading is not evidence the act failed: scoring it negative would
    teach the posterior that answering drives people away."""
    assert bid_mod.verdict_for(attentive_after=False) == rows.OUTCOME_NEGATIVE
    assert bid_mod.verdict_for(attentive_after=None) == rows.OUTCOME_NEUTRAL

    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    answerer.answer(opening(rows.OPENING_ATTENTIVE), episode_s=3.0)
    now[0] += rows.OUTCOME_WINDOW_S + 0.1
    assert answerer.score(attentive={})[0]["verdict"] == rows.OUTCOME_NEUTRAL


def test_the_outcome_goes_to_the_ANSWERED_posterior_and_never_a_pooled_one(store):
    """Design 3.4 and HRI 8: the same glance answering a look and starting an
    interaction are different evidence about different questions, and one
    posterior over both would learn neither."""
    assert rows.POSTERIOR_ANSWERED == "answered"
    with pytest.raises(ValueError):
        bid_mod.outcome_row(ts="t", act="a", kind=rows.ACT_GLANCE, rung=0,
                            who=None, verdict="good", level=None, window_s=4.0,
                            posterior=rows.POSTERIOR_ANSWERED,
                            window_from=rows.OUTCOME_FROM_ACT,
                            verdict_by=rows.OUTCOME_BY_LEVEL)
    #: TASK 141 commit 2 made the posterior a required PARAMETER (it was the
    #: literal ANSWERED on every row, so the initiated posterior could not have
    #: had one). A bad kind is refused like a bad verdict, and there is no default.
    with pytest.raises(ValueError):
        bid_mod.outcome_row(ts="t", act="a", kind=rows.ACT_GLANCE, rung=0,
                            who=None, verdict=rows.OUTCOME_POSITIVE, level=None,
                            window_s=4.0, posterior="pooled",
                            window_from=rows.OUTCOME_FROM_ACT,
                            verdict_by=rows.OUTCOME_BY_LEVEL)
    with pytest.raises(TypeError):
        bid_mod.outcome_row(ts="t", act="a", kind=rows.ACT_GLANCE, rung=0,
                            who=None, verdict=rows.OUTCOME_POSITIVE, level=None,
                            window_s=4.0)


def test_every_act_and_outcome_row_lands_under_the_social_source(store):
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    answerer.answer(opening(rows.OPENING_ATTENTIVE), episode_s=3.0)
    now[0] += rows.OUTCOME_WINDOW_S + 0.1
    answerer.score(attentive={"id:Ryan": True})
    found = store.query("ledger", where={"source": rows.SOURCE},
                        order="id asc", limit=20)
    events = [r["json"]["event"] for r in found]
    assert rows.ACT in events and rows.OUTCOME in events
    #: NO WORDS ON EITHER ROW, and no name beyond the roster key `room_now`
    #: already publishes.
    for stored in found:
        assert set(stored["json"]) in (rows.ACT_KEYS, rows.OUTCOME_KEYS,
                                       rows.OPENNESS_ROW_KEYS, rows.FOCUS_ROW_KEYS)


# ================================================================= TASK 136 D3
#
# Rungs 2 and 3: composition per rung BY FRAME TYPE AND FIELD, which is D3's own
# test list. The composition is asserted through `compose` (no hub needed, so the
# decision is testable without the transport) and then through the real send, so
# the two cannot drift.


@pytest.mark.parametrize(("rung", "expected_parts"), [
    (rows.RUNG_GLANCE, ["glance"]),
    (rows.RUNG_EMOTION, ["emotion"]),
    (rows.RUNG_COMPOSED, ["glance", "emotion", "sfx"]),
])
def test_each_rungs_COMPOSITION_is_what_the_plan_says(rung, expected_parts):
    parts, _render = bid_mod.compose(rung)
    assert parts == expected_parts


def test_rung_2_carries_its_TICK_AS_A_STANDIN_and_the_row_says_so(store):
    """`face_lock` is a camera fact on the Pi and the bank D3 asks for does not
    exist, so the row carries `render: standin_tick`. A borrowed sound passing for
    the designed one is the thing this label refuses -- the same discipline as
    task 119's `speakable_now`, where a guess about upstream reached a test."""
    now = [1000.0]
    m, answerer, hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    row = answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan", why="curiosity")
    assert row["kind"] == rows.ACT_COMPOSED and row["rung"] == 2
    assert row["parts"] == ["glance", "emotion", "sfx"]
    assert row["render"] == rows.RENDER_STANDIN_TICK
    assert set(row) == rows.ACT_KEYS
    kinds = [f["type"] for f in hub.frames]
    assert "emotion" in kinds and "sfx" in kinds
    emotion = next(f for f in hub.frames if f["type"] == "emotion")
    assert emotion["intensity"] == pytest.approx(rows.RUNG2_INTENSITY)


def test_BEEPS_OFF_suppresses_the_tick_and_nothing_else(store):
    """Contract 4.7 at the play site. The gate silences the SOUND; it does not
    cancel the act, so a rung 2 with beeps off is still a glance and an emotion --
    and the row carries two parts rather than three, which is how a reader tells
    a suppressed tick from a missing one."""
    now = [1000.0]
    m, answerer, hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    row = answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan",
                            why="curiosity", beeps=False)
    assert row["parts"] == ["glance", "emotion"]
    assert row["render"] is None, "a stand-in was labelled on an act with no tick"
    assert [f["type"] for f in hub.frames].count("sfx") == 0
    assert row["delivered"] is True


@pytest.mark.parametrize(("valence", "tag"), [
    (0.8, "happy"), (0.3, "happy"), (-0.8, "sad"), (-0.3, "sad"),
    (0.1, None), (0.0, None), (-0.2, None),
])
def test_rung_3s_tag_is_chosen_BY_VALENCE_and_near_zero_says_nothing(valence, tag):
    """"an emotion <= 0.4 by valence". A valence near zero returns NOTHING rather
    than a neutral tag: rung 3 exists to express something, and "nothing in
    particular" is better said by staying still than by a tag chosen to fill the
    slot."""
    assert bid_mod.valence_tag(valence) == tag


def test_rung_3_NEVER_uses_surprised_however_the_valence_reads():
    """A surprise is a reflex the body already owns (`SurprisedImpulseVoice`), and
    an INITIATION that looks like a startle reads as the robot being alarmed by
    its own idea."""
    tags = {bid_mod.valence_tag(v / 10.0) for v in range(-10, 11)}
    assert rows.RUNG3_FORBIDDEN_TAG not in tags


def test_rung_3_is_capped_at_0_4_whatever_the_valence(store):
    now = [1000.0]
    m, answerer, hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    answerer.initiate(rung=rows.RUNG_VALENCE, who="id:Ryan", why="mood",
                      valence=1.0)
    emotion = next(f for f in hub.frames if f["type"] == "emotion")
    assert emotion["intensity"] <= rows.RUNG3_MAX_INTENSITY
    assert emotion["tag"] == "happy"


def test_a_rung_3_WHILE_SPEAKING_is_refused(store):
    """D3's own test. On top of the robot's own voice an unaccompanied expression
    reads as a twitch rather than a feeling."""
    now = [1000.0]
    m, answerer, hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    assert answerer.initiate(rung=rows.RUNG_VALENCE, who="id:Ryan", why="mood",
                             valence=0.8, speaking=True) is None
    assert hub.frames == []


def test_an_initiation_at_REST_is_refused_at_every_rung(store):
    """The gain clamps to <= 0 while rest depth > 0 (RYAN-DECISIONS 26.2 and 33),
    and this is the same refusal at the act's own door: a resting robot initiates
    nothing, whatever a gate upstream computed."""
    now = [1000.0]
    m, answerer, hub, _relay = build(store, clock=lambda: now[0], rest=_Rest(1.0))
    m.tick(present=["id:Ryan"])
    for rung in (rows.RUNG_COMPOSED, rows.RUNG_VALENCE):
        assert answerer.initiate(rung=rung, who="id:Ryan", why="x",
                                 valence=0.8) is None
    assert hub.frames == []


def test_a_rung_3_with_nothing_to_say_writes_NO_ROW(store):
    """No parts, no act: a row for an act that sent nothing would put a decision
    nobody could perceive into the census the acceptance reads."""
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    assert answerer.initiate(rung=rows.RUNG_VALENCE, who="id:Ryan", why="mood",
                             valence=0.0) is None
    found = store.query("ledger", where={"source": rows.SOURCE},
                        order="id desc", limit=5)
    assert [r for r in found if r["json"]["event"] == rows.ACT] == []


def test_the_answering_rungs_carry_parts_and_no_render(store):
    """Rungs 0 and 1 gained the two fields in 136 and must read `[]`/None rather
    than absent, because a field that appears later is a parser surprise."""
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    row = answerer.answer(opening(rows.OPENING_ATTENTIVE))
    assert row["parts"] == ["glance"] and row["render"] is None


def test_the_ACT_ROWS_KEY_SET_is_DECLARED_and_the_writer_matches_it():
    """TASK 138 E3.1. Every other row in `rows.py` has a declared key set and the act
    row did not -- found when a test named `ACT_ROW_KEYS` and it was not there.

    It matters more now than it did: `social/perform.py` writes an act row for a
    REMARK that `bid` did not compose, so two writers produce this shape. The declared
    set is what stops them drifting, and this holds it equal to the WRITER's own output
    rather than to a list typed twice.
    """
    row = bid_mod.act_row(ts="2026-10-03T07:00:00.000Z", kind=rows.ACT_GLANCE, rung=0,
                          who="id:Ryan", why="x", opening="op1", delivered=True,
                          clients=1, openness="available", f=0.5)
    assert set(row) == rows.ACT_KEYS
