"""Topic pages, landing 8: how pages relate, and the recall leg left alone.

`docs/architecture/topics-design-draft.md` 3.4 and section 5 landing 8.
Links come from shared rows (certain, no model) and from nearness of meaning
(one vector per card, which only ever PROPOSES). The vectors are kept off the
`embeddings` table, so the turn's own vector search is untouched.

DRAFT: written on a box with no pytest; none of these arms has been run.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.context import page_vectors, recall
from brain.store import Store

from mind import interests, page_cards, page_links, pages
from tests.rules import pages_harness as H

DAY = H.DAY
DIM = page_vectors.DIMENSIONS


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-08.db") as handle:
        yield handle


def unit(*parts: float) -> list[float]:
    """A 384-float vector with these leading components, the rest zero."""
    return [*parts, *([0.0] * (DIM - len(parts)))]


class Embeds:
    """The gateway's embed path, scripted by a word in the text: the two
    pages about the trip are near each other (cosine 0.8), the third is
    orthogonal to both."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed(self, texts, *, tags=None, **kw):
        self.calls.append(list(texts))
        out = []
        for text in texts:
            if "Tofino" in text:
                out.append(unit(1.0, 0.0))
            elif "partner" in text:
                out.append(unit(0.8, 0.6))
            else:
                out.append(unit(0.0, 0.0, 1.0))
        return out


def person(store, who: str, fact: str, *, at: float) -> None:
    H.told_fact(store, who, fact, run_id=f"run-{who}")


def three_pages(store) -> float:
    """Allison (his partner), a subject page on the Tofino trip, and Zed."""
    at = H.wall(store)
    person(store, "Allison", "Allison is his partner", at=at)
    person(store, "Zed", "Zed is his brother", at=at)
    seed = H.his_turn(store, "the Tofino trip is booked for next month")
    state = interests.load(store)
    interests.touch(state, "Tofino trip", source=interests.SOURCE_THEME, ref=f"turn:{seed}",
                    now=at)
    interests.save(store, state, now=at)

    def reply(messages):
        body = messages[-1]["content"]
        if "Page: Allison" in body:
            return H.card_reply(known=[("She is his partner", ["is his partner"])],
                                gist="Allison: his partner", summary="His partner.")(messages)
        if "Page: Zed" in body:
            return H.card_reply(known=[("He is his brother", ["is his brother"])],
                                gist="Zed: his brother", summary="His brother.")(messages)
        return H.card_reply(known=[("The Tofino trip is booked", ["is booked"])],
                            gist="Tofino trip: next month", summary="A trip to Tofino.")(
                                messages)

    out = H.night(store, at, H.Gateway(reply, reply, reply))
    assert sorted(out["written"]) == ["allison", "tofino-trip", "zed"], out
    return at


def embed(store, gateway=None, *, now: float | None = None) -> dict:
    return asyncio.run(page_vectors.embed_pages(store, gateway or Embeds(), now=now))


# ------------------------------------------------- the recall leg, untouched


def test_the_floor_is_the_recall_legs_own() -> None:
    assert page_links.LINK_FLOOR == recall.MIN_SCORE


def test_automatic_recall_is_identical_with_and_without_page_vectors(store) -> None:
    """FOUND IN THE CODE (3.4): the turn's vector leg takes its nearest three
    with no filter. Page vectors are therefore never written to `embeddings`;
    the leg's hits are the same rows, in the same order, before and after."""
    three_pages(store)
    ids = [H.his_turn(store, text) for text in (
        "we should book the ferry for the Tofino trip",
        "the kettle boiled over again this morning",
        "remind me about the dentist on Thursday")]
    for turn, vector in zip(ids, (unit(1.0, 0.0), unit(0.0, 1.0), unit(0.6, 0.8)),
                            strict=True):
        text = store.query("turns", where={"id": turn}, limit=1)[0]["text"]
        recall.write_embeddings_for(store, "turns", turn, text, embed=lambda _t, v=vector: v)
    query = unit(0.9, 0.1)

    def hits() -> list[tuple[str, int, float]]:
        return [(h.source_table, h.source_id, round(h.score, 6))
                for h in recall._vector_leg(store, query, recall.K_VEC, recall.MIN_SCORE)]

    before = hits()
    rows_before = len(store.query("embeddings", where={"embedding": query}, limit=50))
    assert before, "the control: the leg finds his turns"

    out = embed(store)

    assert out["embedded"] == 3 and out["error"] is None
    assert hits() == before
    after = store.query("embeddings", where={"embedding": query}, limit=50)
    assert len(after) == rows_before
    assert {r["source_table"] for r in after} == {"turns"}
    assert set(page_vectors.vectors(store)) == {"allison", "tofino-trip", "zed"}


