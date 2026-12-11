"""Topic pages, landing 2: filing as rows are written, and by the matcher.

`docs/architecture/topics-design-draft.md` 3.2 (routes 2 and 3, the standing
table) and section 5 landing 2. Fixtures and the store are `pages_harness`'s.

Drafted on the planning box and never run; run and fixed by brief 542, which
added the arms under "542's arms" (the 521 guard on the writers, 541's rules
at write time, and the episode's real shape).
"""

from __future__ import annotations

import pytest
from brain.store import Store

from mind import interests, pages, people, residents
from tests.rules import pages_harness as H


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-02.db") as handle:
        yield handle


def _member(store, pid: str, ref: str) -> dict:
    page = pages.load_page(store, pid)
    assert page is not None, f"no page {pid}"
    found = pages.member(page, ref)
    assert found is not None, (ref, sorted(H.refs(page)))
    return found


def _subject_page(store, topic: str, at: float) -> str:
    """An interest entry by its own writer, and its page by the pass."""
    turn = H.his_turn(store, f"I have been thinking about {topic}")
    state = interests.load(store)
    interests.touch(state, topic, source=interests.SOURCE_THEME, ref=f"turn:{turn}", now=at)
    interests.save(store, state, now=at)
    return str(interests.find(interests.load(store), topic)[interests.ID_FIELD])


# ------------------------------------------------- route 2: by the writer


def test_a_fact_is_on_its_page_before_the_tool_returns(store) -> None:
    """No pass has run: the handler filed it on its own worker thread."""
    key = H.told_fact(store, "Allison", "Allison is his partner")

    got = _member(store, "allison", key)

    assert got["via"] == pages.VIA_WRITER and got["held"] == pages.HELD_KEPT
    assert got["standing"] == pages.TOLD
    (row,) = [r for r in H.events(store, pages.EV_FILED) if r["ref"] == key]
    assert row["page"] == "allison" and row["via"] == pages.VIA_WRITER


def test_the_night_does_not_file_it_again(store) -> None:
    at = H.wall(store)
    key = H.told_fact(store, "Allison", "Allison is his partner")

    H.run_pages(store, at)

    (row,) = [r for r in H.events(store, pages.EV_FILED) if r["ref"] == key]
    assert row["via"] == pages.VIA_WRITER, "the night filed it, not its writer"


def test_a_question_with_a_topic_is_filed_as_it_is_noted(store) -> None:
    """`note_curiosity` already has `topic`; no tool argument is added."""
    H.told_fact(store, "Allison", "Allison is his partner")

    got = H.call(store, "note_curiosity",
                 {"question": "What does she do for work?", "topic": "person:Allison"})

    assert got["ok"], got
    filed = _member(store, "allison", got["key"])
    assert filed["kind"] == pages.K_CURIOSITY and filed["standing"] == pages.THOUGHT
    assert filed["via"] == pages.VIA_WRITER


def test_a_forgotten_fact_leaves_its_page_at_once(store) -> None:
    """3.5: withdrawn, it leaves every page in code, before any pass."""
    key = H.told_fact(store, "Allison", "Allison is his partner")

    assert H.forget(store, {"key": key})["ok"]

    page = pages.load_page(store, "allison")
    assert key not in H.refs(page) and page["unfiled"][key] == pages.WHY_WITHDRAWN


def test_a_replaced_fact_leaves_and_its_replacement_arrives(store) -> None:
    old = H.told_fact(store, "Allison", "Allison works at the hospital", kind="life")
    #: BRIEF 677: a `replaces` on his row runs on his correction.
    H.his_turn(store, "Allison works at the clinic now, not the hospital", run_id="run-pages")
    got = H.call(store, "remember_fact",
                 {"who": "Allison", "fact": "Allison works at the clinic", "kind": "life",
                  "replaces": old})
    assert got["ok"], got

    live = H.refs(pages.load_page(store, "allison"))
    assert old not in live and got["key"] in live


