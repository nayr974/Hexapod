"""BRIEF 588: a link between two pages stands on a row about both.

586's read of the 11-22 night (`docs/results/586-links-11-22.md`): of the 30
links kept as `shared`, many rested only on a `day:YYYY-MM-DD` row. A day's
row is the robot-day's episode (`pages.K_DAY`, `episodic.episode_text`), a
ROLL-UP filed under every page that day touched: it is evidence that two
things happened on one day, not that they are related. Of the 21 kept by
`vector`, 13 cited row tokens in their reason (r46) and stored no refs, so
nothing could check them.

Now a link is kept only on a stored ref to a row that is not a roll-up: a
shared row that is a day's episode links nothing, and a writer's keep is read
for its cited tokens (576's `_cited`, over its refs AND its reason) and is a
refusal when they resolve to nothing or only to a roll-up. A link already
kept that fails this is RETRACTED by the pages leg's link pass: moved off
`links` (never deleted) with its reason, and one ledger row saying why.
"""

from __future__ import annotations

import time

import pytest
from brain.store import Store
from mind.common import iso

from mind import page_cards, page_links, pages
from tests.rules import pages_harness as H

DAY_REF_OF = "day:{}"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-588.db") as handle:
        yield handle


def _day_ref(at: float) -> str:
    """A day row's ref for the robot-day of a seeded stamp (never typed)."""
    return DAY_REF_OF.format(H.day_of(at).isoformat())


def _page(pid: str, *members: tuple[str, str, str]) -> dict:
    page = pages.empty_page(pid, name=pid.title())
    page["members"] = [{"ref": ref, "kind": kind, "standing": standing,
                        "held": pages.HELD_KEPT} for ref, kind, standing in members]
    return page


def _held(*made: dict) -> dict[str, dict]:
    return {p["id"]: p for p in made}


# ------------------------------------------------------- shared rows


def test_two_pages_sharing_only_a_day_row_are_not_linked(store) -> None:
    at = H.wall(store)
    day = _day_ref(at)
    held = _held(_page("wingspan", (day, pages.K_DAY, pages.THOUGHT)),
                 _page("work", (day, pages.K_DAY, pages.THOUGHT)))

    changed = page_links.shared(store, held, now=at)

    assert changed == set()
    assert not held["wingspan"].get("links") and not held["work"].get("links")
    assert page_links.link_of(held["wingspan"], "work") is None
    assert H.events(store, pages.EV_LINK_KEPT) == []


def test_two_pages_sharing_a_turn_are_proposed_on_the_turn_alone(store) -> None:
    """The same pair also shares the day's row: the proposal rests on the
    turn, and the day row is not put on it. BRIEF 935: a shared row only
    PROPOSES; the writer keeps it or not."""
    at = H.wall(store)
    day = _day_ref(at)
    turn = f"t{H.his_turn(store, 'Allison made a spreadsheet for work')}"
    held = _held(_page("allison", (turn, pages.K_TURN, pages.TOLD),
                       (day, pages.K_DAY, pages.THOUGHT)),
                 _page("work", (turn, pages.K_TURN, pages.TOLD),
                       (day, pages.K_DAY, pages.THOUGHT)))

    assert page_links.shared(store, held, now=at) == {"allison", "work"}

    assert page_links.link_of(held["allison"], "work") is None
    (proposal,) = held["allison"]["proposals"]
    assert proposal["via"] == page_links.SOURCE_SHARED and proposal["grounds"] == [turn]
    (made,) = H.events(store, pages.EV_LINK_PROPOSED)
    assert made["refs"] == [turn] and H.events(store, pages.EV_LINK_KEPT) == []


def test_an_existing_day_row_keep_is_retracted_and_its_ledger_row_says_why(store) -> None:
    """A link 11-22 kept on a day's row alone is retracted on the next pass:
    off `links`, kept whole under `retracted_links` with the reason, and ONE
    `page.link_retracted` row naming why. A sound link beside it stands."""
    at = H.wall(store)
    day = _day_ref(at)
    turn = f"t{H.his_turn(store, 'the Wingspan game came out at work')}"
    held = _held(_page("wingspan", (day, pages.K_DAY, pages.THOUGHT),
                       (turn, pages.K_TURN, pages.TOLD)),
                 _page("work", (day, pages.K_DAY, pages.THOUGHT)),
                 _page("allison", (turn, pages.K_TURN, pages.TOLD)))
    #: As 11-22 left them: kept on the day row alone; and one on a turn.
    for a, b, refs in (("wingspan", "work", [day]), ("wingspan", "allison", [turn])):
        for page, other in ((held[a], held[b]), (held[b], held[a])):
            page.setdefault("links", []).append({
                "to": other["id"], "name": other["name"], "why": page_links.SHARED_WHY,
                "refs": list(refs), "strength": 1.0, "at": iso(at - 60.0),
                "source": page_links.SOURCE_SHARED})

    changed = page_links.shared(store, held, now=at)

    assert {"wingspan", "work"} <= changed
    for pid, other in (("wingspan", "work"), ("work", "wingspan")):
        assert page_links.link_of(held[pid], other) is None, pid
        assert page_links.pair_state(held[pid], other) == "", "may be proposed again"
        (gone,) = [x for x in held[pid]["retracted_links"] if x["to"] == other]
        assert gone["refs"] == [day], "retracted, not deleted"
        assert day in gone["retracted_why"]
    assert page_links.link_of(held["wingspan"], "allison") is not None, "a sound link stands"
    (row,) = H.events(store, pages.EV_LINK_RETRACTED)
    assert {row["page"], row["other"]} == {"wingspan", "work"}
    assert row["refs"] == [day] and "day" in row["why"] and day in row["why"]
    page_links.shared(store, held, now=at + 60.0)
    assert len(H.events(store, pages.EV_LINK_RETRACTED)) == 1, "retracted once"


