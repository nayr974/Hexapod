"""Topic pages, landing 6: revising a page nobody touched.

`docs/architecture/topics-design-draft.md` 3.9 (b), (c) and section 5
landing 6: pressure and not a calendar, what a revision does, and
`depth: "history"`. Every interval is `at + n * DAY` from the store's clock.

BRIEF 546: the draft's arms, run and fixed; the arms marked BRIEF 546 are
this landing's own, each seen to fail on the draft as cherry-picked.
"""

from __future__ import annotations

import pytest
from brain.store import Store
from brain.tools import memory as memory_tool

from mind import goals, interests, page_cards, pages
from tests.rules import pages_harness as H

DAY = H.DAY
PARTNER = "Allison is his partner"
TIRED = "Allison is tired this week"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-06.db") as handle:
        yield handle


def card(**extra):
    base = {"known": [("She is his partner", [PARTNER])], "gist": "Allison: his partner",
            "summary": "His partner."}
    return H.card_reply(**{**base, **extra})


def carded(store, reply=None) -> float:
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    assert H.night(store, at, H.Gateway(reply or card()))["written"] == ["allison"]
    return at


def first_due_day(page: dict, at: float) -> int:
    """The first whole day after `at` on which the page's want clears its
    bar, by the rule's own two functions."""
    return next(d for d in range(1, 400)
                if page_cards.want(page, at + d * DAY) >= page_cards.bar(page, at + d * DAY))


# -------------------------------------------------- pressure, not a calendar


def test_the_want_grows_with_time_and_faster_for_a_stronger_page(store) -> None:
    at = H.wall(store)
    weak = {"card_at": page_cards.iso(at), "charge": 0.1, "status": "active"}
    strong = {**weak, "charge": 0.9, "open": [{"ref": "q"}], "doing": [{"ref": "g"}]}

    assert page_cards.want(weak, at) == 0.0
    assert 0.0 < page_cards.want(weak, at + 3 * DAY) < page_cards.want(weak, at + 9 * DAY)
    assert page_cards.want(strong, at + 3 * DAY) > page_cards.want(weak, at + 3 * DAY)
    assert page_cards.want({"charge": 0.9}, at + 99 * DAY) == 0.0, "never written: no want"


def test_a_rewrite_raises_the_bar_and_the_raise_halves(store) -> None:
    at = page_cards.epoch(page_cards.iso(H.wall(store)))
    page = {"card_at": page_cards.iso(at), "status": "active"}
    quiet = {**page, "status": interests.FADED}

    assert page_cards.bar(page, at) == page_cards.BAR_BASE + page_cards.BAR_RAISE
    assert page_cards.bar(page, at + 7 * DAY) == pytest.approx(
        page_cards.BAR_BASE + page_cards.BAR_RAISE / 2, abs=1e-3)
    assert page_cards.bar(quiet, at + 7 * DAY) > page_cards.bar(page, at + 7 * DAY)
    assert page_cards.bar(quiet, at + 56 * DAY) == pytest.approx(
        page_cards.BAR_BASE + page_cards.BAR_RAISE / 2, abs=1e-3)


def test_an_untouched_page_is_not_revised_when_its_want_clears_its_bar(store) -> None:
    """BRIEF 955 (it was 546's "revised when its want clears its bar"): the
    want against its bar was a schedule over the same members, so a page
    nothing reached is not cut again on that night or any later one; a row
    filed on it is what makes it due."""
    carded(store)
    page = pages.load_page(store, "allison")
    wrote = page_cards.epoch(page["card_at"])
    due = first_due_day(page, wrote)
    assert due > 2, "a page just rewritten is not due at once"

    on = H.run_cards(store, wrote + due * DAY, H.NoCalls())
    later = H.run_cards(store, wrote + (due + 30) * DAY, H.NoCalls())

    assert on["due"] == 0 and on["calls"] == 0
    assert later["due"] == 0 and later["calls"] == 0
    assert pages.load_page(store, "allison")["card_at"] == page["card_at"]