def test_filing_never_costs_the_write(store, monkeypatch) -> None:
    """A page that cannot be filed to is the night's to catch up; the fact is
    still remembered."""
    def boom(*a, **kw):
        raise RuntimeError("no pages today")

    monkeypatch.setattr(pages, "file_written", boom)

    key = H.told_fact(store, "Allison", "Allison is his partner")

    assert store.get("state", key)["json"]["fact"] == "Allison is his partner"


# ------------------------------------------------- route 3: by the matcher


def test_his_fact_naming_allison_is_a_candidate_on_her_page(store) -> None:
    """A `fact.ryan.*` row has no key to her page; the one matcher puts it
    there as a candidate, with the words it matched on."""
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner")
    his = H.told_fact(store, "Ryan", "Ryan and Allison are planning a trip to Tofino",
                      kind="event", run_id="run-trip")

    out = H.run_pages(store, at)

    got = _member(store, "allison", his)
    assert got["via"] == pages.VIA_MATCHED and got["held"] == pages.HELD_CANDIDATE
    assert "allison" in got["words"]
    assert got["standing"] == pages.TOLD
    #: BRIEF 932: route 3 is judged after the pass (the harness's stub judge).
    assert out["by_meaning_filed"] >= 1
    #: BRIEF 669: on his own page it is filed by key, not as a candidate.
    assert pages.member(pages.load_page(store, "ryan"), his)["via"] == pages.VIA_WRITER


def test_work_out_the_answer_is_a_candidate_and_not_counted(store) -> None:
    """The guard against one-word subjects: listed, uncounted."""
    at = H.wall(store)
    pid = _subject_page(store, "his work", at)
    turn = H.his_turn(store, "give me a minute to work out the answer")

    H.run_pages(store, at)

    got = _member(store, pid, f"t{turn}")
    assert got["held"] == pages.HELD_CANDIDATE and got["words"] == ["work"]
    page = pages.load_page(store, pid)
    assert page["counts"]["candidates"] >= 1
    assert f"t{turn}" not in H.refs(page, held=pages.HELD_KEPT)


def test_a_turn_on_no_page_is_filed_nowhere(store) -> None:
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner")
    turn = H.his_turn(store, "the weather looks grim this afternoon")

    H.run_pages(store, at)

    assert not [r for r in H.events(store, pages.EV_FILED) if r["ref"] == f"t{turn}"]


def test_an_overheard_row_is_heard_mints_nothing_and_is_never_known(store) -> None:
    """Ruling 1, "never overheard". (a) an overheard turn about a person with
    a page is filed `heard`; (b) a fact the model stored off an overheard
    turn mints no page; (c) `heard` can never stand behind a known line."""
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner")
    over = H.his_turn(store, "Allison said she is coming on Friday", source="overheard")
    H.told_fact(store, "Priya", "Priya is moving to Calgary", run_id="run-overheard",
                source="overheard")

    H.run_pages(store, at)

    assert _member(store, "allison", f"t{over}")["standing"] == pages.HEARD
    assert pages.load_page(store, "priya") is None
    assert interests.by_id(interests.load(store), "priya") is None
    assert pages.HEARD not in pages.KNOWABLE and pages.HEARD not in pages.MINTING
    assert pages.turn_standing("overheard") == pages.HEARD


def test_an_overheard_fact_about_a_known_person_is_not_filed_on_her_page(store) -> None:
    """The page exists (he told the robot about her). Until BRIEF 738 the
    overheard row was filed there as `heard`; now a heard (or thought) fact is
    no fact about a person and her page does not take it. Its standing is
    still the origin's, never the model's `stated`."""
    H.told_fact(store, "Allison", "Allison is his partner")

    key = H.told_fact(store, "Allison", "Allison is thinking of changing jobs",
                      run_id="run-overheard", source="overheard")

    assert pages.member(pages.load_page(store, "allison"), key) is None
    assert pages.fact_standing({"provenance": "stated"}, "overheard") == pages.HEARD


