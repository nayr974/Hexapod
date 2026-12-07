"""BRIEF 763 (9): the 738 and 734 repair tools are safe to run a second time.

* `repair_738_taken_up`: a flag an earlier repair row named is not offered
  again (a second run has nothing to do), and unstamping an old line's answer
  leaves TODAY's reach-out count alone (`reach_out.unanswered` read the day
  from the stamp's own time, so a stamp from an earlier day reset the count).
* `repair_738_thoughts` and `repair_734`: the ledger row is written AFTER the
  changes, from what was done (a ref that was skipped is not named), and what
  an earlier repair row named is not offered again.
"""

from __future__ import annotations

import pytest
from brain.store import Store

from mind import interests, pages, reach_out

from . import test_734_what_it_found_about_a_named_subject_gets_its_page as t734
from . import test_738_a_thought_is_not_a_fact_about_a_person as t738th
from . import test_738_taken_up_means_taken_up as t738up
from .pages_harness import wall


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "repairs-763.db") as handle:
        yield handle


ALL = "2000-01-01T00:00:00"


def _rows(store, source, event):
    return [r for r in store.query("ledger", where={"source": source}, order="id")
            if (r.get("json") or {}).get("event") == event]


# ------------------------------------------------------- repair_738_taken_up


def _challenge(store):
    """A challenge flagged taken up, its answer stamp still in the row."""
    line, at = t738up._robot_line(store, "I asked you straight whether the head wobbles "
                                         "bother you.")
    his, h = t738up._his(store, "When did you ask that?", "r-47720")
    reach_out.spend(store, now=at, ref=t738up.REF, caller="topic")
    reach_out.answered(store, ref=t738up.REF, at=h)
    t738up._flag(store, line, his, h)
    return line, his, h


def test_a_second_taken_up_repair_has_nothing_to_do(store):
    _challenge(store)
    tool = t738up._tool()
    dry = tool.plan(store, since=ALL)
    assert dry["counts"] == [1, 0, 0, 1], dry
    assert tool.apply(store, since=ALL, dry=dry)["written"]
    again = tool.plan(store, since=ALL)
    assert again["counts"] == [0, 0, 0, 0], again
    assert not tool.apply(store, since=ALL, dry=again)["written"]
    assert len(_rows(store, tool.SOURCE, tool.EVENT)) == 1


def test_unstamping_an_earlier_days_answer_keeps_todays_count(store):
    line, his, h = _challenge(store)
    #: The stamp is from an earlier robot-day; today two lines were spent.
    old = h - 2 * 86400.0
    #: "Today" is the robot-day of the repair's own run (`now`), not of the
    #: seeded turn: at the 04:00 edge the minute between them crosses the
    #: day (the clock-span edge arm, 863's land).
    now = h + 60.0
    today = reach_out.robot_day(now)
    store.set("state", reach_out.STATE, {"json": {"day": today, "used": 2, "lines": [
        {"at": old - 30.0, "ref": t738up.REF, "caller": "topic", "answered_at": old}]}},
        writer="test")
    store.append("ledger", {"source": "social", "json": {
        "event": "social.own_line.taken_up", "at": old, "turn": his, "run_id": "r",
        "line_turn": line, "agenda": t738up.REF, "said_answered": True}}, writer="test")
    tool = t738up._tool()
    out = tool.apply(store, since=ALL, now=now)
    assert out["unstamped"] == 1, out
    row = store.get("state", reach_out.STATE)["json"]
    assert (row["day"], row["used"]) == (today, 2), row


# ------------------------------------------------------- repair_738_thoughts


def _thoughts_on_pages(store):
    his = pages.empty_page(pages.PRIMARY, name="Ryan", kind=interests.KIND_PERSON)
    hers = pages.empty_page(pages.person_id("Allison"), name="Allison",
                            kind=interests.KIND_PERSON)
    t738th._as_filed_before_738(store, his, "fact.ryan.state.a", pages.THOUGHT, "a")
    t738th._as_filed_before_738(store, hers, "fact.allison.state.b", pages.HEARD, "b")


