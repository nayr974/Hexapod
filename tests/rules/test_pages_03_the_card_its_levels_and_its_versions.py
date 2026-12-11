"""Topic pages, landing 3: the card, its levels and its versions.

`docs/architecture/topics-design-draft.md` 3.3, 3.5 (`not_about`, `apart`),
3.7 (the ladder's tests, `depth`) and section 5 landing 3. The model is a
scripted gateway (`pages_harness.Gateway`, `card_reply`); every rule under
test is the code's, applied to what the script says.

DRAFT: written on a box with no pytest; none of these arms has been run.
"""

from __future__ import annotations

import pytest
from brain.store import Store
from mind.nightly import GatewayHeld

from mind import faculties, interests, nightly, page_cards, pages
from tests.rules import pages_harness as H

PARTNER = "Allison is his partner"
CLINIC = "Allison works at the clinic"
GIST = "Allison: his partner"
SUMMARY = "Allison is his partner, and she works at a clinic."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-03.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _clean_registry():
    before = list(nightly.FACULTIES)
    yield
    nightly.FACULTIES[:] = before


def two_facts(store) -> tuple[str, str]:
    return (H.told_fact(store, "Allison", PARTNER, run_id="run-a"),
            H.told_fact(store, "Allison", CLINIC, kind="life", run_id="run-b"))


def two_lines(**extra):
    base = {"known": [("She is his partner", [PARTNER]),
                      ("She works at a clinic", [CLINIC])],
            "missing": ["what she does there"], "gist": GIST, "gist_from": (1,),
            "summary": SUMMARY, "summary_from": (1, 2)}
    return H.card_reply(**{**base, **extra})


def written(store) -> dict:
    """Allison's page with a two-line card, through both legs."""
    at = H.wall(store)
    two_facts(store)
    out = H.night(store, at, H.Gateway(two_lines()))
    assert out["written"] == ["allison"], out
    return pages.load_page(store, "allison")


# ------------------------------------------------------------ the wiring


def test_the_card_leg_runs_after_everything_it_reads_and_before_the_note() -> None:
    registered = {f.name: f for f in faculties.assemble()}
    leg = registered["page_cards"]
    assert leg.order == faculties.ORDER["page_cards"] == 62
    assert faculties.ORDER["self_intentions"] < leg.order < faculties.ORDER["correspond"]
    assert faculties.ORDER["goals"] < leg.order, "no model call stands in front of goals"
    assert leg.deps == ("pages", "people", "episodic")


def test_one_call_per_due_page_and_none_for_a_page_nobody_touched(store) -> None:
    at = H.wall(store)
    two_facts(store)
    gateway = H.Gateway(two_lines())
    H.night(store, at, gateway)
    assert len(gateway.calls) == 1 and gateway.calls[0]["consumer"] == page_cards.CONSUMER

    again = H.night(store, at, H.NoCalls())

    assert again["calls"] == 0 and again["due"] == 0


# --------------------------------------------------------- the card's rules


def test_the_card_is_written_with_its_standings_stamped_in_code(store) -> None:
    page = written(store)

    assert [k["text"] for k in page["known"]] == ["She is his partner",
                                                  "She works at a clinic"]
    assert all(k["standing"] == pages.TOLD for k in page["known"])
    assert page["gist"] == GIST and page["summary"] == SUMMARY
    assert page["missing"] == ["what she does there"]
    assert page["rev"] == 1 and page["dirty"] is False and page["card_at"]


def test_a_known_line_citing_no_shown_ref_is_refused_and_counted(store) -> None:
    """`goals.cited`'s rule: a token the call was not shown is no citation."""
    at = H.wall(store)
    two_facts(store)
    reply = two_lines(known=[("She is his partner", [PARTNER]),
                             ("She is a doctor", ["!r99"]),
                             ("She likes hiking", [])])

    H.night(store, at, H.Gateway(reply))

    page = pages.load_page(store, "allison")
    assert [k["text"] for k in page["known"]] == ["She is his partner"]
    assert page["run"]["lines_uncited"] == 2


