"""BRIEF 867: the rest of O3 (personality 5.3; design sections 4-6).

(a) THE TELLING: a held position, and each later revision, is one agenda
candidate (origin `position`, a writer of the collect), marked told for that
state only when the line is delivered (`reach.told` at the act). (b) NO VIEW
YET: a card riding with no tested view carries the no-view clause in the one
instruction line; a page that rode in a talk with him is picked first.
(c) THE CONCESSION: the tag call also says whether its view was stated; the
outcome of the re-weigh a granted point arms is told only when the view was
stated or rode. (d) A NEW HOST arms the re-weigh through the same want.
Rider: a nightly leg ending after the pool closed is not stamped.

The model is a scripted stub: NO model call is made.
"""

from __future__ import annotations

import asyncio
import threading
from datetime import date
from typing import Any

import pytest
from brain.context import blocks
from brain.mind_loop import position_pass
from brain.store import Store
from brain.turn import late_context as lc
from mind.common import iso

from mind import agenda, pages, reach
from mind import position as P
from tests.rules import pages_harness as H
from tests.rules.test_762_a_position_on_a_page import (
    Script,
    _finding,
    _form,
    _page_named,
    _run,
    _two_hosts,
)
from tests.rules.test_866_a_tested_view_rides_with_its_page import BRIEF, held, page_row

CONCEDED = "You're right that the install cost is the weak spot in my view."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-867.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _fresh():
    P.forget_want()
    P._RUNNING.clear()
    P._BACKOFF.clear()
    P._LAST["pid"] = ""
    yield
    P.forget_want()
    P._RUNNING.clear()
    P._BACKOFF.clear()
    P._LAST["pid"] = ""


def _held(store, name: str = "", at: float | None = None) -> tuple[dict, float]:
    """A held position (tested with nothing of his to weigh)."""
    if not name:
        page, at = _two_hosts(store)
    else:
        assert at is not None
        page = _page_named(store, name, at)
        _finding(store, page, f"{name} last for decades.", "https://one.example.com/a",
                 at=at, subject=name)
        _finding(store, pages.load_page(store, page["id"]), f"{name} got cheaper.",
                 "https://two.example.org/b", at=at, subject=name)
    form = {**_form(), "brief": BRIEF}
    out = _run(store, page["id"], Script(form=form))
    assert out["outcome"] == P.HELD, out
    return pages.load_page(store, page["id"]), at


def _items(store, at: float) -> dict[str, Any]:
    return {i.store_key: i for i in P.agenda_items(store, now=at)}


def _deliver(store, pid: str, at: float) -> bool:
    """The act's own call for a spoken line (`perform._tell_produced`)."""
    return reach.told(store, P.TELL_ORIGIN, f"{P.TELL_PREFIX}{pid}", now=at)


# ------------------------------------------------------------- (a) telling


def test_a_newly_held_position_is_one_candidate_and_none_after_delivery(store) -> None:
    page, at = _held(store)
    items = _items(store, at + 1.0)
    key = f"{P.TELL_PREFIX}{page['id']}"
    assert list(items) == [key]
    item = items[key]
    assert item.origin == P.TELL_ORIGIN and item.until_told == key
    note = P.note(store, key)
    assert BRIEF in note and "they keep working in deep cold" in note
    assert note.startswith("I") and " you " not in f" {note} "
    assert _deliver(store, page["id"], at + 2.0)
    assert _items(store, at + 3.0) == {}
    told = pages.load_page(store, page["id"])[P.FIELD][P.TOLD_FIELD]
    assert told == [f"{page[P.FIELD]['call']}:{P.HELD}"]


def test_a_queued_undelivered_telling_is_still_untold(store) -> None:
    page, at = _held(store)
    (item,) = _items(store, at + 1.0).values()
    ref, _created = agenda.offer(store, item, now=at + 1.0)
    assert ref
    #: Queued, raised, never spoken: no delivery, so nothing is marked.
    assert P.TOLD_FIELD not in pages.load_page(store, page["id"])[P.FIELD]
    assert list(_items(store, at + 5.0)) == [f"{P.TELL_PREFIX}{page['id']}"]


def test_telling_one_position_leaves_a_second_untold(store) -> None:
    first, at = _held(store)
    second, _ = _held(store, "Solar panels", at)
    assert set(_items(store, at + 1.0)) == {f"{P.TELL_PREFIX}{first['id']}",
                                            f"{P.TELL_PREFIX}{second['id']}"}
    assert _deliver(store, first["id"], at + 2.0)
    assert list(_items(store, at + 3.0)) == [f"{P.TELL_PREFIX}{second['id']}"]


