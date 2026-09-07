"""`docs/rules/mind-faculties.md` s17 (eras) and s18 (weekly reflection).

Task 20 Part C. The scheduling half -- once a week, stamped per Sunday, caught
up after a missed night -- is `test_nightly_month.py`; this file is the two
engines' own rules.
"""

from __future__ import annotations

import datetime as _dt

import pytest
from brain.store import Store
from mind.common import read_state, write_state

from mind import eras, reflect

SUNDAY = _dt.date(2026, 9, 6)
TZ = "America/Vancouver"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


# ------------------------------------------------------------------ eras


def test_eras_is_off_by_default(store):
    """[s17] "tick knob-gated `eras_enabled`, default False"."""
    out = eras.weekly(store, None, SUNDAY)
    assert out["skipped"] == "eras_enabled is off"


def test_eras_is_a_no_op_with_no_open_era(store):
    """[job table] "no-op with no open era". Both gates, in order: the knob
    first, then the era, so turning the knob on does not by itself do anything
    to a robot that has no chapter open."""
    store.set("knobs", eras.ENABLED_KNOB, {"value": True}, writer="test")
    assert eras.weekly(store, None, SUNDAY)["skipped"] == "no open era"


@pytest.mark.parametrize(
    ("cite", "transitions", "age_days", "why"),
    [
        ("tr-nope", [{"id": "tr-1", "from": "t-a", "to": "t-b"}], 30,
         "the cite is not a pending transition"),
        ("tr-1", [{"id": "tr-1", "from": "t-other", "to": "t-b"}], 30,
         "the cite does not depart the open era's thread"),
        ("tr-1", [{"id": "tr-1", "from": "t-a", "to": ""}], 30,
         "the cite has no successor"),
        ("tr-1", [{"id": "tr-1", "from": "t-a", "to": "t-b"}], 2,
         "the era is younger than 5 days"),
    ],
)
def test_a_close_is_dropped_unless_all_four_conditions_hold(cite, transitions, age_days, why):
    """[s17 Weekly close] "a close is dropped unless the cite is pending,
    departs the open era's thread, has a successor, and the era is >= 5 days
    old" -- the 2026-07-03 hardening, "a model mis-cite must not close this era
    onto an unrelated boundary".

    Each case fails exactly one condition and names it, so a dropped close can
    be told from a mis-cite by its reason.
    """
    now = 1_788_000_000.0
    era = {"id": "era-1", "thread": "t-a", "started_ts": now - age_days * 86400.0}
    state = {"eras": [era], "pending_transitions": transitions}
    allowed, reason = eras.close_is_allowed(state, era, cite, now)
    assert allowed is False
    assert reason == why


def test_a_close_with_all_four_conditions_is_allowed():
    now = 1_788_000_000.0
    era = {"id": "era-1", "thread": "t-a", "started_ts": now - 30 * 86400.0}
    state = {"eras": [era], "pending_transitions": [{"id": "tr-1", "from": "t-a", "to": "t-b"}]}
    assert eras.close_is_allowed(state, era, "tr-1", now) == (True, "")


def test_a_theme_that_says_nothing_new_is_rejected():
    """[s17] "theme rejected if content-word Jaccard with the prior theme > 0.5"."""
    assert eras.theme_overlap("learning to listen well", "learning to listen well") == 1.0
    assert eras.theme_overlap("learning to listen", "building the garden") == 0.0
    assert eras.theme_overlap("", "anything") == 0.0


def test_open_era_is_the_one_without_a_closed_on(store):
    state = {"eras": [
        {"id": "era-1", "closed_on": "2026-08-01"},
        {"id": "era-2"},
    ]}
    assert eras.open_era(state)["id"] == "era-2"
    assert eras.open_era({"eras": [{"id": "era-1", "closed_on": "2026-08-01"}]}) is None


# --------------------------------------------------------------- reflect


def test_the_floor_invariant_refuses_an_edit_that_touches_the_guardrails():
    """[s18] "the authored write aborts and logs if the bytes between the floor
    markers would change" -- Ryan, 2026-06-30: "the robot can never edit its own
    guardrails"."""
    before = "a\n<!-- floor:start -->keep me<!-- floor:end -->\nb"
    same = "CHANGED\n<!-- floor:start -->keep me<!-- floor:end -->\nzzz"
    touched = "a\n<!-- floor:start -->rewritten<!-- floor:end -->\nb"
    assert reflect.floor_would_change(before, same) is False
    assert reflect.floor_would_change(before, touched) is True


def test_a_missing_floor_marker_counts_as_a_change():
    """If the floor cannot be located, an edit cannot be SHOWN to have left it
    alone. "The robot can never edit its own guardrails" is not a rule to
    resolve in favour of writing."""
    before = "a\n<!-- floor:start -->keep me<!-- floor:end -->\nb"
    assert reflect.floor_would_change(before, "no markers at all") is True
    assert reflect.floor_would_change("no markers at all", before) is True


def test_the_mirror_invariant_guards_the_authored_block():
    """[s18] "a floor edit aborts if the authored block would change"."""
    before = "<!-- authored:start -->mine<!-- authored:end -->"
    assert reflect.authored_would_change(before, before) is False
    assert reflect.authored_would_change(
        before, "<!-- authored:start -->rewritten<!-- authored:end -->") is True


def test_this_port_has_no_path_from_a_model_to_soul_md():
    """The invariant is satisfied by construction, not by a check.

    Part C builds the weekly job, not the `SOUL.md` writer, so there is no
    function here that a model's output could reach the file through. When one
    is written it must call `floor_would_change` first; recorded in the results.
    """
    assert not hasattr(reflect, "apply_to_soul")
    assert not hasattr(reflect, "write_soul")


def test_the_window_is_the_nudges_since_the_last_review(store):
    """[s18 Window] "mood nudges since `last_review`" -- an unbounded window was
    "the source of spurious drift"."""
    write_state(store, "mind.mood", {"recent_nudges": [
        {"ts": 100.0, "reason": "old"},
        {"ts": 900.0, "reason": "new"},
    ]}, writer="test")
    assert [n["reason"] for n in reflect.nudges_since(store, 500.0)] == ["new"]
    assert len(reflect.nudges_since(store, 0.0)) == 2


def test_a_failed_call_does_not_advance_the_review_window(store):
    """A gap must not eat a week of evidence: with no gateway the call fails,
    and `last_review` has to stay where it was so the next run still sees the
    nudges."""
    write_state(store, "mind.mood",
                {"recent_nudges": [{"ts": 10.0, "reason": "a thing"}]}, writer="test")
    out = reflect.nightly(store, None, SUNDAY)
    assert out.get("skipped")
    assert (read_state(store, reflect.STATE) or {}).get("last_review") in (None, 0, 0.0)


def test_the_default_floor_is_carried_verbatim():
    """[s18 Default floor] "privacy and honesty; ask before reaching outside;
    "I'm a small robot""."""
    joined = " ".join(reflect.DEFAULT_FLOOR).lower()
    assert "confidence" in joined
    assert "ask before reaching outside" in joined
    assert "i'm a small robot" in joined
