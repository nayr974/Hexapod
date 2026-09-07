"""Music's rules: the scrobble, the field it writes, the digest's music row.

`docs/rules/mind-faculties.md` s22 (`music-scrobble.py`), s4.2 §4 and s20, plus
`REWRITE-PLAN.md` 6.4's two corrections that land here:

* **D11**, "Music scrobbling ... consult reachability first and record
  skipped". The consult is the job's (`tests/rules/test_integrations_briefing_
  music.py`); the record is `mind.music.skipped`, asserted here.
* **s20's music key bug**, "filters `music_log.jsonl` rows on `ts`, but the
  scrobbler writes `at`, so the Music row is always empty". The fix is a
  contract between two modules written by two agents, so the test that holds it
  runs the *scrobbler* and then Part B's *daily digest* and asserts the row is
  not empty. That one test is the whole of "fixed in the port, not carried".

Nothing here opens a socket or reads a clock: the store is a real SQLite file,
the time is a number, and there is no Roon.
"""

from __future__ import annotations

import datetime as _dt
from datetime import date
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import read_state

from mind import becoming
from mind import music as music_engine
from mind import nightly as nightly_mod

TZ = ZoneInfo("America/Vancouver")
DAY = date(2026, 9, 6)


def at(hour: int, minute: int = 0, *, day: date = DAY) -> float:
    return _dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ).timestamp()


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def track(title: str, artist: str = "Someone", *, state: str = "playing", **extra):
    return {"state": state, "title": title, "artist": artist, **extra}


def scrobbles(store) -> list[dict]:
    rows = store.query("ledger", where={"source": music_engine.LEDGER_SOURCE}, order="id asc")
    return [r["json"] for r in rows if r["json"].get("event") == "scrobble"]


# ==========================================================================
# 1. "Log on change only" [s22, `music-scrobble.py:56-69`]
# ==========================================================================


@pytest.mark.parametrize(
    ("reading", "last", "expected", "why"),
    [
        (track("A"), None, True, "a first track is a change"),
        (track("A", state="paused"), None, False, "state != playing"),
        (track("A", state="stopped"), None, False, "state != playing"),
        (track(""), None, False, "no title"),
        (track("A", "X"), {"title": "A", "artist": "X"}, False, "same title+artist"),
        (track("A", "Y"), {"title": "A", "artist": "X"}, True, "same title, new artist"),
        (track("B", "X"), {"title": "A", "artist": "X"}, True, "new title"),
        (None, None, False, "nothing read at all"),
    ],
)
def test_a_reading_is_logged_only_when_it_is_a_change(reading, last, expected, why):
    """s22: "skip if state != playing, no title, or same title+artist as the
    last row". The reason it is a *change* rule is s9's: "the scrobbler logs
    track CHANGES, not stops" (2026-06-12)."""
    assert music_engine.is_change(music_engine.normalise(reading), last) is expected, why


def test_a_pause_after_a_track_writes_nothing(store):
    music_engine.scrobble(store, track("A", "X"), at(9))
    out = music_engine.scrobble(store, track("A", "X", state="paused"), at(9, 10))
    assert out == {"logged": False, "reason": "not playing", "row": None}
    assert len(scrobbles(store)) == 1


def test_the_same_track_read_twice_writes_one_row(store):
    music_engine.scrobble(store, track("A", "X"), at(9))
    second = music_engine.scrobble(store, track("A", "X"), at(9, 10))
    assert second["reason"] == "same track"
    assert len(scrobbles(store)) == 1
    music_engine.scrobble(store, track("B", "X"), at(9, 20))
    assert [r["title"] for r in scrobbles(store)] == ["A", "B"]


# ==========================================================================
# 2. The row, and the field the digest reads [s22 Row; s20's bug]
# ==========================================================================