def test_an_inner_life_note_is_thought(store) -> None:
    """The reflective firewall: the robot's own note is listed apart."""
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner")
    row_id = residents.admit_moment(
        store, "I keep wondering what Allison makes of me", now=at, source="inner_life")

    H.run_pages(store, at)

    got = _member(store, "allison", f"l{row_id}")
    assert got["standing"] == pages.THOUGHT and got["kind"] == pages.K_MOMENT
    assert pages.THOUGHT not in pages.KNOWABLE


def test_the_standing_is_computed_from_the_origin(store) -> None:
    """Never by a model: the table of 3.2, row by row."""
    assert pages.fact_standing({"provenance": "stated"}, "voice") == pages.TOLD
    assert pages.fact_standing({"provenance": "stated"}, "web") == pages.TOLD
    assert pages.fact_standing({"provenance": "observed"}, "voice") == pages.SEEN
    assert pages.fact_standing({"provenance": "speculated"}, "voice") == pages.THOUGHT
    assert pages.fact_standing({"provenance": "stated"}, "overheard") == pages.HEARD
    assert pages.fact_standing({"provenance": "stated"}, "inner_life") == pages.THOUGHT
    assert pages.turn_standing("voice") == pages.TOLD
    assert pages.turn_standing("inner_life") == pages.THOUGHT
    assert pages.ledger_standing("loom") == pages.THOUGHT
    assert pages.ledger_standing("perception") == pages.SEEN
    assert pages.evidence_ref("turn:12") == ("t12", pages.K_TURN, pages.TOLD)


def test_a_candidate_never_mints_a_page(store) -> None:
    """His turn names someone no page holds: nothing is minted from words."""
    at = H.wall(store)
    H.his_turn(store, "Priya is coming over on Saturday")

    out = H.run_pages(store, at)

    assert out["minted"] == 0 and interests.by_id(interests.load(store), "priya") is None


def test_a_second_night_files_no_candidate_twice(store) -> None:
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner")
    H.his_turn(store, "Allison and I are off to Tofino next month")
    #: BRIEF 932: route 3 is judged after the pass (the harness's stub judge),
    #: and a row judged is never asked again.
    assert H.run_pages(store, at)["by_meaning_filed"] >= 1
    first = len(H.events(store, pages.EV_FILED))

    again = H.run_pages(store, at)

    assert again["by_meaning_filed"] == 0 and len(H.events(store, pages.EV_FILED)) == first


def test_the_matcher_is_the_one_matcher(store, monkeypatch) -> None:
    """MUTATION: match with anything but the one matcher's turn mode
    (`subject.turn_on_words`, `turn_on` over words; BRIEF 954 prepares the
    words once per run and calls it directly). Every candidate goes through
    it, and what it refuses is not filed."""
    from mind import subject

    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner")
    turn = H.his_turn(store, "Allison and I are off to Tofino next month")
    asked: list[frozenset[str]] = []
    real = subject.turn_on_words

    def refusing(said, about, lexicon=None):
        asked.append(frozenset(said))
        return subject.Match()

    monkeypatch.setattr(subject, "turn_on_words", refusing)
    H.run_pages(store, at)
    monkeypatch.setattr(subject, "turn_on_words", real)

    assert any("tofino" in said for said in asked)
    assert f"t{turn}" not in H.refs(pages.load_page(store, "allison"))


def test_no_raw_row_is_touched_by_either_route(store) -> None:
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner")
    H.told_fact(store, "Ryan", "Ryan and Allison are planning a trip", run_id="run-b")
    H.his_turn(store, "Allison said hello", source="overheard")
    people.note(store, "sam", "came by with the dog", date=H.day_of(at).isoformat())
    before = H.raw_rows(store)

    H.run_pages(store, at)

    H.unchanged(before, H.raw_rows(store))


# ------------------------------------------------------------ 542's arms


