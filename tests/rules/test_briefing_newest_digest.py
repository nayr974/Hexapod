"""238: the briefing uses the newest digest, whatever its age.

RYAN-DECISIONS 96, his words: *"the last successful is fine, no matter how old.
I might go on vacation for a week, that doesn't mean what's there is wrong."*

223's interest frame read the night's digest through `Digest.of`, whose date
guard returns an EMPTY digest unless the stored row is FOR the day asked for.
Correct for the seven nightly legs, each integrating one target date; wrong for
a reader asking what the robot knows of him. On any morning whose nightly
failed the frame's richest surface vanished in silence and the block filled
from the people record alone -- measured over 2026-10-17 to 19 in results 223
section 7.

**EVERY FIXTURE IS BUILT BY CALLING THE WRITER** (`Digest.to_state`, the shape
the nightly writes), never a hand dict: the reader and a hand fixture would
share the reader's invented spelling and agree about a shape no writer
produces.
"""

from __future__ import annotations

from datetime import date as _date
from datetime import timedelta

import pytest
from brain.store import Store
from mind.common import write_state
from mind.digest import BECOMING_STATE, Digest

from mind import briefing as be

DAY = _date(2026, 10, 19)
NOW = 1_760_000_000.0


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def seed(store, *, date: _date, theme: str = "the kitchen tap",
         note: str = "") -> None:
    """Through `Digest.to_state`, which is what the nightly leg writes."""
    day = Digest(date=date.isoformat(), themes=[theme],
                 people=[{"name": "ryan", "note": note}] if note else [])
    write_state(store, BECOMING_STATE, day.to_state(), writer="mind.becoming")


def frame(store):
    return be.interest_frame(store, now=NOW, target_date=DAY)


# ------------------------------------------------------------- his ruling


def test_A_WEEK_OLD_DIGEST_STILL_REACHES_THE_FRAME(store):
    """His own example, as the arm. Before 238 this surface was absent."""
    seed(store, date=DAY - timedelta(days=7))
    lines, prov = frame(store)
    assert "digest" in prov["surfaces"]
    assert any("kitchen tap" in ln for ln in lines), lines


@pytest.mark.parametrize("days", [1, 7, 30, 365])
def test_NO_AGE_LIMIT_WAS_SMUGGLED_IN(store, days):
    """"No matter how old" is the ruling, so a bound at any age -- however
    reasonable-looking -- is a decision he already made differently."""
    seed(store, date=DAY - timedelta(days=days))
    lines, prov = frame(store)
    assert "digest" in prov["surfaces"], days
    assert any("kitchen tap" in ln for ln in lines), (days, lines)


def test_THE_DIGESTS_OWN_DATE_TRAVELS_WITH_WHAT_IT_PRODUCED(store):
    """A seven-day-old theme rendered as "last night" is the stale-row fault
    230 fixed in the room block: a true statement about an earlier instant,
    served as a statement about now."""
    seed(store, date=DAY - timedelta(days=7))
    lines, _ = frame(store)
    assert any("2026-10-12" in ln for ln in lines), lines
    assert not any("last night" in ln for ln in lines), lines


def test_TODAYS_DIGEST_STILL_SAYS_LAST_NIGHT(store):
    """The common case keeps its plain words -- the date is carried because it
    might be old, not because every line should read like a citation."""
    seed(store, date=DAY)
    lines, _ = frame(store)
    assert any("last night" in ln for ln in lines), lines
    assert not any(DAY.isoformat() in ln for ln in lines), lines


def test_AN_ABSENT_DIGEST_IS_STILL_ABSENT(store):
    """"No row ever" is not "an old row". The frame must not invent one."""
    lines, prov = frame(store)
    assert "digest" not in prov["surfaces"]
    assert lines == [be.FRAME_EMPTY_LINE]


def test_A_ROW_WITH_NO_DATE_IS_ABSENT_RATHER_THAN_GUESSED(store):
    """The frame's job here is to say how old the day is; a row that cannot be
    placed in time cannot do that, and dating it to today would be the
    invention the whole surface exists to avoid."""
    write_state(store, BECOMING_STATE, {"version": 1, "digest": {"themes": ["x"]}},
                writer="mind.becoming")
    assert Digest.newest(store) is None
    assert "digest" not in frame(store)[1]["surfaces"]


# --------------------------------------------- the legs keep their guard


def test_THE_NIGHTLY_LEGS_DATE_EXACT_READ_IS_UNCHANGED(store):
    """**THE HALF THAT MUST NOT MOVE.** The seven nightly legs each integrate
    ONE target date, and s4.4's re-run guard turns on exactly this comparison:
    a row for another day is not this day's digest. 238 adds an entry point
    beside `of` rather than loosening it, and this is the arm that keeps the
    two apart."""
    seed(store, date=DAY - timedelta(days=7))
    stale = Digest.of(store, None, DAY)
    assert stale.date == DAY.isoformat()
    assert not stale.themes, "the legs' date guard was loosened"

    fresh = Digest.newest(store)
    assert fresh is not None and fresh.date == (DAY - timedelta(days=7)).isoformat()
    assert fresh.themes == ["the kitchen tap"]


def test_THE_NEWER_ROW_WINS_WHEN_BOTH_EXIST(store):
    """`mind.becoming` is one keyed row, so "newest" is simply what is there;
    pinned because a reader could reasonably expect a scan."""
    seed(store, date=DAY - timedelta(days=7), theme="the old thing")
    seed(store, date=DAY, theme="the new thing")
    lines, _ = frame(store)
    assert any("the new thing" in ln for ln in lines), lines
    assert not any("the old thing" in ln for ln in lines), lines


# ------------------------------------------------------------ reverse-apply


def test_THE_PRE_238_FRAME_LOSES_THE_WEEK_OLD_DIGEST(store):
    """REVERSE-APPLY: the pre-238 read, on 238's own fixture.

    `Digest.of(store, None, target_date)` is exactly what `interest_frame`
    called before this task. Driven here to show it returns the EMPTY digest on
    the row the fixed frame renders -- the live defect, not a mutant of it.
    """
    seed(store, date=DAY - timedelta(days=7))

    pre_238 = Digest.of(store, None, DAY)
    assert not pre_238.themes, "the reverse-apply did not reproduce the loss"

    lines, prov = frame(store)
    assert "digest" in prov["surfaces"], "the fix does not change this fixture"
    assert any("kitchen tap" in ln for ln in lines)


def test_THE_FRAMES_ROW_STILL_CARRIES_NO_WORDS_OF_HIS(store):
    """223's privacy line, re-asserted because 238 changes what reaches the
    frame: the block may carry his subjects into a local prompt, the row may
    not."""
    import json

    seed(store, date=DAY - timedelta(days=7),
         theme="the mortgage", note="He seemed worried")
    lines, prov = frame(store)
    assert any("mortgage" in ln for ln in lines), "the fixture proves nothing"
    assert "mortgage" not in json.dumps(prov)
    assert "worried" not in json.dumps(prov)