def test_a_line_resting_only_on_overheard_or_thought_rows_is_refused(store) -> None:
    """`heard` never makes a known line on its own, nor does the robot's own
    thinking (the reflective firewall). BRIEF 961 (decision 410): an
    overheard row is not even shown to the writer."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.his_turn(store, "Allison said she is changing jobs", source="overheard")
    shown: dict[str, str] = {}
    told = H.card_reply(known=[("She is his partner", [PARTNER])],
                        gist=GIST, summary="His partner.")

    def reply(messages):
        shown.update(H.shown_rows(messages))
        return told(messages)

    H.night(store, at, H.Gateway(reply))

    page = pages.load_page(store, "allison")
    assert [k["text"] for k in page["known"]] == ["She is his partner"]
    assert not any("changing jobs" in line for line in shown.values()), shown


def test_a_single_source_line_is_not_confirmed_until_a_second_row_agrees(store) -> None:
    """A line about a person from one source reads "not confirmed"; told
    plus seen is two independent rows."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.night(store, at, H.Gateway(H.card_reply(
        known=[("She is his partner", [PARTNER])], gist=GIST, summary="His partner.")))
    page = pages.load_page(store, "allison")
    (line,) = page["known"]
    assert line["confirmed"] is False
    assert page_cards.NOT_CONFIRMED in page_cards.known_line(line, page)

    H.told_fact(store, "Allison", "Allison lives here with him", kind="life",
                run_id="run-seen", provenance="observed")
    H.night(store, at, H.Gateway(H.card_reply(
        known=[("She is his partner", [PARTNER, "lives here"])], gist=GIST,
        summary="His partner.")))

    page = pages.load_page(store, "allison")
    (line,) = page["known"]
    assert line["confirmed"] is True and line["standing"] == pages.TOLD
    assert page_cards.NOT_CONFIRMED not in page_cards.known_line(line, page)


def test_a_candidate_the_writer_was_shown_and_kept_counts_from_then_on(store) -> None:
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    turn = H.his_turn(store, "Allison and I are off to Tofino next month")
    H.run_pages(store, at)
    assert pages.member(pages.load_page(store, "allison"), f"t{turn}")["held"] \
        == pages.HELD_CANDIDATE

    H.run_cards(store, at, H.Gateway(H.card_reply(
        known=[("They are going to Tofino next month", ["Tofino"])],
        gist="Allison: someone he travels with", summary="Going to Tofino.")))

    page = pages.load_page(store, "allison")
    assert pages.member(page, f"t{turn}")["held"] == pages.HELD_KEPT
    assert page["counts"][pages.K_TURN] >= 1
    assert f"t{turn}" in [r["ref"] for r in H.events(store, pages.EV_KEPT)]
    H.run_pages(store, at)
    assert pages.member(pages.load_page(store, "allison"), f"t{turn}")["held"] \
        == pages.HELD_KEPT, "kept is rebuilt from the series"


# ----------------------------------------------------- the ladder (3.7)


def test_short_is_byte_for_byte_lines_of_the_card(store) -> None:
    page = written(store)

    short = page["short"]
    card = page_cards.render_card(page)
    assert short["summary"] == page["summary"] and short["summary"] in card
    assert short["known"] == [page_cards.known_line(k, page) for k in page["known"]]
    for line in short["known"]:
        assert f"Known: {line}" in card
    assert short["missing"] == page["missing"][0]
    assert f"Not known yet: {short['missing']}" in card
    assert short == page_cards.cut_short(page), "cut by code, from the card alone"


def test_short_stays_inside_its_size_by_dropping_whole_lines(store) -> None:
    at = H.wall(store)
    two_facts(store)
    long = "She " + "really " * 60 + "is his partner"
    H.night(store, at, H.Gateway(two_lines(
        known=[(long[:page_cards.LINE_CHARS], [PARTNER]),
               ("She works at a clinic " + "x" * 150, [CLINIC])])))

    page = pages.load_page(store, "allison")
    short = page["short"]
    spent = sum(len(t) for t in (short["summary"], *short["known"], short["missing"]))
    assert spent <= page_cards.SHORT_TOKENS * 4 + 12
    whole = [page_cards.known_line(k, page) for k in page["known"]]
    assert all(line in whole for line in short["known"]), "never a cut line"


