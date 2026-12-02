"""Topic pages, landing 1: pages by key, read back on request.

`docs/architecture/topics-design-draft.md` sections 3.1, 3.2 (route 1), 3.5
and section 5 landing 1. Fixtures and the store are `pages_harness`'s: every
row is written by its own writer on a real `Store`, every stamp is read from
the clock.

541 ran them: the draft was written on the planning box and never run. Each
behaviour arm names the mutation of `mind/pages.py` it was seen to fail on.
"""

from __future__ import annotations

import pytest
from brain.row_keys import HIS_TURN_SOURCES
from brain.store import Store
from brain.tools import memory as memory_tool

from mind import faculties, interests, nightly, pages, people
from tests.rules import pages_harness as H


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-01.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _clean_registry():
    before = list(nightly.FACULTIES)
    yield
    nightly.FACULTIES[:] = before


def allison(store, at: float) -> dict[str, str]:
    """The design's own example (section 2), through the writers: a fact he
    told it, a question about her, a goal on her and what it found."""
    fact = H.told_fact(store, "Allison", "Allison is his partner")
    asked = H.question(store, "What does Allison do for work?", about="Allison", at=at)
    goal = H.goal(store, "Get to know who Allison is", subject="Allison", at=at)
    found = H.finding(store, goal["id"], "Allison is a common given name.", at=at + 1.0)
    return {"fact": fact, "question": asked, "goal": goal["id"], "finding": found}


# ------------------------------------------------------------ the wiring


def test_the_pages_leg_runs_between_interests_and_goals() -> None:
    """MUTATION: drop `"pages"` from `faculties.ENGINE_MODULES`, or move its
    order outside (44, 46)."""
    assert "pages" in faculties.ENGINE_MODULES
    registered = {f.name: f for f in faculties.assemble()}
    leg = registered["pages"]
    assert leg.order == faculties.ORDER["pages"] == 45
    assert faculties.ORDER["interests"] < leg.order < faculties.ORDER["goals"]
    assert leg.deps == ("interests",)


def test_the_respelled_names_are_the_brains_own() -> None:
    """`mind` does not import `brain`, so two spellings are held equal here:
    a person page's id is `fact.<who>`'s slug, and his sources are his."""
    for name in ("Allison", "Mary Ann O'Neil", "  ", "A" * 60, "Jean-Luc"):
        want = memory_tool.slug(name, limit=24) if name.strip() else ""
        assert pages.person_id(name) == want, name
    assert pages.HIS_SOURCES == tuple(HIS_TURN_SOURCES)
    assert pages.PRIMARY == people.PRIMARY
    assert pages.FACT_PREFIX == people.FACT_KEY_PREFIX


def test_no_new_ledger_source_and_no_new_table() -> None:
    """Design section 4: membership rides the `becoming` source."""
    assert pages.LEDGER_SOURCE == interests.LEDGER_SOURCE == "becoming"


# ---------------------------------------------------------------- filing


def test_each_kind_files_to_the_right_page(store) -> None:
    """A fact, a question, a goal and its finding about one person all land
    on her page, each by key, each with its standing."""
    at = H.wall(store)
    made = allison(store, at)

    out = H.run_pages(store, at)

    assert out["ok"] is True
    page = pages.load_page(store, "allison")
    assert page is not None and page["kind"] == interests.KIND_PERSON
    #: The kept members. (From landing 2 his turn naming her is also there,
    #: as a candidate the matcher filed.)
    by_ref = {m["ref"]: m for m in pages.members(page, held=pages.HELD_KEPT)}
    assert set(made.values()) == set(by_ref)
    assert by_ref[made["fact"]]["kind"] == pages.K_FACT
    assert by_ref[made["fact"]]["standing"] == pages.TOLD
    assert by_ref[made["question"]]["kind"] == pages.K_CURIOSITY
    assert by_ref[made["question"]]["standing"] == pages.THOUGHT
    assert by_ref[made["goal"]]["kind"] == pages.K_GOAL
    assert by_ref[made["finding"]]["standing"] == pages.FOUND
    #: By key at night, or by its writer the minute it was written (landing
    #: 2): never by the matcher, so each is kept and none is a candidate.
    assert all(m["via"] in (pages.VIA_KEY, pages.VIA_WRITER)
               and m["held"] == pages.HELD_KEPT for m in by_ref.values())
    assert page["counts"][pages.K_FACT] == 1
    filed = H.events(store, pages.EV_FILED)
    assert {r["ref"] for r in filed if r["page"] == "allison"
            and r["via"] != pages.VIA_MATCHED} == set(by_ref)


