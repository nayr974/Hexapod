"""BRIEF 973 (personality.md 5.3 and the console section; design
`docs/research/taste-depth-design-2026-12-11.md` 3.4): the console shows a
taste's depth, and its projects have a section of their own.

Ryan asked "did we add projects and tastes to the console?". 947b's view
served the depth fields and the page drew none of them; projects were an h3
inside Goals. What is held here, each store seeded by the faculty's own
writer (`taste.tick` with the real miner, 947b's apply as `replay_all` and
the mark, `taste_join.join`; `goals.mint` and `goals.save`, `pages.save_page`):

  * the taste view says whether the apply has run (`summary.depth_on`), and
    each taste carries, per occasion, the ROBOT'S LINE of it (an occasion
    keeps turn ids, never the line), the newest occasion's age, and the rows
    JOINED INTO it (the pointer names the survivor, so it is read off the
    whole row, not the page);
  * the `projects` domain is one item per project (active or archived) with
    its state, stages done of total, when last worked, its page's id and
    name, and each stage with its state;
  * the page draws both: before the apply what the readers read today,
    after it the depths, a row opening to its occasions, wordings and
    joined rows; Projects under "Goals and beliefs" beside Goals.
"""

from __future__ import annotations

import datetime as dt
import re
import time
from pathlib import Path
from typing import Any

import pytest
from brain.console import domain_views
from brain.mind_loop.loop import MindConfig
from brain.store import Store

from mind import goals, interests, pages, projects, taste, taste_join

REPO_ROOT = Path(__file__).resolve().parents[2]
PAGE = REPO_ROOT / "console" / "index.html"

NOW = time.time()
DAY = 86400.0
SESSION = MindConfig().session_id
KEY = taste.CONCEPT_PREFIX + "jazz"
LINE = "I really like jazz, the way it never sits still."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "console973.db") as handle:
        yield handle


def _turn(store: Any, role: str, text: str, *, at: float) -> int:
    turn_id = store.append("turns", {"session_id": SESSION, "role": role, "text": text},
                           writer="test")
    store._conn.execute("UPDATE turns SET ts = ? WHERE id = ?",
                        (dt.datetime.fromtimestamp(at, dt.UTC).isoformat(), turn_id))
    store._conn.commit()
    if role == "assistant":
        store.set_speech_outcome(turn_id, outcome="spoken", spoken_ms=1200, chunks=3,
                                 writer="test")
    return turn_id


def _likes_jazz(text: str, candidates: Any) -> taste.Verdict:
    return taste.Verdict(target="jazz", polarity=1, sincere=True, kind="topic",
                         answer="likes")


def _mined(store: Any, at: float) -> int:
    """One exchange about jazz, mined by the real miner: one occasion."""
    _turn(store, "user", "what do you make of jazz?", at=at)
    line = _turn(store, "assistant", LINE, at=at + 10)
    taste.tick(store, NOW, session_id=SESSION, classify=_likes_jazz, limit=500)
    return line


def _apply(store: Any) -> None:
    """947b's apply, on a store: the occasions replayed and the mark."""
    state = taste.load(store)
    taste.replay_all(state)
    state[taste.DEPTH_ON] = {"at": "t", "by": "test"}
    taste.refresh_lines(state)
    taste.save(store, state)


def _taste_item(got: dict, key: str) -> dict:
    return next(i for i in got["items"] if i["item_key"] == key)


def test_before_the_apply_a_taste_shows_its_occasions_with_the_robots_line(store):
    _mined(store, NOW - 3 * DAY)
    got = domain_views.mind_domain(store, "taste", now=NOW)
    assert got["summary"]["depth_on"] is False
    item = _taste_item(got, KEY)
    #: What the readers read today is still served beside the depth.
    assert item["charge"] is not None and "felt" in item and "conf" in item
    assert item["depth"]["L"] is None, "no depth before the apply"
    (occ,) = item["depth"]["occasions"]
    assert occ["lines"] == [LINE]
    assert item["last_occasion_age_s"] == pytest.approx(3 * DAY - 10, abs=30)
    assert item["joined_in"] == []


