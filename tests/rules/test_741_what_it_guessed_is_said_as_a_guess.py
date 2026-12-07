"""BRIEF 741: what it only guessed, saw or overheard is said as that, never as a
fact about him.

`personality.md` sections 7.2 (how a row was learned: told, found, seen, heard,
thought) and 8 (the telling frame, the line checks). His words, 2026-12-02: "It
often asserts things I wasn't doing ... I was using or adjusting the
microphones, but I never said or hinted that I was "testing" microphones."

THE READ (gx10-1, read-only). Turn 50618, 2026-12-02 20:06:46Z, spoken: "You
were testing mics Friday. [EMOTION:curious] Is the boom mic giving you trouble
again, or was that just a cleaning?"; 50619 (web) "I wasn't testing mics
Friday". The item: `curiosity.is-the-boom-mic-giving-you-trouble-agai-8f76aabd`
(origin live, no cites, minted by the mull 19:18:55Z, 8309731). The camera's
account (SEV 8254241, 15:22:12Z) was "wipes the microphone with a white cloth":
seen, and no purpose. "Testing" was the robot's own: its reply of Friday 27
November 19:26:17Z (44598, "Two mics tested in a row -- is something actually
breaking today, or are you just checking?", after his "Test one, two, three."),
and the mull's "he's been testing my audio for weeks" (8254678). The frame
(turn_request 8318451) had no "Where it comes from" and one "What I already
know": "I said to him on Friday 27 November: “... Two mics tested in a row
...”". The line turned the robot's own past guess into a fact about him.

DOUBLES ONLY: a real `Store` under tmp_path. Every arm was seen to fail on
w739 5bb813c71 except those marked PIN.
"""

from __future__ import annotations

import dataclasses
import json
import time

import pytest
from brain.social import l4
from brain.store import Store
from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from brain.tools.registry import ToolRegistry

from mind import pursuit, telling

SEEN_MIC = "handling the boom microphone"
THOUGHT_TESTING = "he is testing the mics"
LIVE_LINE = ("You were testing mics Friday. [EMOTION:curious] Is the boom mic giving you "
             "trouble again, or was that just a cleaning?")
HEDGED_LINE = ("It looked like you were working on the mics Friday. [EMOTION:curious] Is the "
               "boom mic giving you trouble again, or was that just a cleaning?")
NOTE = "Is the boom mic giving you trouble again, or was that just a cleaning?"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-741.db") as handle:
        yield handle


def _mic_grounds(*extra: telling.Ground) -> list[str]:
    return telling.ground_lines([telling.Ground(standing=telling.SEEN, text=SEEN_MIC),
                                 telling.Ground(standing=telling.THOUGHT,
                                                text=THOUGHT_TESTING), *extra])


# ------------------------------------------------ (2) the standing, in words


def test_each_standing_reaches_the_frame_in_its_own_words():
    """told "he told me", found "I read", seen "the camera's account, it looked
    like", heard "I overheard, not said to me", thought "my guess, not
    confirmed". RED: seen read "which can be wrong", thought "I worked this
    out myself", overheard had no "not said to me"."""
    at = time.time() - 3 * 86400
    lines = {
        g.standing: telling.ground_line(g) for g in (
            telling.Ground(standing=telling.TOLD, text="I'm testing the mics", at=at),
            telling.Ground(standing=telling.FOUND, text="nine are reversible", at=at,
                           source="https://scryfall.com/x"),
            telling.Ground(standing=telling.SEEN, text=SEEN_MIC),
            telling.Ground(standing=telling.OVERHEARD, text="three more plates", at=at),
            telling.Ground(standing=telling.THOUGHT, text=THOUGHT_TESTING),
        )}
    assert lines[telling.TOLD].startswith("he told me on ")
    assert lines[telling.FOUND].startswith("I read (scryfall.com, ")
    assert lines[telling.SEEN] == f"the camera's account, it looked like: {SEEN_MIC}"
    assert lines[telling.OVERHEARD].startswith("I overheard, not said to me, on ")
    assert lines[telling.THOUGHT] == f"my guess, not confirmed: {THOUGHT_TESTING}"


def test_its_own_past_line_is_its_words_not_his():
    """The vector of 50618: "I said to him on Friday 27 November: “Two mics
    tested in a row ...”" read as what happened. RED: no mark."""
    g = telling.Ground(standing=telling.SAID, text="Two mics tested in a row",
                       at=time.time() - 5 * 86400)
    line = telling.ground_line(g)
    assert line.startswith("I said to him on ") and "(my words, not his)" in line, line


