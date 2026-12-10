"""Topic pages, landing 4: the index in the prefix, the short form on a turn.

`docs/architecture/topics-design-draft.md` 3.7 (on the turn, the budget rule,
the index) and section 5 landing 4. The brain is 404's `sealed_brain` (an
aligned brain on a real store, the prelude on, tokens counted as words).

Written as a draft on a box with no pytest; run and fixed by 544.
"""

from __future__ import annotations

import asyncio
import time

import pytest
from brain.context import blocks
from brain.context.assembly import PAGE_ON_TURN_SLOT
from brain.context.prelude import prelude_for_store
from brain.mind_loop import inner_life
from brain.store import Store

from mind import curiosity, interests, page_cards, pages
from tests.rules import pages_harness as H
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import (
    SESSION,
    sealed_brain,
)

PARTNER = "Allison is his partner"
CLINIC = "Allison works at the clinic"
ON_ALLISON = "Did Allison say when she is coming back?"
ON_WEATHER = "It looks like rain again this afternoon."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-04.db") as handle:
        yield handle


def words(text: str) -> int:
    return len(text.split())


def carded(store, who: str = "Allison", *, gist: str = "") -> dict:
    """A person page with a two-line card, through the writers and both legs."""
    at = H.wall(store)
    H.told_fact(store, who, f"{who} is his partner", run_id=f"run-a-{who}")
    H.told_fact(store, who, f"{who} works at the clinic", kind="life", run_id=f"run-b-{who}")
    out = H.night(store, at, H.Gateway(H.card_reply(
        known=[("She is his partner", ["is his partner"]),
               ("She works at a clinic", ["works at the clinic"])],
        missing=["when she is around"], gist=gist or f"{who}: his partner",
        summary="His partner; she works at a clinic.", summary_from=(1, 2))))
    assert out["written"], out
    return pages.load_page(store, pages.person_id(who))


def slot(ctx, name: str) -> str:
    return next((s.text for s in ctx.slots if s.name == name), "")


def others(ctx) -> dict[str, str]:
    return {s.name: s.text for s in ctx.slots if s.name != PAGE_ON_TURN_SLOT}


def page_row(pid: str, name: str, *, gist: str = "", status: str = "active",
             charge: float = 0.2, **extra) -> dict:
    """A page dict for the PURE renderers, from the row's own declared shape
    (`pages.empty_page`). The store-backed arms below go through the writers."""
    row = pages.empty_page(pid, name=name)
    row.update({"gist": gist or f"{name}: something he cares about", "status": status,
                "charge": charge, "card_at": "set", "rev": 1,
                "known": [{"id": "k1", "text": "a line", "refs": ["t1"],
                           "standing": pages.TOLD, "confirmed": True}],
                "short": {"summary": f"About {name}.", "known": ["a line (told)"],
                          "missing": ""}, **extra})
    return row


# --------------------------------------------------------------- the index


def test_the_index_is_ordered_by_page_id_and_never_by_strength() -> None:
    """412's rule: an order that moves with a number re-seals the prefix."""
    rows = [page_row("zebra-finches", "zebra finches", charge=0.9),
            page_row("allison", "Allison", charge=0.1),
            page_row("magic", "Magic", charge=0.5)]

    text = blocks.render_pages_index(rows)

    lines = text.splitlines()
    assert lines[0] == blocks.PAGES_INDEX_HEADER
    assert lines[1:4] == ["- Allison: something he cares about",
                          "- Magic: something he cares about",
                          "- zebra finches: something he cares about"]
    stronger = [dict(r, charge=1.0 - r["charge"]) for r in rows]
    assert blocks.render_pages_index(stronger) == text
    assert blocks.render_pages_index(list(reversed(rows))) == text


