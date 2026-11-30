"""Reverie: loom's mechanism with its own row of the s10 table.

`docs/rules/mind-faculties.md` s10 and s10.1, `inner_voice.py:420-425,485-488,
737-741`. What is shared is tested in `test_mind_loom.py`; this file is what
differs, and the fact that it really is the same mechanism.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store

from mind import loom, residents, reverie
from tests.rules.test_mind_loom import residents_line

TZ = ZoneInfo("America/Vancouver")
NOW = _dt.datetime(2026, 9, 7, 12, 0, tzinfo=TZ).timestamp()


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def beats(store, n=3):
    return [
        residents.admit_moment(
            store, f"the kettle boiled twice before he came back ({i})",
            now=NOW - 60 * (n - i), source="felt_unnamed",
        )
        for i in range(n)
    ]


def test_constants_carry_verbatim():
    """s10's table: 1500 s, offset 300 s, 10800 s. BRIEF 590: its three live
    arms (`ARM_CAP`) are gone."""
    assert reverie.REFRACTORY_S == 1500.0
    assert reverie.OFFSET_S == 300.0
    assert not hasattr(reverie, "ARM_CAP")
    assert reverie.OPPORTUNITY_REFRACTORY_S == 10800.0
    assert reverie.WRITEBACK_DEFAULT is True
    assert (reverie.TIER, reverie.PRIORITY) == ("b", 1)


def test_the_knob_defaults_to_the_recorded_live_value():
    """arch.md s3.9: Reverie is one of the three that "have since earned
    arm-and-fire voice paths"."""
    assert reverie.ENABLED_DEFAULT is True


def test_the_offset_is_not_looms():
    """`inner_voice.py:695-697`: the offsets exist so "equal cadences don't
    align and stampede the 35B after a restart"."""
    assert reverie.OFFSET_S != loom.OFFSET_S


def test_it_is_the_same_mechanism_with_a_second_spec():
    """s10.1 is one table for both (`inner_voice.py:710-741`, one runner)."""
    assert isinstance(reverie.REVERIE, loom.Spec)
    assert reverie.REVERIE.prefix == "reverie-"
    assert reverie.SYSTEM != loom.SYSTEM, "two prompts, one mechanism"


def test_no_arm_cap_refuses_its_pass(store):
    """BRIEF 590 (was `test_its_own_arm_cap_is_three`): three live arms, the
    old cap, and the pass still runs, as loom's does."""
    beats(store, 5)
    for i in range(3):
        residents.arm_curiosity(
            store, now=NOW, faculty="reverie", kind="reverie",
            arm_id=f"reverie-{i}", question=f"q{i}",
            watch_terms=["kettle"], refractory_s=reverie.OPPORTUNITY_REFRACTORY_S,
        )
    assert reverie.prepare(store, NOW, reverie.REVERIE) is not None
    assert loom.prepare(store, NOW, loom.LOOM) is not None


def test_an_armed_reverie_carries_its_own_prefix_and_origin(store):
    ids = [f"m{i}" for i in beats(store, 3)]
    out = reverie.tick(
        store,
        NOW,
        ask=lambda _p: {
            "realization": "the kettle is how he marks the hour",
                residents.TO_HIM_FIELD: residents_line("the kettle is how he marks the hour"),
            "beat_ids": ids,
            "watch_terms": ["kettle"],
        },
    )
    assert out["armed"].startswith("curiosity.reverie-")
    assert store.get("state", out["armed"])["json"]["origin"] == "reverie"


def test_the_nightly_is_its_own_faculty(store):
    from mind import nightly as nightly_mod

    row = reverie.nightly(store, None, _dt.date(2026, 9, 6))
    assert row["faculty"] == "reverie" and "cap" not in row
    nightly_mod.unregister("reverie")
    reverie.register_faculties()
    assert nightly_mod.get("reverie").tier == "b"
    nightly_mod.unregister("reverie")
