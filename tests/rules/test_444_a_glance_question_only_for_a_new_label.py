"""Brief 444: a glance question only for a new label.

438's finding 3: all 9 live `view.object` rows said a candle, figurine,
headphones, lamp, ... "has appeared where there was none", about labels the
`entities` table had held since 09-12 to 09-16 (headphones: 10,685 rows).
277's p90 rule let a KNOWN label returning after a gap mint a question that
called it new.

(1) A `view.object` question is minted only for a label the `entities` table
has never held before this sighting, worded as the event: "I haven't seen a
<label> in this room before." (2) A known label returning re-arms its open
row if there is one and otherwise writes nothing. (3) The decay pass archives
an open `view.object` row whose label the table held before the row's birth,
reason "known fixture". (4) RULING 2026-11-12 00:58Z: a goal's raise and reply
entries live in their own `heard` list, capped apart from the nightly notes.

Every instant is derived from the row the test seeded: `entities.ts` is
stamped by the store, so the sighting is placed relative to the stamp read
back. No date literal.
"""

from __future__ import annotations

import time
from typing import Any

import pytest
from brain.social.moment import VIEW_NEW_AFTER_S
from brain.store import Store
from mind.common import epoch, iso

from mind import curiosity, goals, residents, topics

LABEL = "headphones"
NEW_LABEL = "kettle"
KEY = f"{residents.CURIOSITY_PREFIX}view.object.{LABEL}"
NEW_KEY = f"{residents.CURIOSITY_PREFIX}view.object.{NEW_LABEL}"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "test-444.db") as handle:
        yield handle


def _entity(store, label: str, key: str | None = None) -> float:
    """One perception object row; returns its store-stamped birth (epoch)."""
    name = key or f"{label}-track-1"
    store.set("entities", name, {"kind": "object", "label": label,
                                 "last_seen": iso(time.time()), "confidence": 0.9},
              writer="test")
    return float(epoch(store.get("entities", name)["ts"]))


def _moment(store, now: float) -> Any:
    from brain.social import moment as moment_mod

    made = moment_mod.Moment.__new__(moment_mod.Moment)
    made._store = store              # noqa: SLF001
    made._view_noted = None          # noqa: SLF001
    made._wall = lambda: now         # noqa: SLF001
    made.curiosities_noted = 0
    return made


def _row(store, key: str) -> dict | None:
    got = store.get("state", key)
    return dict(got["json"]) if got else None


def _notes(store) -> list[dict]:
    return [r for r in store.query("ledger", where={"source": residents.MEMORY_SOURCE})
            if (r.get("json") or r).get("event") == "note_curiosity"]


# ------------------------------------------------------- (1) a new label


def test_A_LABEL_WITH_NO_ENTITY_ROW_MINTS_THE_NEW_WORDING(store):
    now = time.time()
    _moment(store, now)._note_view(why="object", subject=NEW_LABEL)   # noqa: SLF001
    row = _row(store, NEW_KEY)
    assert row is not None
    assert row["question"] == f"I haven't seen a {NEW_LABEL} in this room before."
    assert row["kind"] == residents.KIND_VIEW_OBJECT


def test_THIS_SIGHTINGS_OWN_ENTITY_ROW_DOES_NOT_MAKE_THE_LABEL_KNOWN(store):
    """Perception writes the row before the brain sees the payload."""
    born = _entity(store, NEW_LABEL)
    _moment(store, born + 1.0)._note_view(why="object", subject=NEW_LABEL)  # noqa: SLF001
    row = _row(store, NEW_KEY)
    assert row is not None and row["question"].startswith("I haven't seen a")


# ------------------------------------------------- (2) a known label returns


def test_A_KNOWN_LABEL_RETURNING_MINTS_NOTHING_when_no_row_is_open(store):
    born = _entity(store, LABEL)
    sighting = born + VIEW_NEW_AFTER_S + 1.0
    before = len(_notes(store))
    _moment(store, sighting)._note_view(why="object", subject=LABEL)   # noqa: SLF001
    assert _row(store, KEY) is None
    assert len(_notes(store)) == before


def test_A_KNOWN_LABEL_RETURNING_RE_ARMS_ITS_OPEN_ROW_and_mints_none_beside_it(store):
    born = _entity(store, LABEL)
    _entity(store, "lamp")
    old = "A headphones has appeared where there was none"
    store.set("state", KEY, {"json": {
        "question": old, "status": "open", "kind": residents.KIND_VIEW_OBJECT,
        "topic": LABEL, "origin": residents.VIEW_ORIGIN, "times": 3,
        "first_seen": iso(born + 1.0)}}, writer="test")
    sighting = born + VIEW_NEW_AFTER_S + 1.0
    _moment(store, sighting)._note_view(why="object", subject=LABEL)   # noqa: SLF001
    row = _row(store, KEY)
    assert row["times"] == 4
    assert row["status"] == "open"
    assert row["last_touched_ts"] == sighting
    assert "I haven't seen" not in row["question"]
    #: the same sighting's other known label, with no open row, writes nothing
    _moment(store, sighting)._note_view(why="object", subject="lamp")   # noqa: SLF001
    assert _row(store, f"{residents.CURIOSITY_PREFIX}view.object.lamp") is None