def test_the_index_counts_the_quiet_ones_and_leaves_out_the_gone() -> None:
    rows = [page_row("allison", "Allison"),
            page_row("barn-owls", "barn owls", status="faded"),
            page_row("mtg", "MTG", merged_into="magic"),
            page_row("sam", "Sam", forgotten=True)]

    text = blocks.render_pages_index(rows)

    assert "- Allison" in text and "barn owls" not in text
    assert "MTG" not in text and "Sam" not in text
    assert "And 1 more that is quiet" in text
    assert blocks.render_pages_index([rows[1]]) == "", "no active page, no section"
    assert blocks.render_pages_index(None) == ""


def test_the_index_holds_its_ceiling() -> None:
    rows = [page_row(f"page-{n:03d}", f"subject number {n}") for n in range(120)]

    text = blocks.render_pages_index(rows, count_tokens=words)

    assert words(text) <= blocks.PAGES_INDEX_BUDGET_TOKENS
    shown = [line for line in text.splitlines() if line.startswith("- ")]
    assert 0 < len(shown) < 120
    assert shown == [f"- subject number {n}: something he cares about"
                     for n in range(len(shown))], "cut from the end of the id order"
    assert f"And {120 - len(shown)} more" in text


def test_the_index_is_in_the_sealed_prefix_beside_the_people(store) -> None:
    carded(store)
    brain = sealed_brain(store)

    prefix = brain.assembler.prefix

    assert blocks.PAGES_INDEX_HEADER in prefix and "- Allison: his partner" in prefix
    assert brain.prelude.pages_index.startswith(blocks.PAGES_INDEX_HEADER)
    ctx = brain.assembler.build(ON_WEATHER, session_id=SESSION)
    assert blocks.PAGES_INDEX_HEADER in ctx.messages[0]["content"]
    assert blocks.PAGES_INDEX_HEADER not in ctx.messages[-1]["content"]


def test_the_prefix_is_byte_equal_across_a_day_in_which_pages_changed(store) -> None:
    """The index is built where the prelude is built fresh; an off-turn
    re-seal carries the sealed text through. A page born at noon is not in
    it until morning, and still reaches a turn on it through the tail."""
    carded(store)
    brain = sealed_brain(store)
    sealed = brain.prelude
    carded(store, "Priya", gist="Priya: a friend from work")

    resealed = prelude_for_store(store, brain.config.memory_dir,
                                 count_tokens=brain.assembler.count_tokens,
                                 on_my_mind_wording=sealed.on_my_mind_wording or None,
                                 pages_index=sealed.pages_index)
    fresh = prelude_for_store(store, brain.config.memory_dir,
                              count_tokens=brain.assembler.count_tokens)

    assert resealed.pages_index == sealed.pages_index
    assert "Priya" not in resealed.pages_index and "Priya" in fresh.pages_index
    assert "priya" in [e["id"] for e in resealed.pages_on_turn]
    start = sealed.text.index(blocks.PAGES_INDEX_HEADER)
    assert resealed.text[:start + len(sealed.pages_index)] \
        == sealed.text[:start + len(sealed.pages_index)]


def test_a_reseal_refreshes_the_turns_list_and_not_the_index(store) -> None:
    """The draft's DRAFT-UNVERIFIED arm, run (544). It drives
    `brain.mind_reseal.tick()` as 404's arms do (`_clocked`: the window past
    and his last turn quiet), with a new curiosity so the re-seal RUNS and the
    prefix moves: the `## On my mind` section changes and the index section
    does not, and the page born after the seal reaches the turn's list. The
    draft's version could not run (`carded` inside a running loop) and its
    assertion held whether or not a re-seal ran."""
    from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import _clocked

    carded(store)
    brain = sealed_brain(store)
    _clocked(brain)
    before = brain.assembler.prefix
    sealed = brain.prelude.pages_index
    carded(store, "Priya", gist="Priya: a friend from work")
    curiosity.add(store, "Why is the hallway light on at noon?", now=time.time())

    result = asyncio.run(brain.mind_reseal.tick())

    assert result and result["ran"] and result["ok"], result
    after = brain.assembler.prefix
    assert after != before and "hallway light" in after, "the re-seal did not run"
    start = before.index(blocks.PAGES_INDEX_HEADER)
    #: BRIEF 545 MOVES THIS PIN: Priya's card arms her gap as a question
    #: (3.6), which `## On my mind` carries after the re-seal; her name is
    #: still in no byte up to the end of the sealed index.
    assert brain.prelude.pages_index == sealed and "Priya" not in after[:start + len(sealed)]
    assert after[:start + len(sealed)] == before[:start + len(sealed)], \
        "a byte up to the end of the index moved at a re-seal"
    assert "priya" in [e["id"] for e in brain.assembler.pages_on_turn]
    assert slot(brain.assembler.build("Is Priya coming too?", session_id=SESSION),
                PAGE_ON_TURN_SLOT), "a page born after the seal reaches a turn on it"


