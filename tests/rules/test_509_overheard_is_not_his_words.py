"""BRIEF 509: what the microphone overheard is not shown to the robot as his
words, and its own line ends with the conversation.

`personality.md` section 3 (what is admitted as his turn) and section 7.
Attribution only: nothing here changes when or how the robot speaks up
(decision 191), and overheard speech stays "think only".

STEP 0 (gx10-1, read-only, 2026-11-16 21:39Z, `bench`-free session `reachy`):
of his last 200 voice turns (2026-11-13T17:21Z .. 2026-11-16T20:14Z) all 200
have a `turn_request` row, and 138 of those prompts replayed at least one
`source='overheard'` row in their history (3 048 distinct lines), 130 of
them with a line under the name "Ryan" (1 894 distinct lines). Of those 130,
0 were during a track by the brain's own record (the newest `scrobble` is
2026-11-08T17:30Z; `state.mind.music.last_check` read `stopped`), so the
"Fix You" lines of r0e255b8bf936 (28141-28144) were not known to the brain as
music at all. THE LABEL IS APPLIED AT THE RENDER: the row stores
`source='overheard'` and the diarizer tag, and `SessionHistory._entry` put
the binder's name on it like any turn of his.

THE WIRING UNDER TEST: `RunEngine.overheard` -> `_record_heard_during_track`
(one `gateway` ledger row when `mind.music.playing` names a track) ->
`HistorySource.labelled` (`HEARD_DURING_KEY` on the copy) ->
`SessionHistory._entry` (`HEARD_LABEL` / `MUSIC_LABEL`); and
`own_line.block` -> `own_line.ended_after` (the inner life's
`conversation_ended` arming rows) -> `own_line.carried(..., ended=)`.

DOUBLES ONLY: a real `Store` under tmp_path, the 394 engine rig. Every arm
but the two marked PIN were SEEN TO FAIL on the pre-509 tree (61cdd09fb).
"""

from __future__ import annotations

import time

import pytest
from brain.context.history import (
    HEARD_LABEL,
    MUSIC_LABEL,
    HistorySource,
    SessionHistory,
)
from brain.mind_loop import inner_life
from brain.store import Store
from brain.turn import Turn
from brain.turn import binder as binder_mod
from mind.common import epoch

from mind import music
from tests.rules.test_499_what_it_found_reaches_him import FOUND, SESSION
from tests.rules.test_506_his_yeah_is_a_take_up_and_the_subject_continues import (
    OWN_LINE_SLOT,
    _assembler,
    _his,
    _robot,
    _slot,
    _told,
)
from tests.rules.test_speaker_binder import EPOCH, engine_for, face, write_feed

LYRIC = "When you try your best but you don't succeed"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-509.db") as handle:
        yield handle


def _history_lines(store) -> list[str]:
    history = SessionHistory(SESSION, block=10_000)
    HistorySource(store).refresh(history)
    #: An overheard row has no run: it joins the region when the next run's
    #: rows arrive, so one exchange of his is seeded after it.
    return [e.line for e in history.entries]


def _close(store) -> None:
    _his(store, "Yeah.", run="r-close")
    _robot(store, "Mm.", run="r-close")


def _bound_engine(store, tmp_path, *, his_face: bool = True):
    feed = tmp_path / "faces.json"
    write_feed(feed, [face("450ed9", label="Ryan", status="known")] if his_face else [])
    return engine_for(store, feed)


# --------------------------------------- (1) overheard is not his words


def test_an_overheard_line_renders_as_heard_in_the_room_not_under_his_name(store, tmp_path):
    """His voice, overheard (not addressed), bound to his face as 394 binds it:
    the history line is "heard in the room", never "Ryan:". RED on pre-509
    code: `_entry` rendered it under the binder's name, as turns 28141-28144
    were rendered in r0e255b8bf936's prompt."""
    engine = _bound_engine(store, tmp_path)
    row_id = engine.overheard(Turn(text="the kettle is on", speaker="speaker_1",
                                   speaker_epoch=EPOCH, session_id=SESSION))
    (row,) = store.query("turns", where={"id": row_id})
    assert binder_mod.label_for(store, row["speaker"], row["speaker_epoch"],
                                row["turn_seq"]) == "Ryan", "PIN: the row is his voice"
    _close(store)

    (line,) = [ln for ln in _history_lines(store) if "the kettle is on" in ln]

    assert f"{HEARD_LABEL}: the kettle is on" in line, line
    assert "Ryan:" not in line and "speaker_1:" not in line, line
    assert row["source"] == "overheard", "the row is not rewritten"


def test_a_lyric_line_during_a_playing_track_renders_as_the_music(store, tmp_path):
    """A track playing by the brain's own record (`music.scrobble`), and a line
    overheard that no speaker was identified for: rendered as the music, with
    the track. RED on pre-509 code: it rendered as `speaker_2:`."""
    music.scrobble(store, {"state": "playing", "title": "Fix You", "artist": "Coldplay",
                           "zone": "Office"}, now=time.time())
    engine = _bound_engine(store, tmp_path, his_face=False)
    engine.overheard(Turn(text=LYRIC, speaker="speaker_2", speaker_epoch=EPOCH,
                          session_id=SESSION))
    _close(store)

    (line,) = [ln for ln in _history_lines(store) if LYRIC in ln]

    assert MUSIC_LABEL in line and "Fix You" in line, line
    assert "speaker_2:" not in line and HEARD_LABEL not in line, line


