"""Brief 411: the daily note's lines.

The first daily note (`memory/2026-11-07.md` on gx10-1, written by the nightly
`daily_digest` at 2026-11-08 08:45Z, read in the prelude on every turn since
the 08:58Z reseal) said:

    - Mood, and why: the room's quiet now; the room's quiet now; ... (5 times)
    - Speech: reachy: 98 of 104 replies spoken, ...
    - Objects in the room: glasses; glasses; shelf; ...; glasses (glasses 6, shelf 2)

and the digest's ledger row counted news=3 with no News line. The fixtures
below are those rows, read read-only from that store (`state.mind.daily_digest`
and `state.mind.briefing`, 11-08 12:30Z), so each arm fails on the tree before
411 for the reason the note was wrong.
"""

from __future__ import annotations

import datetime as _dt
import sqlite3
from datetime import date
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import iso, read_state, write_state

from mind import becoming, daynotes
from mind import music as music_engine

TZ_NAME = "America/Vancouver"
TZ = ZoneInfo(TZ_NAME)
DAY = date(2026, 11, 7)
NEXT = date(2026, 11, 8)

#: `state.mind.daily_digest.rows` for 2026-11-07, verbatim (gx10-1, read-only).
DIGEST_1107 = {
    "around": ["Ryan"],
    "music": [],
    "mood": ["the room's quiet now"] * 5,
    "news": [
        "y day, with storms expected to hit the Island this evening.",
        "## Highlights",
        "The Vancouver Canucks lost 4-2 to the Edmonton Oilers, with Draisaitl scoring "
        "twice. This loss comes amid frustrations regarding an atrocious icing call by "
        "the refs that contributed to the team's fifth straight loss.",
    ],
    "objects": ["glasses", "glasses", "shelf", "armchair", "bottle", "microphone_stand",
                "headphones", "glasses", "glasses", "glasses", "shelf", "glasses"],
    "speech": ["reachy: 98 of 104 replies spoken, 6 cancelled before any audio, "
               "12 cut off part-way"],
}

#: `state.mind.briefing.today` for 2026-11-07, verbatim (gx10-1, read-only).
BRIEFING_1107 = (
    "It is a rainy and windy day, with storms expected to hit the Island this evening.\n\n"
    "## Highlights\n\n"
    "The Vancouver Canucks lost 4-2 to the Edmonton Oilers, with Draisaitl scoring twice. "
    "This loss comes amid frustrations regarding an atrocious icing call by the refs that "
    "contributed to the team's fifth straight loss.\n\n"
    "Because you enjoy gaming, you might be interested to hear that re-releases of the "
    "*Wing Commander* and *Ultima* titles have hit Steam and GOG.\n\n"
    "The GVPL has launched a free take-home board game program, supported by a local board "
    "game cafe, which might interest you given your interest in tabletop games.\n\n"
    "In music news, the guitarist Richard Lloyd from the band Television has died at age 75."
    "\n\nA wind warning is in effect for Greater Victoria as gusts near 90 km/h are "
    "expected, especially near the water."
)


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.delenv(daynotes.MEMORY_DIR_ENV, raising=False)
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def local(day: date, hour: int, minute: int = 0) -> float:
    return _dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ).timestamp()


def note_of(store, day: date = DAY) -> str:
    root = daynotes.memory_root(store.path)
    return daynotes.note_path(root, day.isoformat()).read_text(encoding="utf-8")


def line_of(text: str, title: str) -> str:
    found = [ln for ln in text.splitlines() if ln.startswith(f"- {title}:")]
    assert len(found) == 1, (title, text)
    return found[0]


def items_of(line: str) -> list[str]:
    return line.split(": ", 1)[1].split("; ")


def sighting(store, label: str, at: float, n: int) -> None:
    store.append("ledger", {"source": "perception", "json": {
        "event": "object.enter", "key": f"obj:{label}:{n}", "label": label,
        "at": iso(at)}}, writer="perception")


#: BRIEF 415: the News row is feed headlines, which the briefing stores on
#: its row; 411's arms below read them rather than the summary's sentences.
HEADLINES_1107 = [
    "Canucks lose fifth straight, 4-2 to the Oilers (cbc.ca)",
    "Wing Commander and Ultima re-releases hit Steam and GOG (arstechnica.com)",
    "GVPL launches a take-home board game program (victoriabuzz.com)",
]