def test_a_kept_fact_in_recall_keeps_its_standing_in_the_frame():
    """A fact recall returned carries its mark (`memory.standing_mark`); the
    frame's "What I already know" reads it as a guess, not as "a fact I keep".
    RED: a marked fact fell through to "I worked this out myself: my own
    thought, not his words · [fact.x] · ..."."""
    hit = type("Hit", (), {"source_table": "ledger", "source": "memory", "ts": None,
                           "text": memory_tool.fact_line(
                               "fact.mic.state.x", memory_tool.standing_mark(
                                   {"standing": "thought"}), "the mic was wiped down")})()
    got = telling.ground_lines(telling.knows([hit]))
    assert got == ["my guess, not confirmed: the mic was wiped down"], got


def _registry() -> ToolRegistry:
    cfg = dataclasses.replace(ToolsConfig.from_env({}))
    return ToolRegistry(memory_tool.build(cfg))


@pytest.mark.asyncio
async def test_a_recalled_thought_fact_reaches_a_replys_prompt_labelled_as_a_guess(store):
    """The inner pass's fact (8254670, standing thought) recalled on a reply
    of his: by `recall_memory` on his turn (the automatic half keeps the inner
    session's rows out of his conversation, 7.2), and in the automatic block
    of the session that wrote it. RED: it read "my own thought, not his
    words", never "a guess"."""
    from brain.context.recall import recall

    ctx = ToolContext(store=store, session_id="reachy-iv", run_id="r741-pass",
                      read_only=True, turn_source="inner_life")
    fact = "The desk boom mic was wiped down with a white cloth and taken off the arm."
    res = await _registry().execute("remember_fact", json.dumps(
        {"who": "the microphone arm", "fact": fact, "kind": "state"}), ctx)
    assert res.result["ok"] is True, res
    his = ToolContext(store=store, session_id="reachy", run_id="r741-reply",
                      turn_source="voice")
    got = await _registry().execute("recall_memory", json.dumps(
        {"query": "boom mic wiped cloth arm", "kind": "fact"}), his)
    line = got.result["memories"][0]
    assert "wiped down" in line and "my guess, not confirmed" in line, line
    block = recall(store, "boom mic wiped cloth arm", embed=None,
                   session_id="reachy-iv").block
    assert "wiped down" in block and "my guess, not confirmed" in block, block


def test_memory_marks_each_standing_in_its_words():
    """`standing_mark`: thought, heard and seen in words; a told or found
    fact unmarked as before (the recall_memory line says "he told me")."""
    assert memory_tool.standing_mark({"standing": "thought"}).startswith(
        "my guess, not confirmed")
    assert memory_tool.standing_mark({"standing": "heard"}) == "I overheard, not said to me"
    assert memory_tool.standing_mark({"standing": "seen"}) == \
        "the camera's account, it looked like"
    assert memory_tool.standing_mark({"standing": "told"}) == ""


def test_a_page_line_says_how_it_is_known_in_words():
    """A page's known line reads its standing in words. RED: "(seen, not
    confirmed)"."""
    from mind import page_cards

    page = {"kind": "subject", "known": []}
    line = {"text": "he uses a boom arm", "standing": "seen", "confirmed": False}
    assert page_cards.known_line(line, page) == \
        "he uses a boom arm (the camera's account, it looked like)"
    told = {"text": "he sings Fix You", "standing": "told", "confirmed": True}
    assert page_cards.known_line(told, page) == "he sings Fix You (he told me)"


def test_a_page_on_his_turn_is_worded_at_read_not_as_stored():
    """The short form stored by an older card is re-cut when a turn reads it,
    so a card written before 741 reads in the new words. RED: the stored
    "(seen)" string rode as written."""
    from brain.context import blocks

    from mind import page_cards

    page = {"id": "mic", "name": "the microphone", "kind": "subject", "rev": 1,
            "card_at": 1.0, "summary": "His boom mic.", "gist": "His boom mic.",
            "known": [{"id": "k1", "text": "he uses a boom arm", "standing": "seen",
                       "confirmed": False, "refs": []}],
            "short": {"summary": "His boom mic.", "known": ["he uses a boom arm (seen)"]}}
    if not page_cards.has_card(page):
        pytest.skip("the double is not a carded page")
    got = blocks.pages_on_turn([page])
    assert got and got[0]["short"]["known"] == (
        "he uses a boom arm (the camera's account, it looked like)",), got


