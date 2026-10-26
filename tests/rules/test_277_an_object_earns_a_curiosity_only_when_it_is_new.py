"""Brief 277: an object earns a curiosity only when it is NEW TO THE ROOM.

Ryan, RYAN-DECISIONS 111: *"what's the purpose of the object curiosities?
they seem like noise"* and, asked whether to narrow the writer or drop
object curiosities, *"Narrow the writer for now."*

THE FAULT. `interesting_view` admitted an object whose KEY was absent from
the previous room payload. A new key is not a new object: the tracker
re-mints a key for a label it already holds whenever a track drops and
re-forms, so furniture re-asked the same question for ever. Measured by
gx10-1 over 42 days (results 277 step 0): 22 of 25 `view.object` arms are
for labels with exactly ONE room interval and no absence at all, and they
hold 5,012 of 5,020 arming events; `glasses` armed 1,931 times for a label
that has never once left the room.

THE REPAIR. The moment keeps a label-to-last-seen map beside the `previous`
payload it already keeps, on the brain's clock, and a label is new when it
has been out of the room for at least `VIEW_NEW_AFTER_S` or has not been
seen since the map was seeded. The map is seeded from the first payload
after boot and nothing in that payload is new, so a restart does not re-ask
about the furniture.

WHY THE MEMORY AND NOT THE FIELD. `since_last_seen_s` exists only on the
`object.re_mint` EVENT row, never on the room payload, whose object entries
carry ten fields and no age. It is also useless as a bound: 142,311 of
246,183 of those rows are exactly 0.0.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.social.moment import (
    VIEW_NEW_AFTER_S,
    interesting_view,
    seen_labels,
)
from mind.residents import VIEW_ORIGIN

NEAR = 1.0      # inside VIEW_NEAR_DEG
FAR = 80.0      # outside it
T0 = 1_000_000.0


def room(*objects: dict[str, Any], activity: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"objects": list(objects)}
    if activity is not None:
        payload["gist"] = {"activity": activity}
    return payload


def obj(label: str, *, key: str | None = None, at: float = NEAR) -> dict[str, Any]:
    """An object as `perception/room.py` builds it: the key is NOT the label."""
    return {"key": key or f"{label}-track-1", "label": label, "bearing_deg": at}


# ------------------------------------------------------- the bound's derivation


def test_the_bound_is_the_measured_p90_and_not_a_round_number() -> None:
    """A floor is set from a measured distribution, never by analogy.

    The value is results 277 step 0's all-time p90 of the room leave-to-return
    gap, n 1,037, nearest-rank. If someone rounds it to a tidy 3 hours this
    goes red and the derivation has to be rewritten with it.
    """
    assert VIEW_NEW_AFTER_S == 10578.2


# ----------------------------------------------------------- new to the ROOM


def test_a_re_keyed_label_inside_the_bound_arms_nothing() -> None:
    """Fault (1), and the arm that is red on the pre-fix code.

    Same label, a brand new tracker key, one second later. The old reader
    compared keys and called this a new object; it is the shelf being
    re-minted.
    """
    before = room(obj("lamp", key="lamp-track-1"))
    after = room(obj("lamp", key="lamp-track-2"))
    seen = {"lamp": T0}
    assert interesting_view(room=after, previous=before,
                            label_last_seen=seen, now=T0 + 1.0) == (False, None, None)


def test_a_label_absent_past_the_bound_arms_once_on_its_return() -> None:
    """The other side of the same edge: a real absence IS new."""
    before = room()
    after = room(obj("bottle"))
    seen = {"bottle": T0}
    verdict = interesting_view(room=after, previous=before,
                               label_last_seen=seen,
                               now=T0 + VIEW_NEW_AFTER_S + 1.0)
    assert verdict == (True, "object", "bottle")


def test_the_bound_separates_just_under_from_just_over() -> None:
    """Asserted strictly, because a threshold reached by addition is a trap.

    **EXACT EQUALITY AT THE BOUND IS NOT ASSERTED, and that is the honest
    thing rather than a weaker test.** `(T0 + VIEW_NEW_AFTER_S) - T0` is
    10578.199999999255, not 10578.2, so a test pinning the `>=` branch at
    the nominal bound pins a floating-point artefact of the stamps it chose
    and would flip with a different `T0`. The margin below is far larger
    than that error in both directions, so what is pinned is the comparison
    and not the arithmetic.
    """
    seen = {"bottle": T0}
    over = interesting_view(room=room(obj("bottle")), previous=room(),
                            label_last_seen=seen, now=T0 + VIEW_NEW_AFTER_S + 1.0)
    under = interesting_view(room=room(obj("bottle")), previous=room(),
                             label_last_seen=seen,
                             now=T0 + VIEW_NEW_AFTER_S - 1.0)
    assert over == (True, "object", "bottle")
    assert under == (False, None, None)


def test_a_label_the_map_has_never_held_is_new() -> None:
    """Never seen since the map was seeded, so there is nothing to wait for."""
    verdict = interesting_view(room=room(obj("kettle")), previous=room(),
                               label_last_seen={"lamp": T0}, now=T0 + 1.0)
    assert verdict == (True, "object", "kettle")


def test_an_object_out_of_view_is_still_refused_however_new_it_is() -> None:
    """The direction filter is unchanged: a thing it is not looking at is not a view."""
    verdict = interesting_view(room=room(obj("kettle", at=FAR)), previous=room(),
                               label_last_seen={}, now=T0)
    assert verdict == (False, None, None)


def test_with_no_map_the_reader_refuses_rather_than_admits() -> None:
    """An unbuilt memory must not re-open the thing it was built to close.

    The fallback direction matters: defaulting to "new" would have made the
    narrowed writer arm on every object on every tick, which is worse than
    the fault.
    """
    assert interesting_view(room=room(obj("kettle")), previous=room()) \
        == (False, None, None)


def test_an_activity_change_needs_its_own_memory_since_284() -> None:
    """**284 STEP 2 SUPERSEDED THIS ARM AND IT IS AMENDED, NOT DELETED.**

    It read `test_an_activity_change_is_untouched_by_any_of_this` and
    asserted `(True, "activity", "cooking")` from an object map alone, on
    277's own scope line ("Activity views are unchanged"). That scope was the
    defect 284 found: the 7 `view.activity` arms never met `new_to_the_room`,
    so an activity that flipped back re-armed every time. The activity now
    takes the same predicate against its own map, and the direction of the
    missing-map fallback is the object path's -- refuse.

    Both halves are kept here so the change of mind is visible at the site:
    with no activity memory nothing arms, and with an empty one -- "cooking"
    never seen -- the arm is exactly what 277 asserted.
    """
    assert interesting_view(room=room(activity="cooking"),
                            previous=room(activity="reading"),
                            label_last_seen={}, now=T0) == (False, None, None)
    assert interesting_view(room=room(activity="cooking"),
                            previous=room(activity="reading"),
                            label_last_seen={}, activity_last_seen={},
                            now=T0) == (True, "activity", "cooking")


# ----------------------------------------------------------------- the labels


def test_seen_labels_reads_labels_and_tolerates_a_junk_payload() -> None:
    assert seen_labels(room(obj("lamp"), obj("bottle"))) == {"lamp", "bottle"}
    assert seen_labels({"objects": ["not a dict", {}, {"label": "mug"}]}) == {"mug"}
    assert seen_labels(None) == set()


# -------------------------------------------------- the seed, through the Moment


class Rig:
    """The production path: `Moment._interesting_view` against a fake store.

    Driven through the method the tick calls, not through `interesting_view`,
    because the seeding rule lives in the caller and a test of the pure
    function cannot see it.
    """

    def __init__(self, moment: Any) -> None:
        self.moment = moment
        self.payload: dict[str, Any] | None = None

    def tick(self, payload: dict[str, Any] | None, *, now: float) -> tuple:
        self.payload = payload
        self.moment._wall = lambda: now          # noqa: SLF001
        return self.moment._interesting_view()   # noqa: SLF001


@pytest.fixture()
def rig(monkeypatch) -> Rig:
    from brain.social import moment as moment_mod

    made = moment_mod.Moment.__new__(moment_mod.Moment)
    #: 284: a store with no `query`, so the boot seed finds nothing and these
    #: arms stay about the FIRST PAYLOAD, which is what 277 built. The seed's
    #: own arms are in `tests/rules/test_284_*`.
    made._store = object()                        # noqa: SLF001
    made._room_seen = None                        # noqa: SLF001
    made._label_last_seen = {}                    # noqa: SLF001
    made._activity_last_seen = {}                 # noqa: SLF001
    made._labels_seeded = False                   # noqa: SLF001
    made._store_seeded = False                    # noqa: SLF001
    made.view_seed = None
    harness = Rig(made)
    monkeypatch.setattr("brain.turn.gates.read_room", lambda _store: harness.payload)
    return harness


def test_the_first_payload_after_boot_seeds_the_map_and_is_not_an_edge(rig) -> None:
    """Planning's ruling: a restart must not re-ask about the furniture.

    Everything in the first payload is recorded as seen now, and the tick
    reports no edge even though `previous` was None and the objects are in
    view.
    """
    verdict = rig.tick(room(obj("lamp"), obj("shelf")), now=T0)
    assert verdict == (False, None, None)
    assert rig.moment._label_last_seen == {"lamp": T0, "shelf": T0}   # noqa: SLF001
    assert rig.moment._labels_seeded is True                          # noqa: SLF001


def test_a_label_in_the_seed_payload_does_not_arm_on_the_next_tick(rig) -> None:
    """The furniture case end to end, which is what Ryan actually saw."""
    rig.tick(room(obj("lamp", key="lamp-1")), now=T0)
    #: a re-key one second later, exactly what the tracker does
    assert rig.tick(room(obj("lamp", key="lamp-2")), now=T0 + 1.0) \
        == (False, None, None)
    #: and still nothing an hour later, while it has never left
    assert rig.tick(room(obj("lamp", key="lamp-3")), now=T0 + 3600.0) \
        == (False, None, None)


def test_a_label_that_leaves_and_returns_past_the_bound_arms(rig) -> None:
    """The seeded map still admits a real absence, so the fix is not a mute."""
    rig.tick(room(obj("lamp")), now=T0)
    rig.tick(room(), now=T0 + 10.0)
    late = T0 + 10.0 + VIEW_NEW_AFTER_S + 1.0
    assert rig.tick(room(obj("lamp")), now=late) == (True, "object", "lamp")


def test_the_map_is_stamped_after_the_verdict_and_not_before(rig) -> None:
    """Stamping first would make every label zero seconds old, for ever."""
    rig.tick(room(obj("lamp")), now=T0)
    rig.tick(room(), now=T0 + 10.0)
    late = T0 + 10.0 + VIEW_NEW_AFTER_S + 1.0
    rig.tick(room(obj("lamp")), now=late)
    assert rig.moment._label_last_seen["lamp"] == late      # noqa: SLF001
    #: and the second return, immediately after, is no longer new
    assert rig.tick(room(obj("lamp")), now=late + 1.0) == (False, None, None)


def test_an_empty_first_payload_still_seeds_so_the_room_fills_normally(rig) -> None:
    """A boot into an empty room: the map seeds empty and the first arrival is new."""
    assert rig.tick(room(), now=T0) == (False, None, None)
    assert rig.moment._labels_seeded is True                # noqa: SLF001
    assert rig.tick(room(obj("mug")), now=T0 + 5.0) == (True, "object", "mug")


# ------------------------------------------- step 3: reading skips a glance


def test_the_research_picker_skips_a_view_arm_and_takes_a_real_curiosity() -> None:
    """Brief 277 step 3, at `brain/mind_loop/brief.py:top_curiosity`.

    The view arm has the HIGHER salience, so a picker that merely sorted
    would take it; the skip is what makes the lower-salience real question
    win.
    """
    from brain.mind_loop.brief import top_curiosity

    glance = {"id": "curiosity.view.object.bottle", "status": "open",
              "salience": 0.9, "origin": VIEW_ORIGIN,
              "question": "A bottle has appeared where there was none"}
    thought = {"id": "curiosity.wonder-1", "status": "open", "salience": 0.2,
               "origin": "mind.loom", "question": "What is a thermostat for?"}
    assert top_curiosity([glance, thought]) is thought


def test_the_picker_returns_nothing_when_every_open_arm_is_a_glance() -> None:
    """Not the highest glance, and not a crash: nothing to research."""
    from brain.mind_loop.brief import top_curiosity

    glances = [{"id": f"curiosity.view.object.{i}", "status": "open",
                "salience": 0.9, "origin": VIEW_ORIGIN} for i in range(3)]
    assert top_curiosity(glances) is None


def test_an_arm_with_no_origin_is_still_pickable() -> None:
    """Every arm written before 277 has an origin of its faculty, not `view`.

    The skip must not quietly drop the whole back catalogue, so a missing or
    unfamiliar origin stays eligible.
    """
    from brain.mind_loop.brief import top_curiosity

    old = {"id": "curiosity.old", "status": "open", "salience": 0.3}
    assert top_curiosity([old]) is old
