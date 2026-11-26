"""Topic pages, landing 5: steering goals and curiosity.

`docs/architecture/topics-design-draft.md` 3.6 and section 5 landing 5. The
page changes what the existing passes are SHOWN and what they may write; it
adds no actor, and the inner voice gains no effect.

Drafted on a box with no pytest; run and fixed in 545, whose own arms
(each seen to fail on the draft) are the last section.
"""

from __future__ import annotations

import pytest
from brain.store import Store

from mind import curiosity, goals, interests, page_cards, pages, pursuit
from tests.rules import pages_harness as H

PARTNER = "Allison is his partner"
CLINIC = "Allison works at the clinic"
MISSING = "what she does there"
#: Modelled on 497's own question steps ("Ask Ryan who VG is when he next
#: mentions them.").
WHO_Q = "Ask Ryan who Allison is when he next mentions her."
WORK_Q = "Ask Ryan what Allison does for work when he next mentions her."
BIRTHDAY_Q = "Ask Ryan when Allison's birthday is when he next mentions her."
OWN_STEP = "Look up ferry times to Tofino online and bring him the answer"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-05.db") as handle:
        yield handle


def card(**extra):
    base = {"known": [("She is his partner", [PARTNER]),
                      ("She works at a clinic", [CLINIC])],
            "missing": [MISSING], "gist": "Allison: his partner",
            "summary": "His partner; she works at a clinic.", "summary_from": (1, 2)}
    return H.card_reply(**{**base, **extra})


def carded(store, reply=None) -> float:
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.told_fact(store, "Allison", CLINIC, kind="life", run_id="run-b")
    out = H.night(store, at, H.Gateway(reply or card()))
    assert out["written"] == ["allison"], out
    return at


def page_questions(store) -> list[tuple[str, dict]]:
    return [(k, r) for k, r in curiosity.open_rows(store)
            if r.get("origin") == page_cards.ASK_ORIGIN]


# ----------------------------------------- a step is written with the page


def test_what_a_known_line_answers_is_found_by_the_one_matcher(store) -> None:
    """The subject's own name is left out of what is compared: every step
    about her names her, so her name says nothing about WHICH thing is asked."""
    carded(store)
    page = pages.load_page(store, "allison")

    assert page_cards.answers(page, WHO_Q), "the page is who she is"
    assert page_cards.answers(page, WORK_Q), "'works at a clinic' answers it"
    assert not page_cards.answers(page, BIRTHDAY_Q), "a gap is not answered"
    assert not page_cards.answers(page, OWN_STEP)
    assert not page_cards.answers(pages.empty_page("allison", name="Allison"), WHO_Q), (
        "a page with no known line answers nothing")


def test_a_step_that_asks_a_known_thing_is_refused(store) -> None:
    """`goals.do_before_ask`, the one place a writer's step is admitted."""
    carded(store)
    page = pages.load_page(store, "allison")

    known = goals.do_before_ask(WORK_Q, "", True, (), page=page)
    beside = goals.do_before_ask(WORK_Q, OWN_STEP, True, (), page=page)
    gap = goals.do_before_ask(BIRTHDAY_Q, "", True, (), page=page)
    without = goals.do_before_ask(WORK_Q, "", True, ())

    assert known == ("", "", goals.KNOWN_ALREADY)
    assert beside == (OWN_STEP, "", goals.KNOWN_ALREADY), "the own step still moves it"
    assert gap == (BIRTHDAY_Q, "", "")
    assert without == (WORK_Q, "", ""), "the control: no page, the question stands"


def test_the_refusal_is_counted_on_the_steps_own_row(store) -> None:
    """The draft's DRAFT-UNVERIFIED, resolved by running (545):
    `record_first_step` passes the answer through `_rekind` before
    `do_before_ask`, and `_rekind` leaves a question step as written (its
    object is him, so it is the right kind), so the refusal is the page's."""
    assert goals._rekind(WORK_Q) == (WORK_Q, "")
    at = carded(store)
    state = goals.load(store)
    goal = goals.mint(state, title="Get to know Allison better", now=at, next_step="")
    goal[goals.SUBJECT_FIELD] = "Allison"
    goals.save(store, state, now=at)
    assert goals.needs_step(goals.find(goals.load(store), goal["id"]))

    out = goals.record_first_step(store, goal["id"], WORK_Q, now=at + 1.0,
                                  only_he_knows=True)

    assert out["step_written"] is False
    assert goals.find(goals.load(store), goal["id"])["next_step"] == ""
    row = [r["json"] for r in store.query("ledger", where={
        "source": "becoming", "event": goals.EVENT_STEP_WRITTEN}, order="id")][-1]
    assert row["refused"] == goals.KNOWN_ALREADY
    assert row["deferred_why"] == goals.KNOWN_ALREADY and row["deferred"] == WORK_Q