def add_turn(store, *, ts: float, session: str, role: str, seq: int,
             speaker: str | None = None, epoch: str | None = None,
             outcome: str | None = None) -> None:
    """A `turns` row with a chosen `ts` (the store stamps its own on append)."""
    conn = sqlite3.connect(str(store.path))
    try:
        conn.execute(
            "INSERT INTO turns (ts, writer, session_id, turn_seq, role, text, speaker,"
            " speaker_epoch, speech_outcome) VALUES (?,?,?,?,?,?,?,?,?)",
            (iso(ts), "test", session, seq, role, "x", speaker, epoch, outcome),
        )
        conn.commit()
    finally:
        conn.close()


# ------------------------------------------------- (1) every list is a set


def test_six_glasses_render_one_glasses_6(store):
    """11-07: twelve objects, glasses six times and shelf twice. BRIEF 415:
    seeded as the day's sightings (`object.enter`); BRIEF 419: rendered as
    each object's span, once, never a count."""
    for i, label in enumerate(DIGEST_1107["objects"]):
        sighting(store, label, local(DAY, 12, i), i)
    out = becoming.nightly_daily_digest(store, None, DAY, tz=TZ_NAME)
    line = line_of(note_of(store), "Objects in the room")
    items = items_of(line)
    assert items[0] == "glasses (from 12:00)" and "shelf (from 12:02)" in items, line
    assert len(items) == len(set(items)) == 6, line
    assert line.count("glasses") == 1, line
    #: the count the ledger writes is the set's size, the line's item count
    assert out["counts"]["objects"] == len(items)


def test_a_stored_digest_with_repeats_renders_as_a_set():
    """The render applies the rule too, so a pre-411 row is never repeated."""
    text = daynotes.render_note(DAY.isoformat(), DIGEST_1107, quiet=False)
    for line in text.splitlines()[2:]:
        items = items_of(line)
        assert len(items) == len(set(items)), line
    assert "glasses (6)" in text and "the room's quiet now (5)" in text, text
    assert text.count("the room's quiet now") == 1, text


# ------------------------------------------- a recurring mood, once, with its span


def test_a_mood_that_recurs_renders_once_with_its_span(store):
    nudges = [{"at": local(DAY, h, 0), "reason": "the room's quiet now", "source": "tick"}
              for h in (14, 15, 16, 17, 19)]
    nudges.insert(2, {"at": local(DAY, 15, 30), "reason": "Ryan laughed", "source": "turn"})
    write_state(store, "mind.mood", {"recent_nudges": nudges}, writer="t")
    becoming.nightly_daily_digest(store, None, DAY, tz=TZ_NAME)
    line = line_of(note_of(store), "Mood, and why")
    assert line.count("the room's quiet now") == 1, line
    assert "the room's quiet now (from 14:00 to 19:00)" in items_of(line), line
    assert "Ryan laughed" in items_of(line), line


# ------------------------------------------------------ (2) speech is by person


def test_the_speech_label_is_the_people_records_name(store):
    """11-07: `reachy:` (the session id). The diarizer's `speaker_1` is bound to
    Ryan for that turn; his entity spells him `Ryan`."""
    store.set("entities", "id:Ryan", {"kind": "person", "label": "Ryan",
                                      "last_seen": iso(local(DAY, 12))}, writer="t")
    store.set("speaker_bindings", "ep1:10:speaker_1",
              {"name": "ryan", "face_id": "f", "confidence": 0.9, "bound_by": "face",
               "seq_floor": 10}, writer="t")
    add_turn(store, ts=local(DAY, 12, 0), session="reachy", role="user", seq=10,
             speaker="speaker_1", epoch="ep1")
    add_turn(store, ts=local(DAY, 12, 1), session="reachy", role="assistant", seq=11,
             outcome="spoken")
    #: an unbound voice and a reply with no user turn before it: `someone`
    add_turn(store, ts=local(DAY, 13, 0), session="reachy", role="user", seq=12,
             speaker="speaker_2", epoch="ep1")
    add_turn(store, ts=local(DAY, 13, 1), session="reachy", role="assistant", seq=13,
             outcome="cancelled")
    add_turn(store, ts=local(DAY, 14, 1), session="other", role="assistant", seq=1,
             outcome="spoken")
    becoming.nightly_daily_digest(store, None, DAY, tz=TZ_NAME)
    line = line_of(note_of(store), "Speech")
    assert "reachy" not in line, line
    assert items_of(line) == [
        "Ryan: 1 of 1 replies spoken",
        "someone: 1 of 2 replies spoken, 1 cancelled before any audio",
    ], line