def test_the_writers_file_off_the_loop(store) -> None:
    """The 521 guard: under test a read through the read-ahead on the loop
    thread outside `serving()` raises and is recorded. Each handler's filing
    (`remember_fact`, `note_curiosity`, and `_withdraw` under `forget_fact`)
    reads the store, and all of it runs on the write's own worker thread.

    MUTATION: call `_file_fact_on_its_page` after `await asyncio.to_thread(
    write)` in `remember_fact` (on the loop): the read is recorded here."""
    from brain.store import read_ahead as ra
    from brain.store.read_ahead import ReadAhead

    ra.LOOP_READS.clear()
    ahead = ReadAhead(store)
    key = H.told_fact(ahead, "Allison", "Allison is his partner")
    asked = H.call(ahead, "note_curiosity",
                   {"question": "What does she do for work?", "topic": "person:Allison"})
    assert asked["ok"], asked
    page = pages.load_page(store, "allison")
    assert {key, asked["key"]} <= H.refs(page)
    assert H.forget(ahead, {"key": key})["ok"]
    seen = list(ra.LOOP_READS)
    ra.LOOP_READS.clear()

    assert seen == []
    assert key not in H.refs(pages.load_page(store, "allison"))


def test_a_withdrawn_fact_told_again_is_on_its_page_as_it_is_written(store) -> None:
    """541's rule at write time: withdrawal is the row's state, not a ruling,
    so the same words told again are back on the page before any pass.

    MUTATION: `REFILED_AFTER` empty."""
    key = H.told_fact(store, "Allison", "Allison is his partner")
    assert H.forget(store, {"key": key})["ok"]
    assert key not in H.refs(pages.load_page(store, "allison"))

    again = H.told_fact(store, "Allison", "Allison is his partner", run_id="run-again")

    assert again == key
    page = pages.load_page(store, "allison")
    assert key in H.refs(page) and key not in (page.get("unfiled") or {})


def test_an_answer_keyed_under_a_subject_files_as_a_subject_when_written(store) -> None:
    """541's rule for brief 540 at write time: `file_fact` on a told answer
    keyed under a question's subject topic (`people.told_fact`'s row) files
    to a subject page and mints no person.

    MUTATION: `file_fact` without its `_keys_a_person` branch (the draft)."""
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

    pid = pages.file_fact(store, key, store.get("state", key)["json"], now=at,
                          turn_source="voice")

    state = interests.load(store)
    assert pid and interests.kind_of(interests.by_id(state, pid)) == interests.KIND_SUBJECT
    assert all(interests.kind_of(e) == interests.KIND_SUBJECT
               for e in interests.entries(state, status=None))
    assert pages.member(pages.load_page(store, pid), key)["via"] == pages.VIA_WRITER


def test_the_days_episode_is_a_candidate_with_its_text(store) -> None:
    """The draft's DRAFT-UNVERIFIED, resolved: the episode is
    `mind.episodic`'s `episodes[]` entry, written as `episodic.integrate`
    writes it, and its text is `episodic.episode_text` (summary, beats and
    `digest_text`). The pages leg (ORDER 45) runs before `episodic` (56), so
    the newest episode on its night is the day before's.

    MUTATION: read only the target day's episode (the draft): nothing files."""
    import datetime as _dt

    from mind import episodic

    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner")
    day = H.day_of(at)
    before = (day - _dt.timedelta(days=1)).isoformat()
    state = episodic.load(store)
    state["episodes"] = [{"date": before, "summary": "A quiet evening at home.",
                          "beats": ["he made tea"],
                          "digest_text": "Notable: Allison called about the cabin"}]
    episodic.save(store, state)

    H.run_pages(store, at)

    got = _member(store, "allison", f"day:{before}")
    assert got["kind"] == pages.K_DAY and got["held"] == pages.HELD_CANDIDATE
    assert got["standing"] == pages.THOUGHT and "allison" in got["words"]
    assert "the cabin" in got["text"]
    from brain.tools.memory import page_member_line

    assert "the cabin" in page_member_line(store, got)[1]