def test_the_step_passes_are_shown_the_card(store) -> None:
    """A stepless goal's step pass and the pass after a finding both carry
    the card of the goal's subject."""
    at = carded(store)
    page = pages.load_page(store, "allison")
    state = goals.load(store)
    stepless = goals.mint(state, title="Get to know Allison better", now=at, next_step="")
    stepless[goals.SUBJECT_FIELD] = "Allison"
    goals.save(store, state, now=at)

    first = goals.prepare_daily_step(store, at + 1.0, goal_id=stepless["id"])

    assert first is not None and goals.PAGE_LINES_HEADER in first.user
    for line in page_cards.render_card(page):
        assert line in first.user

    looked = H.goal(store, "Learn what Allison's clinic does", subject="Allison", at=at)
    H.finding(store, looked["id"], "The clinic offers physiotherapy.", at=at + 2.0)
    after = goals.prepare_next_from_finding(store, at + 3.0, goal_id=looked["id"])

    assert after is not None and goals.PAGE_LINES_HEADER in after.user
    assert "Known: She works at a clinic" in after.user


def test_a_goal_on_no_page_gets_no_card_lines(store) -> None:
    at = carded(store)

    assert goals.page_lines(store, {goals.SUBJECT_FIELD: "the weather"}) == []
    assert goals.page_lines(store, {"title": "no subject at all"}) == []
    assert goals.goal_page(None, {goals.SUBJECT_FIELD: "Allison"}) is None
    assert at


def test_the_nightly_goals_pass_sees_each_interests_gap(store) -> None:
    """The interest line gains its page's summary and what is missing; the
    text a citation is matched against is the topic alone, as before."""
    at = carded(store)

    sources = goals.mint_sources(store, H.day_of(at), session=H.SESSION)

    (token, source), = [(t, s) for t, s in sources.items()
                        if s["kind"] == goals.CITE_INTEREST and s["text"] == "Allison"]
    assert source["ref"] == "Allison"
    assert "His partner; she works at a clinic." in source["page"]
    assert f"not known yet: {MISSING}" in source["page"]
    (line,) = [x for x in goals._source_lines(sources, goals.CITE_INTEREST)
               if x.startswith(f"- [{token}] ")]
    assert line.startswith(f"- [{token}] Allison (my page on it: ")


# ---------------------------------------------- a gap becomes a question


def test_a_missing_line_arms_one_question_and_a_second_night_rearms_it(store) -> None:
    at = carded(store)

    (key, row), = page_questions(store)
    assert row["question"] == f"About Allison: {MISSING}"
    assert row["about"] == "Allison"
    page = pages.load_page(store, "allison")
    (ask,) = page["asks"].values()
    assert ask["key"] == key and ask["n"] == 1 and ask["line"] == MISSING
    assert key in H.refs(page), "the question is on the page it came from"
    assert page_cards.wants_card(page) is False, "its own question does not make it due"

    out = H.night(store, at, H.NoCalls())

    assert out["questions"] == {"armed": 0, "rearmed": 1, "asked": 0}
    (again_key, again), = page_questions(store)
    assert again_key == key, "re-armed, never a second question"
    assert int(again.get("spikes") or 0) + int(again.get("times") or 0) \
        > int(row.get("spikes") or 0) + int(row.get("times") or 0)
    assert next(iter(pages.load_page(store, "allison")["asks"].values()))["n"] == 2