def test_a_revision_yields_a_new_candidate_citing_the_change() -> None:
    told_held = held(call="pos-new", history=[{
        "claim": "I think heat pumps are not worth it.", "call": "pos-old", "by": "pos-new",
        "why": ["the measured bills came down after all"]}], told=["pos-old:held"])
    page = page_row("heat-pumps", "Heat pumps", {**told_held, "state": P.REVISED})
    got = P.telling_of(page)
    assert got is not None and got["kind"] == P.REVISED
    assert got["keys"] == ["pos-new:revised"]
    assert "I used to think: I think heat pumps are not worth it." in got["note"]
    assert "the measured bills came down after all" in got["note"] and BRIEF in got["note"]
    #: The same position held and already told: nothing.
    assert P.telling_of(page_row("heat-pumps", "Heat pumps",
                                 held(call="pos-old", told=["pos-old:held"]))) is None


def test_an_untested_position_yields_no_candidate(store) -> None:
    page, at = _two_hosts(store)
    script = Script(form={**_form(), "brief": BRIEF}, test=RuntimeError("cancelled"))
    #: Step 1 alone, stored at once as untested.
    asyncio.run(P._form(store, pages.load_page(store, page["id"]), ask=script,
                        search=None, at=at, day=None))
    assert pages.load_page(store, page["id"])[P.FIELD]["state"] == P.UNTESTED
    assert _items(store, at + 1.0) == {}
    assert P.telling_of(page_row("x", "X", held(state=P.UNTESTED, call="c"))) is None


# ------------------------------------------------------------ (b) no view yet


def test_a_card_with_no_view_carries_the_instruction_and_one_with_a_view_does_not() -> None:
    bare = blocks.pages_on_turn([page_row("shelf", "The shelf")])[0]
    text = blocks.render_page_on_turn(bare, room=4000)
    assert P.NO_VIEW_INSTRUCTION in text.split("\n")
    assert "first reaction" in text
    viewed = blocks.pages_on_turn([page_row("heat-pumps", "Heat pumps", held(call="c1"))])[0]
    text = blocks.render_page_on_turn(viewed, room=4000)
    assert P.RIDE_INSTRUCTION in text.split("\n") and P.NO_VIEW_CLAUSE not in text
    #: One line per prompt, saying both when both ride.
    out = blocks.one_view_instruction([blocks.render_page_on_turn(bare, room=4000),
                                       f"{P.RIDE_INSTRUCTION}\n- What I think: x"])
    lines = [x for t in out for x in t.split("\n") if x in P.INSTRUCTIONS]
    assert lines == [P.BOTH_INSTRUCTION]


def test_a_page_that_rode_with_him_is_picked_before_one_that_did_not(store) -> None:
    at = H.wall(store)
    wide = _page_named(store, "Wind turbines", at)
    for n, url in enumerate(("https://a.example.com/1", "https://b.example.org/2",
                             "https://c.example.net/3")):
        _finding(store, pages.load_page(store, wide["id"]), f"Turbines fact {n}.", url,
                 at=at, subject="Wind turbines")
    narrow = _page_named(store, "Tidal power", at)
    for n, url in enumerate(("https://d.example.com/1", "https://e.example.org/2")):
        _finding(store, pages.load_page(store, narrow["id"]), f"Tidal fact {n}.", url,
                 at=at, subject="Tidal power")
    assert P.want(store, at, fresh=True) == wide["id"], "the most hosts first"
    P.note_rode(store, [narrow["id"]], now=at)
    assert P.want(store, at, fresh=True) == narrow["id"]


def test_the_ended_pass_reads_which_pages_rode_in_the_talk(store) -> None:
    his = H.his_turn(store, "what about heat pumps")
    mine = int(store.append("turns", {"session_id": H.SESSION, "role": "assistant",
                                      "text": "I like them.", "run_id": "run-a"},
                            writer=H.WRITER))
    for run, rode, views in (("run-a", ["shelf", "heat-pumps"], ["heat-pumps"]),
                             ("run-other", ["solar"], ["solar"])):
        store.append("ledger", {"source": lc.LEDGER_SOURCE, "json": {
            "event": lc.LEDGER_EVENT, "run_id": run, "views_rode": views,
            "pages_rode": rode}}, writer=H.WRITER)
    span = [(0.0, r) for r in store.query("turns", where={"id": [his, mine]},
                                          order="id desc")]
    assert position_pass.rode_in_talk(store, span) == {"shelf": False, "heat-pumps": True}


# ---------------------------------------------------------- (c) concession