def test_after_the_apply_the_depths_and_the_rows_joined_into_it(store):
    _mined(store, NOW - 10 * DAY)
    state = taste.load(store)
    occ = {"key": "concept::bebop", "at": NOW - 2 * DAY, "sign": 1, "exchange": 999,
           "turns": [999], "words": "bebop", "from": "ledger"}
    state["targets"]["concept::bebop"] = {"label": "bebop", "charge": 0.5,
                                          taste.OCCASIONS: [occ]}
    taste.save(store, state)
    _apply(store)
    taste_join.join(store, "concept::bebop", KEY, now=NOW)
    got = domain_views.mind_domain(store, "taste", now=NOW)
    assert got["summary"]["depth_on"] is True
    item = _taste_item(got, KEY)
    for part in ("L", "K", "R", "F"):
        assert isinstance(item["depth"][part], float), part
    assert item["depth"]["sign"] == 1
    assert item["joined_in"] == [{"key": "concept::bebop", "label": "bebop"}]
    assert [o["lines"] for o in item["depth"]["occasions"]] == [[LINE]]
    #: The joined row says what it went into, and has nothing joined into it.
    joined = _taste_item(got, "concept::bebop")
    assert joined["depth"]["joined_into"] == KEY and joined["joined_in"] == []


def test_the_joined_rows_are_read_off_the_whole_row_not_the_page(store):
    """A page of one still names the rows joined into it."""
    _mined(store, NOW - 10 * DAY)
    state = taste.load(store)
    for n in range(3):
        state["targets"][f"concept::jazz {n}"] = {"label": f"jazz {n}",
                                                  taste.JOINED: KEY}
    taste.save(store, state)
    got = domain_views.mind_domain(store, "taste", now=NOW, limit=1)
    assert [i["item_key"] for i in got["items"]] == [KEY]
    assert sorted(j["key"] for j in got["items"][0]["joined_in"]) == [
        f"concept::jazz {n}" for n in range(3)]


STAGES = [
    {"what": "Write down what I already know about tide pool animals",
     "done_when": "a list of at least five animals with one line each"},
    {"what": "Compare how three of them survive the low tide",
     "done_when": "three animals compared on water, heat and hiding"},
    {"what": "Draft a short field guide page from the comparison",
     "done_when": "a draft page of about two hundred words exists"},
]


def _subject_page(store: Any, subject: str, at: float) -> dict:
    state = interests.load(store)
    interests.touch(state, subject, source=interests.SOURCE_THEME, ref="turn:1", now=at)
    interests.assign_ids(state)
    interests.save(store, state, now=at)
    entry = interests.find(interests.load(store), subject)
    page = pages.empty_page(entry[interests.ID_FIELD], name=subject)
    pages.save_page(store, page, now=at)
    return page


def _project(state: dict, subject: str, at: float, *, done: int, worked: float) -> dict:
    made = goals.mint(state, title=f"Make a field guide to {subject.lower()}", now=at,
                      kind="project", origin="self", motivation="I keep wondering",
                      next_step="Write down what I already know")
    assert made is not None
    made[goals.SUBJECT_FIELD] = subject
    made[projects.STAGES_FIELD] = [
        {**s, "state": projects.DONE, "done_at": dt.datetime.fromtimestamp(
            worked, dt.UTC).isoformat()} if i < done else {**s, "state": projects.OPEN}
        for i, s in enumerate(STAGES)]
    made[goals.STEP_AT_FIELD] = dt.datetime.fromtimestamp(worked, dt.UTC).isoformat()
    return made