def test_a_lookup_is_tried_before_a_question_to_him(store) -> None:
    """The gap is armed on the search route. Only once the lookup was tried
    (its pursuit log holds a step) and the line is still missing is it put
    to him."""
    at = carded(store)
    (key, row), = page_questions(store)
    assert pursuit.route_of(key, row) == pursuit.ROUTE_SEARCH

    H.night(store, at, H.NoCalls())
    (_, untried), = page_questions(store)
    assert pursuit.route_of(key, untried) == pursuit.ROUTE_SEARCH, "not tried yet"

    curiosity.progress(store, key, "searched; nothing sourced came back", now=at + 5.0)
    out = H.night(store, at, H.NoCalls())

    asked = curiosity.open_rows(store)
    (_, tried), = [(k, r) for k, r in asked if k == key]
    assert pursuit.route_of(key, tried) == pursuit.ROUTE_ASKED
    assert out["questions"]["asked"] == 1
    assert next(iter(pages.load_page(store, "allison")["asks"].values()))["route"] \
        == page_cards.ROUTE_ASK_HIM


def test_an_answer_filed_to_the_page_removes_the_missing_line(store) -> None:
    """He answers; the answer is filed to the page as told; the next rebuild
    writes it as a known line and the missing line goes."""
    at = carded(store)
    (key, _), = page_questions(store)
    turn = H.his_turn(store, "She is a nurse at the clinic")
    assert curiosity.resolve(store, key, "She is a nurse at the clinic", now=at + 5.0,
                             via="asked", source=f"turn:{turn}").get("ok", True)

    out = H.night(store, at, H.Gateway(card(
        known=[("She is his partner", [PARTNER]), ("She works at a clinic", [CLINIC]),
               ("She is a nurse there", ["Answer: She is a nurse"])], missing=[])))

    assert out["written"] == ["allison"]
    page = pages.load_page(store, "allison")
    answer = pages.member(page, f"{key}{pages.ANSWER_SUFFIX}")
    assert answer["standing"] == pages.TOLD and answer["via"] == pages.VIA_KEY
    nurse = next(k for k in page["known"] if k["text"] == "She is a nurse there")
    assert nurse["refs"] == [f"{key}{pages.ANSWER_SUFFIX}"] and nurse["standing"] == pages.TOLD
    assert page["missing"] == [] and page["asks"] == {}
    assert page_questions(store) == []


def test_an_answered_question_is_never_rearmed_over(store) -> None:
    """Even when the writer leaves the line standing, the answered row is
    not written over: the answer is on the page and the gap is the writer's."""
    at = carded(store)
    (key, _), = page_questions(store)
    turn = H.his_turn(store, "She is a nurse at the clinic")
    curiosity.resolve(store, key, "She is a nurse at the clinic", now=at + 5.0,
                      via="asked", source=f"turn:{turn}")

    H.night(store, at, H.Gateway(card()))

    row = store.get("state", key)["json"]
    assert row["status"] == "resolved" and row["answer"] == "She is a nurse at the clinic"
    (ask,) = pages.load_page(store, "allison")["asks"].values()
    assert ask["answered"] is True
    assert page_questions(store) == []


def test_an_overheard_answer_is_heard_and_a_search_is_found(store) -> None:
    over = H.his_turn(store, "she is a nurse", source="overheard")
    his = H.his_turn(store, "she is a nurse")
    row = {"resolve_via": "asked", "resolved_source": f"turn:{over}"}

    assert pages.answer_standing(store, row) == pages.HEARD
    assert pages.answer_standing(store, {**row, "resolved_source": f"turn:{his}"}) \
        == pages.TOLD
    assert pages.answer_standing(store, {"resolve_via": "search",
                                         "resolved_source": H.SOURCE_URL}) == pages.FOUND
    assert pages.answer_standing(store, {"resolve_via": "look",
                                         "resolved_source": "frame"}) == pages.SEEN
    assert pages.answer_standing(store, {"resolve_via": "asked"}) == pages.THOUGHT
    assert pages.answer_standing(store, {"resolve_via": "nightly",
                                         "resolved_source": "x"}) == pages.THOUGHT


