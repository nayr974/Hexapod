"""Counterfactual replay: the cursor, the signature, the arm and the residue.

`docs/rules/mind-faculties.md` s10.2 (`replay.py`, `inner_voice.py:752-806`).
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import read_state, write_state

from mind import mood as mood_engine
from mind import replay

TZ = ZoneInfo("America/Vancouver")
NOW = _dt.datetime(2026, 9, 7, 12, 0, tzinfo=TZ).timestamp()


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def turn(store, role, text, *, seq=1, session="reachy"):
    return store.append(
        "turns",
        {"session_id": session, "turn_seq": seq, "role": role, "text": text},
        writer="test",
    )


def exchange(store, said="can you find my keys", answered="I looked on the table"):
    turn(store, "user", said, seq=1)
    return turn(store, "assistant", answered, seq=2)


def reply(better="I could have asked which room", felt=0.0):
    return {"better_way": better, "felt": felt}


# --------------------------------------------------------------- constants


def test_constants_carry_verbatim():
    """s10's table and s10.2: 600 s, offset 150 s, Jaccard 0.40, arm at two
    sightings, prune at 30 days, residue gain 0.15 over a 0.05 floor."""
    assert replay.REFRACTORY_S == 600.0
    assert replay.OFFSET_S == 150.0
    assert replay.MATCH_AT == 0.40
    assert replay.ARM_AT_SEEN == 2
    assert replay.PRUNE_AFTER_S == 30 * 86400.0
    assert (replay.RESIDUE_GAIN, replay.RESIDUE_FLOOR) == (0.15, 0.05)
    assert replay.BETTER_WAY_CHARS == 200
    assert (replay.TIER, replay.PRIORITY) == ("b", 1)


def test_the_knob_default_is_on_since_332():
    """**FLIPPED BY BRIEF 332, 2026-10-30, under Ryan's decision 83.** This
    function read `assert replay.ENABLED_DEFAULT is False` and its docstring
    read "Unlike loom, reverie and preoccupation, arch.md s3.9 does NOT record
    replay as having earned a voice path, so the live value the rules record is
    `iv_counterfactual_replay`'s code default: off."

    The reading was right; the authority over it was not. "There should be no
    hard gate on inner life ... only triggers and pressure" (decision 83), and
    a default inherited from a 2026-06-30 RRRobot flag with no decision behind
    it kept this faculty at 0 passes for 53 days. The way back is the knob, in
    allowlist form, and `tests/rules/test_332_the_two_built_off_faculties_run.py`
    is where the flip is driven end to end before it is trusted."""
    assert replay.ENABLED_DEFAULT is True


# ----------------------------------------------------------------- cursor


def test_the_pass_takes_the_latest_reply_and_the_turn_before_it(store):
    """`replay.py:79-89`, `inner_voice.py:752-785`."""
    exchange(store)
    pass_ = replay.prepare(store, NOW)
    assert "can you find my keys" in pass_.user
    assert "I looked on the table" in pass_.user


def test_a_batch_ending_on_an_unreplied_user_turn_is_left(store):
    """"leaves the cursor if the batch ends on an unreplied user turn"."""
    turn(store, "user", "are you there", seq=1)
    assert replay.prepare(store, NOW) is None


def test_the_cursor_advances_only_after_a_judgment(store):
    """"advances after a judgment" -- a model failure must leave the same
    exchange to be judged next pass."""
    last = exchange(store)
    pass_ = replay.prepare(store, NOW)
    replay.apply(store, NOW, None, pass_)
    assert replay.load(store)["cursor"] == 0
    replay.apply(store, NOW, reply(), pass_)
    assert replay.load(store)["cursor"] == last
    assert replay.prepare(store, NOW) is None, "the same exchange is not replayed twice"


def test_another_session_is_not_replayed(store):
    """The cursor is over the voice session `reachy` (`replay.py:79-89`)."""
    turn(store, "user", "hello", seq=1, session="reachy-iv")
    turn(store, "assistant", "hi", seq=2, session="reachy-iv")
    assert replay.prepare(store, NOW) is None


# -------------------------------------------------------------- the prior


MATCH_CASES = [
    ("an identical signature matches", ("alpha", "bravo", "charlie"), True),
    ("two of three shared is 0.5 and matches", ("alpha", "bravo", "delta"), True),
    ("one of five shared is under 0.40 and does not",
     ("alpha", "delta", "echo", "foxtrot", "golf"), False),
    ("nothing shared does not", ("delta", "echo"), False),
]


@pytest.mark.parametrize("name,sig,expected", MATCH_CASES, ids=[c[0] for c in MATCH_CASES])
def test_match_at_040(name, sig, expected):
    """`replay.py:33,101-107`: Jaccard >= 0.40."""
    priors = [{"id": "p1", "sig": ["alpha", "bravo", "charlie"], "seen": 1}]
    assert (replay.match(priors, sig) is not None) is expected


def test_a_tie_goes_to_the_most_seen_prior():
    """`replay.py:101-107`: "ties to the most-seen prior"."""
    priors = [
        {"id": "quiet", "sig": ["alpha", "bravo"], "seen": 1},
        {"id": "loud", "sig": ["alpha", "bravo"], "seen": 7},
    ]
    assert replay.match(priors, ("alpha", "bravo"))["id"] == "loud"


def test_a_new_shape_makes_a_prior_and_a_repeat_arms_it(store):
    """`replay.py:91-141`: a match increments `seen`; at two the prior is
    armed -- "anti one-off-glib" -- and never actuates."""
    exchange(store)
    pass_ = replay.prepare(store, NOW)
    first = replay.apply(store, NOW, reply(), pass_)
    assert (first["outcome"], first["seen"], first["armed"]) == ("new", 1, False)

    turn(store, "user", "can you find my keys again", seq=3)
    turn(store, "assistant", "I looked on the table again", seq=4)
    second = replay.apply(store, NOW + 600, reply(), replay.prepare(store, NOW + 600))
    assert (second["outcome"], second["seen"], second["armed"]) == ("seen again", 2, True)
    assert replay.load(store)["priors"][0]["armed"] is True


def test_the_arm_is_banked_and_never_becomes_a_curiosity(store):
    """s10.2: "banked, logged, never actuates" -- replay is the one faculty
    with no arm prefix in `curiosity.py`'s reflective budget."""
    from mind import residents

    exchange(store)
    replay.apply(store, NOW, reply(), replay.prepare(store, NOW))
    assert residents.read_curiosities(store) == []
    assert "replay-" not in "".join(residents.ARM_PREFIXES)