def test_the_just_noticed_line_and_the_scene_say_how_they_are_known():
    from brain.context import blocks, sighting

    camera = blocks.noticed_line({"text": "he wipes the microphone",
                                  blocks.NOTICED_SOURCE: blocks.NOTICED_FROM_CAMERA})
    own = blocks.noticed_line({"text": "he is testing the mics",
                               blocks.NOTICED_SOURCE: blocks.NOTICED_FROM_OWN})
    heard = blocks.noticed_line({"text": "three more plates",
                                 blocks.NOTICED_SOURCE: blocks.NOTICED_FROM_OVERHEARD})
    assert "it looked like" in camera, camera
    assert "my guess, not confirmed" in own, own
    assert "I overheard, not said to me" in heard, heard
    assert "it looked like" in sighting.SIGHT_HEADER, sighting.SIGHT_HEADER


def test_the_thoughts_it_tells_when_asked_say_where_they_came_from():
    """12-01 16:04:10Z (48035): "just watching you laugh at your screen" from
    a thought ("he is laughing while looking at the screen", 8068341, citing
    SEV 8068300) handed bare under "Thoughts I have had lately". RED."""
    from brain.context import blocks, invited
    from brain.row_keys import MIND_LAST_THOUGHT

    now = time.time()
    surface = {blocks.NOTICED_RECENT: [
        {"kind": "notice", "at": now - 10, "text": "he is laughing while looking at the screen",
         blocks.NOTICED_SOURCE: blocks.NOTICED_FROM_CAMERA}]}
    inner = {MIND_LAST_THOUGHT: {"at": now - 20, "text": "he is testing the mics"}}
    got = invited.thoughts_from(inner, surface, now=now)
    assert got[0] == "the camera's account, it looked like: he is laughing while " \
                     "looking at the screen", got
    assert got[1] == "my guess, not confirmed: he is testing the mics", got


# ------------------------------------------------ (3) the line


def test_the_frame_says_what_may_be_said_as_fact_about_him():
    frame = l4.words_frame(subject="x", origin="curiosity", note=NOTE, store_key="k",
                           grounds=_mic_grounds(), form=l4.ASK_FORM)
    assert l4.STANDING_RULE_FRAME in frame
    tell = l4.words_frame(subject="x", origin="topic", note="a note", store_key="k",
                          grounds=_mic_grounds())
    assert l4.STANDING_RULE_FRAME in tell


def test_the_mic_line_is_refused_and_the_line_that_says_it_looked_that_way_passes():
    held = l4.held_lines(_mic_grounds())
    assert held == []
    assert l4.unfounded_premise(LIVE_LINE, held, note=NOTE) == l4.UNSPEAKABLE_PREMISE
    assert l4.unfounded_premise(HEDGED_LINE, held, note=NOTE) == ""
    assert l4.unfounded_premise(
        "I guessed you were testing the mics. Were you?", held, note=NOTE) == ""


def test_with_his_own_words_the_plain_statement_passes():
    at = time.time() - 5 * 86400
    told = telling.Ground(standing=telling.TOLD, text="I'm testing the mics", at=at)
    held = l4.held_lines(_mic_grounds(told))
    assert len(held) == 1 and held[0].startswith("he told me on ")
    assert l4.unfounded_premise(LIVE_LINE, held, note=NOTE) == ""


def test_a_finding_it_read_stays_a_plain_statement_of_what_it_read():
    g = telling.Ground(standing=telling.FOUND, text="nine of the 35 Ixalan cards are reversible",
                       at=time.time() - 86400, source="https://scryfall.com/sets/abc")
    held = l4.held_lines(telling.ground_lines([g]))
    assert held and held[0].startswith("I read (scryfall.com")
    line = "I read on Scryfall that nine of the 35 Ixalan cards are reversible."
    assert l4.unfounded_premise(line, held, note="reversible cards") == ""


def test_every_ask_and_tell_is_held_to_it_and_refused_once_with_the_reason():
    """The check reaches every checked origin, not only a follow-up's. RED:
    `_note_context` carried grounds for a follow-up alone. BRIEF 769: the
    premise loop is off the path (the verdict's `unfounded` judges it, with
    every ground shown: `test_769_...`); the rule stays callable."""
    assert l4.unfounded_premise(LIVE_LINE, l4.held_lines(_mic_grounds()),
                                note=NOTE) == l4.UNSPEAKABLE_PREMISE
    l4._note_context("r-741-mic", {"subject": "x", "note": NOTE}, store=None,
                     held=l4.held_lines(_mic_grounds()))
    assert l4.precheck_run("r-741-mic", LIVE_LINE) == ""
    l4._forget_run("r-741-mic")
    l4._note_context("r-741-mic2", {"subject": "x", "note": NOTE}, store=None,
                     held=l4.held_lines(_mic_grounds()))
    assert l4.precheck_run("r-741-mic2", HEDGED_LINE) == ""
    l4._forget_run("r-741-mic2")
    assert l4.UNSPEAKABLE_PREMISE in l4.RETRY_REASONS
    words = l4.RETRY_WORDS[l4.UNSPEAKABLE_PREMISE]
    assert "looked like" in words and "guess" in words, words