def test_with_no_track_playing_an_unidentified_line_is_heard_in_the_room(store, tmp_path):
    """No track by the brain's record: the same unidentified line is heard in
    the room, not the music."""
    music.scrobble(store, {"state": "stopped", "title": "", "zone": "Office"},
                   now=time.time())
    engine = _bound_engine(store, tmp_path, his_face=False)
    engine.overheard(Turn(text=LYRIC, speaker="speaker_2", speaker_epoch=EPOCH,
                          session_id=SESSION))
    _close(store)

    (line,) = [ln for ln in _history_lines(store) if LYRIC in ln]

    assert f"{HEARD_LABEL}: {LYRIC}" in line, line


def test_an_admitted_turn_of_his_still_renders_under_his_name(store, tmp_path):
    """PIN: a voice turn of his, bound to his face, keeps "Ryan:"."""
    engine = _bound_engine(store, tmp_path)
    import asyncio

    async def say() -> None:
        await engine.submit(Turn(text="hello there", speaker="speaker_1",
                                 speaker_epoch=EPOCH, via=binder_mod.VIA_VOICE,
                                 session_id=SESSION))
        await engine.drain()

    asyncio.run(say())

    (line,) = [ln for ln in _history_lines(store) if "hello there" in ln]

    assert "Ryan: hello there" in line, line


# --------------------------------------- (2) the line ends with the conversation


def _conversation_ended(store) -> None:
    """The brain's own conversation-end signal: the inner life's arming row on
    the scene's `ended` edge (`inner_life.ended_arming_row`'s event/trigger)."""
    store.append("ledger", {"source": inner_life.LEDGER_SOURCE, "json": {
        "event": inner_life.ARMED_EVENT, "at": time.time(),
        "trigger": inner_life.TRIGGER_ENDED}}, writer="test.509")


def test_own_line_survives_a_301_s_pause_inside_one_conversation(store):
    """The line spoken 301 s before his "Yeah.", and no conversation end
    between: still carried. RED on pre-509 code: `AMBIENT_GAP_MIN_S` (300 s)
    ended it."""
    from brain.social import own_line

    _told(store)
    row = own_line.read(store)
    assert row, "no line kept"
    store.set("state", own_line.STATE_KEY, {"json": {**row, "at": row["at"] - 301.0}},
              writer="test.509")
    _his(store, "Yeah.", run="r-yeah")

    ctx = _assembler(store).build("Yeah.", session_id=SESSION)

    assert FOUND in _slot(ctx), ctx.slot_names


def test_own_line_ends_at_the_conversations_end(store):
    """He took the line up, the conversation then ENDED (the scene's edge), and
    his next "Yeah." is a new conversation: built without the line. RED on
    pre-509 code: with no 300 s gap the line was still carried."""
    _told(store)
    _his(store, "Yeah.", run="r-yeah")
    _robot(store, "It's about the master tape.", run="r-yeah")
    time.sleep(0.01)
    _conversation_ended(store)
    time.sleep(0.01)
    _his(store, "Yeah.", run="r-yeah-2")

    ctx = _assembler(store).build("Yeah.", session_id=SESSION)

    assert not _slot(ctx), ctx.slot_names


def test_an_end_before_he_answers_does_not_end_the_line(store):
    """PIN: the robot speaks up while no conversation is under way, so an `ended`
    edge between its line and his first answer (its own speech settling) is
    not the end of a conversation of his: his "Yeah." still carries it."""
    _told(store)
    time.sleep(0.01)
    _conversation_ended(store)
    time.sleep(0.01)
    _his(store, "Yeah.", run="r-yeah")

    ctx = _assembler(store).build("Yeah.", session_id=SESSION)

    assert OWN_LINE_SLOT in ctx.slot_names and FOUND in _slot(ctx), ctx.slot_names


def test_the_ending_is_read_from_the_row_not_a_clock():
    """`carried` takes the ends as data: a pause of any length between his
    turns is one conversation unless an end falls between them."""
    import datetime as _dt

    from brain.social import own_line

    base = time.time()

    def stamp(offset: float) -> str:
        at = _dt.datetime.fromtimestamp(base + offset, _dt.UTC)
        return at.isoformat(timespec="milliseconds").replace("+00:00", "Z")

    row = {"said": "I found what is behind the sticker.", "at": base}
    turns = [{"role": "user", "source": "voice", "text": "Yeah.", "ts": stamp(10.0)},
             {"role": "assistant", "text": "The tape.", "ts": stamp(12.0)},
             {"role": "user", "source": "voice", "text": "Go on.", "ts": stamp(18_000.0)}]
    assert epoch(turns[-1]["ts"]) == pytest.approx(base + 18_000.0, abs=0.01)
    assert own_line.carried(row, turns, ended=()) == (True, "")
    assert own_line.carried(row, turns, ended=(base + 5.0,)) == (True, "")
    assert own_line.carried(row, turns, ended=(base + 60.0,)) == (False, "conversation")