def _seal(brain) -> None:
    """The per-turn seal after his reply: read the store, then re-pad."""
    brain.assembler.refresh_history(SESSION)
    brain.assembler.seal_history(SESSION, brain.prefix_token_counter(brain.aligned_tool_specs))


def _say(store, run: str, user: str, reply: str) -> None:
    store.append("turns", {"session_id": SESSION, "role": "user", "text": user,
                           "source": "voice", "run_id": run}, writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": reply,
                           "run_id": run}, writer="test")


def test_consecutive_turns_share_the_sealed_prefix_page_section_or_not(store) -> None:
    """531's rule for this landing: the index sits in the seal and the short
    form in the tail, so turns on a page, off it and on it again each carry
    the previous turn's warm byte for byte, and the base prefix (bootstrap,
    prelude, index) is the same string on every turn. A page carded between
    two turns (no re-seal) moves nothing either."""
    carded(store)
    brain = sealed_brain(store)
    base = brain.assembler.prefix
    systems, warms = [], []
    turns = [ON_ALLISON, ON_WEATHER, ON_ALLISON, "And what does Allison do?"]
    for n, text in enumerate(turns):
        if n == 2:
            carded(store, "Priya", gist="Priya: a friend from work")
        ctx = brain.assembler.build(text, session_id=SESSION)
        assert bool(slot(ctx, PAGE_ON_TURN_SLOT)) == ("Allison" in text), text
        systems.append(ctx.messages[0]["content"])
        _say(store, f"r{n}", text, "Mm.")
        _seal(brain)
        warms.append(brain.assembler.build("", session_id=SESSION,
                                           sealed_only=True).messages[0]["content"])
        assert brain.assembler.prefix == base, f"the base prefix moved at turn {n}"
    for n in range(1, len(turns)):
        assert systems[n].startswith(warms[n - 1]), f"turn {n} moved a sealed byte"
        assert systems[n].startswith(base)
    end = base.index(blocks.PAGES_INDEX_HEADER) + len(brain.prelude.pages_index)
    assert len({s[:end] for s in systems}) == 1
    assert "Priya" not in systems[-1][:end], "a page carded at noon entered the index"


# ----------------------------------------------------------- on the turn


def test_a_turn_on_allison_carries_her_short_form_and_the_weather_none(store) -> None:
    page = carded(store)
    brain = sealed_brain(store)

    on = brain.assembler.build(ON_ALLISON, session_id=SESSION)
    off = brain.assembler.build(ON_WEATHER, session_id=SESSION)

    section = slot(on, PAGE_ON_TURN_SLOT)
    assert section.splitlines()[0] == blocks.PAGE_ON_TURN_HEADER.format(name="Allison")
    assert page["short"]["summary"] in section
    for line in page["short"]["known"]:
        assert f"- {line}" in section, "the card's own line, verbatim"
    assert section in on.messages[-1]["content"]
    assert slot(off, PAGE_ON_TURN_SLOT) == ""
    assert PAGE_ON_TURN_SLOT not in [s.name for s in off.slots], "no slot at all"
    assert "What I know about" not in off.messages[-1]["content"]


