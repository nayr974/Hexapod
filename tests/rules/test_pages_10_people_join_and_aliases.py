"""Topic pages, landing 10: people join, and aliases from `names`.

`docs/architecture/topics-design-draft.md` 3.4 (a person page and its people
record), 3.5 (aliases, forgetting a person) and section 5 landing 10. Aliases
arrive last because they are where a one-word subject over-matches: every
name is admitted by code, grounded in a row.

550 ran them (the draft, 1d6d9f22, was written on a box with no pytest) and
fixed what they found; its own arms are below the draft's, each seen to fail
on the draft first.
"""

from __future__ import annotations

import pytest
from brain.store import Store
from brain.tools import memory as memory_tool

from mind import interests, page_cards, pages, people, subject
from tests.rules import pages_harness as H

PARTNER = "Allison is his partner"
ALLY = "Allison goes by Ally with her friends"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-10.db") as handle:
        yield handle


def card(names=None, **extra):
    build = H.card_reply(known=[("She is his partner", [PARTNER])],
                         gist="Allison: his partner", summary="His partner.", **extra)

    def reply(messages):
        out = build(messages)
        if names is not None:
            out["names"] = list(names)
        return out

    return reply


def named(store, names) -> float:
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.told_fact(store, "Allison", ALLY, kind="trait", run_id="run-b")
    assert H.night(store, at, H.Gateway(card(names)))["written"] == ["allison"]
    return at


# ------------------------------------------------------------------ aliases


def test_a_name_the_rows_use_becomes_an_alias_of_the_page(store) -> None:
    named(store, ["Ally"])

    entry = interests.by_id(interests.load(store), "allison")
    assert entry[interests.NAMES_FIELD] == ["Ally"]
    assert pages.page_names(entry) == ["Allison", "Ally"]
    assert pages.load_page(store, "allison")["names"] == ["Ally"]
    assert pages.load_page(store, "allison")["run"]["names_refused"] == 0


def test_the_alias_feeds_the_one_matchers_own_alias_rule(store) -> None:
    """One speller: the lexicon carries the page's names beside its merged
    names, and `subject.match` joins the two by `VIA_ALIAS`."""
    named(store, ["Ally"])

    lex = subject.lexicon(store)
    found = subject.match("Ally", "Allison", lex)

    assert found and found.via == subject.VIA_ALIAS and found.alias == "Allison"
    assert not subject.match("Ally", "Allison", subject.EMPTY), "the control: no lexicon"


def test_a_turn_using_the_alias_is_filed_to_her_page(store) -> None:
    at = named(store, ["Ally"])
    turn = H.his_turn(store, "Ally said the ferry was late again")

    H.run_pages(store, at)

    got = pages.member(pages.load_page(store, "allison"), f"t{turn}")
    assert got is not None and got["held"] == pages.HELD_CANDIDATE
    assert "ally" in got["words"]
    assert pages.lookup(store, "Ally")["id"] == "allison"


def test_a_name_no_row_uses_is_refused_and_counted(store) -> None:
    """Every admitted name rests on a row, like every other line."""
    named(store, ["Ally", "Sunshine", "Ryan", "find out who she is", "Allison"])

    entry = interests.by_id(interests.load(store), "allison")
    assert entry[interests.NAMES_FIELD] == ["Ally"]
    assert pages.load_page(store, "allison")["run"]["names_refused"] == 4


def test_a_name_another_page_goes_by_is_refused(store) -> None:
    """An alias must never join two pages."""
    at = H.wall(store)
    H.told_fact(store, "Priya", "Priya is a friend from work", run_id="run-p")
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.told_fact(store, "Allison", "Allison and Priya share an office", kind="life",
                run_id="run-b")

    def reply(messages):
        if "Page: Allison" in messages[-1]["content"]:
            return card(["Priya"])(messages)
        return H.card_reply(known=[("She is a friend from work", ["friend from work"])],
                            gist="Priya: a friend", summary="A friend.")(messages)

    H.night(store, at, H.Gateway(reply, reply))

    entry = interests.by_id(interests.load(store), "allison")
    assert not entry.get(interests.NAMES_FIELD)
    assert pages.load_page(store, "allison")["run"]["names_refused"] == 1
    assert pages.lookup(store, "Priya")["id"] == "priya"