def test_the_row_is_at_artist_title_album_and_at_is_local(store):
    """s22: `{at: local ISO, artist, title, album}` (`music-scrobble.py:68-69`).

    `at` and not `ts`: s20's Music row asked for `ts` and the file carried `at`,
    so the row was empty from import to extraction. One key, written here, read
    by every consumer."""
    music_engine.scrobble(store, track("Blue in Green", "Miles Davis", album="Kind of Blue"),
                          at(14, 30))
    row = scrobbles(store)[0]
    assert set(row) >= {"event", "at", "artist", "title", "album"}
    assert "ts" not in row
    assert row["at"].startswith("2026-09-06T14:30:00")
    # Local, not UTC: the offset is the zone's, not Z.
    assert row["at"].endswith("-07:00")
    assert row["title"] == "Blue in Green" and row["album"] == "Kind of Blue"


def test_the_state_row_carries_the_last_track_and_the_last_check(store):
    music_engine.scrobble(store, track("A", "X"), at(9))
    row = read_state(store, music_engine.MUSIC_STATE)
    assert row["last"]["title"] == "A"
    assert row["last_check"]["status"] == "scrobbled"
    assert [e["title"] for e in row["recent"]] == ["A"]


def test_a_tag_from_a_strangers_file_is_truncated(store):
    music_engine.scrobble(store, track("t" * 500, "a" * 500), at(9))
    row = scrobbles(store)[0]
    assert len(row["title"]) == music_engine.TAG_CHARS
    assert len(row["artist"]) == music_engine.TAG_CHARS


# ==========================================================================
# 3. "skipped, unreachable" is recorded [D11]
# ==========================================================================


def test_a_skip_is_recorded_in_the_state_row_and_logs_nothing(store):
    """D11: "the scrobbler swallows every error and exits 0 silently". It does
    not any more -- and it still logs no track, because there was none."""
    out = music_engine.skipped(store, "unreachable", at(9), detail="core.lan is unreachable")
    assert out["status"] == "skipped" and out["reason"] == "unreachable"
    row = read_state(store, music_engine.MUSIC_STATE)
    assert row["last_skip"] == row["last_check"]
    assert row["last_skip"]["detail"] == "core.lan is unreachable"
    assert scrobbles(store) == []


def test_a_skip_does_not_disturb_the_last_track(store):
    music_engine.scrobble(store, track("A", "X"), at(9))
    music_engine.skipped(store, "unreachable", at(9, 10))
    row = read_state(store, music_engine.MUSIC_STATE)
    assert row["last"]["title"] == "A"
    assert row["last_check"]["status"] == "skipped"


# ==========================================================================
# 4. The day's rows [s4.2 §4, s20]
# ==========================================================================


def test_played_reads_at_and_only_the_target_date(store):
    music_engine.scrobble(store, track("Yesterday", "X"), at(20, day=date(2026, 9, 5)))
    music_engine.scrobble(store, track("Today", "X"), at(9))
    music_engine.scrobble(store, track("Tomorrow", "X"), at(9, day=date(2026, 9, 7)))
    assert [t["title"] for t in music_engine.played(store, DAY)] == ["Today"]


def test_a_row_written_with_ts_instead_of_at_is_not_counted(store):
    """The bug, stated as a test: a `ts`-keyed row is not the contract, and the
    reader does not quietly accept one. `mind/becoming.py` accepts either key on
    its side (Part B's half of the fix); this module writes and reads only
    `at`, which is why the two can never diverge again."""
    store.append("ledger", {"source": music_engine.LEDGER_SOURCE,
                            "json": {"event": "scrobble", "ts": "2026-09-06T09:00:00-07:00",
                                     "title": "Ghost", "artist": "X"}},
                 writer="test")
    assert music_engine.played(store, DAY) == []


def test_the_digest_row_is_title_em_dash_artist_last_twelve(store):
    for i in range(15):
        music_engine.scrobble(store, track(f"t{i}", "X"), at(9, i))
    rows = music_engine.digest_row(music_engine.played(store, DAY, limit=music_engine.LOG_KEEP))
    assert len(rows) == music_engine.DIGEST_ROWS
    assert rows[0] == "t3 — X" and rows[-1] == "t14 — X"