def test_a_gist_or_summary_citing_no_known_line_is_refused(store) -> None:
    """BRIEF 575: a gist or summary refused in code leaves the reply no
    card: it is a failed call (asked once more), and no card is stored."""
    at = H.wall(store)
    two_facts(store)

    bad = two_lines(gist_from=(), summary_from=(7,))
    out = H.night(store, at, H.Gateway(bad, bad))

    page = pages.load_page(store, "allison")
    assert not page_cards.has_card(page) and page["gist"] == "" and page["summary"] == ""
    assert "refused" in out["failed"]["allison"] and out["written"] == []
    assert page["card_try"]["outcome"] == "failed" and page.get("card_failed_at")


def test_a_gist_that_is_a_question_is_refused(store) -> None:
    at = H.wall(store)
    two_facts(store)

    bad = two_lines(gist="Allison: who is she really?")
    out = H.night(store, at, H.Gateway(bad, bad))

    assert pages.load_page(store, "allison")["gist"] == ""
    assert "allison" in out["failed"] and out["written"] == []


def test_striking_a_known_line_marks_the_gist_stale_with_no_model_call(store) -> None:
    """Between nights: the fact is withdrawn, the line that cites it goes at
    once, the gist that rested on it falls back to a surviving line."""
    page = written(store)
    partner = next(k for k in page["known"] if k["text"] == "She is his partner")

    got = H.forget(store, {"key": partner["refs"][0]})

    assert got["ok"], got
    page = pages.load_page(store, "allison")
    assert [k["text"] for k in page["known"]] == ["She works at a clinic"]
    assert page["stale"] == {"gist": True, "summary": True}
    assert page_cards.gist_of(page) == "Allison: She works at a clinic"
    assert page["short"]["summary"] == "" and len(page["short"]["known"]) == 1
    (version,) = page_cards.versions(store, "allison")
    assert version["why"] == pages.WHY_WITHDRAWN
    assert version["changes"]["known_removed"] == ["She is his partner"]


def test_a_gist_resolves_through_the_card_to_row_refs(store) -> None:
    page = written(store)

    by_id = {k["id"]: k for k in page["known"]}
    assert page["gist_from"] and set(page["gist_from"]) <= set(by_id)
    on_page = H.refs(page)
    for line_id in (*page["gist_from"], *page["summary_from"]):
        assert by_id[line_id]["refs"] and set(by_id[line_id]["refs"]) <= on_page


def test_each_depth_returns_its_level(store) -> None:
    page = written(store)

    card = H.call(store, "recall_memory", {"about": "Allison"})
    rows = H.call(store, "recall_memory", {"about": "Allison", "depth": "rows"})

    assert card["depth"] == "card" and card["memories"] == page_cards.render_card(page)
    assert rows["depth"] == "rows"
    assert any(PARTNER in line for line in rows["memories"])
    assert not any(line.startswith("Known:") for line in rows["memories"])
    from brain.context.blocks import approx_tokens
    from brain.tools.memory import RECALL_STORY_BUDGET_TURN_TOKENS

    assert sum(approx_tokens(line) for line in card["memories"]) <= 400
    assert sum(approx_tokens(line) for line in rows["memories"]) \
        <= RECALL_STORY_BUDGET_TURN_TOKENS


def test_a_bad_depth_and_depth_without_about_are_refusals(store) -> None:
    """Validated at the tool boundary, as a result the model can read."""
    written(store)

    bad = H.call(store, "recall_memory", {"about": "Allison", "depth": "everything"})
    bare = H.call(store, "recall_memory", {"query": "Allison", "depth": "card"})
    nobody = H.call(store, "recall_memory", {"about": "Priya", "depth": "card"})
    typed = H.call(store, "recall_memory", {"about": "Allison", "depth": 3})

    assert bad["ok"] is False and "depth must be one of" in bad["error"]
    assert bare["ok"] is False and "depth needs about" in bare["error"]
    #: BRIEF 669 (2): no page answers, so the name became the search.
    assert nobody["ok"] is True and "error" not in nobody
    assert typed["ok"] is False