def test_a_page_keeps_a_few_names_and_no_more(store) -> None:
    page = pages.empty_page("allison", name="Allison")
    shown = [{"text": "she is called Ally, Allie, Al Pal, Sunny Girl, Lissa and Lis",
              "standing": pages.TOLD}]

    names, refused = page_cards.accept_names(
        None, interests.empty_state(), page,
        ["Ally", "Allie", "Sunny Girl", "Lissa", "Lis Lissa", "ally"], shown)

    assert names == ["Ally", "Allie", "Sunny Girl", "Lissa"]
    assert len(names) == page_cards.NAMES_MAX and refused == 0


def test_an_overheard_row_grounds_no_alias(store) -> None:
    page = pages.empty_page("allison", name="Allison")
    shown = [{"text": "someone called her Ally", "standing": pages.HEARD}]

    assert page_cards.accept_names(None, interests.empty_state(), page, ["Ally"], shown) \
        == ([], 1)


# -------------------------------------------- the person record joins


def test_a_face_enrolment_joins_the_page_that_is_already_there(store) -> None:
    """Allison was only heard about and has a page. When she is first
    identified, the record the existing gate makes joins THAT page: one page,
    joined by the slug, and the record is read, not copied."""
    at = H.wall(store)
    key = H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.run_pages(store, at)
    assert "allison" not in (people.load(store).get("people") or {})
    day = H.day_of(at).isoformat()

    people.note(store, "Allison", "came by with the dog", date=day)
    state = people.load(store)
    record = dict(state["people"]["allison"])
    record["summary"] = "His partner; warm, quick to laugh."
    people.add_fact(record, "Allison brought the dog", kind="event", provenance="observed",
                    date=day, source="curator")
    state["people"]["allison"] = record
    people.save(store, state)
    H.run_pages(store, at)

    entries = [e for e in interests.entries(interests.load(store), status=None)
               if str(e.get(interests.ID_FIELD, "")).startswith("allison")]
    assert len(entries) == 1 and interests.kind_of(entries[0]) == interests.KIND_PERSON
    page = pages.load_page(store, "allison")
    joined = pages.member(page, f"{pages.PEOPLE_REF_PREFIX}allison")
    assert joined["kind"] == pages.K_PERSON and joined["standing"] == pages.SEEN
    assert key in H.refs(page), "what was already there stays"
    when, text = pages.member_text(store, joined)
    assert "warm, quick to laugh" in text and "Allison brought the dog" in text
    assert "came by with the dog" not in str(joined), "the record is read, not copied"


def test_a_record_with_a_two_word_name_joins_by_the_same_slug(store) -> None:
    at = H.wall(store)
    H.told_fact(store, "Mary Ann", "Mary Ann is his sister", run_id="run-m")
    people.note(store, "Mary Ann", "visited", date=H.day_of(at).isoformat())

    H.run_pages(store, at)

    assert pages.person_id("mary ann") == pages.person_id("Mary Ann") == "mary-ann"
    page = pages.load_page(store, "mary-ann")
    assert f"{pages.PEOPLE_REF_PREFIX}mary ann" in H.refs(page)
    assert pages.load_page(store, "mary ann") is None


# ----------------------------------------------------- forgetting a person