class Tagger:
    def __init__(self, tags: list[dict[str, str]], stated: bool = False,
                 test: Any = None) -> None:
        self.tags, self.stated, self.test = tags, stated, test

    async def __call__(self, messages, schema, *, schema_name, consumer, max_tokens):
        if schema_name == "position_tag":
            assert "stated" in schema["required"]
            return {"tags": self.tags, "stated": self.stated}
        return self.test


def _talk(store, *lines: tuple[str, str]) -> list[dict[str, Any]]:
    out = []
    for who, text in lines:
        tid = (H.his_turn(store, text) if who == "him" else int(store.append(
            "turns", {"session_id": H.SESSION, "role": "assistant", "text": text},
            writer=H.WRITER)))
        out.append({"id": tid, "his": who == "him", "text": text})
    return out


def _conceded(store, *, stated: bool, rode: bool, quote: str = CONCEDED
              ) -> tuple[dict, float]:
    page, at = _held(store)
    assert list(_items(store, at + 1.0)) == [f"{P.TELL_PREFIX}{page['id']}"]
    assert _deliver(store, page["id"], at + 1.0)
    talk = _talk(store, ("him", "Heat pumps cost a fortune to install though."),
                 ("robot", quote))
    asyncio.run(P.tag_talk(store, talk, ask=Tagger(
        [{"kind": P.CONCESSION, "turn": "r1", "quote": quote}], stated=stated),
        now=at + 5.0, rode={page["id"]: True} if rode else {}))
    P.forget_want()
    return pages.load_page(store, page["id"]), at


def test_a_granted_point_arms_the_reweigh_and_fair_point_does_not(store) -> None:
    page, at = _conceded(store, stated=True, rode=False)
    (granted,) = page[P.FIELD][P.CONCEDED_FIELD]
    assert granted["quote"] == CONCEDED and granted["stated"] is True
    assert granted["rode"] is False
    assert P.want(store, at + 5.0, fresh=True) == page["id"]


def test_fair_point_arms_nothing(store) -> None:
    page, at = _conceded(store, stated=True, rode=True, quote="Fair point.")
    assert not page[P.FIELD].get(P.CONCEDED_FIELD)
    assert P.want(store, at + 5.0, fresh=True) == ""
    assert P.read_stated({"tags": [], "stated": "yes"}) is False


HELD_REPLY = {"arguments": [{"n": 1, "verdict": P.OUTWEIGHED, "defeats": 0, "stands": 1,
                             "evidence": [], "why": "deep cold still favours them"}],
              "claim": _form()["claim"], "brief": ""}


async def _quiet(query: str) -> list[dict[str, str]]:
    return []


def _reweigh(store, page: dict, at: float) -> dict:
    return asyncio.run(P.run(store, page["id"], ask=Tagger([], test=HELD_REPLY),
                             search=_quiet, now=at))


def test_the_outcome_is_not_told_when_the_view_neither_rode_nor_was_stated(store) -> None:
    page, at = _conceded(store, stated=False, rode=False)
    out = _reweigh(store, page, at + 10.0)
    assert out["outcome"] == P.HELD, out
    (granted,) = pages.load_page(store, page["id"])[P.FIELD][P.CONCEDED_FIELD]
    assert granted["verdict"] == "weighed" and granted["outcome"] == P.HELD
    assert _items(store, at + 11.0) == {}


def test_the_outcome_is_told_when_the_view_rode_in_that_talk(store) -> None:
    page, at = _conceded(store, stated=False, rode=True)
    _reweigh(store, page, at + 10.0)
    (item,) = _items(store, at + 11.0).values()
    note = P.note(store, item.store_key)
    assert CONCEDED in note and "I spoke too soon" in note


# ----------------------------------------------------------- (d) a new host


def _weighed_earlier(store, pid: str, at: float) -> None:
    """The position as weighed a minute before the rows filed next."""
    page = pages.load_page(store, pid)
    page[P.FIELD] = {**page[P.FIELD], "at": round(at - 60.0, 3), "tested_at": iso(at - 60.0)}
    pages.save_page(store, page, now=at)


def test_a_new_host_arms_a_reweigh_and_a_repeat_or_its_own_row_does_not(store) -> None:
    page, at = _held(store)
    seen = page[P.FIELD]["seen_hosts"]
    #: Its own search's host (762's stub) was weighed with the sources.
    assert "critic.example.net" in seen
    _weighed_earlier(store, page["id"], at)
    _finding(store, pages.load_page(store, page["id"]), "A repeat host's new row.",
             "https://research.example.org/again", at=at)
    _finding(store, pages.load_page(store, page["id"]), "Its own search, filed back.",
             "https://critic.example.net/x", at=at)
    P.forget_want()
    assert P.want(store, at, fresh=True) == ""
    _finding(store, pages.load_page(store, page["id"]), "A new site weighs in.",
             "https://fresh.example.io/new", at=at)
    P.forget_want()
    assert P.want(store, at, fresh=True) == page["id"]
    out = _reweigh(store, pages.load_page(store, page["id"]), at + 10.0)
    assert out["outcome"] == P.HELD, out
    assert "fresh.example.io" in pages.load_page(store, page["id"])[P.FIELD]["seen_hosts"]
    P.forget_want()
    assert P.want(store, at + 10.0, fresh=True) == "", "weighed: armed no more"


