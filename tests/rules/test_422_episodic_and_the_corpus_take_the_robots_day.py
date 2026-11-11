"""Brief 422: episodic and the comprehension corpus take the robot's day.

420 moved the night's note to the robot's day (`daynotes.note_day_bounds`,
04:00 to 04:00 local) and left the episodic day and the corpus the digest
comprehends on the calendar day (`becoming.on_day`), so a 00:30 moment sat in
one day's note and the other day's episode.

(1) ONE DAY: every row selection in `episodic.py` and in `gather_corpus`'s legs
takes `note_day_bounds`; the calendar `on_day` is called from neither (the AST
arm below). (2) `nightly.target_date_for` stays the owner of which day the
night works on: every day here is derived from a seeded row by it. (3) The
week chapter keys on the robot's day, so a Monday 00:30 row is the previous
week's. (4) `/health.mind.episodic.day` names `robot_day` and its bounds.

No date literal: each test seeds a row at a local wall time derived from the
clock and asks `nightly.target_date_for` which robot's day the row is in. The
zone is the one handed to the code, never the host's, so `make test-clock`'s
offsets do not move it.
"""

from __future__ import annotations

import ast
import datetime as _dt
import pathlib
import sqlite3
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import iso, write_state
from mind.nightly import Digest as Context

from brain import row_keys
from mind import becoming, daynotes, episodic, nightly
from mind import music as music_engine

TZ_NAME = "America/Vancouver"
TZ = ZoneInfo(TZ_NAME)
MIND_SRC = pathlib.Path(becoming.__file__).resolve().parent

DIGEST = {
    "day_summary": "A day in the room.",
    "events": ["something happened"],
    "people": [],
    "emotional_texture": "calm",
    "themes": [],
    "reactions": [],
    "questions": [],
    "intentions": [],
}


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.delenv(daynotes.MEMORY_DIR_ENV, raising=False)
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


class Gateway:
    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        self.calls.append({"consumer": consumer, "messages": messages})
        if not self.replies:
            raise RuntimeError("no reply queued")
        return self.replies.pop(0)


def curation() -> dict[str, Any]:
    return {"threads": [], "today_threads": [], "revise": [], "lately": "",
            "lately_line": ""}


def wall(day: _dt.date, hour: int, minute: int = 0) -> float:
    """`hour:minute` local on the calendar date `day`, in the zone the code is handed."""
    return _dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ).timestamp()


def robot_day_of(at: float) -> _dt.date:
    """The robot's day a row at `at` belongs to, by the rule production uses."""
    return nightly.target_date_for(_dt.datetime.fromtimestamp(at, TZ))


def a_calendar_day() -> _dt.date:
    """A calendar date well over, from the clock (never typed)."""
    return (_dt.datetime.now(TZ) - _dt.timedelta(days=5)).date()


def mark(store, text: str, at: float) -> None:
    store.append("ledger", {"source": episodic.MEMORY_SOURCE, "json": {
        "event": episodic.MARK_EVENT, "moment": text, "significance": "normal",
        "at": iso(at)}}, writer="t")


def add_turn(store, *, ts: float, text: str, seq: int) -> None:
    conn = sqlite3.connect(str(store.path))
    try:
        conn.execute(
            "INSERT INTO turns (ts, writer, session_id, turn_seq, role, text, speaker,"
            " speech_outcome) VALUES (?,?,?,?,?,?,?,?)",
            (iso(ts), "test", "reachy", seq, "user", text, "Ryan", None))
        conn.commit()
    finally:
        conn.close()


def seed_corpus_moment(store, at: float, tag: str, seq: int) -> None:
    """One row for every corpus leg that selects by day, at `at`, named by `tag`."""
    add_turn(store, ts=at, text=f"line{tag}", seq=seq)
    nudges = (becoming.read_state(store, "mind.mood") or {}).get("recent_nudges") or []
    write_state(store, "mind.mood", {"recent_nudges": [
        *nudges, {"at": at, "reason": f"mood{tag}"}]}, writer="t")
    store.append("ledger", {"source": music_engine.LEDGER_SOURCE, "json": {
        "event": "scrobble", "at": iso(at), "artist": "X", "title": f"Song{tag}",
        "album": ""}}, writer="integration")
    store.append("ledger", {"source": "perception", "json": {
        "ts": iso(at), "names": [f"Visitor{tag}"], "action": f"waved{tag}",
        "target": f"thing{tag}"}}, writer="perception")


