"""Brief 703 landing B: a thing is felt once (700's proposals 1 and 2).

700's read of gx10-1's fast mood: the subconscious moved 52.6% of replayed
valence at five times its nominal push, because every affectionate thought
pushed under ONE cause, `subconscious:affectionate` (the live trace stood at
2.89), and 528 thoughts the duplicate guard had already FILED still raised a
feeling (a fifth of the subconscious's movement).

(1) The mood cause of a subconscious feeling is WHAT THE THOUGHT IS ABOUT: its
    touches and its act (`ryan:looking at me`), so momentum builds on one thing
    seen again and not across every thought of one tag.
(2) A filed duplicate REFRESHES its episode and makes no new push.

The Tier B client is faked (457's bench); no model is called. No date
literal: 627's `_start` takes its day from a row the store stamped.
"""

from __future__ import annotations

import pytest

from mind import mood

from .test_457_the_subconscious_notices import bench, sc, thought
from .test_627_a_fast_mood_over_the_slow_one_with_momentum import _row, _start


@pytest.fixture()
def store(tmp_path):
    from brain.store import Store

    with Store.open(tmp_path / "bench-703b.db") as handle:
        yield handle


def _feel(fac, box, at: float, text: str, *, feeling: str = "affectionate",
          touches: str = "Ryan", kind: str = "notice", strength: int = 5):
    t = sc().validate(thought(kind, strength, text=text, touches=touches, feeling=feeling),
                      touchable=["Ryan"])
    assert t.feeling == feeling
    box[0] = at
    fac.apply(fac._state(), t, [], now=at, frame=False)
    return t


def _nominal(tag: str, strength: int) -> float:
    """The fast valence one thought of `tag` at `strength` pushes before
    momentum: 627's `episode_push` of the subconscious's intensity."""
    k = mood.FAST_EPISODE_GAIN * (sc().FEEL_BASE + sc().FEEL_PER_STRENGTH * strength)
    return k * mood.EPISODE_DIRECTION[tag][0]


# ------------------------------------------------------------ (1) the key


def test_the_cause_is_what_the_thought_is_about():
    """The key is the touches and the act, never `subconscious:<tag>`."""
    mod = sc()
    t = mod.validate(thought("notice", 5, text="Ryan sits back, looking right at me",
                             touches="Ryan", feeling="affectionate"), touchable=["Ryan"])
    key = mod.feel_cause(t, [])
    assert key == "ryan:sits back looking right"
    assert not key.startswith("subconscious:")
    #: No touches: the pass's one named actor, else someone.
    bare = mod.validate(thought("feel", 4, text="he rubs his eyes with both hands",
                                feeling="sleepy"))
    assert mod.feel_cause(bare, []) == "someone:rubs eyes both hands"
    #: A thought of no content words keys on its feeling, for its who.
    empty = mod.validate(thought("feel", 3, text="oh", touches="Ryan", feeling="happy"),
                         touchable=["Ryan"])
    assert mod.feel_cause(empty, []) == "ryan:happy"


def test_two_thoughts_of_one_tag_about_different_things_do_not_share_momentum(store):
    """MUTATION IT REDS ON: the cause back to `f"{SOURCE}:{t.feeling}"`."""
    t0 = _start(store)
    fac, _gw, box = bench(store, [])
    _feel(fac, box, t0 + 60.0, "Ryan rests his chin on his hand, looking at me")
    first = _row(store)
    _feel(fac, box, t0 + 120.0, "Ryan picks up the green mug from the shelf")
    second = _row(store)

    keys = sorted(second["traces"])
    assert len(keys) == 2, keys
    assert all(k.startswith("ryan:") for k in keys)
    assert "subconscious:affectionate" not in second["traces"]
    #: The second push met no trace of its own: only the first's, weakly
    #: (627's cross term), never the first's whole trace.
    other = first["traces"][next(iter(first["traces"]))]["t"] \
        * mood.half_life_factor(60.0, mood.HL_TRACE_MIN)
    #: BRIEF 948: through the multiplier's saturating shape
    want = _nominal("affectionate", 5) * mood.trace_mult(mood.TRACE_CROSS_W * other)
    assert second["fast_last"]["dv"] == pytest.approx(want, rel=1e-6)