def test_the_thoughts_row_is_written_after_and_names_only_what_was_unfiled(store,
                                                                         monkeypatch):
    _thoughts_on_pages(store)
    tool = t738th._tool()
    real = pages.unfile

    def unfile(store_, page, ref, **kw):
        return False if ref == "fact.allison.state.b" else real(store_, page, ref, **kw)

    monkeypatch.setattr(pages, "unfile", unfile)
    out = tool.apply(store, now=t738th.NOW + 60)
    assert out["unfiled"] == 1
    (row,) = _rows(store, tool.LEDGER_SOURCE, tool.EVENT)
    assert row["json"]["unfiled"] == [[pages.PRIMARY, "fact.ryan.state.a"]], row["json"]
    unfiled = _rows(store, pages.LEDGER_SOURCE, pages.EV_UNFILED)
    assert unfiled and all(u["id"] < row["id"] for u in unfiled), "the row came first"


def test_what_an_earlier_thoughts_repair_named_is_not_offered_again(store):
    _thoughts_on_pages(store)
    tool = t738th._tool()
    store.append("ledger", {"source": tool.LEDGER_SOURCE, "json": {
        "event": tool.EVENT, "unfiled": [[pages.person_id("Allison"), "fact.allison.state.b"]],
        "worded": []}}, writer="test")
    assert tool.plan(store)["counts"] == [1, 0, 0]


# ---------------------------------------------------------------- repair_734


def _funk(store):
    """734's own shape: three findings unfiled from Work naming Jon Funk."""
    at = wall(store)
    work, _ = t734._work(store, at)
    goal = t734.H.goal(store, "identify Jon Funk", subject=t734.FUNK_SUBJECT, at=at)
    keys = [t734.H.finding(store, goal["id"], text, at=at) for text in t734.FUNK_FINDINGS]
    state = interests.load(store)
    state["interests"] = [e for e in state["interests"]
                          if e.get(interests.ID_FIELD) != pages.person_id("Jon Funk")]
    interests.save(store, state, now=at)
    for key, text in zip(keys, t734.FUNK_FINDINGS, strict=True):
        t734._file_on(store, work, key, kind=pages.K_FINDING, standing=pages.FOUND, at=at,
                      text=text)
    for key in keys:
        assert pages.unfile(store, work, key, why="About identifying Jon Funk.", now=at)
    pages.save_page(store, work, now=at)
    return at, keys


def test_the_734_row_is_written_after_and_names_only_what_moved(store, monkeypatch):
    from mind import page_cards

    at, keys = _funk(store)
    tool = t734._repair()
    real = page_cards.refile_ruled

    def refile(store_, state, page, member, ruling, **kw):
        if member["ref"] == keys[0]:
            return "", None, False
        return real(store_, state, page, member, ruling, **kw)

    monkeypatch.setattr(page_cards, "refile_ruled", refile)
    out = tool.apply(store, since=pages.iso(at - 60), now=at + 1)
    assert out["written"]
    (row,) = _rows(store, pages.LEDGER_SOURCE, tool.EVENT)
    assert sorted(r[2] for r in row["json"]["rows"]) == sorted(keys[1:]), row["json"]
    filed = [r for r in _rows(store, pages.LEDGER_SOURCE, pages.EV_FILED)
             if r["json"].get("page") == pages.person_id("Jon Funk")]
    assert filed and all(f["id"] < row["id"] for f in filed), "the row came first"


def test_what_an_earlier_734_repair_named_is_not_offered_again(store):
    at, keys = _funk(store)
    tool = t734._repair()
    since = pages.iso(at - 60)
    dry = tool.plan(store, since)
    assert dry["counts"] == [3, 1]
    first = dry["moves"][0]
    store.append("ledger", {"source": pages.LEDGER_SOURCE, "json": {
        "event": tool.EVENT, "rows": [[first["ledger"], first["page"], first["ref"],
                                       first["to"]]]}}, writer="test")
    assert tool.plan(store, since)["counts"][0] == 2

