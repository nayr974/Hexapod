"""Topic pages, landing 8: how pages relate, and the recall leg left alone.

`docs/architecture/topics-design-draft.md` 3.4 and section 5 landing 8.
Links come from shared rows (certain, no model) and from nearness of meaning
(one vector per card, which only ever PROPOSES). The vectors are kept off the
`embeddings` table, so the turn's own vector search is untouched.

BRIEF 548: the draft's arms run here, each seen to fail with the behaviour
removed or mutated; the arms marked BRIEF 548 each failed on the draft as it
landed. Replies are routed to their call by the page they are for (`ByPage`),
never by the order the leg happens to reach the pages in.
"""

from __future__ import annotations

import asyncio
import inspect
import time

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


class ByPage(H.Gateway):
    """BRIEF 548: a scripted nightly gateway that answers each card call by
    the PAGE it is for (`Page: <name>`), so a reply never goes to the wrong
    page because the leg reached them in another order. A page with no
    script is an unscripted call (the test fails). Records the pages asked."""

    def __init__(self, **by_name) -> None:
        super().__init__()
        self.by_name = {k.replace("_", " "): v for k, v in by_name.items()}
        self.pages: list[str] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer=""):
        self.calls.append({"messages": list(messages), "schema": dict(schema),
                           "schema_name": schema_name, "consumer": consumer})
        head = messages[-1]["content"].splitlines()[0]
        name = head.removeprefix("Page: ").split(" (")[0]
        self.pages.append(name)
        if name not in self.by_name:
            raise AssertionError(f"an unscripted card call for {name!r}")
        return self.by_name[name](list(messages))


def person(store, who: str, fact: str, *, at: float) -> None:
    H.told_fact(store, who, fact, run_id=f"run-{who}")


def three_pages(store) -> float:
    """Allison (his partner), a subject page on the Tofino trip, and Zed."""
    at = H.wall(store)
    #: BRIEF 935: a keep cites a row about both pages: each names the other.
    person(store, "Allison", "Allison is his partner, planning the Tofino trip", at=at)
    person(store, "Zed", "Zed is his brother", at=at)
    seed = H.his_turn(store, "the Tofino trip with Allison is booked for next month")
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


def embed(store, gateway=None, *, now: float) -> dict:
    return asyncio.run(page_vectors.embed_pages(store, gateway or Embeds(), now=now))


# ------------------------------------------------- the recall leg, untouched


def test_the_floor_is_the_recall_legs_own() -> None:
    assert page_links.LINK_FLOOR == recall.MIN_SCORE


def test_automatic_recall_is_identical_with_and_without_page_vectors(store) -> None:
    """FOUND IN THE CODE (3.4): the turn's vector leg takes its nearest three
    with no filter. Page vectors are therefore never written to `embeddings`;
    the leg's hits are the same rows, in the same order, before and after."""
    at = three_pages(store)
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

    out = embed(store, now=at + 10.0)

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

    out = embed(store, now=at + 10.0)

    assert out["proposed"], "the control: the vectors did propose"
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


def ruling(keep, why: str, *, to: str = "l1", shown: list | None = None):
    """A card reply that rules on the proposal `to` when it is shown one,
    citing a row of its own page; with none shown, the card alone. `shown`
    collects the pages that were shown a proposal."""
    def reply(messages):
        body = messages[-1]["content"]
        mine = "Allison" if "Page: Allison" in body else "Tofino trip"
        if mine == "Allison":
            base = allison_card(messages)
            needle = "is his partner"
        else:
            base = H.card_reply(known=[("The Tofino trip is booked", ["is booked"])],
                                gist="Tofino trip: next month",
                                summary="A trip to Tofino.")(messages)
            needle = "is booked"
        if page_links.RULING_HEADER not in body:
            return base
        if shown is not None:
            shown.append(mine)
        other = "Tofino trip: A trip to Tofino." if mine == "Allison" else "Allison: His partner."
        assert f"[{to}] {other}" in body, body
        return {**base, "links": [{"to": to, "keep": keep, "why": why,
                                   "refs": [H.token(messages, needle)]}]}
    return reply


def trip_card(messages):
    """The trip page's own card, when it has nothing to rule on."""
    return H.card_reply(known=[("The Tofino trip is booked", ["is booked"])],
                        gist="Tofino trip: next month", summary="A trip to Tofino.")(messages)


def proposed_and_due(store) -> float:
    """The pair proposed; the night after, when both pages are due."""
    at = three_pages(store)
    embed(store, now=at + 10.0)
    return at + DAY


