"""Task 110 B.5: short timestamps on the conversation log's lines.

Ryan, 2026-09-25: "We should include short timestamps in the conversation
log." The Now block and recall carry minutes; the history region's lines carry
none, so nothing in the replayed conversation says when any of it happened.
"""

from __future__ import annotations

import datetime
import pathlib
from zoneinfo import ZoneInfo

import pytest
from brain.context import DEFAULT_TZ, ContextAssembler, HistorySource
from brain.context import history as H
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"

TZ = datetime.timezone(datetime.timedelta(hours=-7), "PDT")


def region(**kw):
    kw.setdefault("block", 1600)
    kw.setdefault("tz", TZ)
    return H.SessionHistory(session_id="reachy", **kw)


def row(text: str, ts: str, role: str = "user", speaker: str = "Ryan"):
    return {"text": text, "ts": ts, "role": role, "speaker": speaker}


def line_for(r, rowdict, row_id=1):
    entry = r._entry(row_id, "run-1", rowdict.get("role", "user"), rowdict)
    return entry.line


@pytest.fixture
def stamps_on(monkeypatch):
    monkeypatch.setenv(H.HISTORY_LINE_STAMPS_ENV, "1")


# ------------------------------------------------- the knob


def test_with_the_knob_off_the_line_is_byte_identical_to_today(monkeypatch):
    """The same guard shape as B.2's: the default must be provably unchanged."""
    monkeypatch.delenv(H.HISTORY_LINE_STAMPS_ENV, raising=False)
    assert H.history_line_stamps() is False
    assert line_for(region(), row("hello there", "2026-09-19T16:14:00Z")) == (
        "Ryan: hello there")


def test_the_knob_turns_them_on(monkeypatch):
    monkeypatch.setenv(H.HISTORY_LINE_STAMPS_ENV, "1")
    assert H.history_line_stamps() is True


# ------------------------------------------------- the stamp


def test_the_stamp_comes_from_the_rows_own_ts(stamps_on):
    #: 16:14Z is 09:14 in PDT, the robot's timezone here. The region's first
    #: line also opens with the day marker, per the ruling.
    assert line_for(region(), row("hello", "2026-09-19T16:14:00Z")) == (
        "--- Saturday 19 Sep ---\n09:14 Ryan: hello")


def test_the_same_row_renders_the_same_bytes_however_much_later(stamps_on):
    """**THIS IS WHAT KEEPS THE REGION CACHEABLE.** A stamp taken at render
    time would change every one of these lines on every turn, so the aligned
    region -- whose whole value is that its bytes do not move -- would be
    re-prefilled on every call.
    """
    r = row("hello", "2026-09-19T16:14:00Z")
    assert line_for(region(), r) == line_for(region(), r) == (
        "--- Saturday 19 Sep ---\n09:14 Ryan: hello")


def test_a_row_stamped_AHEAD_of_this_boxs_clock_still_renders_its_own_ts(stamps_on):
    """The reason this does not go through `row_epoch`.

    `row_epoch` clamps a future stamp to now, which is right for the silence
    timer it was written for and fatal here: the boxes' clocks are skewed by
    up to about 3 s and not by a constant, so a row stamped a second ahead
    would render at `now` -- and `now` moves on every render, so that one
    line's bytes would move on every turn and the seal would never hold.
    """
    ahead = datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=3)
    ts = ahead.strftime("%Y-%m-%dT%H:%M:%SZ")
    want = ahead.astimezone(TZ).strftime("%H:%M")

    assert line_for(region(), row("hi", ts)).endswith(f"{want} Ryan: hi")
    #: and `row_epoch`, asked the same row, gives the answer that would have
    #: moved -- the two readers differ, deliberately.
    assert H.row_epoch(row("hi", ts)) == pytest.approx(
        datetime.datetime.now(datetime.UTC).timestamp(), abs=5)