def test_what_it_saw_him_do_is_said_as_it_looked_and_what_he_said_is_715s():
    """The bench's #9 and #12 (12-01 21:33Z "You had a bowl there a minute
    ago."; 22:17Z "That thing you said about not grounding the photo"): a
    camera-based statement is refused with no told line under it; what he
    said is a recount, searched over his own turns by 715's check, not here;
    "what you meant" states nothing."""
    assert l4.unfounded_premise("You had a bowl there a minute ago. What was in it?",
                                [], note="") == l4.UNSPEAKABLE_PREMISE
    assert l4.unfounded_premise("It looked like you had a bowl there. What was in it?",
                                [], note="") == ""
    assert l4.unfounded_premise("You said you'd fix the arm on Tuesday.", [], note="") == ""
    assert l4.unfounded_premise("I never worked out what you meant by that photo line.",
                                [], note="") == ""


def test_a_line_with_no_claim_about_him_is_not_touched():
    """PIN: a greeting, a line about itself, a question asked openly."""
    for line in ("Morning.", "I read something odd about octopuses today.",
                 "Were you working on the mics earlier?",
                 "How did the recording go?"):
        assert l4.unfounded_premise(line, [], note="") == "", line


# ------------------------------------------------ (4) overheard alone is not asked


def _turn(store, text: str, source: str) -> int:
    return store.append("turns", {"session_id": "reachy", "role": "user", "text": text,
                                  "source": source, "speaker": "speaker_1",
                                  "run_id": None}, writer="test")


def _question(now: float, cites: list[int]) -> dict:
    return {"question": "Are the three plates for the card shuffler?",
            "why": "inner_life", "status": "open", "kind": "question", "origin": "live",
            "resolve_via": "ask him", "salience": 0.9,
            "first_seen": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 600)),
            "cites": [{"table": "turns", "id": i} for i in cites]}


def test_an_overheard_only_question_is_raised_and_one_with_his_words_is(store):
    """BRIEF 758 reversed 741 (4) on his word: an overheard-only question is
    raised, worded as overheard (`test_758_...`)."""
    now = time.time()
    heard = _turn(store, "Three more plates to print.", "overheard")
    key = "curiosity.are-the-three-plates-for-the-card-shuffler"
    store.set("state", key, {"json": _question(now, [heard])}, writer="test")
    assert telling.overheard_only(store, _question(now, [heard]))
    assert key in [k for k, _r in pursuit.asked_rows(store, now=now)]

    his = _turn(store, "I'm printing plates for the shuffler.", "voice")
    both = _question(now, [heard, his])
    store.set("state", key, {"json": both}, writer="test")
    assert not telling.overheard_only(store, both)
    assert key in [k for k, _r in pursuit.asked_rows(store, now=now)]


def test_a_thought_citing_only_overheard_turns_is_overheard_only(store):
    now = time.time()
    heard = _turn(store, "This one is designed for C.", "overheard")
    row = dict(_question(now, [heard]), origin="loom")
    assert telling.overheard_only(store, row)
    assert not telling.overheard_only(store, dict(row, cites=[]))


# ------------------------------------------------ planning's rulings on 741


def _seen(text: str) -> str:
    return telling.ground_line(telling.Ground(standing=telling.SEEN, text=text))