def allison_card(messages):
    return H.card_reply(known=[("She is his partner", ["is his partner"])],
                        gist="Allison: his partner", summary="His partner.")(messages)


def test_a_proposal_makes_both_pages_due_the_next_night(store) -> None:
    """BRIEF 548, PRESSURE THAT DID NOT FIRE IN TIME: 3.4 says a proposal
    raises the want "so it is ruled on within a night or two". The draft's
    jump was one event (1.0), and a page carded that day stayed under its
    bar (up to 3.0) for about nine days. The proposal's jump is the whole of
    the highest bar."""
    when = proposed_and_due(store)

    for pid in ("allison", "tofino-trip"):
        page = pages.load_page(store, pid)
        assert page_cards.want(page, when) >= page_cards.bar(page, when), pid
        assert page_cards.wants_card(page, when)
    zed = pages.load_page(store, "zed")
    assert not page_cards.wants_card(zed, when), "the control: no proposal, not due"
    assert page_links.PROPOSED_JUMP >= page_cards.BAR_BASE + page_cards.BAR_RAISE


def test_a_kept_link_carries_its_reason_on_both_pages(store) -> None:
    """Ruled on at the page's next write: kept, with the reason in one short
    clause, cited to rows where it can be."""
    when = proposed_and_due(store)
    #: Each page's reply goes to that page's call, whichever the leg reaches
    #: first; whichever rules first, the other has nothing left to rule on.
    shown: list[str] = []
    rule = ruling(True, "his partner; they are planning the trip", shown=shown)
    gateway = ByPage(Allison=rule, Tofino_trip=rule)
    H.run_cards(store, when, gateway)
    H.run_pages(store, when)

    allison, trip = pages.load_page(store, "allison"), pages.load_page(store, "tofino-trip")
    (ruler,) = shown
    (link,) = allison["links"]
    assert link["to"] == "tofino-trip" and link["source"] == page_links.SOURCE_VECTOR
    assert link["why"] == "his partner; they are planning the trip"
    ruled = allison if ruler == "Allison" else trip
    assert link["refs"] and link["refs"][0] in H.refs(ruled), "cited to the ruling page's row"
    assert [x["to"] for x in trip["links"]] == ["allison"]
    assert allison["proposals"] == [] and trip["proposals"] == []
    (kept,) = H.events(store, pages.EV_LINK_KEPT)
    assert kept["why"] == link["why"] and kept["via"] == "vector"
    assert sorted(gateway.pages) == ["Allison", "Tofino trip"]
    got = H.call(store, "recall_memory", {"about": "Allison"})
    assert ("Related: Tofino trip (his partner; they are planning the trip): "
            "Tofino trip: next month") in got["memories"]


def test_the_related_list_comes_back_on_request_only(store) -> None:
    """BRIEF 548: "the related list comes back on request only in this
    landing" (and 3.7: related lines reach a reply one landing after links).
    The draft put "Related:" lines into `render_card`, which is also what a
    goal's step and an inner-life pass are handed (`card_for`,
    `goals.page_lines`): pushed, not pulled. Only `recall_memory` says it."""
    at, _ = shared_row(store)
    allison = pages.load_page(store, "allison")
    assert allison["related"], "the control: the page has a related list"

    assert not [x for x in page_cards.render_card(allison) if x.startswith("Related")]
    assert "Related" not in page_cards.card_for(store, "Allison")
    assert page_cards.card_for(store, "Allison"), "the control: the card is read"
    got = H.call(store, "recall_memory", {"about": "Allison"})
    assert [x for x in got["memories"] if x.startswith("Related: Tofino trip")]


def test_a_refused_pair_is_not_proposed_again(store) -> None:
    when = proposed_and_due(store)

    refuse = ruling(False, "nothing ties them")
    H.run_cards(store, when, ByPage(Allison=refuse, Tofino_trip=refuse))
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

    H.run_cards(store, when, ByPage(Allison=silent, Tofino_trip=silent))

    assert [p["to"] for p in pages.load_page(store, "allison")["proposals"]] == ["tofino-trip"]
    assert H.events(store, pages.EV_LINK_KEPT, pages.EV_LINK_REFUSED) == []