def test_a_binding_newer_than_the_turn_does_not_name_it(store):
    store.set("speaker_bindings", "ep1:10:speaker_1",
              {"name": "Ryan", "face_id": "f", "confidence": 0.9, "bound_by": "face",
               "seq_floor": 11}, writer="t")
    turn = {"speaker": "speaker_1", "speaker_epoch": "ep1", "turn_seq": 10}
    assert becoming.speaker_name(store, turn) == becoming.UNATTRIBUTED


# ------------------------------------------------------ (3) a count has its line


def test_news_3_renders_a_news_line_with_three_items(store):
    write_state(store, "mind.briefing", {"date": DAY.isoformat(), "today": BRIEFING_1107,
                                         "headlines": HEADLINES_1107,
                                         "status": "summarised"}, writer="t")
    out = becoming.nightly_daily_digest(store, None, DAY, tz=TZ_NAME)
    assert out["counts"]["news"] == 3, out
    items = items_of(line_of(note_of(store), "News"))
    assert items == HEADLINES_1107, items


def test_another_days_briefing_is_no_news_for_this_one(store):
    write_state(store, "mind.briefing", {"date": "2026-11-06", "today": BRIEFING_1107,
                                         "headlines": HEADLINES_1107}, writer="t")
    out = becoming.nightly_daily_digest(store, None, DAY, tz=TZ_NAME)
    assert out["counts"]["news"] == 0 and "- News:" not in note_of(store)


def test_the_briefings_late_merge_rewrites_the_note(store):
    """The briefing runs after the digest and merges its News row; the note
    is rendered from the merged row, so counts and lines agree."""
    write_state(store, "mind.mood", {"recent_nudges": [
        {"at": local(DAY, 9), "reason": "the light works"}]}, writer="t")
    becoming.nightly_daily_digest(store, None, DAY, tz=TZ_NAME)
    assert "- News:" not in note_of(store)
    music_engine.set_digest_row(store, "news", HEADLINES_1107, DAY)
    text = note_of(store)
    rows = read_state(store, becoming.DAILY_DIGEST_STATE)["rows"]
    for key, title in daynotes.NOTE_ROWS:
        if rows.get(key):
            assert len(items_of(line_of(text, title))) == len(rows[key]), (key, text)
        elif key != "around":  # an empty Around is its own "no one" line
            assert f"- {title}:" not in text, (key, text)


def test_every_digest_row_has_a_note_line():
    """A row the digest counts is a row the note can render."""
    import inspect

    #: BRIEF 420: the rows are built by `note_rows` (one day selection for all).
    src = inspect.getsource(becoming.note_rows)
    assert "note_rows(store, target_date, tz)" in inspect.getsource(
        becoming.nightly_daily_digest)
    for key in ("around", "music", "mood", "news", "objects", "speech"):
        assert f'"{key}":' in src
    assert {k for k, _ in daynotes.NOTE_ROWS} == {
        "around", "music", "mood", "news", "objects", "speech"}


# ------------------------------------------------------ the note under its ceiling


def big_rows() -> dict:
    return {
        "around": [f"Person{i}" for i in range(10)],
        "music": [f"A rather long song title number {i} — An artist with a long name"
                  for i in range(12)],
        "mood": [f"a reason that goes on and on about the room and the light {i}"
                 for i in range(5)],
        "news": [" ".join([f"word{n}"] * 40) for n in range(3)],
        "objects": [f"object_{i}" for i in range(40)],
        "speech": ["Ryan: 98 of 104 replies spoken, 6 cancelled before any audio"],
    }