def test_an_unsure_line_counts_as_missing_and_arms_a_question(store) -> None:
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison works at the clinic", kind="life", run_id="run-a")
    H.told_fact(store, "Allison", "Allison works at the hospital", kind="state",
                run_id="run-b")
    unsure = "whether she works at the clinic or the hospital"

    H.night(store, at, H.Gateway(H.card_reply(
        known=[("She works in health care", ["at the clinic", "at the hospital"])],
        unsure=[(unsure, ["at the clinic", "at the hospital"])],
        gist="Allison: someone he knows", summary="She works in health care.")))

    (_, row), = page_questions(store)
    assert row["question"] == f"About Allison: {unsure}"


def test_a_quiet_page_stops_steering(store) -> None:
    """3.5: going quiet is the interest fade; the page is kept whole and
    arms no question and feeds no goal source."""
    at = carded(store)
    state = interests.load(store)
    entry = interests.by_id(state, "allison")
    entry["status"] = interests.FADED
    entry["charge"] = 0.0
    interests.save(store, state, now=at)
    for key, _ in page_questions(store):
        curiosity.resolve(store, key, "", now=at + 1.0)

    out = H.night(store, at, H.NoCalls())

    assert out["questions"] == {"armed": 0, "rearmed": 0, "asked": 0}
    assert page_questions(store) == []
    assert page_cards.steers(pages.load_page(store, "allison")) is False
    assert goals._page_note(store, interests.by_id(interests.load(store), "allison")) == ""


def test_steering_adds_no_write_route_for_the_inner_voice() -> None:
    """Nothing here is a tool: the page is read by `recall_memory` (read
    only) and written only by the night's legs and the memory writers."""
    by_name = H.tools()

    #: 641 (3): `on_my_mind` reads too, and writes nothing.
    assert sorted(n for n, t in by_name.items() if t.read_only) == ["on_my_mind", "recall_memory"]
    assert not [n for n in by_name if "page" in n]


# ------------------------------------------------- 545: the landing's fixes


SECOND_GAP = "when she is around"


class MovesAfterRead:
    """The store, with ANOTHER WRITER's change landing right after this
    writer's first read of `key` (a second process between its read and
    its write)."""

    def __init__(self, store, key, move) -> None:
        self._store, self._key, self._move, self.moved = store, key, move, False

    def get(self, table, key):
        got = self._store.get(table, key)
        if (table, key) == ("state", self._key) and not self.moved:
            self.moved = True
            self._move(self._store)
        return got

    def __getattr__(self, name):
        return getattr(self._store, name)


def test_add_never_writes_over_a_resolved_question(store) -> None:
    """545, FOR EVERY CALLER: the same question added again once it was
    resolved leaves the resolved row as it was (its answer, its source);
    the words still come back (s11's re-add, the refractory off) on a key
    of their own beside it, and a third add reinforces that one. Fails on
    the pre-545 `add`, which wrote a fresh open row over the resolved one.

    BRIEF 638 (4): resolved by a LOOKUP here. A question HE answered is not
    asked again at all (`curiosity.answered`; test_638_*), so the re-add
    beside a resolved row is the case of an answer that is not his."""
    at = H.wall(store)
    key = H.question(store, "What does Allison do for work?", at=at)
    curiosity.resolve(store, key, "She is a nurse", now=at + 1.0, via="search",
                      source="https://example.test/allison")
    before = store.get("state", key)["json"]

    again = curiosity.add(store, "What does Allison do for work?", now=at + 2.0,
                          origin="pass")
    third = curiosity.add(store, "What does Allison do for work?", now=at + 3.0)

    assert store.get("state", key)["json"] == before, "a resolved question was overwritten"
    assert again["action"] == "added" and again["key"] == f"{key}-2", again
    assert third == {"action": "reinforced", "key": f"{key}-2"}


def test_a_question_put_to_him_that_closed_is_not_asked_again(store) -> None:
    """545: one lookup and one question to him per gap. The question to him
    closed with nothing sourced: no third row is armed for the line."""
    at = carded(store)
    (key, _), = page_questions(store)
    curiosity.resolve(store, key, "", now=at + 5.0, via="nightly", source=None)
    H.night(store, at, H.NoCalls())
    (ask_key, _), = page_questions(store)
    curiosity.resolve(store, ask_key, "", now=at + 6.0, via="nightly", source=None)

    out = H.night(store, at, H.NoCalls())

    assert out["questions"] == {"armed": 0, "rearmed": 0, "asked": 0}
    assert page_questions(store) == []
    (ask,) = pages.load_page(store, "allison")["asks"].values()
    assert ask["closed"] is True and ask["key"] == ask_key