# ==========================================================================
# 5. The faculty, and the digest's music row
# ==========================================================================


def test_the_faculty_writes_the_digest_music_row_from_the_scrobblers_field(store):
    music_engine.scrobble(store, track("A", "X"), at(9))
    music_engine.scrobble(store, track("B", "Y"), at(10))
    out = music_engine.nightly(store, nightly_mod.Digest(target_date=DAY), DAY)

    assert out == {"ok": True, "date": "2026-09-06", "tracks": 2, "artists": 2,
                   "rows": ["A — X", "B — Y"], "gaps": {}}
    digest = read_state(store, music_engine.DAILY_DIGEST_STATE)
    assert digest["date"] == "2026-09-06"
    assert digest["rows"]["music"] == ["A — X", "B — Y"]
    assert read_state(store, music_engine.MUSIC_STATE)["day"]["artists"] == ["X", "Y"]


def test_the_faculty_merges_into_the_block_becoming_wrote(store):
    """The two writers of s20's block, in the order the pool runs them: Part B's
    `daily_digest` (ORDER 5) writes the block, this faculty (ORDER 96,
    `deps=("daily_digest",)`) owns one row of it and leaves the rest alone."""
    music_engine.scrobble(store, track("A", "X"), at(9))
    becoming.nightly_daily_digest(store, None, DAY)
    before = read_state(store, music_engine.DAILY_DIGEST_STATE)

    music_engine.nightly(store, nightly_mod.Digest(target_date=DAY), DAY)
    after = read_state(store, music_engine.DAILY_DIGEST_STATE)

    assert after["rows"]["music"] == ["A — X"]
    # And it is the same row the daily digest computed by its own path: s20's
    # bug is fixed on both sides, not patched on one.
    assert before["rows"]["music"] == after["rows"]["music"]
    for row in ("around", "mood", "news", "objects"):
        assert after["rows"][row] == before["rows"][row]


def test_a_block_from_another_date_is_replaced_not_merged(store):
    music_engine.set_digest_row(store, "news", ["old"], date(2026, 9, 5))
    music_engine.set_digest_row(store, "music", ["A — X"], DAY)
    digest = read_state(store, music_engine.DAILY_DIGEST_STATE)
    assert digest["date"] == "2026-09-06"
    assert digest["rows"] == {"music": ["A — X"]}


def test_a_silent_day_is_an_empty_row_and_not_a_failure(store):
    out = music_engine.nightly(store, nightly_mod.Digest(target_date=DAY), DAY)
    assert out["ok"] is True and out["tracks"] == 0
    assert read_state(store, music_engine.DAILY_DIGEST_STATE)["rows"]["music"] == []


def test_the_faculty_records_its_dependency_gap(store):
    """D1: "a failed dependency means run with what exists and record the gap"."""
    ctx = nightly_mod.Digest(target_date=DAY, gaps={"daily_digest": "timeout"})
    out = music_engine.nightly(store, ctx, DAY)
    assert out["gaps"] == {"daily_digest": "timeout"}


# ==========================================================================
# 6. Registration
# ==========================================================================


def test_the_faculty_registers_tier_a_priority_2_after_the_digest():
    from mind import faculties as faculties_mod

    faculties_mod.assemble()
    faculty = nightly_mod.get("music")
    assert faculty is not None
    assert (faculty.tier, faculty.priority) == ("a", 2)
    assert faculty.order == faculties_mod.ORDER["music"] == 96
    assert faculty.deps == ("daily_digest",)
    assert faculty.timeout_s == music_engine.FACULTY_TIMEOUT_S


def test_the_outcome_is_json_serialisable(store):
    """`mind/nightly.py`: the outcome crosses a process boundary."""
    import json

    music_engine.scrobble(store, track("A", "X"), at(9))
    out = music_engine.nightly(store, nightly_mod.Digest(target_date=DAY), DAY)
    assert json.loads(json.dumps(out)) == out