def test_a_note_stays_under_its_ceiling_and_cuts_by_items():
    rows = big_rows()
    text = daynotes.render_note(DAY.isoformat(), rows, quiet=False)
    assert daynotes.note_tokens(text) <= daynotes.NOTE_TOKENS, daynotes.note_tokens(text)
    whole = {daynotes.clean_item(i) for row in rows.values() for i in row}
    for line in text.splitlines()[2:]:
        items = items_of(line)
        assert items, line
        for item in items:
            assert item in whole or (item.startswith("+") and item.endswith(" more")), item
    #: something was cut, and it said so
    assert "more" in text, text


def test_the_ceiling_leaves_the_prelude_room_for_its_wrapper(tmp_path):
    """The prelude charges the fence, the title and the guard to the file's
    300; a note at the ceiling must arrive whole, never clipped there."""
    from brain.context import prelude

    root = tmp_path / "memory"
    root.mkdir()
    text = daynotes.render_note(NEXT.isoformat(), big_rows(), quiet=False)
    (root / f"{NEXT.isoformat()}.md").write_text(text, encoding="utf-8")
    out = prelude.render_prelude(root, service_day=NEXT)
    assert len(out.sources) == 1
    assert text.strip() in out.text, out.text
    assert daynotes.NOTE_TOKENS < prelude.PRELUDE_FILE_TOKENS
    assert daynotes.note_tokens(text) == prelude.approx_tokens(text)


# --------------------------------------------- (4) the re-run path for 11-07


def test_the_next_nightly_rerenders_the_prior_note_from_its_digest(store):
    """11-07's digest and note as they are on the robot; the 11-08 nightly
    re-renders 11-07's note under this build's rules before writing its own."""
    write_state(store, becoming.DAILY_DIGEST_STATE,
                {"date": DAY.isoformat(), "rows": DIGEST_1107, "line": "", "quiet": False},
                writer="t")
    root = daynotes.memory_root(store.path)
    root.mkdir(parents=True)
    old = daynotes.note_path(root, DAY.isoformat())
    old.write_text("# 2026-11-07 (Saturday)\n\n- Mood, and why: "
                   + "; ".join(DIGEST_1107["mood"]) + "\n", encoding="utf-8")
    store.set("speaker_bindings", "ep1:10:speaker_1",
              {"name": "Ryan", "face_id": "f", "confidence": 0.9, "bound_by": "face",
               "seq_floor": 10}, writer="t")
    add_turn(store, ts=local(DAY, 12, 0), session="reachy", role="user", seq=10,
             speaker="speaker_1", epoch="ep1")
    add_turn(store, ts=local(DAY, 12, 1), session="reachy", role="assistant", seq=11,
             outcome="spoken")

    #: at 08:45Z the briefing row is still the prior day's (it runs after)
    write_state(store, "mind.briefing", {"date": DAY.isoformat(), "today": BRIEFING_1107,
                                         "headlines": HEADLINES_1107}, writer="t")
    #: BRIEF 415/419: the objects are re-derived from the day's sightings
    for i, label in enumerate(DIGEST_1107["objects"]):
        sighting(store, label, local(DAY, 13, i), i)

    out = becoming.nightly_daily_digest(store, None, NEXT, tz=TZ_NAME)
    assert out["note_rerendered"] == str(old), out
    text = old.read_text(encoding="utf-8")
    assert text.count("the room's quiet now") == 1 and "glasses (from 13:00)" in text, text
    assert items_of(line_of(text, "News")) == HEADLINES_1107, text
    assert "reachy" not in text and "Ryan: 1 of 1 replies spoken" in text, text
    assert daynotes.note_tokens(text) <= daynotes.NOTE_TOKENS
    assert daynotes.note_path(root, NEXT.isoformat()).is_file()


def test_the_rerun_path_never_mints_a_note_for_a_day_that_had_none(store):
    write_state(store, becoming.DAILY_DIGEST_STATE,
                {"date": DAY.isoformat(), "rows": DIGEST_1107, "quiet": False}, writer="t")
    out = becoming.nightly_daily_digest(store, None, NEXT, tz=TZ_NAME)
    assert out["note_rerendered"] is None
    assert not daynotes.note_path(daynotes.memory_root(store.path), DAY.isoformat()).exists()