# ---------------------------------------------------- vectors only propose


def test_a_near_pair_is_proposed_and_a_far_one_is_not(store) -> None:
    at = three_pages(store)

    out = embed(store, now=at + 10.0)

    assert out["proposed"] == [["allison", "tofino-trip", 0.8]]
    (row,) = H.events(store, pages.EV_LINK_PROPOSED)
    assert (row["page"], row["other"], row["score"]) == ("allison", "tofino-trip", 0.8)
    for pid, other in (("allison", "tofino-trip"), ("tofino-trip", "allison")):
        page = pages.load_page(store, pid)
        assert [p["to"] for p in page["proposals"]] == [other]
        assert page_links.PROPOSED_JUMP_WHY in [j["why"] for j in page["jumps"]], (
            "a proposal raises the page's want to be revised")
        assert page.get("links") in (None, []), "proposed is not linked"
    assert pages.load_page(store, "zed").get("proposals") in (None, [])


def test_a_vector_never_files_a_row_or_merges_a_page(store) -> None:
    at = three_pages(store)
    filed = H.events(store, pages.EV_FILED, pages.EV_KEPT, pages.EV_UNFILED)
    entries = [(e[interests.ID_FIELD], e.get(interests.MERGED_INTO_FIELD), e["status"])
               for e in interests.entries(interests.load(store), status=None)]
    members = {p["id"]: H.refs(p) for p in pages.all_pages(store)}

    embed(store, now=at + 10.0)

    assert H.events(store, pages.EV_FILED, pages.EV_KEPT, pages.EV_UNFILED) == filed
    assert [(e[interests.ID_FIELD], e.get(interests.MERGED_INTO_FIELD), e["status"])
            for e in interests.entries(interests.load(store), status=None)] == entries
    assert {p["id"]: H.refs(p) for p in pages.all_pages(store)} == members


def test_a_card_is_embedded_once_until_it_is_rewritten(store) -> None:
    at = three_pages(store)
    gateway = Embeds()
    embed(store, gateway, now=at + 10.0)

    again = embed(store, gateway, now=at + 20.0)

    assert again["embedded"] == 0 and again["proposed"] == []
    assert len(gateway.calls) == 1 and len(gateway.calls[0]) == 3
    assert len(H.events(store, pages.EV_LINK_PROPOSED)) == 1, "pending is not proposed twice"


# ------------------------------------------------- the writer rules on them


def ruling(keep: bool, why: str):
    def reply(messages):
        body = messages[-1]["content"]
        assert page_links.RULING_HEADER in body, "the proposal was not shown"
        if "Page: Allison" in body:
            base = H.card_reply(known=[("She is his partner", ["is his partner"])],
                                gist="Allison: his partner", summary="His partner.")(messages)
            assert "[l1] Tofino trip: A trip to Tofino." in body
        else:
            base = H.card_reply(known=[("The Tofino trip is booked", ["is booked"])],
                                gist="Tofino trip: next month",
                                summary="A trip to Tofino.")(messages)
        return {**base, "links": [{"to": "l1", "keep": keep, "why": why,
                                   "refs": [H.token(messages, "is his partner")]
                                   if "Page: Allison" in body else []}]}
    return reply


def trip_card(messages):
    """The trip page's own card, when it has nothing to rule on."""
    return H.card_reply(known=[("The Tofino trip is booked", ["is booked"])],
                        gist="Tofino trip: next month", summary="A trip to Tofino.")(messages)


def proposed_and_due(store) -> float:
    at = three_pages(store)
    embed(store, now=at + 10.0)
    page = pages.load_page(store, "allison")
    wrote = page_cards.epoch(page["card_at"])
    due = next(d for d in range(1, 400)
               if page_cards.want(page, wrote + d * DAY) >= page_cards.bar(page, wrote + d * DAY))
    return wrote + due * DAY