def test_forget_covers_a_page_with_no_record_and_at_once(store) -> None:
    """She was only ever heard about: no record to remove, and a page that
    must still go. No night has to pass."""
    at = H.wall(store)
    key = H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.night(store, at, H.Gateway(card()))
    assert "allison" not in (people.load(store).get("people") or {})

    existed = people.forget(store, "Allison")

    assert existed is False, "there was no record; that is the point"
    assert "allison" in people.load(store)["forgotten"]
    page = pages.load_page(store, "allison")
    assert page["forgotten"] is True and pages.members(page) == []
    assert page["known"] == [] and page["gist"] == "" and page["short"] == {}
    gone = [r for r in H.events(store, pages.EV_UNFILED) if r["page"] == "allison"]
    assert key in [r["ref"] for r in gone]
    assert {r["why"] for r in gone} == {pages.REFUSED_FORGOTTEN}
    got = H.call(store, "recall_memory", {"about": "Allison"})
    assert got["memories"] == [] and got["note"] == memory_tool.PAGE_FORGOTTEN_NOTE
    assert page_cards.card_for(store, "Allison") == ""


def test_a_forgotten_persons_entry_goes_quiet_and_is_not_revived(store) -> None:
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.run_pages(store, at)

    people.forget(store, "Allison")

    state = interests.load(store)
    entry = interests.by_id(state, "allison")
    assert entry["status"] == interests.FADED and entry[interests.FORGOTTEN_FIELD] is True
    assert "Allison" not in interests.render_line(state)
    turn = H.his_turn(store, "Allison might come by")
    assert interests.touch(state, "Allison", source=interests.SOURCE_THEME,
                           ref=f"turn:{turn}", now=at + 5.0) == interests.REFUSED
    H.told_fact(store, "Allison", "Allison likes hiking", run_id="run-after")
    H.run_pages(store, at)
    assert pages.members(pages.load_page(store, "allison")) == []
    from brain.context import blocks

    assert blocks.render_pages_index(pages.all_pages(store)) == ""
    assert blocks.pages_on_turn(pages.all_pages(store)) == ()


def test_lifting_the_tombstone_starts_her_page_empty(store) -> None:
    """An explicit note lifts it (`people.note`, s7). The page comes back
    empty: what was forgotten stays ruled out, appended and never deleted."""
    at = H.wall(store)
    old = H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.run_pages(store, at)
    people.forget(store, "Allison")

    people.note(store, "Allison", "she is back in the picture",
                date=H.day_of(at).isoformat())
    new = H.told_fact(store, "Allison", "Allison likes hiking", run_id="run-new")
    H.run_pages(store, at)

    page = pages.load_page(store, "allison")
    assert page["forgotten"] is False
    assert new in H.refs(page) and old not in H.refs(page)
    assert page["unfiled"][old] == pages.REFUSED_FORGOTTEN
    entry = interests.by_id(interests.load(store), "allison")
    assert not entry.get(interests.FORGOTTEN_FIELD)


# ===================================================== BRIEF 550: the landing
#
# Each arm below was written against the draft (1d6d9f22 on 548) and seen to
# fail there before the fix it names.

from tests.rules.test_pages_08_links import embed, others, shared_row  # noqa: E402

DAY_S = 86400.0


def _forget_rows(store, key: str) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": people.LEDGER_SOURCE},
                                           order="id")
            if (r.get("json") or {}).get("event") == "forget"
            and (r.get("json") or {}).get("person") == key]


class MovesOnRead:
    """The store, with `between` run once on the other process's behalf right
    after this writer's first read of the `state` row `key`."""

    def __init__(self, store, key: str, between) -> None:
        self._store, self._key, self._between = store, key, between

    def get(self, table, key, *a, **kw):
        got = self._store.get(table, key, *a, **kw)
        if (table, key) == ("state", self._key) and self._between is not None:
            between, self._between = self._between, None
            between(self._store)
        return got

    def __getattr__(self, name):
        return getattr(self._store, name)