def test_a_keep_with_no_reason_stays_proposed_and_is_not_refused(store) -> None:
    """BRIEF 548: 3.4 keeps a link "with the reason" or refuses it. The draft
    read a keep that gave no reason as a refusal, so a malformed reply ended
    the pair for good."""
    when = proposed_and_due(store)
    reasonless = ruling(True, "  ")

    out = H.run_cards(store, when, ByPage(Allison=reasonless, Tofino_trip=reasonless))

    assert sorted(out["written"]) == ["allison", "tofino-trip"], out
    for pid, other in (("allison", "tofino-trip"), ("tofino-trip", "allison")):
        page = pages.load_page(store, pid)
        assert [p["to"] for p in page["proposals"]] == [other]
        assert page.get("refused_links") in (None, []) and page.get("links") in (None, [])
    assert H.events(store, pages.EV_LINK_KEPT, pages.EV_LINK_REFUSED) == []


def test_a_ruling_token_names_its_proposal_not_its_place(store) -> None:
    """BRIEF 548, A TOKEN THAT SHIFTED: the writer cites a proposal by token
    and the reply is read on the page as it is AFTER the call. The draft's
    token was the proposal's place among the pending ones, so a proposal
    ruled on meanwhile moved every later token onto another pair. The token
    is the proposal's own number (`l<n>`)."""
    page = pages.empty_page("hub", name="Hub")
    page["proposals"] = [{"to": "aa", "score": 0.5, "n": 1}, {"to": "bb", "score": 0.5, "n": 2}]
    assert page_links.ruling_tokens(page) == {"l1": "aa", "l2": "bb"}
    page["proposals"] = page["proposals"][1:]
    assert page_links.ruling_tokens(page) == {"l2": "bb"}


def test_a_ruling_made_while_another_proposal_left_lands_on_its_own_pair(store) -> None:
    """The same, through the leg: Allison's page holds two proposals (the
    trip, l1; Zed, l2). While her call runs, the trip's proposal leaves her
    row (another write ruled on it); her reply refuses l2. Zed's pair is the
    one refused, and the trip is not touched."""
    at = three_pages(store)

    class Near(Embeds):
        async def embed(self, texts, *, tags=None, **kw):
            self.calls.append(list(texts))
            return [unit(1.0, 0.0) if "Allison" in t or "partner" in t
                    else unit(0.8, 0.6) for t in texts]

    out = embed(store, Near(), now=at + 10.0)
    assert len(out["proposed"]) == 3, out
    allison = pages.load_page(store, "allison")
    tokens = page_links.ruling_tokens(allison)
    assert tokens == {"l1": "tofino-trip", "l2": "zed"}, tokens

    def her(messages):
        page = pages.load_page(store, "allison")
        page["proposals"] = [p for p in page["proposals"] if p["to"] != "tofino-trip"]
        pages.save_page(store, page, now=at + DAY)
        return {**allison_card(messages),
                "links": [{"to": "l2", "keep": False, "why": "not tied"}]}

    def plain(messages):
        body = messages[-1]["content"]
        name = body.splitlines()[0].removeprefix("Page: ").split(" (")[0]
        return H.card_reply(known=[], gist=f"{name}: a page", summary="A page.")(messages)

    H.run_cards(store, at + DAY, ByPage(Allison=her, Zed=plain, Tofino_trip=plain))

    assert pages.load_page(store, "allison")["refused_links"] == ["zed"]
    assert pages.load_page(store, "zed")["refused_links"] == ["allison"]
    assert "allison" not in (pages.load_page(store, "tofino-trip").get("refused_links") or [])


# --------------------------------------------------------------- shared rows


def his_card(messages):
    """BRIEF 669: his page holds the fact keyed to him, so it is due a card
    too; its one line rests on that fact."""
    return H.card_reply(known=[("He is going to Tofino with Allison", ["Tofino trip in May"])],
                        gist="Ryan: off to Tofino", summary="He is going to Tofino.")(messages)


def others(page) -> list[dict]:
    """The page's links to anyone but him. BRIEF 669: the fact of his that
    names both is on his page by key, so his page shares it with both."""
    return [x for x in page["links"] if x["to"] != pages.PRIMARY]


def shared_row(store) -> tuple[float, str]:
    """A fact of his that names both: a candidate on both pages, kept by
    each page's writer, and from then on a row the two pages share. BRIEF
    669: it is on his page by key too, so his page is linked to both."""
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
        if "Page: Ryan" in messages[-1]["content"]:
            return his_card(messages)
        if "Page: Allison" in messages[-1]["content"]:
            return H.card_reply(known=[("She is his partner", ["is his partner"])],
                                gist="Allison: his partner", summary="His partner.")(messages)
        return H.card_reply(known=[("The Tofino trip is booked", ["is booked"])],
                            gist="Tofino trip: next month", summary="A trip.")(messages)

    H.night(store, at, H.Gateway(reply, reply, reply))
    H.run_pages(store, at)
    judge_shared(store, at, key)
    return at, key