def test_projects_are_their_own_domain_with_stages_and_a_page(store):
    page = _subject_page(store, "Tide pools", NOW - 5 * DAY)
    state = goals.load(store)
    tide = _project(state, "Tide pools", NOW - 5 * DAY, done=1, worked=NOW - 2 * DAY)
    plain = goals.mint(state, title="Learn the names of the birds at the feeder",
                       now=NOW - 5 * DAY, origin="self", motivation="they come every day",
                       next_step="look them up")
    assert plain is not None
    goals.save(store, state, now=NOW - DAY)
    got = domain_views.mind_domain(store, "projects", now=NOW)
    assert got["total"] == 1, "an ordinary goal is not a project"
    (item,) = got["items"]
    assert item["item_key"] == tide["id"] and item["text"] == tide["title"]
    assert item["state"] == goals.ACTIVE
    assert (item["done"], item["of"]) == (1, 3)
    assert item["last_worked_age_s"] == pytest.approx(2 * DAY, abs=5)
    assert item["page_id"] == page["id"] and item["page_name"] == "Tide pools"
    assert [s["state"] for s in item["stages"]] == [projects.DONE, "current", projects.OPEN]
    assert item["stages"][0]["done_age_s"] == pytest.approx(2 * DAY, abs=5)
    assert item["stages"][1]["done_age_s"] is None
    assert got["summary"] == {"n": 1, "by_state": {goals.ACTIVE: 1}, "stages_done": 1,
                              "stages": 3, "last_worked_age_s": pytest.approx(2 * DAY, abs=5)}
    #: Nothing was written by looking.
    assert goals.load(store)["goals"][0].get(goals.STEP_AT_FIELD) == tide[goals.STEP_AT_FIELD]


def test_projects_on_an_empty_store_say_not_written_yet(store):
    got = domain_views.mind_domain(store, "projects", now=NOW)
    assert got["items"] == [] and got["total"] is None and got["summary"] is None
    assert got["absent"]["projects"] == f"state {goals.STATE} has no row yet"


# ---- the page ----------------------------------------------------------------


def _script() -> str:
    return PAGE.read_text(encoding="utf-8")


def _faculty(script: str, name: str) -> str:
    block = script.split("const FACULTY = {", 1)[1].split("\n};", 1)[0]
    return block.split(f"\n  {name}: {{", 1)[1].split("\n  } },", 1)[0]


def test_the_tastes_table_shows_todays_readings_before_the_apply_and_the_depths_after():
    body = _faculty(_script(), "taste")
    assert "s.depth_on" in body
    for heading in ('"like or dislike"', '"strength"', '"lasting"', '"recent"', '"freshness"',
                    '"occasions"', '"last"', '"felt"', '"charge"', '"confidence"', '"times"'):
        assert heading in body, heading
    for field in ("depthOf(x).L", "depthOf(x).K", "depthOf(x).R", "depthOf(x).F",
                  "depthOf(x).sign", "D.said_as", "x.joined_in", "o.lines",
                  "x.last_occasion_age_s"):
        assert field in body, field
    #: The old note is gone: a charge is not what halves after the apply.
    assert "renewed halves in three weeks" not in body
    assert "lasting" in body.split('el("p", { class: "note dim2" }', 1)[1]


def test_projects_have_a_section_beside_goals_and_a_page_link():
    script = _script()
    assert re.search(r'\["Projects", Object\.assign\(mindSection\("projects", "think"\), '
                     r'\{ group: "Goals and beliefs", fig: "goals" \}\)\]', script)
    body = _faculty(script, "projects")
    for field in ("x.done", "x.of", "x.last_worked_age_s", "x.page_id", "x.stages", "x.state"):
        assert field in body, field
    assert '"#/remember/topic-pages?page=" + encodeURIComponent(x.page_id)' in body
    pages_view = script.split('VIEWS.push({ id: "pages"', 1)[1].split("\n}});", 1)[0]
    assert 'get("page")' in pages_view
    #: Goals points to Projects, no longer drawing each project's stages.
    assert '"project: " + (it.text' not in script