@pytest.mark.parametrize("writer", ["reroute", "spike", "rearm"])
def test_a_question_resolved_under_a_writer_stays_resolved(store, writer) -> None:
    """545: the open-row writers this landing calls from the night (`spike`
    through `add`, `rearm`, the new `reroute`) are compare-and-sets: a
    resolve by the other process between their read and their write is
    never written back to open. Fails on the plain read-then-set."""
    at = H.wall(store)
    key = H.question(store, "What does Allison do at the clinic?", at=at)
    turn = H.his_turn(store, "She is a nurse")

    def resolve(real) -> None:
        curiosity.resolve(real, key, "She is a nurse", now=at + 1.0, via="asked",
                          source=f"turn:{turn}")

    moving = MovesAfterRead(store, key, resolve)
    if writer == "reroute":
        assert curiosity.reroute(moving, key, "asked", now=at + 2.0) is False
    elif writer == "spike":
        assert curiosity.spike(moving, key, now=at + 2.0)["ok"] is False
    else:
        assert curiosity.rearm(moving, key, now=at + 2.0, origin="page",
                               writer=curiosity.WRITER) is False

    assert moving.moved
    row = store.get("state", key)["json"]
    assert row["status"] == "resolved" and row["answer"] == "She is a nurse"


def test_each_missing_line_arms_its_own_question(store) -> None:
    """545: two gaps of one page are two questions. The draft put `page` on
    the near-duplicate check, and every question of one page shares its
    frame and the page's name ("About Allison: ..."), so the second gap
    re-armed the first question and was never asked."""
    carded(store, card(missing=[MISSING, SECOND_GAP]))

    asked = sorted(r["question"] for _, r in page_questions(store))

    assert asked == sorted([f"About Allison: {MISSING}", f"About Allison: {SECOND_GAP}"])
    assert len(pages.load_page(store, "allison")["asks"]) == 2


def test_a_closed_lookup_is_asked_of_him_on_its_own_row(store) -> None:
    """545: the lookup was tried and closed with nothing sourced (the
    night's own resolve) and the line is still missing: the question to him
    is a row of its own, on the asked route, and the closed lookup row is
    byte-equal. The draft re-added the same question, which (pre-545
    `add`) wrote a fresh row over the resolved one."""
    at = carded(store)
    (key, _), = page_questions(store)
    curiosity.resolve(store, key, "", now=at + 5.0, via="nightly", source=None)
    closed = store.get("state", key)["json"]

    out = H.night(store, at, H.NoCalls())

    assert store.get("state", key)["json"] == closed, "the closed lookup was written over"
    (ask_key, row), = page_questions(store)
    assert ask_key != key and pursuit.route_of(ask_key, row) == pursuit.ROUTE_ASKED
    assert out["questions"] == {"armed": 1, "rearmed": 0, "asked": 1}
    (ask,) = pages.load_page(store, "allison")["asks"].values()
    assert ask["key"] == ask_key and ask["route"] == page_cards.ROUTE_ASK_HIM
    assert ask_key in H.refs(pages.load_page(store, "allison"))

    again = H.night(store, at, H.NoCalls())

    assert again["questions"] == {"armed": 0, "rearmed": 1, "asked": 0}
    assert [k for k, _ in page_questions(store)] == [ask_key], "its own row re-armed"
    assert store.get("state", key)["json"] == closed


def test_a_question_put_to_him_is_counted_asked_once(store) -> None:
    """545: `asked` counts the nights a gap is PUT to him, not every night
    it stays there. The draft counted the reroute's no-op as asked again."""
    at = carded(store)
    (key, _), = page_questions(store)
    curiosity.progress(store, key, "searched; nothing sourced came back", now=at + 5.0)
    assert H.night(store, at, H.NoCalls())["questions"]["asked"] == 1

    again = H.night(store, at, H.NoCalls())

    assert again["questions"] == {"armed": 0, "rearmed": 1, "asked": 0}