def test_a_kept_link_carries_its_reason_on_both_pages(store) -> None:
    """Ruled on at the page's next write: kept, with the reason in one short
    clause, cited to rows where it can be."""
    when = proposed_and_due(store)
    #: Allison's page is written first and rules on the proposal; the trip's
    #: page is read again at its turn and has nothing left to rule on.
    gateway = H.Gateway(ruling(True, "his partner; they are planning the trip"), trip_card)

    H.run_cards(store, when, gateway)
    H.run_pages(store, when)

    allison, trip = pages.load_page(store, "allison"), pages.load_page(store, "tofino-trip")
    (link,) = allison["links"]
    assert link["to"] == "tofino-trip" and link["source"] == page_links.SOURCE_VECTOR
    assert link["why"] == "his partner; they are planning the trip"
    assert link["refs"] and link["refs"][0].startswith("fact.allison.")
    assert [x["to"] for x in trip["links"]] == ["allison"]
    assert allison["proposals"] == [] and trip["proposals"] == []
    kept = H.events(store, pages.EV_LINK_KEPT)
    assert kept and kept[0]["why"] == link["why"] and kept[0]["via"] == "vector"
    assert "Related: Tofino trip: his partner; they are planning the trip" \
        in page_cards.render_card(pages.load_page(store, "allison"))
    got = H.call(store, "recall_memory", {"about": "Allison"})
    assert ("Related: Tofino trip (his partner; they are planning the trip): "
            "Tofino trip: next month") in got["memories"]


def test_a_refused_pair_is_not_proposed_again(store) -> None:
    when = proposed_and_due(store)

    H.run_cards(store, when, H.Gateway(ruling(False, "nothing ties them"), trip_card))
    again = embed(store, now=when + 100.0)
    for pid in ("allison", "tofino-trip"):
        page = pages.load_page(store, pid)
        page["card_at"] = "rewritten"
        pages.save_page(store, page, now=when)
    reembedded = embed(store, now=when + 200.0)

    (refused,) = H.events(store, pages.EV_LINK_REFUSED)
    assert refused["why"] == "nothing ties them"
    assert pages.load_page(store, "allison")["refused_links"] == ["tofino-trip"]
    assert pages.load_page(store, "tofino-trip")["refused_links"] == ["allison"]
    assert again["proposed"] == [] and reembedded["proposed"] == []
    assert reembedded["embedded"] == 2, "the control: the vectors were made again"
    assert len(H.events(store, pages.EV_LINK_PROPOSED)) == 1
    assert pages.load_page(store, "allison").get("links") in (None, [])


def test_a_proposal_not_ruled_on_stays_proposed(store) -> None:
    when = proposed_and_due(store)

    def silent(messages):
        base = ruling(True, "x")(messages)
        return {k: v for k, v in base.items() if k != "links"}

    H.run_cards(store, when, H.Gateway(silent, silent))

    assert [p["to"] for p in pages.load_page(store, "allison")["proposals"]] == ["tofino-trip"]
    assert H.events(store, pages.EV_LINK_KEPT, pages.EV_LINK_REFUSED) == []


# --------------------------------------------------------------- shared rows


def shared_row(store) -> tuple[float, str]:
    """A fact of his that names both: a candidate on both pages, kept by
    each page's writer, and from then on a row the two pages share."""
    at = H.wall(store)
    person(store, "Allison", "Allison is his partner", at=at)
    seed = H.his_turn(store, "the Tofino trip is booked for next month")
    state = interests.load(store)
    interests.touch(state, "Tofino trip", source=interests.SOURCE_THEME, ref=f"turn:{seed}",
                    now=at)
    interests.save(store, state, now=at)
    key = H.told_fact(store, "Ryan", "Ryan and Allison are going on the Tofino trip in May",
                      kind="event", run_id="run-both")

    def reply(messages):
        if "Page: Allison" in messages[-1]["content"]:
            return H.card_reply(known=[("She is his partner", ["is his partner"])],
                                gist="Allison: his partner", summary="His partner.")(messages)
        return H.card_reply(known=[("The Tofino trip is booked", ["is booked"])],
                            gist="Tofino trip: next month", summary="A trip.")(messages)

    H.night(store, at, H.Gateway(reply, reply))
    H.run_pages(store, at)
    return at, key