def test_every_interest_entry_gets_an_id_and_a_page(store) -> None:
    """3.1: every entry, active or faded, has a stable id and a page row."""
    at = H.wall(store)
    turn = H.his_turn(store, "the barn owls were out again tonight")
    state = interests.load(store)
    interests.touch(state, "barn owls", source=interests.SOURCE_THEME,
                    ref=f"turn:{turn}", now=at)
    interests.save(store, state, now=at)
    ident = interests.find(interests.load(store), "barn owls")[interests.ID_FIELD]

    H.run_pages(store, at)
    H.run_pages(store, at)

    entry = interests.find(interests.load(store), "barn owls")
    assert entry[interests.ID_FIELD] == ident, "an id once given never changes"
    page = pages.load_page(store, ident)
    assert page is not None and page["name"] == "barn owls"
    assert H.refs(page) == {f"t{turn}"}, "the entry's evidence is on its page"


def test_a_second_run_files_nothing(store) -> None:
    at = H.wall(store)
    allison(store, at)
    H.run_pages(store, at)
    first = len(H.events(store, pages.EV_FILED))
    assert first

    again = H.run_pages(store, at)

    assert again["filed"] == 0 and again["minted"] == 0 and again["candidates"] == 0
    assert len(H.events(store, pages.EV_FILED)) == first


def test_a_retracted_fact_is_not_listed(store) -> None:
    """Withdrawn, the fact is not rendered even before the next pass, and the
    pass rules it out of the page with an appended row."""
    at = H.wall(store)
    made = allison(store, at)
    H.run_pages(store, at)
    got = H.forget(store, {"key": made["fact"], "why": "he corrected it"})
    assert got["ok"], got

    before_pass = H.call(store, "recall_memory", {"about": "Allison"})
    assert not any(f"[{made['fact']}]" in line for line in before_pass["memories"])
    #: 542: from landing 2 the turn he told it on is a matched candidate on
    #: her page; his own words stay listed, marked a candidate, never the fact.
    assert all("candidate" in line for line in before_pass["memories"]
               if "is his partner" in line)

    H.run_pages(store, at)

    page = pages.load_page(store, "allison")
    assert made["fact"] not in H.refs(page)
    assert page["unfiled"][made["fact"]] == pages.WHY_WITHDRAWN
    (row,) = [r for r in H.events(store, pages.EV_UNFILED) if r["ref"] == made["fact"]]
    assert row["why"] == pages.WHY_WITHDRAWN
    H.run_pages(store, at)
    assert made["fact"] not in H.refs(pages.load_page(store, "allison")), (
        "a withdrawn row is not filed again while it is withdrawn")


def test_a_withdrawn_fact_told_again_is_back_on_its_page(store) -> None:
    """541's fix: withdrawal is the row's state, not a ruling on the page. Told
    again in the same words (the same key, rewritten in force by
    `remember_fact`), the fact files again and reads back.

    MUTATION: `REFILED_AFTER` empty (the draft: every unfiling final)."""
    at = H.wall(store)
    made = allison(store, at)
    H.run_pages(store, at)
    assert H.forget(store, {"key": made["fact"]})["ok"]
    H.run_pages(store, at)
    assert made["fact"] not in H.refs(pages.load_page(store, "allison"))

    again = H.told_fact(store, "Allison", "Allison is his partner", run_id="run-again")
    assert again == made["fact"]
    H.run_pages(store, at)

    page = pages.load_page(store, "allison")
    assert made["fact"] in H.refs(page) and made["fact"] not in page["unfiled"]
    got = H.call(store, "recall_memory", {"about": "Allison"})
    assert any("Allison is his partner" in line for line in got["memories"])
    page["members"] = []
    store.set("state", pages.page_key("allison"), {"json": {"id": "allison"}},
              writer="test")
    H.run_pages(store, at)
    assert made["fact"] in H.refs(pages.load_page(store, "allison")), (
        "the series rebuilds the refiled member")


