"""BRIEF 823 (personality.md 3.4, the agenda): `followups`, the stage that
builds `reach.context`, took 2.75 s on live after 816 while the same stage
over the same store read-only took 0.13 to 0.27 s of CPU (gx10-1, cProfile,
`Store.open_read_only`).

The profile named, with 816's keep held, `reach.his_of` (the items' match
over his turns) and the window read; live, the stage's seconds went with the
rows it read (5,999, of which the window's 5,486 came in ONE `read_sql`).
`sqlite3` lets go of the GIL for every row it steps, and the brain's
collect shares it with some fifteen busy threads: each row cost a wait for
the GIL back. So the window is now read as ONE row (`json_group_array` of
the same columns, in the same order): one step, whatever the window holds.

And the open question of 816: the collect is the mind loop's, on the
brain's one `Store` (`Brain.store`, opened once), which is the store the
warm memory's keep was built on and handed for (`reach.hold_words`); the
`followups` line of the job row now carries the keep's counts
(`keep_hit`: turns whose words were held, `keep_made`: turns whose words
were made), so the live row says it.

No day is derived here: every turn is seeded relative to the test's own
"now" (the wall clock, so each clock arm moves both together).
"""

from __future__ import annotations

import sqlite3
import time
import types

import pytest
from brain.store import Store
from mind.common import iso, write_state

from brain import job_meter
from mind import agenda, followups, interests, people, reach
from mind import subject as subj
from tests.rules.live_state import no_live_state_dir  # noqa: F401

SESSION = "s823"
DAY_S = 86400.0
WINDOW_S = 30 * DAY_S
HIM = "id:Ryan"
NOUNS = ("lamp hallway garden tomato bicycle guitar kettle window shelf river "
         "bridge coffee printer keyboard monitor sweater camera tripod battery").split()


def _text(i: int) -> str:
    return (f"the {NOUNS[i % len(NOUNS)]} near the {NOUNS[(i * 7 + 3) % len(NOUNS)]} "
            f"number{i}")


def _insert(store, rows) -> list[int]:
    """`turns` rows with a chosen `ts`, through their own connection."""
    conn = sqlite3.connect(str(store.path))
    ids = []
    try:
        for ts, role, source, text, outcome in rows:
            cur = conn.execute(
                "INSERT INTO turns (ts, writer, session_id, role, source, text, "
                "speech_outcome) VALUES (?,?,?,?,?,?,?)",
                (iso(ts), "test-823", SESSION, role, source, text, outcome))
            ids.append(int(cur.lastrowid))
        conn.commit()
    finally:
        conn.close()
    return ids


def _seed(store, now: float, n: int) -> int:
    """`n` of his turns over the 30 days up to `now` and a spoken robot line
    before every tenth; the number of rows the window holds."""
    rows = []
    span = WINDOW_S - 3600.0
    for i in range(n):
        at = now - span + span * i / n
        if i % 10 == 0:
            rows.append((at - 1.0, "assistant", None, f"robot said {_text(i + 1)}", "spoken"))
        rows.append((at, "user", "voice", _text(i), None))
    _insert(store, rows)
    return len(rows)


def _flat(his, heard):
    return ([(t.id, t.at, t.words, t.before, t.text) for t in his],
            [(at, w) for at, w in heard])


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setenv(interests.SESSION_ENV, SESSION)
    reach._CACHE.clear()
    held = dict(reach._KEEPS)
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s
    reach._CACHE.clear()
    reach._KEEPS.clear()
    reach._KEEPS.update(held)


@pytest.fixture()
def him_here(store, monkeypatch):
    """He is in the room and the roster names him; one talk follow-up of his
    is due an hour before the test's now."""
    monkeypatch.setattr(people, "roster_key_for", lambda store, name, **kw: (HIM, ""))
    store.set("state", "social.scene", {"json": {"people": [{"who": HIM}]}}, writer="test")

    def due(now: float) -> None:
        write_state(store, followups.STATE, {"entries": [{
            "id": "e823", "kind": followups.KIND_TALK, "about": "the lamp in the hallway",
            "ask": "", "cites": [], "said": [], "day": "", "for_date": "",
            "due_at": now - 3600.0, "flag": "", "matters": "", "why": "test",
            "rank": 0, "consequence": 1.0, "dropped_cites": []}], "nights": {}},
            writer=followups.WRITER)

    return due


def _collect(store, now: float) -> dict:
    """One collect of the followups writer under a job meter: its line."""
    meter = job_meter.JobMeter("mind_agenda", time.monotonic)
    token = job_meter.bind(meter)
    try:
        agenda.collect(store, now=now, writers=(followups,), stage=job_meter.stage)
    finally:
        job_meter.unbind(token)
    return dict(meter.stages["followups"])