def test_a_read_only_turn_may_call_every_depth_and_a_write_is_still_refused(store) -> None:
    written(store)
    by_name = H.tools()

    for depth in ("card", "rows"):
        got = H.call(store, "recall_memory", {"about": "Allison", "depth": depth},
                     read_only=True, turn_source="inner_life")
        assert got["ok"] is True and got["found"] >= 1, got
    assert by_name["recall_memory"].read_only is True
    #: 641 (3): `on_my_mind` is the memory family's second reader.
    assert [n for n, t in by_name.items() if n != "recall_memory" and t.read_only] == \
        ["on_my_mind"]


def test_a_page_born_today_answers_with_its_rows_and_says_so(store) -> None:
    H.told_fact(store, "Allison", PARTNER)

    got = H.call(store, "recall_memory", {"about": "Allison"})

    assert got["depth"] == "rows" and "not written yet" in got["note"]
    assert any(PARTNER in line for line in got["memories"])


# ------------------------------------------------- not_about, and apart


def _work_page(store, at: float) -> tuple[str, int]:
    seed = H.his_turn(store, "my work has been busy this week")
    state = interests.load(store)
    interests.touch(state, "his work", source=interests.SOURCE_THEME, ref=f"turn:{seed}",
                    now=at)
    interests.save(store, state, now=at)
    turn = H.his_turn(store, "give me a minute to work out the answer")
    H.run_pages(store, at)
    return str(interests.find(interests.load(store), "his work")[interests.ID_FIELD]), turn


def test_not_about_unfiles_with_its_reason_and_is_never_offered_again(store) -> None:
    at = H.wall(store)
    pid, turn = _work_page(store, at)
    reply = H.card_reply(known=[("Work has been busy this week", ["busy this week"])],
                         gist="his work: busy lately", summary="Busy.",
                         not_about=[("work out the answer", "solving something, not his job",
                                     "")])

    H.run_cards(store, at, H.Gateway(reply))

    page = pages.load_page(store, pid)
    assert f"t{turn}" not in H.refs(page)
    assert page["unfiled"][f"t{turn}"] == "solving something, not his job"
    assert page["run"]["unfiled"] == 1
    out = H.run_pages(store, at)
    assert out["candidates"] == 0
    assert f"t{turn}" not in H.refs(pages.load_page(store, pid))


def test_a_row_ruled_to_belong_elsewhere_becomes_a_candidate_there(store) -> None:
    """Where the writer names the subject, the row is filed there as a
    candidate; with no such page one is minted under the usual refusal, and
    the two pages are held apart."""
    at = H.wall(store)
    pid, turn = _work_page(store, at)
    reply = H.card_reply(known=[("Work has been busy this week", ["busy this week"])],
                         gist="his work: busy lately", summary="Busy.",
                         not_about=[("work out the answer", "a puzzle, not his job",
                                     "crossword puzzles")])

    H.run_cards(store, at, H.Gateway(reply))

    state = interests.load(store)
    minted = interests.find(state, "crossword puzzles")
    assert minted is not None
    other = pages.load_page(store, minted[interests.ID_FIELD])
    got = pages.member(other, f"t{turn}")
    assert got["held"] == pages.HELD_CANDIDATE and got["via"] == pages.VIA_MATCHED
    (moved,) = [r for r in H.events(store, pages.EV_FILED)
                if r["ref"] == f"t{turn}" and r["page"] == other["id"]]
    assert moved["from"] == pid
    (unfiled,) = [r for r in H.events(store, pages.EV_UNFILED) if r["ref"] == f"t{turn}"]
    assert unfiled["to"] == other["id"]
    (apart,) = H.events(store, pages.EV_APART)
    assert sorted((apart["page"], apart["other"])) == sorted((pid, other["id"]))
    assert sorted((pid, other["id"])) in state[interests.APART_MEMBER]