def test_his_answer_keyed_under_a_subject_is_not_a_person(store) -> None:
    """541's fix for brief 540, which landed after the draft: his answer to a
    question with a `topic` and no `about` is a `fact.<topic>.*` row
    (`people.told_about`). That `<who>` is a subject, so its page is a subject
    page, never a person page.

    MUTATION: `_keys_a_person` always True (the draft's rule) makes
    `barn-owls` a person."""
    at = H.wall(store)
    asked = H.call(store, "note_curiosity",
                   {"question": "Where do the barn owls nest?", "topic": "barn owls"})
    assert asked["ok"], asked
    row = store.get("state", asked["key"])["json"]
    #: BRIEF 715 (6): the question was put to him aloud and he heard it.
    store.append("turns", {"session_id": H.SESSION, "role": "assistant",
                           "text": "Where do the barn owls nest?",
                           "speech_outcome": "spoken"}, writer=H.WRITER)
    turn = H.his_turn(store, "In the old silo past the creek")
    key = people.told_fact(store, row, "In the old silo past the creek",
                           curiosity=asked["key"], source=f"turn:{turn}", now=at)
    assert key and key.startswith("fact.barn-owls.")

    H.run_pages(store, at)

    state = interests.load(store)
    assert all(interests.kind_of(e) == interests.KIND_SUBJECT
               for e in interests.entries(state, status=None))
    entry = interests.find(state, "barn owls")
    assert entry is not None
    page = pages.load_page(store, entry[interests.ID_FIELD])
    assert key in H.refs(page) and pages.member(page, key)["standing"] == pages.TOLD
    #: 541: its stamp is the row's (`updated_at`, as `_recall_facts` reads
    #: it): a told answer's `last_seen` is an epoch float, which the draft
    #: printed as the line's time.
    got = H.call(store, "recall_memory", {"about": "barn owls"})
    (line,) = [m for m in got["memories"] if "old silo" in m]
    assert str(int(at))[:6] not in line


def test_a_merged_entrys_page_is_followed(store) -> None:
    """3.5: the interest merge is the page merge. The weaker entry's page
    points at the stronger; a reader asking for it gets the stronger."""
    at = H.wall(store)
    first = H.his_turn(store, "I opened the Magic: The Gathering starter set")
    again = H.his_turn(store, "more Magic: The Gathering tonight")
    second = H.his_turn(store, "the MTG cards need sleeves")
    state = interests.load(store)
    for turn in (first, again):
        interests.touch(state, "Magic: The Gathering", source=interests.SOURCE_THEME,
                        ref=f"turn:{turn}", now=at)
    #: BRIEF 559: a touch of "MTG" finds "Magic: The Gathering" by the one
    #: matcher now, so the second entry (one minted before 559) is minted by id.
    assert interests.touch(state, "MTG", source=interests.SOURCE_THEME,
                           ref=f"turn:{second}", now=at,
                           ident=interests.new_id(state, "MTG")) == interests.ADDED
    interests.save(store, state, now=at)
    merged = [e for e in interests.entries(interests.load(store), status=None)
              if e.get(interests.MERGED_INTO_FIELD)]
    assert merged, "the one matcher did not join MTG and its name (519's rule)"

    H.run_pages(store, at)

    loser = merged[0][interests.ID_FIELD]
    winner = interests.find(interests.load(store), "Magic: The Gathering")[interests.ID_FIELD]
    assert pages.load_page(store, loser)["merged_into"] == winner
    assert pages.lookup(store, loser)["id"] == winner
    followed = pages.lookup(store, "MTG")
    assert followed["id"] == winner
    assert {f"t{first}", f"t{second}"} <= H.refs(followed), (
        "the merged entry's filings are read by the page it was merged into")