#: The writer's reason for keeping the shared pairs (`judge_shared`).
JUDGED_WHY = "both are about the Tofino trip in May"


def judge_shared(store, at: float, key: str, *, why: str = JUDGED_WHY) -> None:
    """BRIEF 935: a shared row only PROPOSES; the writer keeps each pair on
    the row about both (`page_links.rule`, as the card write applies it),
    then the pages leg refreshes `related`."""
    for pid in (pages.PRIMARY, "allison", "tofino-trip"):
        page = pages.load_page(store, pid)
        tokens = page_links.ruling_tokens(page)
        if not tokens:
            continue
        reply = {"links": [{"to": t, "keep": True, "why": why, "refs": ["r1"]}
                           for t in tokens]}
        page_links.rule(store, page, reply, lambda raw: page_cards._cited(raw, {"r1": key}),
                        now=at)
        pages.save_page(store, page, now=at)
    H.run_pages(store, at)


def test_two_pages_that_hold_the_same_row_are_proposed_and_linked_when_judged(store
                                                                              ) -> None:
    """BRIEF 935: the shared row PROPOSES with no model; the writer keeps it
    with its reason on the row about both."""
    at, key = shared_row(store)

    proposed = H.events(store, pages.EV_LINK_PROPOSED)
    assert len(proposed) == 3 and all(p["via"] == page_links.SOURCE_SHARED for p in proposed)
    allison = pages.load_page(store, "allison")
    (link,) = others(allison)
    assert link["to"] == "tofino-trip" and link["source"] == page_links.SOURCE_SHARED
    assert link["refs"] == [key] and link["why"] == JUDGED_WHY and link["judged"] is True
    assert link["strength"] == page_links.LINK_STRENGTH
    assert [x["to"] for x in others(pages.load_page(store, "tofino-trip"))] == ["allison"]
    #: BRIEF 669: his page is linked to the pages of his life by the row.
    his = pages.load_page(store, pages.PRIMARY)
    assert sorted(x["to"] for x in his["links"]) == ["allison", "tofino-trip"]
    assert all(x["refs"] == [key] for x in his["links"])
    kept = H.events(store, pages.EV_LINK_KEPT)
    assert len(kept) == 3, "three pages, three pairs"
    assert all(k["via"] == page_links.SOURCE_SHARED and k["refs"] == [key] for k in kept)
    H.run_pages(store, at)
    assert len(H.events(store, pages.EV_LINK_KEPT)) == 3, "the same row links them once"
    assert [r["gist"] for r in allison["related"] if r["to"] == "tofino-trip"] == [
        "Tofino trip: next month"]


def test_a_links_strength_halves_and_a_shared_row_raises_it(store) -> None:
    at, key = shared_row(store)
    (link,) = others(pages.load_page(store, "allison"))
    set_at = page_cards.epoch(link["at"])

    assert page_links.strength(link, set_at) == pytest.approx(page_links.LINK_STRENGTH)
    assert page_links.strength(link, set_at + 30 * DAY) == pytest.approx(
        page_links.LINK_STRENGTH / 2)
    assert page_links.strength(link, set_at + 150 * DAY) < page_links.LINK_QUIET_UNDER

    H.told_fact(store, "Ryan", "Ryan and Allison booked a cabin for the Tofino trip",
                kind="event", run_id="run-cabin")

    def keep(messages):
        if "Page: Ryan" in messages[-1]["content"]:
            return his_card(messages)
        if "Page: Allison" in messages[-1]["content"]:
            return H.card_reply(known=[("She is his partner", ["is his partner"])],
                                gist="Allison: his partner", summary="His partner.")(messages)
        return H.card_reply(known=[("The Tofino trip is booked", ["is booked"])],
                            gist="Tofino trip: next month", summary="A trip.")(messages)

    H.night(store, at, H.Gateway(keep, keep, keep))
    H.run_pages(store, at)

    (raised,) = others(pages.load_page(store, "allison"))
    assert raised["strength"] > page_links.LINK_STRENGTH
    assert raised["strength"] <= page_links.LINK_MAX
    assert len(raised["refs"]) == 2 and key in raised["refs"]