def test_a_task_named_as_the_subject_mints_no_page(store) -> None:
    """The usual refusal (`interests.minted_refusal`): the row is still
    unfiled, and nothing is minted from "find out what he meant"."""
    at = H.wall(store)
    pid, turn = _work_page(store, at)
    before = len(interests.entries(interests.load(store), status=None))
    reply = H.card_reply(known=[("Work has been busy this week", ["busy this week"])],
                         gist="his work: busy lately", summary="Busy.",
                         not_about=[("work out the answer", "not his job",
                                     "find out what he meant")])

    H.run_cards(store, at, H.Gateway(reply))

    assert len(interests.entries(interests.load(store), status=None)) == before
    assert f"t{turn}" in pages.load_page(store, pid)["unfiled"]


def test_a_row_that_came_by_its_own_key_cannot_be_ruled_out(store) -> None:
    """3.5: a fact told about a person stands on that person's page until it
    is withdrawn; the writer's `not_about` on it is refused and counted."""
    at = H.wall(store)
    key, _ = two_facts(store)

    H.night(store, at, H.Gateway(two_lines(not_about=[(PARTNER, "wrong person", "")])))

    page = pages.load_page(store, "allison")
    assert key in H.refs(page) and page["run"]["not_about_refused"] == 1


def test_an_apart_pair_is_not_merged(store) -> None:
    """MUTATION: drop `held_apart` from `interests.merge_duplicates`. The
    control arm is landing 1's: without the ruling this pair is merged."""
    at = H.wall(store)
    first = H.his_turn(store, "I opened the Magic: The Gathering starter set")
    second = H.his_turn(store, "the MTG cards need sleeves")
    state = interests.load(store)
    interests.touch(state, "Magic: The Gathering", source=interests.SOURCE_THEME,
                    ref=f"turn:{first}", now=at)
    #: BRIEF 559: a touch of "MTG" finds "Magic: The Gathering" by the one
    #: matcher now, so the second entry (one minted before 559) is minted by id.
    interests.touch(state, "MTG", source=interests.SOURCE_THEME, ref=f"turn:{second}", now=at,
                    ident=interests.new_id(state, "MTG"))
    ids = [e[interests.ID_FIELD] for e in interests.entries(state)]
    assert page_cards._apart(store, state, ids[0], ids[1], now=at)

    interests.save(store, state, now=at)

    after = interests.entries(interests.load(store), status=None)
    assert not [e for e in after if e.get(interests.MERGED_INTO_FIELD)]
    assert len(H.events(store, pages.EV_APART)) == 1


# ---------------------------------------------------------------- versions


def test_a_changed_cards_previous_version_is_on_the_ledger(store) -> None:
    page = written(store)
    first = page_cards.card_view(page)
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison grew up in Halifax", kind="life", run_id="run-c")

    H.night(store, at, H.Gateway(two_lines(
        known=[("She is his partner", [PARTNER]), ("She works at a clinic", [CLINIC]),
               ("She grew up in Halifax", ["Halifax"])])))

    page = pages.load_page(store, "allison")
    assert page["rev"] == 2
    (version,) = page_cards.versions(store, "allison")
    assert version["card"] == first, "the card as it was, whole"
    assert version["changes"] == {"known_added": ["She grew up in Halifax"]}
    got = H.call(store, "recall_memory",
                 {"about": "Allison", "since": H.day_of(at).isoformat()})
    assert any(line.startswith("Changed ") and "She grew up in Halifax" in line
               for line in got["memories"]), got["memories"]


def test_a_rewrite_that_changes_no_line_writes_no_version(store) -> None:
    written(store)
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison grew up in Halifax", kind="life", run_id="run-c")

    H.night(store, at, H.Gateway(two_lines()))

    assert page_cards.versions(store, "allison") == []
    assert pages.load_page(store, "allison")["rev"] == 1