def test_a_row_with_no_usable_ts_gets_no_stamp_rather_than_an_invented_one(stamps_on):
    for bad in ({}, {"ts": ""}, {"ts": "not a date"}):
        r = {"text": "hi", "role": "user", "speaker": "Ryan", **bad}
        assert line_for(region(), r) == "Ryan: hi", bad


def test_the_stamp_is_in_the_robots_timezone(stamps_on):
    at = row("hi", "2026-09-19T16:14:00Z")
    assert line_for(region(tz=datetime.UTC), at).endswith("\n16:14 Ryan: hi")
    assert line_for(region(tz=TZ), at).endswith("\n09:14 Ryan: hi")


def test_it_is_zero_padded_so_the_column_does_not_move(stamps_on):
    r = region(tz=datetime.UTC)
    assert line_for(r, row("hi", "2026-09-19T04:07:00Z")).endswith("\n04:07 Ryan: hi")


# ------------------------------------------------- the day marker


def test_the_marker_appears_at_the_regions_start_and_at_every_date_change(stamps_on):
    """The planning session's ruling. The literal reading of the brief -- a
    marker only where a date CHANGES -- left the first line's date unstated,
    so every stamp before the first change was a dayless `09:14`."""
    r = region(tz=datetime.UTC)
    first = line_for(r, row("a", "2026-09-19T10:00:00Z"), 1)
    same = line_for(r, row("b", "2026-09-19T23:00:00Z"), 2)
    next_day = line_for(r, row("c", "2026-09-20T01:00:00Z"), 3)
    later = line_for(r, row("d", "2026-09-20T02:00:00Z"), 4)

    assert first == "--- Saturday 19 Sep ---\n10:00 Ryan: a", first
    assert "---" not in same, "and none again within the same day"
    assert next_day == "--- Sunday 20 Sep ---\n01:00 Ryan: c"
    assert "---" not in later, "and none on the second line of the new day"


def test_the_marker_is_not_written_when_the_knob_is_off(monkeypatch):
    monkeypatch.delenv(H.HISTORY_LINE_STAMPS_ENV, raising=False)
    r = region(tz=datetime.UTC)
    line_for(r, row("a", "2026-09-19T10:00:00Z"), 1)
    assert "---" not in line_for(r, row("b", "2026-09-20T10:00:00Z"), 2)


def test_the_day_boundary_is_the_robots_local_one_not_utc(stamps_on):
    """23:30 PDT and 00:30 PDT are different days to him though both are the
    20th in UTC."""
    r = region(tz=TZ)
    line_for(r, row("a", "2026-09-20T06:30:00Z"), 1)            # 23:30 PDT, the 19th
    crossed = line_for(r, row("b", "2026-09-20T07:30:00Z"), 2)  # 00:30 PDT, the 20th
    assert crossed == "--- Sunday 20 Sep ---\n00:30 Ryan: b"


def test_an_unstamped_row_does_not_move_the_day(stamps_on):
    """A row with no ts says nothing about the date, so it cannot suppress the
    next real row's marker or fire one of its own."""
    r = region(tz=datetime.UTC)
    line_for(r, row("a", "2026-09-19T10:00:00Z"), 1)
    assert line_for(r, {"text": "b", "role": "user", "speaker": "Ryan"}, 2) == "Ryan: b"
    #: and the marker that follows is the DATE CHANGE's, not a second start's
    assert line_for(r, row("c", "2026-09-20T10:00:00Z"), 3).startswith("--- Sunday 20 Sep ---\n")


# ------------------------------------------------- the cost, measured


def _tokenizer():
    import glob
    hits = glob.glob("/home/ryan/.cache/huggingface/hub/models--*Qwen3*/"
                     "snapshots/*/tokenizer.json")
    return hits[0] if hits else None