def test_its_own_seeing_needs_the_act_in_a_seen_ground():
    """Planning's ruling (2): "I've noticed you re-seating ..." and "I'm
    watching you shuffle ..." are worded as its own seeing, which is the rule,
    provided the act is in a seen ground (the bench's #10 and #11). With no
    seen ground for the act it is refused."""
    noticed = "I've noticed you re-seating those headphones. Is one cup tighter?"
    watching = "I'm watching you shuffle those gray cards."
    for line in (noticed, watching):
        assert l4.unfounded_premise(line, [], note="", seen=[]) == l4.UNSPEAKABLE_PREMISE, line
    assert l4.unfounded_premise(noticed, [], note="",
                                seen=[_seen("re-seating his headphones")]) == ""
    assert l4.unfounded_premise(watching, [], note="",
                                seen=[_seen("shuffles a stack of gray cards")]) == ""
    #: A seen ground of something else does not hold the act.
    assert l4.unfounded_premise(watching, [], note="",
                                seen=[_seen("drinks from a mug")]) == l4.UNSPEAKABLE_PREMISE
    #: Wired: a run's seen lines are noted beside its told and found ones.
    lines = [_seen("re-seating his headphones")]
    l4._note_context("r-741-seen", {"subject": "x", "note": "n"}, store=None,
                     held=l4.held_lines(lines), seen=l4.seen_lines(lines))
    assert l4.precheck_run("r-741-seen", noticed) == ""
    l4._forget_run("r-741-seen")
    #: BRIEF 769: off the path; the verdict's `unfounded` judges its seeing.
    l4._note_context("r-741-unseen", {"subject": "x", "note": "n"}, store=None,
                     held=[], seen=[])
    assert l4.precheck_run("r-741-unseen", noticed) == ""
    l4._forget_run("r-741-unseen")


def test_a_premise_only_its_own_earlier_line_holds_is_unfounded():
    """Planning's ruling (4), the root of 50618: "Two mics tested in a row"
    was the robot's own line of Friday 27 November (44598), handed back as
    "I said to him on Friday 27 November: ..."; its own words are not his,
    and hold no fact about him."""
    said = telling.Ground(standing=telling.SAID, at=time.time() - 5 * 86400,
                          text="[EMOTION:happy] Hi. [EMOTION:curious] Two mics tested in a "
                               "row — is something actually breaking today, or are you just "
                               "checking?")
    lines = telling.ground_lines([said])
    assert "(my words, not his)" in lines[0]
    assert l4.held_lines(lines) == []
    assert l4.unfounded_premise(LIVE_LINE, l4.held_lines(lines), note=NOTE) == \
        l4.UNSPEAKABLE_PREMISE
    assert l4.unfounded_premise("You were testing mics Friday.", l4.held_lines(lines)) == \
        l4.UNSPEAKABLE_PREMISE


def _sev(store, text: str) -> int:
    return store.append("ledger", {"source": "perception", "json": {
        "event": "sev_event", "kind": "event", "text": text}}, writer="test")


def test_a_question_whose_cites_are_all_seen_rows_is_the_cameras(store):
    """Planning's ruling (3): a thought, or a note_curiosity `why`, whose
    cites are all scene events counts as the camera's for 726b, as one citing
    only overheard turns counts as overheard. RED: a ledger cite was not read,
    so the row rested on its own thought and was not camera-only."""
    from mind import worth

    now = time.time()
    wiped = _sev(store, "wipes the microphone with a white cloth")
    row = dict(_question(now, []), question=NOTE, origin="live",
               why="he's been testing my audio for weeks",
               cites=[{"table": "ledger", "id": wiped, "kind": "sev"}])
    grounds = telling.record_grounds(store, row, now=now)
    assert [g.standing for g in grounds] == [telling.SEEN], grounds
    assert grounds[0].text == "wipes the microphone with a white cloth"
    assert worth.camera_only(store, row, "curiosity.boom")
    #: A turn of his beside it on the point clears it.
    his = _turn(store, "I'm cleaning the boom mic today.", "voice")
    both = dict(row, cites=[*row["cites"], {"table": "turns", "id": his}])
    assert not worth.camera_only(store, both, "curiosity.boom")


def test_a_mulls_pass_cites_alone_are_not_the_cameras(store):
    """PIN, the boom-mic item as 738's cites would stamp it: its pass and its
    tool calls (two recall_memory, a web_search, two web_fetch: run
    r334699a06c0a) are no scene event, so it is not camera-only by its
    cites."""
    from mind import worth

    now = time.time()
    calls = [store.append("ledger", {"source": "gateway", "json": {
        "event": "tool_call", "tool": t, "run_id": "r-mull"}}, writer="test")
        for t in ("recall_memory", "web_search", "web_fetch")]
    row = dict(_question(now, []), question=NOTE,
               cites=[{"table": "run", "id": "r-mull", "kind": "quiet_pressure"},
                      *({"table": "ledger", "id": i, "kind": "tool_call"} for i in calls)])
    assert telling.SEEN not in {g.standing for g in telling.record_grounds(store, row, now=now)}
    assert not worth.camera_only(store, row, "curiosity.boom")