def test_the_sealed_prefix_is_byte_equal_with_and_without_a_page_section(store) -> None:
    carded(store)
    brain = sealed_brain(store)

    on = brain.assembler.build(ON_ALLISON, session_id=SESSION)
    off = brain.assembler.build(ON_WEATHER, session_id=SESSION)
    held = brain.assembler.pages_on_turn
    brain.assembler.pages_on_turn = ()
    without = brain.assembler.build(ON_ALLISON, session_id=SESSION)
    brain.assembler.pages_on_turn = held

    assert slot(on, PAGE_ON_TURN_SLOT)
    assert on.messages[0]["content"] == off.messages[0]["content"] \
        == without.messages[0]["content"]
    assert on.prefix_tokens == off.prefix_tokens == without.prefix_tokens


def test_the_page_section_displaces_nothing_at_any_fill_level(store) -> None:
    """THE BUDGET RULE. For a tail at every fill level, every other slot's
    fitted text is byte-equal with pages on and off; the section's lines are
    whole and in order. BRIEF 923 (b): the section is paid for by widening
    the budget by its own cost, so it rides whole at every fill level (876's
    sizing into the tail's leftover room drew none on 322 of 324 turns)."""
    page = carded(store)
    brain = sealed_brain(store)
    held = brain.assembler.pages_on_turn
    whole = [page["short"]["summary"], *(f"- {k}" for k in page["short"]["known"]),
             blocks.PAGE_MISSING_PREFIX + page["short"]["missing"]]
    brain.assembler.pages_on_turn = ()
    base = brain.assembler.build(ON_ALLISON, session_id=SESSION, now=1.0e9)
    floor = base.tail_tokens
    seen: set[int] = set()
    for budget in range(max(1, floor - 6), floor + 60):
        brain.assembler.tail_budget = budget
        brain.assembler.pages_on_turn = ()
        off = brain.assembler.build(ON_ALLISON, session_id=SESSION, now=1.0e9)
        brain.assembler.pages_on_turn = held
        on = brain.assembler.build(ON_ALLISON, session_id=SESSION, now=1.0e9)

        assert others(on) == others(off), f"a slot moved at budget {budget}"
        assert on.truncated == off.truncated
        section = slot(on, PAGE_ON_TURN_SLOT)
        if not section:
            continue
        lines = section.splitlines()[1:]
        assert lines == whole[:len(lines)] and lines, "whole lines, in order, yielding last first"
        assert on.tail_tokens <= budget + brain.assembler.count_tokens(section)
        seen.add(len(lines))
    assert seen == {len(whole)}, f"the section was not whole at every fill: {sorted(seen)}"


def test_a_long_turn_of_his_still_gets_the_page_section_whole(store) -> None:
    """BRIEF 923 (b): REPLACES `test_a_long_turn_of_his_gets_no_page_section`.
    A tail at its budget no longer leaves the section no room: it is paid for
    by widening, so it rides whole and every other slot is as with pages off."""
    carded(store)
    brain = sealed_brain(store)
    held = brain.assembler.pages_on_turn
    long = "Allison " + "and then she said something else about the trip " * 80

    ctx = brain.assembler.build(long, session_id=SESSION)
    brain.assembler.pages_on_turn = ()
    off = brain.assembler.build(long, session_id=SESSION)
    brain.assembler.pages_on_turn = held

    assert slot(ctx, PAGE_ON_TURN_SLOT)
    assert PAGE_ON_TURN_SLOT not in ctx.truncated
    assert others(ctx) == others(off)
    assert "user" in ctx.truncated or ctx.tail_tokens >= brain.assembler.tail_budget


