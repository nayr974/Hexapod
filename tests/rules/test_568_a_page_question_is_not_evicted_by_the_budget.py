"""BRIEF 568: a page question is not evicted by the curiosity budget.

Results 565 (d): the 18 page questions routed "asked" on the 11-19 night were
each an open curiosity row (`origin: page`) created at 08:47:09Z and ALL
archived at 08:50:25Z with `archived_why: "over the durable budget (8)"`;
none was ever a candidate at the gate. The durable budget stops being a
number that archives: every armed curiosity stays armed and competes by its
want, stale ones leave by the decay and by resolution, and what the 8 really
protected -- how many of his questions the gate is offered per tick -- is
kept as what is OFFERED, chosen by want, never as an archive.

Every stamp comes from the store's clock (`pages_harness.wall`); the one
place the old archive reason is spelled is the fixture of the row it seeds
(`OLD_BUDGET_WHY`), which is the live row's own `archived_why`.
"""

from __future__ import annotations

import pathlib
import re

import pytest
from brain.context import blocks, prelude
from brain.store import Store

from mind import curiosity, page_cards, pages, pursuit, residents
from tests.rules import pages_harness as H

#: The live rows' own archive reason (results 565 (d), `pages2.out`).
OLD_BUDGET_WHY = "over the durable budget (8)"
#: Seven people of three gaps each: 21 page questions armed in one pass, past
#: twenty (each page writes at most `page_cards.MISSING_MAX` missing lines).
PEOPLE = ("Allison", "Bertram", "Cordelia", "Desmond", "Eloise", "Fitzgerald", "Gwendolyn")
GAPS = ("where they grew up", "what they do for work", "when their birthday falls")

REPO = pathlib.Path(__file__).resolve().parents[2]
SOURCE_DIRS = ("brain/src", "mind/src", "body/src", "perception/src", "social/src",
               "tools", "deploy")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "curiosity-568.db") as handle:
        yield handle


def _fact(name: str) -> str:
    return f"{name} is his friend from the climbing gym"


def _card_for_each_page(messages):
    """A card for whichever page the call is writing, three gaps each."""
    user = "\n".join(str(m.get("content") or "") for m in messages if m.get("role") == "user")
    (name,) = [n for n in PEOPLE if _fact(n) in user]
    return H.card_reply(known=[(f"{name} climbs with him", [_fact(name)])],
                        missing=list(GAPS), gist=f"{name}: his climbing friend",
                        summary=f"{name} climbs with him.")(messages)


def _twenty_armed(store) -> float:
    at = H.wall(store)
    for i, name in enumerate(PEOPLE):
        H.told_fact(store, name, _fact(name), run_id=f"run-{i}")
    out = H.night(store, at, H.Gateway(*[_card_for_each_page] * len(PEOPLE)))
    assert sorted(out["written"]) == sorted(n.lower() for n in PEOPLE), out
    assert out["questions"]["armed"] == len(PEOPLE) * len(GAPS) > 20, out["questions"]
    return at


def _page_questions(store) -> list[tuple[str, dict]]:
    return [(k, r) for k, r in curiosity.open_rows(store)
            if r.get("origin") == page_cards.ASK_ORIGIN]


# ------------------------------------------------- 1. the upkeep keeps them


def test_twenty_page_questions_armed_in_one_pass_are_all_still_armed_after_upkeep(
        store) -> None:
    """MUTATION: put `BUDGET_DURABLE: ACTIVE_CAP` back in `BUDGET_CAPS` and
    the upkeep archives all but eight, as it did on the 11-19 night."""
    at = _twenty_armed(store)
    armed = {k for k, _ in _page_questions(store)}
    assert len(armed) == len(PEOPLE) * len(GAPS)

    counts = residents.decay_curiosities(store, at + 600.0)
    counts_again = residents.decay_curiosities(store, at + 900.0)

    assert {k for k, _ in _page_questions(store)} == armed
    assert counts["over_cap"] == counts_again["over_cap"] == 0
    drops = [r["json"] for r in store.query("ledger", order="id")
             if (r.get("json") or {}).get("event") == "curiosity.drop"]
    assert drops == [], drops


# ------------------------------- 2. the prelude and the gate keep their budgets


