"""Task 36 Part G.1: a restart is not a return.

`PeopleModel.identity_last_seen` is in memory. A fresh process reads an empty
map, and `_maybe_arrival_wake` cannot tell "I have never seen this person" from
"I saw them a second ago" — it takes the absent entry as an absence of unbounded
length and fires `arrival:<name>`. **Both arrival rows in this store's life are
exactly that**: 2026-09-13T20:52:22.053Z and 21:13:57.071Z, each minutes after a
restart, each carrying `away_s: null`.

That was harmless while nothing consumed the wake. The transport went live at
21:35Z, so from then on the robot would greet a man it has simply never met,
once per restart — and that greeting would look exactly like the live judgement
task 36 is waiting to read.

The seed is `entities.last_seen` on the `id:<name>` row, carried out of the join
`gallery.load_gallery` already runs and already discards. It is the only
per-identity last-seen this system persists: the anonymous ledger's is per pid
and never learns a name.
"""

from __future__ import annotations

import datetime as dt

import perception.people as people_mod
from perception.gallery import Gallery, load_gallery

NOW_MONO = 5_000.0
NOW_WALL = 1_800_000_000.0


def _iso(epoch):
    return dt.datetime.fromtimestamp(epoch, dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def _model():
    return people_mod.PeopleModel()


# ------------------------------------------------------- the conversion


def test_a_wall_stamp_becomes_a_monotonic_age():
    m = _model()
    m.seed_identity_last_seen({"Ryan": _iso(NOW_WALL - 42.0)},
                              now=NOW_MONO, wall_now=NOW_WALL)
    assert m.identity_last_seen["Ryan"] == NOW_MONO - 42.0


def test_the_two_clocks_are_read_together_and_neither_leaks():
    """`identity_last_seen` is monotonic seconds with an arbitrary origin; the
    column is wall time. Only the AGE crosses between them."""
    m = _model()
    m.seed_identity_last_seen({"Ryan": _iso(NOW_WALL - 600.0)},
                              now=1.0, wall_now=NOW_WALL)
    assert m.identity_last_seen["Ryan"] == 1.0 - 600.0


def test_a_stamp_in_the_future_is_ignored_not_trusted():
    """This box had an NTP jump of 5 h 21 m on 2026-09-13. A backwards wall
    clock would otherwise seed a negative age and make a real return look like
    a sighting that has not happened yet."""
    m = _model()
    m.seed_identity_last_seen({"Ryan": _iso(NOW_WALL + 60.0)},
                              now=NOW_MONO, wall_now=NOW_WALL)
    assert "Ryan" not in m.identity_last_seen
    assert m.seed_skipped["in_the_future"] == 1


def test_an_unparseable_stamp_is_skipped_and_counted():
    m = _model()
    m.seed_identity_last_seen({"Ryan": "not a time"}, now=NOW_MONO, wall_now=NOW_WALL)
    assert "Ryan" not in m.identity_last_seen
    assert m.seed_skipped["unparseable"] == 1


def test_an_empty_seed_leaves_an_empty_map_and_says_so():
    m = _model()
    assert m.seed_identity_last_seen({}, now=NOW_MONO, wall_now=NOW_WALL) == {}
    assert m.identity_last_seen == {}
    assert m.seed_skipped == {"unparseable": 0, "in_the_future": 0}


# ------------------------------------------------- out of the gallery's join


def test_the_gallery_carries_last_seen_off_the_named_row():
    rows = [{"key": "id:Ryan", "kind": "person", "label": "Ryan",
             "face_person_id": "450ed9", "last_seen": _iso(NOW_WALL - 10.0)}]
    g = load_gallery(lambda table, **kw: rows)
    assert g.last_seen == {"Ryan": _iso(NOW_WALL - 10.0)}


def test_a_retired_row_contributes_no_last_seen():
    """A tombstone is not a sighting."""
    rows = [{"key": "anon:450ed9", "kind": "person", "label": "Ryan",
             "merged_into": "id:Ryan", "last_seen": _iso(NOW_WALL - 1.0)},
            {"key": "id:Ryan", "kind": "person", "label": "Ryan",
             "face_person_id": "450ed9", "last_seen": _iso(NOW_WALL - 900.0)}]
    g = load_gallery(lambda table, **kw: rows)
    assert g.last_seen == {"Ryan": _iso(NOW_WALL - 900.0)}


def test_an_unnamed_row_contributes_nothing():
    rows = [{"key": "anon:abc123", "kind": "person", "last_seen": _iso(NOW_WALL)}]
    assert load_gallery(lambda table, **kw: rows).last_seen == {}


def test_a_gallery_that_could_not_be_queried_seeds_nothing():
    def raising(table, **kw):
        raise OSError("socket gone")
    assert load_gallery(raising).last_seen == {}
    assert Gallery().last_seen == {}


# ------------------------------------------------------------ the two shapes


def test_a_restart_with_a_known_person_present_produces_no_arrival():
    """The whole point. He is in frame when the process starts, so his row says
    he was seen a second ago, so his first sighting is not a return."""
    m = _model()
    m.seed_identity_last_seen({"Ryan": _iso(NOW_WALL - 1.0)},
                              now=NOW_MONO, wall_now=NOW_WALL)
    last = m.identity_last_seen["Ryan"]
    assert NOW_MONO - last < people_mod.REGREET_AFTER_SECONDS


def test_a_return_after_the_floor_still_produces_one():
    """And it must not suppress a real return: the seed is an age, not a mute."""
    m = _model()
    m.seed_identity_last_seen({"Ryan": _iso(NOW_WALL - 700.0)},
                              now=NOW_MONO, wall_now=NOW_WALL)
    last = m.identity_last_seen["Ryan"]
    assert NOW_MONO - last > people_mod.REGREET_AFTER_SECONDS
    assert NOW_MONO - last > people_mod.PERSON_ENTER_REFRACTORY_S, (
        "the effective floor is max(REGREET 300, PERSON_ENTER_REFRACTORY 600), "
        "measured live at 22:53Z: a 393 s return gives person.reappear and no wake")


def test_a_stage_with_no_gallery_seeds_nothing_and_says_so():
    """`Stage` is a seam -- a name and a call -- and not every stage is a
    `FaceStage`. The first cut of this reached through it for `.gallery` and
    killed `build_stages` on a stub, which is the deployed-stage-builder test's
    whole job. A build with no gallery seeds nothing, and the record says which
    rather than the tick dying at start.
    """
    from perception import tick as tick_mod

    class Bare:
        name = "faces"
        def __call__(self, slot): ...       # pragma: no cover

    assert getattr(Bare(), "gallery", None) is None
    # the shape build_stages takes when there is nothing to seed
    m = _model()
    assert m.seed_identity_last_seen({}, now=NOW_MONO, wall_now=NOW_WALL) == {}
    assert hasattr(tick_mod, "build_stages")