def test_forget_takes_a_clock_and_stamps_by_it(store) -> None:
    """FAULT: `people.forget` read the wall clock for the page's tombstone.
    The caller's clock is the one stamped."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.run_pages(store, at)
    when = at + 3 * DAY_S

    people.forget(store, "Allison", now=when)

    assert pages.load_page(store, "allison")["ts"] == when
    entry = interests.by_id(interests.load(store), "allison")
    assert entry["faded_at"] == pages.iso(when)


def test_forget_is_written_once_when_the_interests_row_moves_under_it(store) -> None:
    """FAULT: the page half ran inside `people.forget`'s guarded run and
    swallowed the interests row's `RowMoved`, so the whole forget ran again
    (a second `forget` ledger row) and the other process's change was only
    kept by luck. The page half is its own guarded writer, after the record."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.run_pages(store, at)
    seed = H.his_turn(store, "the garden needs work")

    def other(raw) -> None:
        state = interests.load(raw)
        interests.touch(state, "the garden", source=interests.SOURCE_THEME,
                        ref=f"turn:{seed}", now=at + 1.0)
        interests.save(raw, state, now=at + 1.0)

    def elsewhere(raw) -> None:
        #: Another thread: its own guarded-run bookkeeping, as another
        #: process has its own.
        import threading

        worker = threading.Thread(target=other, args=(raw,))
        worker.start()
        worker.join()

    people.forget(MovesOnRead(store, interests.STATE, elsewhere), "Allison", now=at + 2.0)

    assert len(_forget_rows(store, "allison")) == 1, "the forget was written twice"
    state = interests.load(store)
    assert interests.find(state, "the garden") is not None, "the other change was lost"
    assert interests.by_id(state, "allison")[interests.FORGOTTEN_FIELD] is True
    assert pages.load_page(store, "allison")["forgotten"] is True


def test_names_survive_an_interests_row_that_moved_under_the_card_save(store,
                                                                      monkeypatch) -> None:
    """FAULT: the names went on the entry but not into `ops`, so when the
    interests row moved under `write_card`'s save (`save_reapplied`) the
    aliases were dropped while the page row still listed them."""
    real = store.set_if
    fired: list[int] = []

    def moved_once(table, key, value, *, expect, writer):
        body = (value or {}).get("json") or {}
        named = any(isinstance(e, dict) and e.get("id") == "allison" and e.get("names")
                    for e in body.get("interests") or ())
        if (table, key) == ("state", interests.STATE) and named and not fired:
            fired.append(1)
            row = dict(store.get("state", key)["json"])
            row["other_process"] = True
            store.set("state", key, {"json": row}, writer="test.other")
        return real(table, key, value, expect=expect, writer=writer)

    monkeypatch.setattr(store, "set_if", moved_once)
    named(store, ["Ally"])

    assert fired, "the control: the row moved under the names' save"
    state = interests.load(store)
    assert state.get("other_process") is True, "the other process's write was lost"
    assert interests.by_id(state, "allison").get(interests.NAMES_FIELD) == ["Ally"]


def test_a_name_whose_row_is_withdrawn_leaves_at_once(store) -> None:
    """FAULT: an alias stayed after the row that grounded it was withdrawn
    (forget_fact), until a rewrite the page might not be due for a week. A
    name rests on rows like every other line, and is struck with them."""
    named(store, ["Ally"])
    ally = next(k for k in H.refs(pages.load_page(store, "allison"))
                if k.startswith("fact.allison.trait"))
    assert H.call(store, "forget_fact", {"key": ally})["ok"]

    assert interests.by_id(interests.load(store), "allison")[interests.NAMES_FIELD] == []
    assert pages.load_page(store, "allison")["names"] == []
    assert not subject.match("Ally", "Allison", subject.lexicon(store))


def test_the_writers_names_are_the_pages_names_at_each_write(store) -> None:
    """FAULT: names only ever accumulated. Each write's grounded names are
    the page's names, as each write's known lines are its card."""
    at = named(store, ["Ally"])
    H.told_fact(store, "Allison", "Allison likes hiking", kind="pref", run_id="run-c")

    assert H.night(store, at, H.Gateway(card([])))["written"] == ["allison"]

    assert interests.by_id(interests.load(store), "allison")[interests.NAMES_FIELD] == []
    assert pages.load_page(store, "allison")["names"] == []