@pytest.mark.skipif(_tokenizer() is None, reason="no Qwen tokenizer on this box")
def test_the_cost_per_line_is_what_the_record_says():
    """Measured, not estimated -- the brief expected 3 to 4 and it is 5."""
    from tokenizers import Tokenizer

    t = Tokenizer.from_file(_tokenizer())

    def n(s: str) -> int:
        return len(t.encode(s, add_special_tokens=False).ids)

    plain = "Ryan: what did you make of the room this morning"
    assert n("09:14 " + plain) - n(plain) == 5, "five tokens a line"
    assert n(H.DAY_MARKER.format(day="Sunday 20 Sep") + "\n") == 8, "eight for the marker"


# ------------------------------------------------- the day survives nothing


def test_a_new_service_day_forgets_the_old_one(stamps_on):
    """`reset()` empties the region, so the day it held goes with the entries.

    **THE RESET MUST NOT CROSS A DATE TO MATTER, AND THAT IS THE WHOLE TEST.**
    The service day turns at 04:00 local, so the last line before a reset is
    often already on the SAME calendar date as the first line after it: he
    speaks at 01:30, the boundary fires, he speaks again at 09:00. With the day
    left behind, `day != self._last_day` is false and the new region opens with
    no marker at all -- while the same rows rebuilt from the store after a
    restart, where `_last_day` starts None, open with one. One set of rows, two
    spellings, and the rebuilt prefix misses the cache at that line and every
    byte after it.

    A reset that DOES cross a date hides the defect, because the stale day
    differs from the new one and a marker is printed either way; the first
    version of this test used 23:00 then 09:00 and passed against the leak.
    """
    r = region(tz=datetime.UTC)
    line_for(r, row("a", "2026-09-20T01:30:00Z"), 1)
    r.reset(boundary_seq=1)
    assert line_for(r, row("b", "2026-09-20T09:00:00Z"), 2) == (
        "--- Sunday 20 Sep ---\n09:00 Ryan: b")


def test_the_same_rows_render_the_same_bytes_however_the_region_got_there(stamps_on):
    """The property the reset fix exists for, asserted end to end: a region
    built across a day boundary and one rebuilt from its rows after a restart
    are the same bytes."""
    after = [row("b", "2026-09-20T09:00:00Z"), row("c", "2026-09-20T10:00:00Z")]

    live = region(tz=datetime.UTC)
    #: on the SAME date as `after`, which is the case the leak breaks
    line_for(live, row("a", "2026-09-20T01:30:00Z"), 1)
    live.reset(boundary_seq=1)
    built = [line_for(live, r, i) for i, r in enumerate(after, 2)]

    fresh = region(tz=datetime.UTC)
    rebuilt = [line_for(fresh, r, i) for i, r in enumerate(after, 2)]

    assert built == rebuilt


# ------------------------------------------------- the assembler's own wiring