# ------------------------------------------------- the deferred/retry rule


def test_a_deferred_legs_retry_files_nothing_twice(store) -> None:
    """No model answered (the gateway held the call): the outcome is the
    pool's deferred class, nothing was written, and the retry does the work
    once."""
    at = H.wall(store)
    two_facts(store)
    turn = H.his_turn(store, "Allison and I are off to Tofino next month")
    H.run_pages(store, at)
    rows_before = len(H.events(store, *pages.REVIEW_EVENTS))

    held = H.run_cards(store, at, H.Gateway(GatewayHeld("the robot is speaking")))

    assert held["ok"] is False and held["why"] == nightly.HELD_WHY
    assert nightly.failed_outcome(nightly.DONE, held) == nightly.DEFERRED
    page = pages.load_page(store, "allison")
    assert not page_cards.has_card(page) and page_cards.wants_card(page)
    assert len(H.events(store, *pages.REVIEW_EVENTS)) == rows_before, (
        "a call nobody answered wrote a page row")

    retry = H.run_cards(store, at, H.Gateway(two_lines()))
    again = H.run_cards(store, at, H.NoCalls())

    assert retry["written"] == ["allison"] and again["calls"] == 0
    kept = [r for r in H.events(store, pages.EV_KEPT) if r["ref"] == f"t{turn}"]
    assert len(kept) == 1
    filed = H.events(store, pages.EV_FILED)
    assert len({(r["page"], r["ref"]) for r in filed}) == len(filed)
    assert page_cards.versions(store, "allison") == []


def test_a_night_with_no_gateway_leaves_the_pages_due(store) -> None:
    """A model-free window is not a failure: nothing is written, the pages
    stay due, and the outcome is `ok`."""
    at = H.wall(store)
    two_facts(store)

    out = H.night(store, at, None)

    assert out["ok"] is True and out["written"] == [] and "no gateway" in out["gap"]
    assert page_cards.wants_card(pages.load_page(store, "allison"))


def test_a_reply_that_is_wrong_fails_one_page_and_not_the_night(store) -> None:
    at = H.wall(store)
    two_facts(store)
    pid, _ = _work_page(store, at)
    boom = RuntimeError("schema refused")
    replies = [boom, H.card_reply(known=[("Work has been busy", ["busy this week"])],
                                  gist="his work: busy lately", summary="Busy.",
                                  not_about=[("work out the answer", "not his job", "")])]
    order = [p["id"] for p in page_cards.due_pages(store, now=at)]
    if order[0] != "allison":
        replies.reverse()

    out = H.run_cards(store, at, H.Gateway(*replies))

    assert out["ok"] is True and out["written"] == [pid]
    assert "RuntimeError" in out["failed"]["allison"]
    assert page_cards.wants_card(pages.load_page(store, "allison"))


def test_the_card_leg_touches_no_raw_row(store) -> None:
    at = H.wall(store)
    two_facts(store)
    H.run_pages(store, at)
    before = H.raw_rows(store)

    H.run_cards(store, at, H.Gateway(two_lines()))

    #: BRIEF 545 MOVES THIS PIN, knowingly: the leg now arms its gaps as
    #: questions (3.6), so it ADDS the page's own `curiosity.<slug>` rows and
    #: curiosity's render; every row present before is byte-equal.
    after = H.raw_rows(store)
    added = set(after["state"]) - set(before["state"])
    assert added and all(k.startswith("curiosity.") or k == "mind.curiosity"
                         for k in added), added
    after["state"] = {k: v for k, v in after["state"].items() if k not in added}
    H.unchanged(before, after)


# ------------------------------- 543: one writer, and never across a call