def test_a_quiet_link_is_kept_and_not_shown_and_returns(store) -> None:
    at, _ = shared_row(store)
    held = {p["id"]: p for p in pages.all_pages(store)}

    page_links.refresh_related(held, now=at + 150 * DAY)

    assert held["allison"]["related"] == [], "quiet: off the card"
    assert [x["to"] for x in others(held["allison"])] == ["tofino-trip"], "and not gone"
    page_links.refresh_related(held, now=at + DAY)
    assert [r["to"] for r in held["allison"]["related"]
            if r["to"] != pages.PRIMARY] == ["tofino-trip"]


def test_the_related_list_holds_at_most_three_links_strongest_first() -> None:
    now = time.time()
    held = {"hub": pages.empty_page("hub", name="Hub")}
    for n, level in enumerate((0.4, 0.9, 0.2, 0.7), 1):
        other = pages.empty_page(f"p{n}", name=f"Page {n}")
        held[f"p{n}"] = other
        held["hub"].setdefault("links", []).append(
            {"to": f"p{n}", "why": f"reason {n}", "strength": level,
             "at": page_cards.iso(now), "refs": []})

    page_links.refresh_related(held, now=now)

    assert [(r["to"], r["name"], r["why"]) for r in held["hub"]["related"]] == [
        ("p2", "Page 2", "reason 2"), ("p4", "Page 4", "reason 4"), ("p1", "Page 1", "reason 1")]


def test_a_rewritten_page_nudges_the_pages_it_is_linked_to_once(store) -> None:
    at, _ = shared_row(store)
    allison = pages.load_page(store, "allison")

    first = page_links.nudge_linked(store, allison, now=at)
    second = page_links.nudge_linked(store, allison, now=at)

    trip = pages.load_page(store, "tofino-trip")
    #: BRIEF 669: she is linked to the trip and to him, one nudge each.
    assert (first, second) == (2, 0)
    assert [j["w"] for j in trip["jumps"] if j["why"] == page_links.LINKED_JUMP_WHY] \
        == [page_links.LINKED_JUMP]
    assert page_links.LINKED_JUMP < page_cards.JUMP


def test_a_quiet_link_does_not_nudge(store) -> None:
    at, _ = shared_row(store)
    allison = pages.load_page(store, "allison")

    assert page_links.nudge_linked(store, allison, now=at + 150 * DAY) == 0
    assert page_links.nudge_linked(store, allison, now=at + DAY) == 2, "the control"


# ------------------------------------------- BRIEF 548: the guard, the clock


def test_a_proposal_does_not_overwrite_a_row_filed_after_the_listing_was_read(
        store, monkeypatch) -> None:
    """BRIEF 548, AN UNGUARDED TWO-PROCESS SAVE: the draft's `propose` saved
    every page dict of a listing it read, outside any guarded writer, so a
    plain set wrote over whatever the memory tools filed onto that row after
    the read. Each pair is now put on the rows as they are (`propose_pair`)."""
    at = three_pages(store)
    rows = page_vectors.stale(store)
    made = asyncio.run(Embeds().embed([t for _, t, _ in rows]))
    assert page_vectors._write(store, rows, made, at + 5.0) == 3
    real = pages.all_pages

    def listing_then_a_filing(handle):
        listed = real(handle)
        #: The brain's memory tools file onto her row after the listing.
        page = pages.load_page(handle, "allison")
        page["members"] = [*pages.members(page), {"ref": "turn:9999", "kind": pages.K_TURN,
                                                  "standing": pages.TOLD, "at": "x"}]
        pages.save_page(handle, page, now=at + 6.0)
        monkeypatch.setattr(pages, "all_pages", real)
        return listed

    held = page_vectors.vectors(store)
    monkeypatch.setattr(pages, "all_pages", listing_then_a_filing)
    made = page_links.propose(store, held, now=at + 10.0)

    assert made == [("allison", "tofino-trip", 0.8)], "the control: it proposed"
    page = pages.load_page(store, "allison")
    assert [p["to"] for p in page["proposals"]] == ["tofino-trip"]
    assert "turn:9999" in H.refs(page), "the filing made after the listing was lost"


def test_the_link_writers_are_guarded_writers() -> None:
    """The census (`test_551`) finds every saver of a page row; these are
    the ones this landing adds, each an `interests.one_writer`."""
    for fn in (page_links.propose_pair, page_links.rule, page_links.nudge_linked):
        assert inspect.unwrap(fn) is not fn and fn.__wrapped__.__name__ == fn.__name__