def test_a_vector_keep_with_no_stored_ref_is_retracted(store) -> None:
    at = H.wall(store)
    held = _held(_page("teams"), _page("work"))
    for page, other in ((held["teams"], held["work"]), (held["work"], held["teams"])):
        page["links"] = [{"to": other["id"], "name": other["name"],
                          "why": "r46 mentions Teams", "refs": [], "strength": 1.0,
                          "at": iso(at - 60.0), "source": page_links.SOURCE_VECTOR}]

    page_links.shared(store, held, now=at)

    assert page_links.link_of(held["teams"], "work") is None
    (row,) = H.events(store, pages.EV_LINK_RETRACTED)
    assert row["via"] == page_links.SOURCE_VECTOR and "no stored row" in row["why"]


# ------------------------------------------------- the writer's keeps


def _proposed(store, at: float, *rows: tuple[str, str, str]) -> tuple[dict, dict]:
    """Page `work` holding `rows`, with `teams` proposed to it as `l1`."""
    work, teams = _page("work", *rows), _page("teams")
    for page, other in ((work, "teams"), (teams, "work")):
        page["proposals"] = [{"to": other, "score": 0.5, "at": iso(at), "n": 1}]
        pages.save_page(store, page, now=at)
    return pages.load_page(store, "work"), pages.load_page(store, "teams")


def _keep(why: str, refs: list[str] | None = None) -> dict:
    item = {"to": "l1", "keep": True, "why": why}
    if refs is not None:
        item["refs"] = refs
    return {"links": [item]}


def test_a_vector_keep_citing_r46_stores_r46s_ref(store) -> None:
    """11-22: "r46 mentions working on a BC conservation officer complaints
    system" was kept with no refs. The token in the reason is a citation."""
    at = H.wall(store)
    turn = f"t{H.his_turn(store, 'I am on the complaints system in Teams today')}"
    work, _ = _proposed(store, at, (turn, pages.K_TURN, pages.TOLD))
    by_token = {"r46": turn}

    ruled = page_links.rule(store, work, _keep("r46 mentions the complaints system in Teams"),
                            lambda raw: page_cards._cited(raw, by_token), now=at)

    assert ruled["links_kept"] == 1
    assert page_links.link_of(work, "teams")["refs"] == [turn]
    (kept,) = H.events(store, pages.EV_LINK_KEPT)
    assert kept["refs"] == [turn]


def test_a_vector_keep_citing_a_token_not_in_its_prompt_is_refused(store) -> None:
    at = H.wall(store)
    turn = f"t{H.his_turn(store, 'I am on the complaints system in Teams today')}"
    work, _ = _proposed(store, at, (turn, pages.K_TURN, pages.TOLD))
    by_token = {"r1": turn}

    ruled = page_links.rule(store, work, _keep("r99 says he uses Teams", ["r99"]),
                            lambda raw: page_cards._cited(raw, by_token), now=at)

    assert ruled["links_kept"] == 0 and ruled["links_refused"] == 1
    assert page_links.link_of(work, "teams") is None
    assert page_links.pair_state(work, "teams") == "refused"
    assert H.events(store, pages.EV_LINK_KEPT) == []
    (row,) = H.events(store, pages.EV_LINK_REFUSED)
    assert "r99" in row["why"] and "not a row shown" in row["why"]


def test_a_vector_keep_resting_only_on_a_day_row_is_refused(store) -> None:
    at = H.wall(store)
    day = _day_ref(at)
    work, _ = _proposed(store, at, (day, pages.K_DAY, pages.THOUGHT))
    by_token = {"r46": day}

    ruled = page_links.rule(store, work, _keep("r46 records him sorting cards at work",
                                               ["r46"]),
                            lambda raw: page_cards._cited(raw, by_token), now=at)

    assert ruled["links_refused"] == 1 and page_links.link_of(work, "teams") is None
    (row,) = H.events(store, pages.EV_LINK_REFUSED)
    assert day in row["why"] and "day" in row["why"]


def test_the_retry_carries_the_refused_keeps_and_their_reasons() -> None:
    """576's one retry: a reply whose keep would be refused is asked again,
    told the pair and the reason."""
    at = time.time()
    page = _page("work", ("t5", pages.K_TURN, pages.TOLD))
    page["proposals"] = [{"to": "teams", "score": 0.5, "at": iso(at), "n": 1}]
    shown = [{"token": "r1", "ref": "t5", "kind": pages.K_TURN, "standing": pages.TOLD,
              "held": pages.HELD_KEPT, "when": "", "text": "Teams at work"}]
    reply = {"gist": "Work", "summary": "Work.", "known": [{"text": "x", "refs": ["r1"]}],
             "gist_from": [1], "summary_from": [1], **_keep("he likely uses it", ["r9"])}

    wanting = page_cards.links_wanting(page, reply, shown)
    note = page_cards.refusal_note(page, reply, shown)

    assert wanting.startswith(page_cards.LINKS_REFUSED) and "l1" in wanting
    assert "l1" in note and "r9" in note and "not a row shown" in note
    sound = {**reply, **_keep("r1 is him on Teams at work", ["r1"])}
    assert page_cards.links_wanting(page, sound, shown) == ""