def test_a_fact_told_while_its_card_is_being_written_is_kept(store) -> None:
    """543 FIX. The draft loaded every due page before its first call and
    saved each one after its own call, so a fact the memory tools filed at
    write time during the call (`pages.file_written`, on the tool's worker
    thread) was dropped by that stale save. Now the page is read again under
    `interests.LOCK` after the call, and the row filed meanwhile stays, due
    a rewrite. Fails on the draft's `nightly`."""
    at = H.wall(store)
    two_facts(store)
    H.run_pages(store, at)
    script = two_lines()
    told: dict[str, str] = {}

    def during(messages):
        told["key"] = H.told_fact(store, "Allison", "Allison grew up in Halifax",
                                  kind="life", run_id="run-c")
        assert told["key"] in H.refs(pages.load_page(store, "allison"))
        return script(messages)

    out = H.run_cards(store, at, H.Gateway(during))

    assert out["written"] == ["allison"]
    page = pages.load_page(store, "allison")
    assert told["key"] in H.refs(page), "the fact filed during the call was lost"
    assert page_cards.has_card(page) and page_cards.wants_card(page), (
        "a row the call was not shown leaves the page due")


def test_an_interest_fed_while_a_card_is_written_is_kept(store) -> None:
    """543 FIX, the interests row's half: a ruling that mints (a row said to
    belong to "crossword puzzles") saves `mind.interests`; the draft saved
    the copy it loaded before its first call, dropping a goal finding's feed
    made during the call. Fails on the draft's `nightly`."""
    at = H.wall(store)
    pid, _ = _work_page(store, at)
    state = interests.load(store)
    interests.touch(state, "barn owls", source=interests.SOURCE_THEME, ref="turn:1", now=at)
    interests.save(store, state, now=at)
    before = float(interests.find(interests.load(store), "barn owls")["charge"])
    script = H.card_reply(known=[("Work has been busy this week", ["busy this week"])],
                          gist="his work: busy lately", summary="Busy.",
                          not_about=[("work out the answer", "a puzzle, not his job",
                                      "crossword puzzles")])

    def during(messages):
        interests.feed(store, "barn owls", ref="mind.goals.finding:g1#1", now=at + 1.0)
        return script(messages)

    H.run_cards(store, at, H.Gateway(during))

    state = interests.load(store)
    assert interests.find(state, "crossword puzzles") is not None
    assert float(interests.find(state, "barn owls")["charge"]) > before, (
        "the feed made during the call was lost")


def test_the_lock_is_not_held_across_a_model_call(store) -> None:
    """The fix must not hold `interests.LOCK` for the call: a fact he tells
    the robot meanwhile would wait on the night's model (up to the leg's
    deadline) before its tool returned."""
    import threading

    at = H.wall(store)
    two_facts(store)
    script = two_lines()
    free: list[bool] = []

    def during(messages):
        def probe() -> None:
            got = interests.LOCK.acquire(blocking=False)
            if got:
                interests.LOCK.release()
            free.append(got)

        t = threading.Thread(target=probe)
        t.start()
        t.join(5.0)
        return script(messages)

    H.night(store, at, H.Gateway(during))

    assert free == [True]


def test_every_depth_and_the_strike_read_off_the_loop(store) -> None:
    """The 521 guard (542's arm, extended): `recall_memory(about=, depth=)`
    at each level, with `since` reading the versions back, and the strike
    under `forget_fact`, read the store only on their worker threads.
    MUTATION: call `recall_page_card` directly in `_recall_page` (on the
    loop): the read is recorded here."""
    from brain.store import read_ahead as ra
    from brain.store.read_ahead import ReadAhead

    page = written(store)
    at = H.wall(store)
    ra.LOOP_READS.clear()
    ahead = ReadAhead(store)
    for args in ({"about": "Allison"}, {"about": "Allison", "depth": "rows"},
                 {"about": "Allison", "since": H.day_of(at).isoformat()}):
        assert H.call(ahead, "recall_memory", args)["ok"], args
    assert H.forget(ahead, {"key": page["known"][0]["refs"][0]})["ok"]
    seen = list(ra.LOOP_READS)
    ra.LOOP_READS.clear()

    assert seen == []
    assert page_cards.versions(store, "allison"), "the strike kept its version"