def test_a_reply_with_no_names_key_keeps_the_names(store) -> None:
    """The control for the arm above: a writer that says nothing about names
    leaves them as they are."""
    at = named(store, ["Ally"])
    H.told_fact(store, "Allison", "Allison likes hiking", kind="pref", run_id="run-c")

    assert H.night(store, at, H.Gateway(card()))["written"] == ["allison"]
    assert interests.by_id(interests.load(store), "allison")[interests.NAMES_FIELD] == ["Ally"]


def test_a_merged_entrys_names_reach_the_page_it_was_merged_into() -> None:
    """3.5: "the nightly `names` and merged names feed the alias rule". The
    draft's lexicon skipped a merged entry before reading its names."""
    state = {"interests": [
        {"topic": "his work", "status": "active", "names": ["the office"]},
        {"topic": "his job", "status": "faded", "merged_into": "his work",
         "names": ["the stand-up"]}]}
    lex = subject.lexicon_from(None, state)

    assert subject.match("the stand-up", "his work", lex)
    assert subject.match("the office", "his work", lex)


def test_a_forgotten_entry_lends_the_matcher_no_alias() -> None:
    """Whatever is left on a marked entry, the matcher reads no alias from
    it (`subject` spells the mark; held equal here)."""
    assert interests.FORGOTTEN_FIELD == "forgotten"
    state = {"interests": [{"topic": "Allison", "status": "faded", "names": ["Ally"],
                            interests.FORGOTTEN_FIELD: True}]}

    assert not subject.match("Ally", "Allison", subject.lexicon_from(None, state))
    state["interests"][0].pop(interests.FORGOTTEN_FIELD)
    assert subject.match("Ally", "Allison", subject.lexicon_from(None, state)), "control"


def test_a_forgotten_entrys_names_leave_the_matcher_at_once(store) -> None:
    """FAULT: the lexicon fed every entry's names whatever its state, and
    forgetting left them on the entry: "Ally" still reached Allison."""
    named(store, ["Ally"])
    assert subject.match("Ally", "Allison", subject.lexicon(store)), "the control"

    people.forget(store, "Allison", now=H.wall(store))

    assert not subject.match("Ally", "Allison", subject.lexicon(store))
    assert not interests.by_id(interests.load(store), "allison").get(interests.NAMES_FIELD)


def test_forgetting_leaves_no_trace_on_other_pages_at_once(store) -> None:
    """FAULT: the draft tombstoned her page at once but left, until a night
    and a window had passed, her name and gist on the page linked to her
    (`links`, `related`), her vector in its row, and her open question
    armed. All go at the forget, with no night."""
    at, _ = shared_row(store)
    asked = H.question(store, "what does Allison do for work", about="Allison", at=at)
    H.run_pages(store, at)
    embed(store, now=at + 10.0)
    trip = pages.load_page(store, "tofino-trip")
    assert [x["to"] for x in others(trip)] == ["allison"] and trip["related"], "control"
    assert store.get("state", pages.vector_key("allison"))["json"]["vector"], "control"
    assert asked in H.refs(pages.load_page(store, "allison")), "control"

    people.forget(store, "Allison", now=at + 20.0)

    trip = pages.load_page(store, "tofino-trip")
    #: BRIEF 669: the trip's link to his page stays; hers goes.
    assert others(trip) == [] and trip.get("proposals") in ([], None)
    assert [r["to"] for r in trip["related"]] == [pages.PRIMARY]
    assert "Allison" not in str(trip.get("related")) + str(trip.get("links"))
    assert store.get("state", pages.vector_key("allison"))["json"]["vector"] is None
    row = store.get("state", asked)["json"]
    assert row["status"] == "archived" and row["archived_why"] == pages.REFUSED_FORGOTTEN