def test_A_KNOWN_LABEL_DOES_NOT_TOUCH_AN_ARCHIVED_ROW(store):
    born = _entity(store, LABEL)
    store.set("state", KEY, {"json": {
        "question": "x", "status": "archived", "kind": residents.KIND_VIEW_OBJECT,
        "topic": LABEL, "times": 3}}, writer="test")
    _moment(store, born + VIEW_NEW_AFTER_S + 1.0)._note_view(  # noqa: SLF001
        why="object", subject=LABEL)
    assert _row(store, KEY)["times"] == 3


def test_THE_SIGHTING_BOUND_IS_277S_P90():
    assert residents.VIEW_SIGHTING_S == VIEW_NEW_AFTER_S


@pytest.mark.parametrize("label", ["", "   ", None, 7])
def test_THE_PREDICATE_REFUSES_A_BAD_LABEL_at_its_boundary(store, label):
    assert residents.label_held_before(store, label, time.time()) is None


def test_APPEARED_HAS_LEFT_THE_CODE():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    for rel in ("brain/src/brain/social/moment.py", "mind/src/mind/topics.py",
                "brain/src/brain/mind_loop/brief.py"):
        assert "appeared where" not in (root / rel).read_text(), rel


# ------------------------------------------------------ (3) the decay pass


def test_THE_DECAY_PASS_ARCHIVES_A_KNOWN_FIXTURE_AND_LEAVES_A_NEW_ONE(store):
    born = _entity(store, LABEL)
    birth = born + VIEW_NEW_AFTER_S + 1.0
    for key, label in ((KEY, LABEL), (NEW_KEY, NEW_LABEL)):
        store.set("state", key, {"json": {
            "question": f"q {label}", "status": "open", "salience": 0.3,
            "kind": residents.KIND_VIEW_OBJECT, "topic": label,
            "origin": residents.VIEW_ORIGIN, "ephemeral": False,
            "first_seen": iso(birth), "last_touched_ts": birth,
            "last_decay_ts": birth}}, writer="test")
    now = birth + 60.0
    curiosity.decay_curiosities(store, now)
    known, new = _row(store, KEY), _row(store, NEW_KEY)
    assert known["status"] == "archived"
    assert known["archived_why"] == residents.KNOWN_FIXTURE
    assert residents.KNOWN_FIXTURE == "known fixture"
    assert new["status"] == "open"
    rows = [r for r in store.query("ledger", where={"source": curiosity.LEDGER_SOURCE})
            if (r.get("json") or r).get("event") == curiosity.DECAY_EVENT]
    archived = (rows[-1].get("json") or rows[-1])["archived"]
    assert archived == {"known fixture": 1}
    drops = [r.get("json") or r for r in store.query(
        "ledger", where={"source": residents.MEMORY_SOURCE})
        if (r.get("json") or r).get("event") == "curiosity.drop"]
    assert [d["kind"] for d in drops] == ["known fixture"]


# ------------------------------------------ topics.py's exclusion still holds


def test_A_NEW_LABEL_GLANCE_IS_STILL_NOT_A_TOPIC(store):
    now = time.time()
    _moment(store, now)._note_view(why="object", subject=NEW_LABEL)   # noqa: SLF001
    row = _row(store, NEW_KEY)
    assert row["question"] == f"I haven't seen a {NEW_LABEL} in this room before."
    assert topics.is_topic(NEW_KEY, row, now) is False
    assert NEW_KEY not in [k for k, _ in topics.live(store, now)]


# ---------------------------------------- (4) a goal's heard list (ruling)


def test_A_REPLY_IS_STILL_RENDERED_AFTER_FIVE_NIGHTLY_NOTES(store):
    state = goals.empty_state()
    t0 = time.time() - 6 * 86400.0
    goal = goals.mint(state, title="Find out whether he likes Atlas Sound", now=t0,
                      next_step="Message Ryan about Atlas Sound")
    goals.save(store, state, now=t0)
    goals.raised(store, goal["id"], now=t0 + 1.0, said="Have you heard Atlas Sound?",
                 turn=11)
    goals.heard(store, goal["id"], "Who's Atlas Sound?", turn=12, at=t0 + 20.0)
    for night in range(5):
        state = goals.load(store)
        g = goals.find(state, goal["id"])
        goals.apply_update(state, g, {"progress_note": f"night {night} note"},
                           now=t0 + (night + 1) * 86400.0)
        goals.save(store, state, now=t0 + (night + 1) * 86400.0)
    g = goals.find(goals.load(store), goal["id"])
    assert len(g["log"]) == goals.LOG_KEEP
    text = goals.current_goals_str(goals.load(store))
    assert "he said: Who's Atlas Sound? (turn 12)" in text, text
    assert "raised with him: Have you heard Atlas Sound? (turn 11)" in text, text
    assert "night 4 note" in text, text
    assert "night 0 note" not in text


def test_THE_HEARD_LIST_IS_CAPPED_AT_8_ON_ITS_OWN(store):
    state = goals.empty_state()
    t0 = time.time() - 86400.0
    goal = goals.mint(state, title="Ask him about a record", now=t0)
    goals.save(store, state, now=t0)
    for i in range(10):
        goals.heard(store, goal["id"], f"reply {i}", turn=100 + i, at=t0 + i)
    g = goals.find(goals.load(store), goal["id"])
    assert [e["turn"] for e in g.get("heard", [])] == list(range(102, 110))
    assert g["log"] == []
    assert goals.HEARD_KEEP == 8