def test_a_forgotten_person_is_refused(store) -> None:
    """3.5: the page row becomes a tombstone, nothing files to it, and its
    rows are never rendered."""
    at = H.wall(store)
    allison(store, at)
    H.run_pages(store, at)
    people.forget(store, "Allison")

    assert H.call(store, "recall_memory", {"about": "Allison"})["memories"] == []
    H.told_fact(store, "Allison", "Allison likes hiking", run_id="run-after")
    H.run_pages(store, at)

    page = pages.load_page(store, "allison")
    assert page["forgotten"] is True and pages.members(page) == []
    got = H.call(store, "recall_memory", {"about": "Allison"})
    assert got["found"] == 0 and got["note"] == memory_tool.PAGE_FORGOTTEN_NOTE
    filed = len(H.events(store, pages.EV_FILED))
    H.run_pages(store, at)
    assert len(H.events(store, pages.EV_FILED)) == filed, "filing to a tombstone"


def test_a_person_only_heard_about_gets_a_page_and_none_from_an_overheard_line(store) -> None:
    """THE LANDING'S PROOF (ruling 1: "Yes. Agree, never overheard."). Allison
    has no people record (the camera never saw her) and still gets a page
    from what he told the robot. Priya, named only in a line the microphone
    overheard, gets none: not from the line, and not from a fact the model
    filed on that line's run. A heard row is not filed on Allison's existing
    page (BRIEF 738 (1); before 738 it stayed there as `heard`).

    MUTATION: `fact_standing` ignoring the turn's source (an overheard run's
    fact read as `stated`, so `told`) mints Priya's page; `MINTING` holding
    `heard` does the same."""
    at = H.wall(store)
    key = H.told_fact(store, "Allison", "Allison is his partner")
    assert "allison" not in (people.load(store).get("people") or {})
    H.his_turn(store, "Priya said she would drop the keys off tonight", source="overheard")
    priya = H.told_fact(store, "Priya", "Priya is dropping the keys off tonight",
                        run_id="run-overheard", source="overheard")
    later = H.told_fact(store, "Allison", "Allison is away this weekend",
                        run_id="run-overheard-2", source="overheard")

    H.run_pages(store, at)

    entry = interests.by_id(interests.load(store), "allison")
    assert entry is not None and entry[interests.KIND_FIELD] == interests.KIND_PERSON
    assert entry["topic"] == "Allison"
    page = pages.load_page(store, "allison")
    #: BRIEF 738 (1): a heard fact is no fact about a person: it is not filed
    #: on her page at all (until 738 it sat there marked `heard`).
    assert H.refs(page, held=pages.HELD_KEPT) == {key}
    assert pages.member(page, key)["standing"] == pages.TOLD
    assert pages.member(page, later) is None
    state = interests.load(store)
    assert interests.by_id(state, "priya") is None
    assert interests.find(state, "Priya") is None
    assert pages.load_page(store, "priya") is None and pages.lookup(store, "Priya") is None
    assert priya not in {r["ref"] for r in H.events(store, pages.EV_FILED)}


def test_his_page_is_a_profile_not_a_pile(store) -> None:
    """3.1 said a page about Ryan would swallow everything. BRIEF 669 (Ryan:
    "shouldn't a person have a page?"): he has one, and it holds only facts
    (`pages.HIS_PAGE_KINDS`), so his turns stay under their subjects."""
    at = H.wall(store)
    key = H.told_fact(store, "Ryan", "Ryan drinks coffee, not tea", kind="pref")

    H.run_pages(store, at)

    page = pages.load_page(store, "ryan")
    assert H.refs(page) == {key}
    assert interests.by_id(interests.load(store), "ryan")[interests.KIND_FIELD] \
        == interests.KIND_PERSON
    assert pages.lookup(store, "Ryan")["id"] == "ryan"


def test_a_subject_minted_by_a_finding_becomes_her_page(store) -> None:
    """A goal's finding can mint the subject "Allison" (`interests.feed`)
    before any fact names her. The entry under her slug is promoted to a
    person page when a fact files to it by key; no second page is made."""
    at = H.wall(store)
    goal = H.goal(store, "Get to know who Allison is", subject="Allison", at=at)
    H.finding(store, goal["id"], "Allison is a common given name.", at=at + 1.0)
    fed = interests.by_id(interests.load(store), "allison")
    assert fed is not None and interests.kind_of(fed) == interests.KIND_SUBJECT
    key = H.told_fact(store, "Allison", "Allison is his partner")

    H.run_pages(store, at)

    state = interests.load(store)
    assert [e[interests.ID_FIELD] for e in interests.entries(state, status=None)
            ].count("allison") == 1
    assert interests.kind_of(interests.by_id(state, "allison")) == interests.KIND_PERSON
    assert key in H.refs(pages.load_page(store, "allison"))