def test_the_turn_reads_no_store_and_calls_no_model_for_pages(store, monkeypatch) -> None:
    """The critical path: the page is matched against the list the prelude
    handed over. With pages on and off the build makes the SAME store reads,
    and every page reader is unplugged for the duration."""
    carded(store)
    brain = sealed_brain(store)
    held = brain.assembler.pages_on_turn
    reads: list[tuple[str, str]] = []
    real_get, real_query = Store.get, Store.query

    def get(self, table, key):
        reads.append(("get", f"{table}/{key}"))
        return real_get(self, table, key)

    def query(self, table, *a, **kw):
        reads.append(("query", table))
        return real_query(self, table, *a, **kw)

    def unplugged(*a, **kw):
        raise AssertionError("a page was read on the turn")

    monkeypatch.setattr(Store, "get", get)
    monkeypatch.setattr(Store, "query", query)
    for name in ("all_pages", "load_page", "lookup", "member_text"):
        monkeypatch.setattr(pages, name, unplugged)
    monkeypatch.setattr(page_cards, "card_for", unplugged)

    #: A first build warms whatever the live source keeps between builds.
    brain.assembler.build(ON_ALLISON, session_id=SESSION, now=1.0e9)
    reads.clear()
    brain.assembler.pages_on_turn = ()
    brain.assembler.build(ON_ALLISON, session_id=SESSION, now=1.0e9)
    without = list(reads)
    reads.clear()
    brain.assembler.pages_on_turn = held
    on = brain.assembler.build(ON_ALLISON, session_id=SESSION, now=1.0e9)

    assert slot(on, PAGE_ON_TURN_SLOT)
    assert reads == without, "the page section cost a store read"
    assert not [r for r in reads if "mind.page" in r[1]]


def test_at_most_one_page_reaches_a_turn_and_it_is_the_one_matcher(store, monkeypatch) -> None:
    carded(store)
    carded(store, "Priya", gist="Priya: a friend from work")
    brain = sealed_brain(store)

    both = brain.assembler.build("Allison and Priya are coming on Friday.",
                                 session_id=SESSION)
    section = slot(both, PAGE_ON_TURN_SLOT)
    assert section.count("## What I know about") == 1
    assert "Allison" in section.splitlines()[0], "the lower id on a tie"

    from mind import subject

    monkeypatch.setattr(subject, "turn_on", lambda *a, **kw: subject.Match())
    refused = brain.assembler.build(ON_ALLISON, session_id=SESSION)
    assert slot(refused, PAGE_ON_TURN_SLOT) == ""


def test_a_quiet_page_is_still_handed_to_a_turn_on_it_and_a_gone_one_is_not() -> None:
    quiet = page_row("allison", "Allison", status="faded")
    gone = [page_row("sam", "Sam", forgotten=True), page_row("mtg", "MTG", merged_into="m")]
    uncarded = pages.empty_page("priya", name="Priya")

    entries = blocks.pages_on_turn([quiet, *gone, uncarded])

    assert [e["id"] for e in entries] == ["allison"]
    assert blocks.match_page_on_turn(entries, ON_ALLISON)["id"] == "allison"
    assert blocks.match_page_on_turn(entries, ON_WEATHER) is None


def test_an_alias_reaches_the_page_through_the_names_it_goes_by() -> None:
    row = page_row("magic-the-gathering", "Magic: The Gathering")

    entries = blocks.pages_on_turn([row], {"magic-the-gathering": ["card sleeves"]})

    assert blocks.match_page_on_turn(entries, "I bought new card sleeves today")


def test_an_inner_life_pass_gets_no_tail_section(store) -> None:
    """Its pass is shown the card through its own observation instead."""
    carded(store)
    brain = sealed_brain(store)

    ctx = brain.assembler.build(ON_ALLISON, session_id=SESSION, inner_life=True,
                                system_context="think about Allison")

    assert slot(ctx, PAGE_ON_TURN_SLOT) == ""


# ------------------------------------------------------------ the inner life