def test_a_quiet_entry_forgotten_is_marked_and_not_revived(store) -> None:
    """FAULT: an entry already faded (quiet) when he had her forgotten was
    never marked, so the next touch revived it."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.run_pages(store, at)
    state = interests.load(store)
    interests.decay_entries(state, at + 120 * DAY_S)
    interests.save(store, state, now=at + 120 * DAY_S)
    assert interests.by_id(interests.load(store), "allison")["status"] == interests.FADED

    people.forget(store, "Allison", now=at + 121 * DAY_S)

    state = interests.load(store)
    assert interests.by_id(state, "allison")[interests.FORGOTTEN_FIELD] is True
    turn = H.his_turn(store, "Allison might come by")
    assert interests.touch(state, "Allison", source=interests.SOURCE_THEME,
                           ref=f"turn:{turn}", now=at + 122 * DAY_S) == interests.REFUSED


def test_a_vector_made_before_the_forget_is_not_written_after_it(store) -> None:
    """FAULT: the window read the stale cards, embedded them (seconds, off
    the loop) and wrote each vector with no look at the page, so a forget in
    between left her vector in its row until the next window."""
    from brain.context import page_vectors

    at, _ = shared_row(store)
    rows = page_vectors.stale(store)
    assert "allison" in [r[0] for r in rows], "the control: her card is stale"

    people.forget(store, "Allison", now=at + 5.0)
    page_vectors._write(store, rows, [[0.1] * page_vectors.DIMENSIONS] * len(rows), at + 6.0)

    held = store.get("state", pages.vector_key("allison"))
    assert held is None or held["json"].get("vector") is None
    assert store.get("state", pages.vector_key("tofino-trip"))["json"]["vector"], "control"


def test_a_face_enrolment_by_the_gate_joins_her_page(store) -> None:
    """3.4 by the existing gate: she was only heard about and has a page;
    perception names her (`entities` `id:Allison`), the people nightly makes
    her record, and the next filing joins it to THAT page by the slug."""
    from mind.common import iso

    at = H.wall(store)
    key = H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.run_pages(store, at)
    day = H.day_of(at)
    store.set("entities", "id:Allison", {"kind": "person", "label": "Allison",
                                         "last_seen": iso(at)}, writer="test.perception")
    assert people.nightly(store, H.ctx(day), day)["ok"]
    assert "allison" in people.load(store)["people"], "the control: the gate made her record"

    H.run_pages(store, at)

    page = pages.load_page(store, "allison")
    joined = pages.member(page, f"{pages.PEOPLE_REF_PREFIX}allison")
    assert joined is not None and joined["standing"] == pages.SEEN
    assert key in H.refs(page)
    assert [e for e in interests.entries(interests.load(store), status=None)
            if str(e.get(interests.ID_FIELD, "")).startswith("allison")] == [
        interests.by_id(interests.load(store), "allison")]


# ------------------- people.forget's caller: forget_person (built, unwired)


def forget_person(store, args: dict, **kw) -> dict:
    """Planning's ruling (b) on 550: the tool is built but NOT offered to the
    model, so it is called directly (`build_forget_person`), never through
    the registry."""
    import asyncio

    from brain.tools.config import ToolsConfig

    tool = memory_tool.build_forget_person(ToolsConfig.from_env({}))
    return asyncio.run(tool.executor(args, H.tool_ctx(store, **kw)))


def test_forget_person_is_not_offered_to_the_model() -> None:
    """Ruling (b): landed unwired. The model's tool list (every core family,
    as the registry renders it) has no `forget_person`, and the inventory
    stays at 12; the tool itself is built."""
    from brain.tools import ToolRegistry, register_core_families
    from brain.tools.config import ToolsConfig

    from tests.rules.test_tools_families import FakeAppConfig

    registry = ToolRegistry()
    register_core_families(registry, store=object(), gateway=object(),
                           config=FakeAppConfig())
    names = [spec["function"]["name"] for spec in registry.specs()]
    assert "forget_person" not in names and len(names) == 13, names  # 641: on_my_mind
    assert "forget_person" not in [t.name for t in memory_tool.build(ToolsConfig.from_env({}))]
    assert memory_tool.build_forget_person(ToolsConfig.from_env({})).name == "forget_person"


def _ask(store, text: str, *, source: str = "voice", run_id: str = "run-forget") -> None:
    H.his_turn(store, text, source=source, run_id=run_id)


def test_his_spoken_forget_reaches_people_forget_and_says_what_went(store) -> None:
    """FOUND BY THE DRAFT'S AUTHOR: `people.forget` had no live caller. His
    "forget Allison" reaches it through `forget_person`: her record goes on
    the forgotten list, her page is a tombstone at once, her facts are
    retracted (marked, never deleted), and the reply says what was forgotten."""
    at = H.wall(store)
    fact = H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.night(store, at, H.Gateway(card()))
    people.note(store, "Allison", "came by", date=H.day_of(at).isoformat())
    _ask(store, "please forget Allison")

    got = forget_person(store, {"who": "Allison"}, run_id="run-forget")

    assert got["ok"], got
    assert got["forgotten"] == "Allison" and got["record"] is True and got["page"] is True
    assert got["facts"] == [fact]
    assert "Allison" in got["said"] and "1 fact" in got["said"]
    assert "allison" in people.load(store)["forgotten"]
    assert "allison" not in people.load(store)["people"]
    assert pages.load_page(store, "allison")["forgotten"] is True
    row = store.get("state", fact)["json"]
    assert row["status"] == "retracted" and row["fact"] == PARTNER, "marked, never deleted"
    assert H.call(store, "recall_memory", {"query": "Allison partner",
                                           "kind": "fact"})["memories"] == []
    assert H.call(store, "recall_memory", {"about": "Allison"})["note"] \
        == memory_tool.PAGE_FORGOTTEN_NOTE


def test_forget_what_i_said_about_her_is_the_same_route(store) -> None:
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.run_pages(store, at)
    _ask(store, "forget what I said about Allison")

    got = forget_person(store, {"who": "Allison"}, run_id="run-forget")

    assert got["ok"] and pages.load_page(store, "allison")["forgotten"] is True


@pytest.mark.parametrize(("text", "source", "why"), [
    ("please forget Allison", "overheard", "not his"),
    ("please forget Allison", "inner_life", "not his"),
    ("Allison is coming for dinner", "voice", "did not ask"),
    ("forget it, never mind", "voice", "did not ask"),
], ids=["overheard", "robot-started", "no-forget-word", "no-name"])
def test_forget_person_is_never_triggered_but_by_his_own_asking_turn(store, text, source,
                                                                    why) -> None:
    """Never by an overheard line, a turn the robot started, or a turn of
    his that does not ask it: the asking turn (the run's own `turns` row)
    must be his and must say "forget" and the person. Nothing is forgotten."""
    at = H.wall(store)
    fact = H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.run_pages(store, at)
    _ask(store, text, source=source)

    got = forget_person(store, {"who": "Allison"}, run_id="run-forget",
                 turn_source=source)

    assert got["ok"] is False and got["status"] == "refused", got
    assert "allison" not in (people.load(store).get("forgotten") or [])
    assert pages.load_page(store, "allison")["forgotten"] is False
    assert store.get("state", fact)["json"].get("status") != "retracted"


def test_he_is_never_forgotten_by_his_own_tool(store) -> None:
    _ask(store, "forget Ryan")

    got = forget_person(store, {"who": "Ryan"}, run_id="run-forget")

    assert got["ok"] is False and "ryan" not in (people.load(store).get("forgotten") or [])


def test_the_tool_answers_by_a_name_the_page_goes_by(store) -> None:
    """He says "forget Ally"; the robot names her as Allison. The asking
    turn names her by one of the names her page goes by."""
    named(store, ["Ally"])
    _ask(store, "forget Ally please")

    got = forget_person(store, {"who": "Allison"}, run_id="run-forget")

    assert got["ok"], got