def test_with_twenty_armed_the_prelude_and_the_gates_tick_stay_in_their_budgets(
        store) -> None:
    """THE BOUND THE 8 PROTECTED, KEPT AS WHAT IS OFFERED. The prelude's
    section has its own item count and token ceiling and is unchanged; the
    gate is offered at most `DURABLE_OFFERED_PER_TICK` of his questions a
    tick, the most wanted, so the 21 stay armed and the gate's per-tick work
    is what it was. Spending the most wanted lets the next one in.
    MUTATION: drop the per-tick cut in `curiosity.candidates`."""
    at = _twenty_armed(store)
    keys = sorted(k for k, _ in _page_questions(store))
    #: Each a different want, so "chosen by want" is a reading, not a tie.
    for i, key in enumerate(keys):
        curiosity.progress(store, key, now=at + 1.0, salience_delta=-0.01 * i)
    now = at + 2.0

    offered = curiosity.candidates(store, now)

    assert len(offered) == residents.DURABLE_OFFERED_PER_TICK == 8
    wants = {k: curiosity.effective_salience(r, now) for k, r in _page_questions(store)}
    best = sorted(wants, key=lambda k: -wants[k])[:residents.DURABLE_OFFERED_PER_TICK]
    assert [c.why for c in offered] == best
    assert len(_page_questions(store)) == len(keys), "offering archived nothing"

    #: Acting on the most wanted spends it (brief 367), and the ninth comes in.
    curiosity.habituate(store, best[0], now=now)
    after = [c.why for c in curiosity.candidates(store, now)]
    assert best[0] not in after and len(after) == residents.DURABLE_OFFERED_PER_TICK
    assert sorted(wants, key=lambda k: -wants[k])[residents.DURABLE_OFFERED_PER_TICK] in after

    #: The prelude's section, from the prelude's own read of these rows.
    payload = prelude.on_my_mind_rows(store, now=now)
    text = blocks.render_on_my_mind(payload, now=now)
    _pre, carried, _goal, _int = blocks.on_my_mind_items(payload, now)
    assert 0 < len(carried) <= blocks.ON_MY_MIND_CURIOSITIES
    assert blocks.approx_tokens(text) <= blocks.ON_MY_MIND_BUDGET_TOKENS


# ------------------------------------------------- 3. a filled gap is retired


def test_a_question_whose_gap_was_filled_is_retired(store) -> None:
    """The writer fills the gap (the line is known now) without his answer
    on the row: the open question has nothing left to ask and is archived
    as `gap filled`, with its `curiosity.drop` row. Before this it stayed
    open, and only the budget would ever have taken it. MUTATION: remove the
    retirement loop at the end of `page_cards.arm_missing`."""
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner", run_id="run-a")
    H.told_fact(store, "Allison", "Allison works at the clinic", kind="life", run_id="run-b")
    out = H.night(store, at, H.Gateway(H.card_reply(
        known=[("She is his partner", ["Allison is his partner"]),
               ("She works at a clinic", ["Allison works at the clinic"])],
        missing=["what she does there"], gist="Allison: his partner",
        summary="She is his partner.")))
    assert out["written"] == ["allison"]
    (key, _), = _page_questions(store)

    H.told_fact(store, "Allison", "Allison is a nurse at the clinic", run_id="run-c")
    H.night(store, at, H.Gateway(H.card_reply(
        known=[("She is his partner", ["Allison is his partner"]),
               ("She is a nurse at the clinic", ["Allison is a nurse at the clinic"])],
        missing=[], gist="Allison: his partner",
        summary="She is his partner.")))

    row = store.get("state", key)["json"]
    assert row["status"] == "archived" and row["archived_why"] == page_cards.GAP_FILLED
    assert _page_questions(store) == []
    assert pages.load_page(store, "allison")["asks"] == {}
    drop = [r["json"] for r in store.query("ledger", order="id")
            if (r.get("json") or {}).get("event") == "curiosity.drop"]
    assert [d["kind"] for d in drop] == [page_cards.GAP_FILLED]


# ------------------------- 4. archived by the old budget, asked on the next pass


def _asked_of_him(store) -> tuple[str, float]:
    """A carded page whose one gap was looked up and is now put to him."""
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner", run_id="run-a")
    H.told_fact(store, "Allison", "Allison works at the clinic", kind="life", run_id="run-b")
    card = H.card_reply(known=[("She is his partner", ["Allison is his partner"]),
                               ("She works at a clinic", ["Allison works at the clinic"])],
                        missing=["what she does there"], gist="Allison: his partner",
        summary="She is his partner.")
    H.night(store, at, H.Gateway(card))
    (key, _), = _page_questions(store)
    curiosity.progress(store, key, "searched; nothing sourced came back", now=at + 5.0)
    H.night(store, at, H.NoCalls())
    (ask,) = pages.load_page(store, "allison")["asks"].values()
    assert ask["route"] == page_cards.ROUTE_ASK_HIM and ask["key"] == key
    return key, at