def test_every_raw_row_is_byte_equal_before_and_after(store) -> None:
    """No raw row is touched: facts, questions, goals, people and turns are
    the same bytes after the pass, and every ledger row that was there is
    unchanged (the pass only appends)."""
    at = H.wall(store)
    allison(store, at)
    people.note(store, "sam", "came by with the dog", date=H.day_of(at).isoformat())
    before = H.raw_rows(store)

    H.run_pages(store, at)
    H.run_pages(store, at)

    H.unchanged(before, H.raw_rows(store))


def test_the_page_row_is_a_view_of_the_ledger_series(store) -> None:
    """Delete nothing, but lose the page row: the next pass rebuilds the same
    members from the `page.filed` rows and files nothing new."""
    at = H.wall(store)
    allison(store, at)
    H.run_pages(store, at)
    want = H.refs(pages.load_page(store, "allison"))
    store.set("state", pages.page_key("allison"), {"json": {"id": "allison"}}, writer="test")

    again = H.run_pages(store, at)

    assert again["filed"] == 0
    assert H.refs(pages.load_page(store, "allison")) == want


# ------------------------------------------------------------- read back


def test_what_do_you_know_about_allison_returns_all_of_it(store) -> None:
    """The landing's use: her facts, the questions about her, the goal and
    what it found, each by its own line, with no query needed."""
    at = H.wall(store)
    allison(store, at)
    H.run_pages(store, at)

    got = H.call(store, "recall_memory", {"about": "Allison"})

    assert got["ok"] is True and got["page"] == "Allison"
    blob = "\n".join(got["memories"])
    assert "Allison is his partner" in blob
    assert "What does Allison do for work?" in blob
    assert "Get to know who Allison is" in blob
    assert "Allison is a common given name." in blob
    assert got["found"] == len(got["memories"]) >= 4
    assert any(line.startswith(pages.TOLD) for line in got["memories"])


def test_about_with_no_page_is_the_recall_it_always_was(store) -> None:
    """`about` naming no page keeps its old meaning, and a named `kind`
    keeps its own leg even when a page exists."""
    at = H.wall(store)
    allison(store, at)
    H.run_pages(store, at)

    nobody = H.call(store, "recall_memory", {"about": "Priya"})
    assert nobody["ok"] is False and "query is required" in nobody["error"]
    facts = H.call(store, "recall_memory",
                   {"about": "Allison", "kind": "fact", "query": "partner"})
    assert "page" not in facts and facts["found"] == 1


def test_the_recall_row_keeps_counts_and_never_the_name(store) -> None:
    at = H.wall(store)
    allison(store, at)
    H.run_pages(store, at)

    H.call(store, "recall_memory", {"about": "Allison"})

    row = store.query("ledger", where={"source": "memory", "event": "recall_memory"},
                      order="id desc", limit=1)[0]["json"]
    assert row["page"] is True and row["about"] is True
    assert "Allison" not in str(row) and "allison" not in str(row)


def test_a_read_only_pass_may_read_a_page(store) -> None:
    """3.7: `recall_memory` is registered read-only, so a robot-started pass
    (the inner life, a goal step; brief 512 refuses writes there) may ask for
    a page and is answered from it. MUTATION: the page branch disabled."""
    at = H.wall(store)
    allison(store, at)
    H.run_pages(store, at)
    by_name = H.tools()
    assert by_name["recall_memory"].read_only is True
    assert by_name["remember_fact"].read_only is False

    got = H.call(store, "recall_memory", {"about": "Allison"}, read_only=True,
                 turn_source=None, run_id="run-inner")

    assert got["ok"] is True and got["page"] == "Allison" and got["found"] >= 4