def test_the_assembler_hands_the_region_a_tzinfo_and_not_the_zone_NAME(
        stamps_on, tmp_path):
    """THE FIRST TEST TO EXERCISE `ContextAssembler`'s WIRING OF THIS ARGUMENT.

    2026-09-28, and it cost Ryan six runs across twelve turns in which the
    robot answered nothing at all. B.5 passed `tz=self.tz` into
    `SessionHistory` (`assembly.py:890` as it shipped). But
    `ContextAssembler.tz` is a zone NAME -- `tz: str = DEFAULT_TZ`,
    "America/Vancouver" -- because `render_now` and the Now block take the name
    and call `ZoneInfo` themselves, while `SessionHistory.tz` is a
    `datetime.tzinfo | None` handed straight to
    `datetime.fromtimestamp(epoch, tz)` in `line_stamp`, `line_day` and
    `day_label`. So the string raised `TypeError: tzinfo argument must be None
    or of a tzinfo subclass, not type 'str'` inside `refresh_history`, on EVERY
    turn, before a single word of context could be assembled.

    **TWO COMPONENTS AGREED ON THE PARAMETER NAME AND DISAGREED ON ITS TYPE,
    AND A SHARED NAME IS NOT A SHARED TYPE.** The gap is narrower than "the
    wiring was untested", which is what this docstring first claimed: twelve
    call sites in four files DO drive `refresh_history`. They never raised
    because the raising lines sit behind `if history_line_stamps():`
    (`history.py:1297`), which defaults OFF in code and is on here by Ryan's
    word -- so the blast radius was boxes with `BRAIN_HISTORY_LINE_STAMPS` set,
    gx10-1 alone. Every knob-ON test above builds the region DIRECTLY and hands
    it a real `tzinfo`. The untested cell was knob-ON times the assembler's own
    wiring, and it is the cell this test occupies.

    So: the DEFAULT config, because the default is what shipped and what the
    robot ran -- a test that passed an explicit `tz` would miss this the same
    way -- and the REAL `SessionHistory` behind the REAL `HistorySource`,
    reached through `build`, the entry point the engine calls
    (`engine.py:3791 -> assembly.py:1083 -> :907 -> history.py:2202 -> :1254
    -> :1306 -> :732 line_day`). Nothing is stubbed on the history side; the
    only thing standing in is the store's own temp file.

    The stamp is asserted against the ROBOT'S zone and against the absence of
    the UTC spelling, so passing `None` -- which raises nothing and renders a
    plausible line seven hours wrong -- fails here too.
    """
    store = Store.open(tmp_path / "hexapod.db")
    try:
        asm = ContextAssembler(PROMPTS, history=HistorySource(store))
        store.append("turns", {"session_id": "reachy", "role": "user",
                               "text": "hello there", "speaker": "Ryan",
                               "run_id": "r1"}, writer="test")
        store.append("turns", {"session_id": "reachy", "role": "assistant",
                               "text": "hi", "run_id": "r1"}, writer="test")

        system = asm.build("next", session_id="reachy").messages[0]["content"]

        #: The store stamps `ts` itself, so what the line must say is computed
        #: from the row that was written rather than pinned to a literal.
        rows = store.query("turns", where={"session_id": "reachy"},
                           order="id asc", limit=2)
        at = H.line_epoch(rows[0])
        local = datetime.datetime.fromtimestamp(at, ZoneInfo(DEFAULT_TZ))
        assert f"{local:%H:%M} Ryan: hello there" in system
        assert H.DAY_MARKER.format(day=H.day_label(at, ZoneInfo(DEFAULT_TZ))) in system
        #: and NOT the UTC fallback: Vancouver is never at UTC+0.
        utc = datetime.datetime.fromtimestamp(at, datetime.UTC)
        assert f"{utc:%H:%M} Ryan: hello there" not in system
    finally:
        store.close()


def test_a_tzless_assembler_still_builds(stamps_on, tmp_path):
    """The falsy branch of the fix, which `ZoneInfo("")` would raise on.

    `tz` is a plain string on the assembler and nothing validates it, so an
    empty one has to mean "no zone" -- the region's own documented default --
    and not a second way for the history to stop a turn.
    """
    store = Store.open(tmp_path / "hexapod.db")
    try:
        asm = ContextAssembler(PROMPTS, tz="", history=HistorySource(store))
        store.append("turns", {"session_id": "reachy", "role": "user",
                               "text": "hello there", "speaker": "Ryan",
                               "run_id": "r1"}, writer="test")
        store.append("turns", {"session_id": "reachy", "role": "assistant",
                               "text": "hi", "run_id": "r1"}, writer="test")

        system = asm.build("next", session_id="reachy").messages[0]["content"]

        rows = store.query("turns", where={"session_id": "reachy"},
                           order="id asc", limit=2)
        at = H.line_epoch(rows[0])
        utc = datetime.datetime.fromtimestamp(at, datetime.UTC)
        assert f"{utc:%H:%M} Ryan: hello there" in system
    finally:
        store.close()