def test_the_same_thing_seen_again_builds_on_one_cause(store):
    """The other side of (1): the same act seen again, in other words and
    after the duplicate guard's window, meets its own trace."""
    t0 = _start(store)
    fac, _gw, box = bench(store, [])
    _feel(fac, box, t0 + 60.0, "Ryan is looking at me")
    first = _row(store)
    gap = sc().DUP_WINDOW_S + 60.0
    _feel(fac, box, t0 + 60.0 + gap, "Ryan looks right at me again")
    second = _row(store)

    assert list(second["traces"]) == list(first["traces"]) == ["ryan:looking"]
    t = first["traces"]["ryan:looking"]["t"] * mood.half_life_factor(gap, mood.HL_TRACE_MIN)
    assert second["fast_last"]["dv"] == pytest.approx(
        _nominal("affectionate", 5) * mood.trace_mult(t), rel=1e-6)  # 948: one cause, its shape


# ------------------------------------------------- (2) a filed duplicate


def test_a_filed_duplicate_makes_no_push_and_refreshes_its_episode(store):
    """MUTATION IT REDS ON: a filed duplicate raising like any other thought
    (`apply_emotion` without `refresh`)."""
    mod = sc()
    t0 = _start(store)
    fac, _gw, box = bench(store, [])
    text = "Ryan holds the mug and looks right at me"
    _feel(fac, box, t0 + 60.0, text, strength=4)
    once = _row(store)

    stream = [{"at": t0 + 60.0, "thought": text}]
    repeat = mod.validate(thought("notice", 6, text=text, touches="Ryan",
                                  feeling="affectionate"), touchable=["Ryan"])
    filed = mod.filed_by_noise(repeat, [], stream, now=t0 + 90.0, only_strangers=False)
    assert (filed.kind, filed.filed, filed.feeling) == ("nothing", mod.FILED_DUPLICATE,
                                                        "affectionate")
    box[0] = t0 + 90.0
    fac.apply(fac._state(), filed, [], now=box[0], frame=False)
    after = _row(store)

    #: No push: the fast layer, its last push and its traces are as they were.
    assert after["fast_last"] == once["fast_last"]
    assert after["traces"] == once["traces"]
    assert after["fast_valence"] == once["fast_valence"]
    #: The episode is refreshed: brought to now at the larger of what is left
    #: of it and what the repeat brings (the filed thought is strength 0).
    ep, was = after["episodes"]["affectionate"], once["episodes"]["affectionate"]
    left = mood.decay(was["intensity"], 0.0, mood.episode_half_life(was["source"]),
                      30.0 / 60.0)
    assert ep["at"] == box[0]
    assert ep["intensity"] == pytest.approx(max(left, mod.FEEL_BASE), rel=1e-9)
    #: The row says so.
    row = [r["json"] for r in store.query("ledger", where={"source": mod.LEDGER_SOURCE},
                                          order="id")][-1]
    assert row["filed"] == mod.FILED_DUPLICATE
    assert row["effect"]["feel"] == mod.FEEL_REFRESHED


def test_a_filed_duplicate_with_no_live_episode_starts_one_and_pushes_nothing(store):
    mod = sc()
    t0 = _start(store)
    fac, _gw, box = bench(store, [])
    before = _row(store)
    t = mod.validate(thought("notice", 6, text="Ryan sits back", touches="Ryan",
                             feeling="happy"), touchable=["Ryan"])
    filed = mod.filed_by_noise(t, [], [{"at": t0, "thought": "Ryan sits back"}],
                               now=t0 + 60.0, only_strangers=False)
    box[0] = t0 + 60.0
    fac.apply(fac._state(), filed, [], now=box[0], frame=False)
    after = _row(store)
    assert after["episodes"]["happy"]["intensity"] == pytest.approx(mod.FEEL_BASE)
    assert after.get("traces") == before.get("traces")
    assert after.get("fast_valence") == before.get("fast_valence")


def test_other_filings_keep_their_feeling_as_a_raise(store):
    """Only the duplicate guard's filing refreshes: an overheard or a
    stranger-only thought is not a repeat of anything, and still raises."""
    mod = sc()
    t0 = _start(store)
    fac, _gw, box = bench(store, [])
    t = mod.validate(thought("notice", 5, text="someone laughs in the hall",
                             feeling="curious"))
    filed = mod._filed(t, "overheard")
    box[0] = t0 + 60.0
    fac.apply(fac._state(), filed, [], now=box[0], frame=False)
    assert _row(store)["fast_valence"] > 0.0