def test_the_embed_is_capped_in_count_and_time(store, monkeypatch) -> None:
    """BRIEF 548, AN UNCAPPED CALL: the draft embedded every stale card in one
    call with no deadline. At most `EMBED_BATCH_MAX` a night, the oldest card
    first, under `EMBED_DEADLINE_S` at the nightly priority; the rest wait."""
    at = three_pages(store)
    monkeypatch.setattr(page_vectors, "EMBED_BATCH_MAX", 2)

    class Timed(Embeds):
        def __init__(self) -> None:
            super().__init__()
            self.kw: list[dict] = []

        async def embed(self, texts, *, tags=None, **kw):
            self.kw.append(dict(kw))
            return await super().embed(texts, tags=tags)

    gateway = Timed()
    first = embed(store, gateway, now=at + 10.0)
    second = embed(store, gateway, now=at + 20.0)

    assert (first["embedded"], first["left"]) == (2, 1)
    assert (second["embedded"], second["left"]) == (1, 0)
    assert [len(c) for c in gateway.calls] == [2, 1]
    assert all(k.get("deadline_s") == page_vectors.EMBED_DEADLINE_S
               and k.get("priority") == page_vectors.EMBED_PRIORITY for k in gateway.kw)


def test_the_gateway_the_window_holds_has_the_embed_it_calls() -> None:
    """The draft's DRAFT-UNVERIFIED (60ccca76), read: `NightlyWindow.gateway`
    is `brain.gateway` (`build_nightly`), a `Gateway`, whose `embed` is a
    coroutine taking the keywords `embed_pages` passes."""
    from brain.gateway.gateway import ModelGateway as Gateway
    from brain.scheduler import nightly

    sig = inspect.signature(Gateway.embed)
    assert inspect.iscoroutinefunction(Gateway.embed)
    assert {"tags", "deadline_s", "priority"} <= set(sig.parameters)
    assert "gateway=brain.gateway" in inspect.getsource(nightly.build_nightly)


def test_the_window_hands_the_job_its_own_clock(store, monkeypatch) -> None:
    """BRIEF 548, A MISSING CLOCK: the draft's job read the wall clock; the
    window hands it the window's own time, read after the pool."""
    import datetime as dt

    from brain.scheduler import nightly

    seen: dict = {}

    async def spy(store, gateway, *, now):
        seen.update(now=now, gateway=gateway)
        return {"embedded": 0, "proposed": [], "error": None}

    monkeypatch.setattr(page_vectors, "embed_pages", spy)

    class Pool:
        gateway_call = None

        def faculties(self):
            return []

        def run(self, store, **kw):
            return {"faculties": []}

    at = dt.datetime.now(dt.UTC).replace(microsecond=0) - dt.timedelta(hours=5)
    window = nightly.NightlyWindow(store=store, gateway=Embeds(),
                                   config=nightly.NightlyConfig(), pool=Pool())
    out = asyncio.run(window.run_window(at=at))

    assert seen["now"] == at.timestamp() and isinstance(seen["gateway"], Embeds)
    assert "page_vectors" in out
    off = nightly.NightlyWindow(store=store, gateway=Embeds(),
                                config=nightly.NightlyConfig(gateway=False), pool=Pool())
    asyncio.run(off.run_window(at=at))
    assert seen["gateway"] is None, "a model-free window embeds nothing"


# ---------------------------------------------------- BRIEF 548: forgetting


def test_a_forgotten_page_leaves_no_name_on_the_pages_linked_to_it(store) -> None:
    """BRIEF 548, 3.5: a forgotten page's tombstone holds no content, but the
    draft left its name and the link's reason on every page linked to it,
    and its vector (made from its card's words) in its row."""
    from mind import people

    at, _ = shared_row(store)
    embed(store, now=at + 10.0)
    assert page_vectors.vectors(store).get("allison"), "the control: her vector is held"
    assert [x["to"] for x in others(pages.load_page(store, "tofino-trip"))] == ["allison"]

    people.forget(store, "Allison")
    H.run_pages(store, at)
    out = embed(store, now=at + 20.0)

    trip = pages.load_page(store, "tofino-trip")
    assert others(trip) == [] and "Allison" not in str(trip["related"])
    #: BRIEF 550: the forget clears the vector itself, at once; the window's
    #: `clear_forgotten` is the backstop and finds nothing left.
    assert out["cleared"] == 0
    held = store.get("state", page_vectors.vector_key("allison"))["json"]
    assert held["vector"] is None