PRUNE_CASES = [
    ("a one-off older than 30 days goes", {"seen": 1, "armed": False}, 31, False),
    ("a one-off inside 30 days stays", {"seen": 1, "armed": False}, 29, True),
    ("an armed prior stays forever", {"seen": 1, "armed": True}, 400, True),
    ("a twice-seen prior stays forever", {"seen": 2, "armed": False}, 400, True),
]


@pytest.mark.parametrize(
    "name,prior,days,kept", PRUNE_CASES, ids=[c[0] for c in PRUNE_CASES]
)
def test_prune(name, prior, days, kept):
    """`replay.py:31,149-160`: "drop priors older than 30 days unless armed or
    seen >= 2"."""
    rows = [{"id": "p", "last_seen": NOW, **prior}]
    assert bool(replay.prune(rows, NOW + days * 86400.0)) is kept


# ------------------------------------------------------------- the residue


RESIDUE_CASES = [
    ("felt below the floor pushes nothing", 0.04, None),
    ("felt at the floor pushes 0.15 x felt", 0.05, 0.15 * 0.05),
    ("a negative felt pushes down", -0.8, 0.15 * -0.8),
]


@pytest.mark.parametrize(
    "name,felt,expected", RESIDUE_CASES, ids=[c[0] for c in RESIDUE_CASES]
)
def test_the_residue(store, name, felt, expected):
    """`inner_voice.py:493,786-791`: `|felt| >= 0.05` -> a mood nudge of
    `0.15 x felt`, source `replay`."""
    mood_engine.tick(store, NOW)
    out = replay.push_residue(store, NOW, felt)
    if expected is None:
        assert out is None
    else:
        assert out == pytest.approx(expected, abs=1e-4)
        nudges = read_state(store, mood_engine.STATE)["recent_nudges"]
        assert nudges[-1]["source"] == "replay"


def test_the_residue_is_firewalled_out_of_the_days_felt(store):
    """Rule 18's reflective-source firewall (`IV:745-748`): replay moves the
    mood and never the day's felt valence."""
    mood_engine.tick(store, NOW)
    replay.push_residue(store, NOW, 0.9)
    felt = read_state(store, mood_engine.STATE)["day_felt"]
    assert set(felt.values()) == {0.0}, "the day's felt valence never moved"
    assert "replay" in mood_engine.REFLECTIVE_SOURCES


def test_no_mood_state_drops_the_residue(store):
    assert replay.push_residue(store, NOW, 0.9) is None


# ---------------------------------------------------------------- nightly


def test_the_nightly_prunes_on_the_target_date(store):
    from mind import nightly as nightly_mod

    write_state(
        store,
        replay.STATE,
        {"cursor": 0, "priors": [
            {"id": "old", "sig": [], "seen": 1, "armed": False,
             "last_seen": NOW - 60 * 86400.0},
            {"id": "kept", "sig": [], "seen": 2, "armed": False, "last_seen": NOW},
        ]},
        writer="test",
    )
    row = replay.nightly(store, None, _dt.date(2026, 9, 6))
    assert row == {"date": "2026-09-06", "priors": 1, "pruned": 1, "armed": 0}
    nightly_mod.unregister("replay")
    replay.register_faculties()
    assert nightly_mod.get("replay").tier == "b"
    nightly_mod.unregister("replay")