def _reference(store, *, now: float):
    """The window read row by row, as before 823, with words made fresh."""
    since = now - max(reach.HIS_WINDOW_S, reach.HEARD_WINDOW_S)
    marks = ",".join("?" for _ in subj.HIS_SOURCES)
    rows = [dict(r) for r in store.read_sql(
        reach.WINDOW_SQL_HEAD
        + f"(role = 'assistant' OR (role = 'user' AND source IN ({marks}))) ORDER BY id",
        (SESSION, iso(since), iso(now), *subj.HIS_SOURCES))]
    fake = types.SimpleNamespace(read_sql=lambda sql, params=(): rows)
    return rows, fake


def test_the_window_comes_back_from_the_store_as_one_row(store):
    """Each row the store steps is a GIL hand-off on a busy brain: the
    window's 2,200 turns come back in one row, and the context is the
    row-by-row read's, turn for turn."""
    now = time.time()
    seeded = _seed(store, now, 2000)
    got: list[int] = []
    real = store.read_sql

    def spy(sql, params=()):
        rows = real(sql, params)
        if "FROM turns" in sql and "MAX(id)" not in sql:
            got.append(len(rows))
        return rows

    store.read_sql = spy
    try:
        his, heard = reach._his_and_heard(store, now=now, session=SESSION)
    finally:
        del store.read_sql
    assert got == [1], f"the window came back as {got} rows (it holds {seeded})"
    assert len(his) == 2000 and len(heard) == 200
    rows, _fake = _reference(store, now=now)
    assert [t.id for t in his] == [int(r["id"]) for r in rows if r["role"] == "user"]
    assert [t.text for t in his] == [r["text"] for r in rows if r["role"] == "user"]


def test_the_one_row_read_equals_the_row_by_row_read_with_marks_and_odd_text(store):
    """Quotes, newlines, a NULL text, unicode, a superseded turn and a spoken
    line all read as the row-by-row read reads them."""
    now = time.time()
    _seed(store, now, 40)
    odd = ['he said "the lamp"\nthen\tleft', "café über naïve 🌱 garden", None,
           "back\\slash and {braces} [tags]"]
    ids = _insert(store, [(now - 50.0 + i, "user", "voice", t, None) for i, t in enumerate(odd)])
    _insert(store, [(now - 10.0, "assistant", None, "the lamp is on", "spoken")])
    conn = sqlite3.connect(str(store.path))
    try:
        conn.execute("UPDATE turns SET superseded_by = ? WHERE id = ?", (ids[1] + 100, ids[1]))
        conn.commit()
    finally:
        conn.close()
    rows, fake = _reference(store, now=now)
    want = reach._his_and_heard_rows(rows, keep=None)
    got = reach._his_and_heard(store, now=now, session=SESSION)
    assert _flat(*got) == _flat(*want)
    assert ids[1] not in {t.id for t in got[0]}


def test_the_followups_line_carries_the_keeps_hit_and_made_counts(store, him_here):
    now = time.time()
    seeded = _seed(store, now, 600)
    him_here(now)
    keep = reach.TurnWords(store)
    keep.build(now=now, session=SESSION)
    line = _collect(store, now)
    assert line.get("keep_hit") == seeded and line.get("keep_made") == 0, line
    (new,) = _insert(store, [(now + 5.0, "user", "voice", "the brand new aquarium filter", None)])
    line = _collect(store, now + 6.0)
    assert line.get("keep_hit") == seeded and line.get("keep_made") == 1, line


def test_a_collect_with_no_keep_held_says_so_on_its_line(store, him_here):
    now = time.time()
    seeded = _seed(store, now, 100)
    him_here(now)
    line = _collect(store, now)
    assert line.get("keep_hit") == 0 and line.get("keep_made") == seeded, line
    assert line.get("keep_none") == 1, line


def test_the_mind_loops_collect_makes_no_words_for_held_turns(store, him_here, monkeypatch):
    """816's open question, settled on the brain's own wiring: the warm
    memory's keep (`Brain._build_warm_memory`) and the mind loop
    (`Brain._build_mind`) are built on one `Store`, so a collect through the
    mind loop's store makes no words for a turn the keep holds."""
    from brain.app import Brain, Config

    brain = Brain(Config.from_env({"BRAIN_MIND_LOOP": "1", "BRAIN_PREFIX_WARM": "0"}))
    brain.store = store
    warm = brain._build_warm_memory(types.SimpleNamespace())
    loop = brain._build_mind()
    assert warm is not None and loop is not None
    now = time.time()
    seeded = _seed(store, now, 500)
    him_here(now)
    assert warm.build_turn_words(now=now) == seeded
    assert reach.keep_of(loop.store) is warm.turn_words
    seen: list[str] = []
    real = subj.words

    def spy(text):
        seen.append(str(text or ""))
        return real(text)

    monkeypatch.setattr(subj, "words", spy)
    line = _collect(loop.store, now)
    turn_texts = {r[0] for r in store.read_sql("SELECT text FROM turns")}
    assert [t for t in seen if t in turn_texts] == [], "words made for held turns"
    assert line.get("keep_hit") == seeded and line.get("keep_made") == 0, line