# ------------------------------------------------------------------- rider


def test_a_leg_ending_after_the_pool_closed_is_not_stamped(store) -> None:
    from mind import nightly

    entered, release = threading.Event(), threading.Event()

    def runner(f, store_, digest, day):
        entered.set()
        assert release.wait(30.0)
        return nightly.DONE, {}, None, 0

    legs = [nightly.Faculty(name="page_cards", run=lambda *a, **k: {}, timeout_s=60.0)]
    day = date.fromtimestamp(H.wall(store))
    #: Control: an open pool stamps the leg it ran.
    release.set()
    nightly.NightlyPool(faculties=legs, size=1, runner=runner).run(store, target_date=day)
    assert nightly.stamp_row(store, "page_cards", day) is not None
    day = date.fromordinal(day.toordinal() - 1)
    entered.clear()
    release.clear()
    pool = nightly.NightlyPool(faculties=legs, size=1, runner=runner)
    worker = threading.Thread(target=pool.run, args=(store,), kwargs={"target_date": day})
    worker.start()
    assert entered.wait(30.0)
    pool.close()
    release.set()
    worker.join(30.0)
    assert not worker.is_alive()
    assert nightly.stamp_row(store, "page_cards", day) is None


@pytest.mark.asyncio
async def test_the_turn_row_names_the_page_whose_card_rode(store) -> None:
    from tests.rules.test_866_a_tested_view_rides_with_its_page import ON_PUMPS
    from tests.rules.test_o2_views_rode_on_the_turn_row import _turn

    row = await _turn(store, ON_PUMPS, page_row("heat-pumps", "Heat pumps"))
    assert row["pages_rode"] == ["heat-pumps"] and row["views_rode"] == []


def test_the_no_view_line_never_displaces_a_card_line_at_any_fill(store) -> None:
    """866's rule for the no-view line: after the card's lines, paid by
    widening, the first to yield; every other slot byte-equal."""
    from brain.context.assembly import PAGE_ON_TURN_SLOT

    from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import (
        SESSION,
        sealed_brain,
    )
    from tests.rules.test_866_a_tested_view_rides_with_its_page import ON_PUMPS

    row = page_row("heat-pumps", "Heat pumps")
    assert P.refusal(row) == "", "a page that could hold a view"
    brain = sealed_brain(store)
    held_ = blocks.pages_on_turn([row])
    short = held_[0]["short"]
    whole = [short["summary"], *(f"- {k}" for k in short["known"]),
             blocks.PAGE_MISSING_PREFIX + short["missing"]]
    brain.assembler.pages_on_turn = ()
    floor = brain.assembler.build(ON_PUMPS, session_id=SESSION, now=1.0e9).tail_tokens
    seen: set[int] = set()
    for budget in range(max(1, floor - 6), floor + 60):
        brain.assembler.tail_budget = budget
        brain.assembler.pages_on_turn = ()
        off = brain.assembler.build(ON_PUMPS, session_id=SESSION, now=1.0e9)
        brain.assembler.pages_on_turn = held_
        on = brain.assembler.build(ON_PUMPS, session_id=SESSION, now=1.0e9)
        assert {s.name: s.text for s in on.slots if s.name != PAGE_ON_TURN_SLOT} == \
            {s.name: s.text for s in off.slots if s.name != PAGE_ON_TURN_SLOT}, budget
        section = next((s.text for s in on.slots if s.name == PAGE_ON_TURN_SLOT), "")
        if not section:
            continue
        lines = section.splitlines()[1:]
        cards = [x for x in lines if x not in P.INSTRUCTIONS]
        assert cards == whole[:len(cards)] and cards, budget
        if P.NO_VIEW_INSTRUCTION in lines:
            assert lines[-1] == P.NO_VIEW_INSTRUCTION, "after the cards"
        seen.add(len(cards))
    #: BRIEF 923 (b): the section is sized into its own room and paid for by
    #: widening, so at every fill it rides with every card line.
    assert seen == {len(whole)}, sorted(seen)