def corpus_words(sections: dict[str, Any]) -> str:
    return " ".join([
        sections["log"]["today"],
        *(n["reason"] for n in sections["mood"]["nudges"]),
        *sections["present"]["names"],
        *(t["title"] for t in sections["music"]),
        *sections["actions"]["counts"], *sections["actions"]["noticed"],
    ])


# --------------------------------------------------- (1) one day: episodic


def test_a_0030_moment_lands_in_the_previous_robot_days_episode(store):
    at = wall(a_calendar_day(), 0, 30)
    day = robot_day_of(at)
    assert day == _dt.datetime.fromtimestamp(at, TZ).date() - _dt.timedelta(days=1)
    mark(store, "the 00:30 moment", at)
    write_state(store, "mind.mood", {"recent_nudges": [
        {"at": at, "reason": "a jolt", "dv": 0.5, "da": 0.0}]}, writer="t")

    out = episodic.nightly(store, Context(target_date=day, data=dict(DIGEST),
                                          gateway=Gateway(curation())), day, tz=TZ_NAME)
    assert out["marks"] == 1, out
    episode = episodic.episode_for(episodic.load(store), day.isoformat())
    assert f"{episodic.MARK_BULLET} the 00:30 moment" in episode["beats"], episode
    assert episodic.mood_peak(becoming.read_state(store, "mind.mood"), day.isoformat(),
                              tz=TZ_NAME) == pytest.approx(0.5)

    calendar = day + _dt.timedelta(days=1)
    later = episodic.nightly(store, Context(target_date=calendar, data=dict(DIGEST),
                                            gateway=Gateway(curation())),
                             calendar, tz=TZ_NAME)
    assert later["marks"] == 0, later
    assert episodic.mood_peak(becoming.read_state(store, "mind.mood"),
                              calendar.isoformat(), tz=TZ_NAME) == 0.0


# ----------------------------------------------------- (1) one day: corpus


def test_a_0359_turn_is_in_that_corpus_and_a_0400_turn_is_in_the_next(store):
    calendar = a_calendar_day()
    before, after = wall(calendar, 3, 59), wall(calendar, 4, 0)
    seed_corpus_moment(store, before, "a", 10)
    seed_corpus_moment(store, after, "b", 20)
    first, second = robot_day_of(before), robot_day_of(after)
    assert second == first + _dt.timedelta(days=1)

    words = corpus_words(becoming.gather_corpus(store, first, tz=TZ_NAME))
    for item in ("linea", "mooda", "Visitora", "Songa", "waveda", "thinga"):
        assert item in words, (item, words)
    assert not any(t in words for t in ("lineb", "moodb", "Visitorb", "Songb", "wavedb")), \
        words

    words = corpus_words(becoming.gather_corpus(store, second, tz=TZ_NAME))
    for item in ("lineb", "moodb", "Visitorb", "Songb", "wavedb", "thingb"):
        assert item in words, (item, words)
    assert not any(t in words for t in ("linea", "mooda", "Visitora", "Songa", "waveda")), \
        words


# ------------------------------------------------- (3) the week's chapter


def test_a_monday_0030_row_is_in_the_previous_weeks_chapter(store):
    some = a_calendar_day() - _dt.timedelta(days=7)
    monday = some - _dt.timedelta(days=some.weekday())
    at = wall(monday, 0, 30)
    sunday = robot_day_of(at)
    row_week = _dt.datetime.fromtimestamp(at, TZ).date().isocalendar()
    assert sunday.isocalendar()[:2] != row_week[:2]

    mark(store, "the late Sunday night", at)
    episodic.nightly(store, Context(target_date=sunday, data=dict(DIGEST),
                                    gateway=Gateway(curation())), sunday, tz=TZ_NAME)
    following = sunday + _dt.timedelta(days=1)
    gateway = Gateway(curation(), {"title": "A week", "summary": "It went by."})
    out = episodic.nightly(store, Context(target_date=following, data=dict(DIGEST),
                                          gateway=gateway), following, tz=TZ_NAME)

    year, week, _ = sunday.isocalendar()
    assert out["chapter"] == f"{year}-W{week:02d}", out
    chapter_call = next(c for c in gateway.calls if c["consumer"] == "episodic.chapter")
    assert "the late Sunday night" in chapter_call["messages"][-1]["content"]
    assert out["marks"] == 0, "the row is Sunday's, not the Monday's"


# --------------------------------------------------------- (1) the AST arm

#: The calendar day's selectors. `local_date` is one too when it is compared
#: against a day (episodic's `mood_peak` did), so episodic may not call it.
CALENDAR = frozenset({"on_day", "day_bounds"})