def test_a_page_whose_question_the_old_budget_archived_is_asked_again(store) -> None:
    """The 18 come back without a migration: the gap is still open by its
    key, so the page's next pass re-arms the same row, on the same route.
    Before this the pass read the archived row as "put to him and closed
    with nothing sourced" and never asked it. MUTATION: drop the
    `evicted` test in `page_cards.arm_missing`."""
    key, at = _asked_of_him(store)
    residents.drop_curiosity(store, key, at + 10.0, OLD_BUDGET_WHY)
    assert store.get("state", key)["json"]["status"] == "archived"

    out = H.night(store, at, H.NoCalls())

    row = store.get("state", key)["json"]
    assert curiosity.is_open(row), row.get("archived_why")
    assert pursuit.route_of(key, row) == pursuit.ROUTE_ASKED
    assert out["questions"]["armed"] == 1 and out["questions"]["asked"] == 1
    (ask,) = pages.load_page(store, "allison")["asks"].values()
    assert ask["key"] == key and ask["route"] == page_cards.ROUTE_ASK_HIM
    assert not ask.get("closed")
    assert [c.why for c in curiosity.candidates(store, at + 20.0)] == [key], (
        "and it is a candidate at the gate again")


def test_a_lookup_the_old_budget_archived_is_looked_up_again_not_put_to_him(store) -> None:
    """An archive by the budget is not a lookup tried: the row comes back on
    its own route (search), never escalated to him on the strength of it."""
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner", run_id="run-a")
    H.told_fact(store, "Allison", "Allison works at the clinic", kind="life", run_id="run-b")
    H.night(store, at, H.Gateway(H.card_reply(
        known=[("She is his partner", ["Allison is his partner"])],
        missing=["what she does there"], gist="Allison: his partner",
        summary="She is his partner.")))
    (key, _), = _page_questions(store)
    residents.drop_curiosity(store, key, at + 10.0, OLD_BUDGET_WHY)

    H.night(store, at, H.NoCalls())

    (again_key, row), = _page_questions(store)
    assert again_key == key and pursuit.route_of(key, row) == pursuit.ROUTE_SEARCH
    (ask,) = pages.load_page(store, "allison")["asks"].values()
    assert ask["route"] == page_cards.ROUTE_LOOKUP


# --------------------------------- the page's asks and the row stay in step


def test_an_archived_question_is_no_longer_shown_as_asked_on_the_page(store) -> None:
    """A question put to him that closed for good (here: untouched 30 days)
    keeps its one-question-per-gap rule, and the page stops saying `asked`:
    its entry carries the row's status, and the review page reads the row
    itself, so it is in step before the next pass too."""
    from brain.console import pages_views

    key, at = _asked_of_him(store)
    residents.drop_curiosity(store, key, at + 10.0, "durable untouched 30 d")
    page = pages.load_page(store, "allison")
    shown = pages_views.levels(page, {}, statuses=pages_views.ask_statuses(store, page))
    (before_pass,) = shown["asks"]
    assert before_pass["route"] != page_cards.ROUTE_ASK_HIM
    assert before_pass["status"] == "archived"

    H.night(store, at, H.NoCalls())

    assert not curiosity.is_open(store.get("state", key)["json"]), "not asked again"
    (ask,) = pages.load_page(store, "allison")["asks"].values()
    assert ask["closed"] is True and ask["status"] == "archived"
    assert ask["route"] != page_cards.ROUTE_ASK_HIM
    H.night(store, at, H.NoCalls())
    assert not curiosity.is_open(store.get("state", key)["json"]), "and not on the next"


# ------------------------------------------------------------- 5. the census


def test_no_file_names_a_durable_budget_as_a_reason_to_archive() -> None:
    """No source file spells the durable budget, and the budget map the
    decay enforces has no durable entry, so no pass can write "over the
    durable budget" again. Tests and bench keep the phrase only as the
    historical rows they seed or record. MUTATION: put the durable cap back.
    BRIEF 590: there is no budget map the decay enforces at all
    (`BUDGET_CAPS` is gone); the per-tick offer view names the durable class
    and archives nothing."""
    assert not hasattr(residents, "BUDGET_CAPS")
    assert residents.BUDGET_DURABLE in residents.BUDGET_NAMES
    phrase = re.compile(r"durable\s+budget|over_cap:durable", re.I)
    named = []
    for top in SOURCE_DIRS:
        root = REPO / top
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if path.suffix not in (".py", ".js", ".html", ".sh", ".service", ".toml"):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            named += [f"{path.relative_to(REPO)}:{n}" for n, line in
                      enumerate(text.splitlines(), 1) if phrase.search(line)]
    assert named == [], named
