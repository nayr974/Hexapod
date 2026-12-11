"""BRIEF 954: a row's words are read once per run, and the day's job does not
match again what it matched under unchanged pages.

`docs/architecture/personality.md` 5.3; `docs/rules/turn-latency-invariants.md`
(a minute of held GIL beside his turn). Live 12-11 on gx10-1, 3,906 rows due:
`mind.pages.due_matched` took 66 s bare, 1.1 million `match_page` calls
spelling each row's words (`subject.words`: stems, initials, runs) again for
every page and each page's names again for every row. Now each row text and
each page is prepared ONCE per run, then matched; the nominees are the same
(held here against the old per-name `subject.turn_on` loop); and a day's-job
kick with no new row and no changed page prepares and matches nothing.

The model is a stub on the brain gateway's surface that answers nothing
usable, so every row stays due (a failed call writes nothing). Every stamp is
the store's own (`H.wall`) and the day is the note day it derives
(`H.day_of`). No order is decided by a sleep.
"""

from __future__ import annotations

import asyncio
import collections
from typing import Any

import pytest
from brain.context import page_reads
from brain.store import Store
from mind.common import DEFAULT_TZ

from mind import interests, pages
from mind import subject as S
from tests.rules import pages_harness as H
from tests.rules.test_932_what_goes_on_a_page_is_judged_by_meaning import _page, _vec

PAGES = ("Work", "Espresso machines", "Garden soil", "Magic: The Gathering")
TURNS = ("My work shift at the plant ran long again today.",
         "The espresso machines at the cafe were broken, and work was slow.",
         "I bought MTG cards after work.",
         "Garden soil is too cold for the beans.",
         "Uh robot.")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-954.db") as handle:
        yield handle


class Gateway:
    """Embeds by `_vec`; answers every judgement with nothing usable, so the
    row is a failed call and stays due."""

    ambient_hold = None

    def __init__(self) -> None:
        self.calls = 0

    async def embed(self, texts, **_kw):
        return [_vec(t) for t in texts]

    async def complete_json(self, request):
        self.calls += 1
        return {}


def _seed(store) -> float:
    for name in PAGES:
        _page(store, name)
    for text in TURNS:
        H.his_turn(store, text)
    return H.wall(store)


def _count_words(monkeypatch) -> collections.Counter:
    """Every `subject.words` argument, counted (the matcher's one speller)."""
    seen: collections.Counter = collections.Counter()
    real = S.words

    def counted(text: object) -> Any:
        seen[str(text)] += 1
        return real(text)

    monkeypatch.setattr(S, "words", counted)
    return seen


def _rows() -> list[dict[str, Any]]:
    return [{"ref": f"t{k}", "kind": pages.K_TURN, "standing": "said", "of": None,
             "text": text, "own": ""} for k, text in enumerate(TURNS)]


def test_each_row_and_each_page_is_prepared_once_per_run(store, monkeypatch) -> None:
    """R rows, P pages: each row's text is spelled once and each page name
    once. RED before: each row's text was spelled once per page (P times) and
    each page's name once per row."""
    _seed(store)
    state = interests.load(store)
    monkeypatch.setattr(S, "lexicon", lambda *_a, **_k: S.EMPTY)
    seen = _count_words(monkeypatch)
    pages.collect_matched(store, state, None, H.day_of(H.wall(store)), tz=DEFAULT_TZ,
                          texts=_rows())
    assert {t: seen[t] for t in TURNS} == {t: 1 for t in TURNS}, seen
    assert {n: seen[n] for n in PAGES} == {n: 1 for n in PAGES}, seen


def test_the_nominees_are_those_of_the_per_name_matcher(store) -> None:
    """The same filings, in the same order, as the old loop: each row against
    each live page, `subject.turn_on` one name at a time."""
    _seed(store)
    state = interests.load(store)
    lex = S.lexicon(store, interests_state=state)
    live = [e for e in interests.entries(state, status=None)
            if not e.get(interests.MERGED_INTO_FIELD) and e.get(interests.ID_FIELD)]
    want = []
    for row in _rows():
        for entry in live:
            for name in pages.page_names(entry):
                found = S.turn_on(row["text"], name, lexicon=lex)
                if found:
                    want.append((row["ref"], str(entry["id"]), list(found.words)))
                    break
    got = [(f["ref"], f["pid"], f["words"]) for f in pages.collect_matched(
        store, state, None, H.day_of(H.wall(store)), tz=DEFAULT_TZ, texts=_rows())]
    assert got == want
    assert len({r for r, _p, _w in got}) >= 4, got


def test_a_kick_with_nothing_new_matches_nothing_again(store, monkeypatch) -> None:
    """Run 1 matches every row; run 2, no new row and no changed page, spells
    and matches none; a new row is the only one matched in run 3; a new page
    matches every row again in run 4. The due list is the same each time.
    RED before: every run matched every row against every page."""
    at = _seed(store)
    seen = _count_words(monkeypatch)
    gw = Gateway()
    job = page_reads.DayJob(store, gw, clock=lambda: at)

    def due() -> list[tuple[str, list[str]]]:
        return [(i["key"], list(i["nominees"])) for i in pages.due_matched(
            store, H.day_of(at), tz=DEFAULT_TZ)]

    before = due()
    assert len(before) == len(TURNS), before
    asyncio.run(job.once())
    assert all(seen[t] >= 1 for t in TURNS), seen
    assert gw.calls, "the rows were judged (and failed)"

    seen.clear()
    asyncio.run(job.once())
    assert {t: seen[t] for t in TURNS} == {t: 0 for t in TURNS}, seen
    assert due() == before

    seen.clear()
    new = "The chess club meets after work on Thursdays."
    H.his_turn(store, new)
    asyncio.run(job.once())
    assert seen[new] == 1 and not any(seen[t] for t in TURNS), seen

    seen.clear()
    _page(store, "Chess clubs")
    asyncio.run(job.once())
    assert all(seen[t] == 1 for t in (*TURNS, new)), seen