def test_an_inner_life_pass_on_a_subject_is_shown_the_card(store) -> None:
    """3.6: mulling on a subject it keeps a page on, the pass starts from the
    card. Read off the loop (`card_for`), handed in as the observation."""
    page = carded(store)

    card = page_cards.card_for(store, "Allison")
    trigger = inner_life.topic_trigger("Allison", "restless", card)
    bare = inner_life.topic_trigger("the weather", "restless",
                                    page_cards.card_for(store, "the weather"))

    assert card.splitlines()[0] == page_cards.CARD_FOR_HEADER
    for line in page_cards.render_card(page):
        assert line in card
    assert card in trigger.observation
    assert bare.observation == inner_life.TOPIC_OBSERVATION.format(topic="the weather")


def test_the_card_shown_to_a_pass_is_never_a_forgotten_persons(store) -> None:
    from mind import people

    carded(store)
    people.forget(store, "Allison")

    assert page_cards.card_for(store, "Allison") == ""


def test_a_person_minted_at_noon_reaches_the_index_only_when_built_fresh(store) -> None:
    """The interests list is the index of record; the prefix section follows
    it at the next fresh build."""
    brain = sealed_brain(store)
    assert brain.prelude.pages_index == ""
    carded(store)

    fresh = prelude_for_store(store, brain.config.memory_dir,
                              count_tokens=brain.assembler.count_tokens)

    assert interests.by_id(interests.load(store), "allison") is not None
    assert "- Allison: his partner" in fresh.pages_index


# ------------------------------------------- 544: forgetting, at once


def test_a_forgotten_person_leaves_the_turn_at_once(store) -> None:
    """The draft's stated GAP, closed: after `people.forget` the assembler's
    in-memory short form goes AT ONCE (the forget hook on `state`), not at
    the next prelude build or re-seal."""
    from mind import people

    carded(store)
    carded(store, "Priya", gist="Priya: a friend from work")
    brain = sealed_brain(store)
    assert slot(brain.assembler.build(ON_ALLISON, session_id=SESSION), PAGE_ON_TURN_SLOT)

    people.forget(store, "Allison")

    assert [e["id"] for e in brain.assembler.pages_on_turn] == ["priya"]
    assert slot(brain.assembler.build(ON_ALLISON, session_id=SESSION), PAGE_ON_TURN_SLOT) == ""
    assert slot(brain.assembler.build("Is Priya coming?", session_id=SESSION),
                PAGE_ON_TURN_SLOT), "only the forgotten page left the turn"


def test_a_forget_owes_the_index_one_reseal_and_moves_nothing_on_a_turn(store) -> None:
    """The sealed index names her, so the forget owes a fresh index to the
    next OFF-TURN re-seal (the only place the prefix moves during the day);
    the turns in between keep the seal byte for byte."""
    from mind import people
    from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import _clocked

    carded(store)
    brain = sealed_brain(store)
    _clocked(brain)
    before = brain.assembler.prefix
    assert "- Allison: his partner" in before

    people.forget(store, "Allison")

    assert brain._pages_index_owed and brain.mind_reseal.dirty
    assert brain.assembler.prefix == before, "the forget moved the seal on the turn path"
    result = asyncio.run(brain.mind_reseal.tick())
    assert result and result["ran"] and result.get("pages_index") == "fresh", result
    assert "Allison: his partner" not in brain.assembler.prefix
    assert blocks.PAGES_INDEX_HEADER not in brain.assembler.prefix, "no active page, no section"
    assert not brain._pages_index_owed


def test_a_fresh_build_never_lists_or_hands_on_a_forgotten_person(store) -> None:
    from brain.console import pages_views

    from mind import people

    carded(store)
    carded(store, "Priya", gist="Priya: a friend from work")
    people.forget(store, "Allison")

    fresh = prelude_for_store(store, None, count_tokens=words)
    view = pages_views.pages(store)["index"]

    assert "Allison" not in fresh.pages_index and "Priya" in fresh.pages_index
    assert fresh.pages_index_ids == ("priya",)
    assert [e["id"] for e in fresh.pages_on_turn] == ["priya"]
    assert "Allison" not in view["text"] and view["on_turn"] == ["priya"]