def test_two_pages_that_hold_the_same_row_are_linked_with_no_model(store) -> None:
    at, key = shared_row(store)

    allison = pages.load_page(store, "allison")
    (link,) = allison["links"]
    assert link["to"] == "tofino-trip" and link["source"] == page_links.SOURCE_SHARED
    assert link["refs"] == [key] and link["why"] == page_links.SHARED_WHY
    assert link["strength"] == page_links.LINK_STRENGTH
    assert [x["to"] for x in pages.load_page(store, "tofino-trip")["links"]] == ["allison"]
    (kept,) = H.events(store, pages.EV_LINK_KEPT)
    assert kept["via"] == page_links.SOURCE_SHARED and kept["refs"] == [key]
    H.run_pages(store, at)
    assert len(H.events(store, pages.EV_LINK_KEPT)) == 1, "the same row links them once"
    assert allison["related"][0]["gist"] == "Tofino trip: next month"


def test_a_links_strength_halves_and_a_shared_row_raises_it(store) -> None:
    at, key = shared_row(store)
    link = pages.load_page(store, "allison")["links"][0]
    set_at = page_cards.epoch(link["at"])

    assert page_links.strength(link, set_at) == pytest.approx(page_links.LINK_STRENGTH)
    assert page_links.strength(link, set_at + 30 * DAY) == pytest.approx(
        page_links.LINK_STRENGTH / 2)
    assert page_links.strength(link, set_at + 150 * DAY) < page_links.LINK_QUIET_UNDER

    H.told_fact(store, "Ryan", "Ryan and Allison booked a cabin for the Tofino trip",
                kind="event", run_id="run-cabin")

    def keep(messages):
        if "Page: Allison" in messages[-1]["content"]:
            return H.card_reply(known=[("She is his partner", ["is his partner"])],
                                gist="Allison: his partner", summary="His partner.")(messages)
        return H.card_reply(known=[("The Tofino trip is booked", ["is booked"])],
                            gist="Tofino trip: next month", summary="A trip.")(messages)

    H.night(store, at, H.Gateway(keep, keep))
    H.run_pages(store, at)

    raised = pages.load_page(store, "allison")["links"][0]
    assert raised["strength"] > page_links.LINK_STRENGTH
    assert raised["strength"] <= page_links.LINK_MAX
    assert len(raised["refs"]) == 2 and key in raised["refs"]


def test_a_quiet_link_is_kept_and_not_shown_and_returns(store) -> None:
    at, _ = shared_row(store)
    held = {p["id"]: p for p in pages.all_pages(store)}

    page_links.refresh_related(held, now=at + 150 * DAY)

    assert held["allison"]["related"] == [], "quiet: off the card"
    assert [x["to"] for x in held["allison"]["links"]] == ["tofino-trip"], "and not gone"
    page_links.refresh_related(held, now=at + DAY)
    assert [r["to"] for r in held["allison"]["related"]] == ["tofino-trip"]


def test_the_card_shows_at_most_three_links_strongest_first() -> None:
    held = {"hub": pages.empty_page("hub", name="Hub")}
    for n, level in enumerate((0.4, 0.9, 0.2, 0.7), 1):
        other = pages.empty_page(f"p{n}", name=f"Page {n}")
        held[f"p{n}"] = other
        held["hub"].setdefault("links", []).append(
            {"to": f"p{n}", "why": f"reason {n}", "strength": level,
             "at": "2026-01-01T00:00:00.000Z", "refs": []})

    page_links.refresh_related(held, now=page_cards.epoch("2026-01-01T00:00:00.000Z"))

    assert [r["to"] for r in held["hub"]["related"]] == ["p2", "p4", "p1"]
    held["hub"]["card_at"] = "set"
    card = page_cards.render_card(held["hub"])
    assert [x for x in card if x.startswith("Related: ")] == [
        "Related: Page 2: reason 2", "Related: Page 4: reason 4", "Related: Page 1: reason 1"]


def test_a_rewritten_page_nudges_the_pages_it_is_linked_to_once(store) -> None:
    at, _ = shared_row(store)
    allison = pages.load_page(store, "allison")

    first = page_links.nudge_linked(store, allison, now=at)
    second = page_links.nudge_linked(store, allison, now=at)

    trip = pages.load_page(store, "tofino-trip")
    assert (first, second) == (1, 0)
    assert [j["w"] for j in trip["jumps"] if j["why"] == page_links.LINKED_JUMP_WHY] \
        == [page_links.LINKED_JUMP]
    assert page_links.LINKED_JUMP < page_cards.JUMP