def _called(node: ast.AST) -> set[str]:
    out = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            fn = sub.func
            out.add(fn.id if isinstance(fn, ast.Name)
                    else fn.attr if isinstance(fn, ast.Attribute) else "")
    return out


def calendar_calls_in_episodic(source: str) -> set[str]:
    return _called(ast.parse(source)) & (CALENDAR | {"local_date"})


def calendar_calls_in_the_corpus(source: str) -> dict[str, set[str]]:
    """Every `gather_corpus` leg (read off its own table) and every module
    function they reach, with the calendar selectors each one calls."""
    tree = ast.parse(source)
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    legs = {e.elts[1].id for e in ast.walk(funcs["gather_corpus"])
            if isinstance(e, ast.Tuple) and len(e.elts) == 2
            and isinstance(e.elts[0], ast.Constant) and isinstance(e.elts[1], ast.Name)}
    assert len(legs) == 9, legs
    seen: dict[str, set[str]] = {}
    todo = sorted(legs)
    while todo:
        name = todo.pop()
        if name in seen or name not in funcs:
            continue
        calls = _called(funcs[name])
        seen[name] = calls & CALENDAR
        todo.extend(c for c in calls if c in funcs)
    assert {"_turns_for", "_perception_rows"} <= set(seen), sorted(seen)
    return {k: v for k, v in seen.items() if v}


def calendar_calls_in_people(source: str) -> dict[str, set[str]]:
    """BRIEF 431: the arm over `people.py`. Every module function with the
    calendar selectors it calls, and `<import>` for a calendar selector the
    module imports at all. `local_date` is NOT one here: `note_seen` writes
    `seen_days` with it, which holds calendar dates by contract."""
    tree = ast.parse(source)
    out: dict[str, set[str]] = {}
    imported = {a.asname or a.name for n in ast.walk(tree)
                if isinstance(n, ast.ImportFrom) for a in n.names} & CALENDAR
    if imported:
        out["<import>"] = imported
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            calls = _called(node) & CALENDAR
            if calls:
                out[node.name] = calls
    return out


def test_neither_module_calls_the_calendar_day_for_a_days_rows():
    assert calendar_calls_in_episodic(
        (MIND_SRC / "episodic.py").read_text(encoding="utf-8")) == set()
    assert calendar_calls_in_the_corpus(
        (MIND_SRC / "becoming.py").read_text(encoding="utf-8")) == {}
    #: BRIEF 431: and the people roster the two of them call.
    assert calendar_calls_in_people(
        (MIND_SRC / "people.py").read_text(encoding="utf-8")) == {}


def test_the_ast_arm_goes_red_when_a_calendar_on_day_is_reintroduced():
    source = (MIND_SRC / "becoming.py").read_text(encoding="utf-8")
    anchor = "def _corpus_music(store: StoreLike, target_date: _date, tz: str)" \
             " -> list[dict[str, Any]]:\n"
    assert anchor in source
    broken = source.replace(anchor, anchor + "    on_day(0, target_date, tz=tz)\n")
    assert calendar_calls_in_the_corpus(broken) == {"_corpus_music": {"on_day"}}
    source = (MIND_SRC / "episodic.py").read_text(encoding="utf-8")
    broken = source + "\n\ndef _x(d):\n    return on_day(0, d)\n"
    assert calendar_calls_in_episodic(broken) == {"on_day"}


# ------------------------------------------------------------ (4) /health


def test_health_names_the_robots_day_and_the_bounds_it_used(store):
    from brain.mind_loop.loop import MindConfig, MindLoop

    at = wall(a_calendar_day(), 2, 0)
    day = robot_day_of(at)
    mark(store, "a moment", at)
    assert episodic.health(store) == {"day": None}
    episodic.nightly(store, Context(target_date=day, data=dict(DIGEST),
                                    gateway=Gateway(curation())), day, tz=TZ_NAME)
    got = episodic.health(store)
    assert set(got) == set(episodic.HEALTH_KEYS)
    start, end = daynotes.note_day_bounds(day, TZ_NAME)
    assert got["day"] == {"robot_day": day.isoformat(), "start": iso(start), "end": iso(end)}
    assert set(got["day"]) == set(episodic.HEALTH_DAY_KEYS)
    assert start <= at < end

    mind = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True), clock=lambda: at)
    assert mind._episodic_health() == got
    #: a NESTED key under `mind`: `HEALTH_WRITES` is the top-level surface and
    #: is unchanged by it (`test_row_keys` holds it equal to `Brain.health()`).
    assert row_keys.HEALTH_MIND in row_keys.HEALTH_WRITES
    assert "episodic" not in row_keys.HEALTH_WRITES