def test_a_fact_filed_while_the_gaps_are_armed_stays_on_the_page(store) -> None:
    """545, 551's rule for the new writer: the gap arming saves the page
    row inside a guarded writer, read when it starts, so a member the
    brain's own process files meanwhile stays. The other process shares no
    lock with this one, so it is a direct write of the page row here. The
    draft saved the page dict `all_pages` handed it before any question
    was armed, dropping it."""
    at = carded(store)
    key = pages.page_key("allison")
    real_add = curiosity.add
    other = {"ref": "fact.allison.life.allison-grew-up-in-halifax", "kind": pages.K_FACT,
             "standing": pages.TOLD, "via": pages.VIA_KEY}

    def add_while_the_brain_files(*a, **kw):
        row = store.get("state", key)["json"]
        if other["ref"] not in {m.get("ref") for m in row.get("members") or ()}:
            row["members"] = [*row["members"], dict(other)]
            store.set("state", key, {"json": row}, writer="brain.other-process")
        return real_add(*a, **kw)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(curiosity, "add", add_while_the_brain_files)
        H.run_cards(store, at, H.NoCalls())

    page = pages.load_page(store, "allison")
    assert other["ref"] in H.refs(page), "the brain's filing was dropped"
    assert page["asks"], "and the night's own change landed too"


def test_a_quiet_page_feeds_no_step_pass(store) -> None:
    """545, 3.5: a quiet page stops steering goals: no card in a step pass
    and no refusal by its known lines. The draft's `goal_page` read the page
    whatever its entry's state."""
    at = carded(store)
    state = interests.load(store)
    entry = interests.by_id(state, "allison")
    entry["status"] = interests.FADED
    entry["charge"] = 0.0
    interests.save(store, state, now=at)
    H.run_pages(store, at)

    assert goals.goal_page(store, {goals.SUBJECT_FIELD: "Allison"}) is None
    assert goals.page_lines(store, {goals.SUBJECT_FIELD: "Allison"}) == []


def test_the_enrichment_step_pass_is_shown_the_card(store) -> None:
    """545, 3.6 names `prepare_step` beside the other two: an enrichment
    goal on a subject with a page carries its card. The draft left it out."""
    at = carded(store)
    page = pages.load_page(store, "allison")
    made = goals.create_enrichment(store, choice=sorted(goals.ENRICH_CHOICES)[0],
                                   title="Write Allison a short poem", why="she is his",
                                   plan=["Draft it", "Finish it"], now=at)
    assert made is not None
    state = goals.load(store)
    goals.find(state, made["id"])[goals.SUBJECT_FIELD] = "Allison"
    goals.save(store, state, now=at)

    step = goals.prepare_step(store, at + 1.0, goal_id=made["id"])

    assert step is not None and goals.PAGE_LINES_HEADER in step.user
    for line in page_cards.render_card(page):
        assert line in step.user


def test_a_rearm_is_not_cooled_with_the_refractory_knob_on(store) -> None:
    """The draft's DRAFT-UNVERIFIED on `spike`'s refractory branch, RUN: the
    branch needs the knob on AND `resolved_frivolous` on an OPEN row, which
    no writer leaves (`resolve` closes the row in the same write), so the
    night's re-arm of the page's own open question spikes it even with the
    knob at an hour."""
    at = carded(store)
    store.set("knobs", curiosity.REFRACTORY_KNOB, {"value": 3600.0}, writer=H.WRITER)
    assert curiosity._refractory_s(store) == 3600.0
    (key, row), = page_questions(store)

    H.night(store, at, H.NoCalls())

    assert int(store.get("state", key)["json"]["spikes"]) == int(row.get("spikes") or 0) + 1


def test_the_curiosity_row_writers_are_compare_and_sets() -> None:
    """545's census of the writers this landing calls or changed on a
    `curiosity.<slug>` row: each is `common.cas_row` (one `set_if` per
    attempt) and none writes the row with the plain `_write_row`.
    MUTATION: put `_write_row` back in any of them."""
    import inspect

    for fn in (curiosity.add, curiosity.spike, curiosity.rearm, curiosity.reroute):
        src = inspect.getsource(fn)
        assert "cas_row(" in src, fn.__name__
        assert "_write_row(" not in src, fn.__name__