def test_a_cited_row_withdrawn_raises_the_want(store) -> None:
    at = carded(store)
    page = pages.load_page(store, "allison")
    calm = page_cards.want(page, at + DAY)

    assert H.forget(store, {"key": page["known"][0]["refs"][0]})["ok"]

    page = pages.load_page(store, "allison")
    (jumped,) = page["jumps"]
    assert jumped["w"] == page_cards.JUMP and "left the page" in jumped["why"]
    assert page_cards.want(page, at + DAY) == pytest.approx(calm + page_cards.JUMP, abs=1e-3)


def test_a_goal_on_the_page_closing_raises_the_want_once(store) -> None:
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    goal = H.goal(store, "Get to know Allison better", subject="Allison", at=at)
    H.night(store, at, H.Gateway(card()))
    state = goals.load(store)
    goals.find(state, goal["id"])["status"] = goals.DONE
    goals.save(store, state, now=at + 5.0)

    H.run_pages(store, at)
    H.run_pages(store, at)

    page = pages.load_page(store, "allison")
    assert [j["why"] for j in page["jumps"]] == [f"goal {goal['id']} closed"]
    assert page["want"] >= page_cards.JUMP and page["bar"] > page_cards.BAR_BASE


def test_an_unreached_page_goes_first_the_next_night(store, monkeypatch) -> None:
    """Inside the leg's deadline: what it does not reach stays due, keeps
    its want and is first in the order tomorrow."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.told_fact(store, "Zed", "Zed is his brother", run_id="run-z")
    H.run_pages(store, at)
    state = interests.load(store)
    interests.by_id(state, "allison")["charge"] = 0.9
    interests.save(store, state, now=at)
    H.run_pages(store, at)
    assert [p["id"] for p in page_cards.due_pages(store, now=at)] == ["allison", "zed"]
    monkeypatch.setattr(page_cards, "LEG_MARGIN_S", page_cards.FACULTY_TIMEOUT_S + 1.0)

    out = H.run_cards(store, at, H.NoCalls())

    assert out["unreached"] == ["allison", "zed"] and out["calls"] == 0
    monkeypatch.undo()
    page = pages.load_page(store, "zed")
    page.pop("unreached_at")
    pages.save_page(store, page, now=at)
    assert [p["id"] for p in page_cards.due_pages(store, now=at)] == ["allison", "zed"]
    weak_first = pages.load_page(store, "allison")
    weak_first.pop("unreached_at")
    pages.save_page(store, weak_first, now=at)
    marked = pages.load_page(store, "zed")
    marked["unreached_at"] = "set"
    pages.save_page(store, marked, now=at)
    assert [p["id"] for p in page_cards.due_pages(store, now=at)] == ["zed", "allison"]


# --------------------------------------------------- what a revision does


def test_two_disagreeing_rows_yield_one_unsure_line_citing_both(store) -> None:
    """Surfaced, never chosen. A line citing one row is not a contradiction."""
    at = H.wall(store)
    clinic = H.told_fact(store, "Allison", "Allison works at the clinic", kind="life",
                         run_id="run-a")
    hospital = H.told_fact(store, "Allison", "Allison works at the hospital", kind="state",
                           run_id="run-b")

    H.night(store, at, H.Gateway(H.card_reply(
        known=[("She works in health care", ["at the clinic", "at the hospital"])],
        unsure=[("whether it is the clinic or the hospital",
                 ["at the clinic", "at the hospital"]),
                ("whether she likes it", ["at the clinic"])],
        gist="Allison: someone he knows", summary="She works in health care.")))

    page = pages.load_page(store, "allison")
    (line,) = page["unsure"]
    assert sorted(line["refs"]) == sorted([clinic, hospital])
    assert page["run"]["unsure_refused"] == 1
    assert "Unsure: whether it is the clinic or the hospital" in page_cards.render_card(page)


def test_a_revision_alone_confirms_nothing(store) -> None:
    """Only a second independent row confirms; rewriting the card does not."""
    carded(store)
    page = pages.load_page(store, "allison")
    wrote = page_cards.epoch(page["card_at"])

    H.run_cards(store, wrote + first_due_day(page, wrote) * DAY, H.Gateway(card()))

    (line,) = pages.load_page(store, "allison")["known"]
    assert line["confirmed"] is False
    assert page_cards.NOT_CONFIRMED in page_cards.known_line(
        line, pages.load_page(store, "allison"))


def test_a_line_not_seen_again_reads_as_of_then_moves_to_earlier(store) -> None:
    """A passing state halves in 21 days (`people.FACT_HALFLIFE_D`). Past
    that the line reads "as of"; past twice that it is in `earlier`: kept,
    out of the short form. Nothing is deleted."""
    at = H.wall(store)
    H.told_fact(store, "Allison", TIRED, kind="state", run_id="run-a")
    H.night(store, at, H.Gateway(H.card_reply(
        known=[("She is tired this week", [TIRED])], gist="Allison: someone he knows",
        summary="She is tired.")))
    page = pages.load_page(store, "allison")
    line = dict(page["known"][0])
    seen = page_cards.epoch(line["as_of"])

    assert page_cards.age(page, now=seen + 20 * DAY) is False
    assert page_cards.age(page, now=seen + 23 * DAY) is True
    shown = page["known"][0]
    assert shown["as_of_shown"] is True
    assert f"as of {line['as_of']}" in page_cards.known_line(shown, page)
    assert page["short"]["known"] == [page_cards.known_line(shown, page)]

    assert page_cards.age(page, now=seen + 44 * DAY) is True
    assert page["known"] == [] and [k["text"] for k in page["earlier"]] == [line["text"]]
    assert page["earlier"][0]["refs"] == line["refs"], "kept, with its rows"
    assert page["short"]["known"] == [] and page["stale"] == {"gist": True, "summary": True}
    assert len(pages.members(page)) >= 1, "no row left the page"


def test_a_new_row_brings_an_earlier_line_back(store) -> None:
    at = H.wall(store)
    H.told_fact(store, "Allison", TIRED, kind="state", run_id="run-a")
    reply = dict(known=[("She is tired this week", [TIRED])],
                 gist="Allison: someone he knows", summary="She is tired.")
    H.night(store, at, H.Gateway(H.card_reply(**reply)))
    page = pages.load_page(store, "allison")
    seen = page_cards.epoch(page["known"][0]["as_of"])
    later = seen + 44 * DAY

    aged = H.run_cards(store, later, H.NoCalls())

    page = pages.load_page(store, "allison")
    #: BRIEF 955: no row came, so no card is cut; the line is aged in code.
    assert aged["written"] == [] and aged["calls"] == 0, aged
    assert [k["text"] for k in page["earlier"]] == ["She is tired this week"]
    assert page["known"] == []
    history, _ = page_cards.history_lines(store, page)
    assert any(h.startswith("Earlier (as of ") and "tired" in h for h in history)

    #: He says it again. The new row is stamped by the store's clock, so the
    #: night that reads it runs on that clock too (the 44-day jump above was
    #: the leg's clock only).
    again = H.told_fact(store, "Allison", "Allison is tired again this week", kind="state",
                        run_id="run-b")
    H.run_cards(store, H.wall(store), H.Gateway(H.card_reply(
        known=[("She is tired this week", ["tired again"])],
        gist="Allison: someone he knows", summary="She is tired.")))

    page = pages.load_page(store, "allison")
    (line,) = page["known"]
    assert line["text"] == "She is tired this week" and line["refs"] == [again]
    assert page["earlier"] == []


def test_a_wrong_candidate_on_an_untouched_page_is_unfiled_at_its_revision(store) -> None:
    """Nobody corrects by hand. A candidate the first write kept is ruled out
    when the page is next written. BRIEF 955: a page is written again only
    when it changed, so here a row filed on it brings the write (546 had a
    revision with no new row)."""
    at = H.wall(store)
    seed = H.his_turn(store, "my work has been busy this week")
    state = interests.load(store)
    interests.touch(state, "his work", source=interests.SOURCE_THEME, ref=f"turn:{seed}",
                    now=at)
    interests.save(store, state, now=at)
    wrong = H.his_turn(store, "give me a minute to work out the answer")
    base = dict(known=[("Work has been busy this week", ["busy this week"])],
                gist="his work: busy lately", summary="Busy.")
    H.night(store, at, H.Gateway(H.card_reply(**base)))
    pid = str(interests.find(interests.load(store), "his work")[interests.ID_FIELD])
    page = pages.load_page(store, pid)
    assert pages.member(page, f"t{wrong}")["held"] == pages.HELD_KEPT
    wrote = page_cards.epoch(page["card_at"])
    assert not page_cards.wants_card(page, wrote + first_due_day(page, wrote) * DAY)
    new = H.his_turn(store, "my work ran late again today")
    assert pages.file(store, page, f"t{new}", kind=pages.K_TURN, via=pages.VIA_KEY,
                      standing=pages.TOLD, now=H.night_now(at))
    pages.save_page(store, page, now=H.night_now(at))
    assert page_cards.wants_card(pages.load_page(store, pid))

    H.run_cards(store, wrote + DAY, H.Gateway(H.card_reply(
        **base, not_about=[("work out the answer", "solving something, not his job", "")])))

    page = pages.load_page(store, pid)
    assert f"t{wrong}" not in H.refs(page)
    assert page["unfiled"][f"t{wrong}"] == "solving something, not his job"


# ------------------------------------------------------------ depth: history


def test_depth_history_reads_back_what_it_used_to_say(store) -> None:
    at = carded(store, card(known=[("She is his partner", [PARTNER])]))
    H.told_fact(store, "Allison", "Allison grew up in Halifax", kind="life", run_id="run-c")
    H.night(store, at, H.Gateway(card(known=[("She is his partner", [PARTNER]),
                                             ("She grew up in Halifax", ["Halifax"])])))

    got = H.call(store, "recall_memory", {"about": "Allison", "depth": "history"})
    inner = H.call(store, "recall_memory", {"about": "Allison", "depth": "history"},
                   read_only=True, turn_source="inner_life")

    assert got["ok"] is True and got["depth"] == "history"
    assert any(line.startswith("Changed ") and "She grew up in Halifax" in line
               for line in got["memories"]), got["memories"]
    assert not any(line.startswith("Known:") for line in got["memories"])
    assert inner["ok"] is True and inner["memories"] == got["memories"]
    assert memory_tool.PAGE_DEPTHS == ("card", "history", "rows")
    from brain.context.blocks import approx_tokens

    assert sum(approx_tokens(x) for x in got["memories"]) <= page_cards.HISTORY_TOKENS + 50


def test_history_of_a_page_that_never_changed_says_so(store) -> None:
    carded(store)

    got = H.call(store, "recall_memory", {"about": "Allison", "depth": "history"})

    assert got["ok"] is True and got["memories"] == [] and "changed" in got["note"]


def test_history_stays_inside_its_budget() -> None:
    page = pages.empty_page("allison", name="Allison")
    page["earlier"] = [{"id": f"k{n}", "text": "an old line " * 20, "as_of": "x", "refs": []}
                       for n in range(200)]

    class NoStore:
        def query(self, *a, **kw):
            return []

    lines, cut = page_cards.history_lines(NoStore(), page, budget=300)

    assert lines and cut == 200 - len(lines)
    assert sum((len(x) + 3) // 4 for x in lines) <= 300


# ------------------------------------------------- BRIEF 546: the fixes' arms


def test_a_withdrawal_jump_is_stamped_when_the_row_left(store) -> None:
    """BRIEF 546: the draft stamped the jump with the card's own time, so
    the review page said the event happened when the card was written."""
    carded(store)
    page = pages.load_page(store, "allison")
    assert H.forget(store, {"key": page["known"][0]["refs"][0]})["ok"]
    left = H.wall(store)

    (jumped,) = pages.load_page(store, "allison")["jumps"]

    assert abs(page_cards.epoch(jumped["at"]) - left) < 5.0
    assert jumped["at"] != page["card_at"]


def test_a_jump_the_brain_appended_survives_the_legs_save() -> None:
    """BRIEF 546: `merge_page` merges the event list by its items. The leg
    read the row, the brain then appended a withdrawal's jump, the leg saved
    a goal's jump: both stand. A rewrite that spent the jumps it read drops
    those and keeps one appended after its read."""
    one = {"at": "a", "why": "a cited row left the page", "w": 1.0}
    two = {"at": "b", "why": "goal g1 closed", "w": 1.0}
    three = {"at": "c", "why": "a cited row left the page", "w": 1.0}
    base = {"id": "allison", "jumps": [one]}

    both = pages.merge_page(base, {"id": "allison", "jumps": [one, two]},
                            {"id": "allison", "jumps": [one, three]})
    spent = pages.merge_page(base, {"id": "allison", "jumps": []},
                             {"id": "allison", "jumps": [one, three]})

    assert both["jumps"] == [one, three, two]
    assert spent["jumps"] == [three]


def test_a_line_ages_by_its_facts_kind_not_by_a_turn_beside_it(store) -> None:
    """3.9 (c): "its kind of fact". A passing state cited with the turn he
    said it in is still a passing state: past twice 21 days it is earlier.
    The draft took the most durable of ALL refs, so the turn's 90 days held
    it in `known` for half a year."""
    at = H.wall(store)
    tired = H.told_fact(store, "Allison", TIRED, kind="state", run_id="run-a")
    H.night(store, at, H.Gateway(H.card_reply(
        known=[("She is tired this week", [TIRED, "something about Allison"])],
        gist="Allison: someone he knows", summary="She is tired.")))
    page = pages.load_page(store, "allison")
    (line,) = page["known"]
    assert tired in line["refs"] and any(r.startswith("t") for r in line["refs"])
    seen = page_cards.epoch(line["as_of"])

    assert page_cards.age(page, now=seen + 44 * DAY) is True

    assert page["known"] == [] and [k["text"] for k in page["earlier"]] == [line["text"]]


def test_a_fact_he_says_again_brings_its_earlier_line_back(store) -> None:
    """3.9 (c): "Seen again, it comes back." He restates the fact: the same
    key, its `last_seen` moves, and nothing new is filed, so only the row's
    own stamp can say it was seen again. The night's aging brings the line
    back to `known`, dated by that day, with no model call. MUTATION:
    `age_page` without `seen=fact_seen(...)` leaves it in `earlier`."""
    at = H.wall(store)
    tired = H.told_fact(store, "Allison", TIRED, kind="state", run_id="run-a")
    H.night(store, at, H.Gateway(H.card_reply(
        known=[("She is tired this week", [TIRED])], gist="Allison: someone he knows",
        summary="She is tired.")))
    seen = page_cards.epoch(pages.load_page(store, "allison")["known"][0]["as_of"])
    assert page_cards.age_page(store, "allison", now=seen + 44 * DAY) is True
    assert pages.load_page(store, "allison")["known"] == []

    row = store.get("state", tired)["json"]
    store.set("state", tired, {"json": {**row, "last_seen": seen + 43 * DAY}},
              writer="test.pages")
    assert page_cards.age_page(store, "allison", now=seen + 44 * DAY) is True

    page = pages.load_page(store, "allison")
    (line,) = page["known"]
    assert line["text"] == "She is tired this week" and page["earlier"] == []
    assert line["as_of"] == page_cards.iso(seen + 43 * DAY)[:10]
    assert line["as_of_shown"] is False, "seen a day ago: it reads plainly again"
    (version, *_) = page_cards.versions(store, "allison")
    assert version["why"] == "seen again" and version["changes"]["earlier_removed"]


def test_a_cut_history_names_the_budget_that_cut_it(store) -> None:
    """BRIEF 546: his turn's read has 6,000 tokens of story budget, the
    history level at most 3,000 (3.3's ladder). The draft cut at 3,000 and
    told the model it was over the 6,000-token budget."""
    carded(store)
    page = pages.load_page(store, "allison")
    page["earlier"] = [{"id": f"k{n}", "text": f"an old line number {n} " * 12,
                        "as_of": page["known"][0]["as_of"], "refs": []} for n in range(200)]
    pages.save_page(store, page, now=H.wall(store))

    got = H.call(store, "recall_memory", {"about": "Allison", "depth": "history"},
                 turn_source="voice")

    assert got["ok"] is True and got["memories"]
    assert f"over the {page_cards.HISTORY_TOKENS}-token budget" in got["note"], got["note"]
